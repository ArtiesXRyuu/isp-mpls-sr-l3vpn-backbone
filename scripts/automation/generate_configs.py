"""Render, independently validate, and publish generated configurations."""

from contextlib import contextmanager
import ctypes
import errno
from pathlib import Path
import os
from tempfile import TemporaryDirectory

from jinja2 import DictLoader, Environment, StrictUndefined, TemplateError

from automation.inventory_model import read_inventory
from automation.manifest import (BUILD_MANIFEST, TOPOLOGY, add_file, build_manifest, json_bytes,
                                 safe_path, tree_files, verify_build, write_tree)
from automation.profiles import (BASE_DAEMONS, BASE_NETWORK, HOST_GATEWAY, LABEL_POLICY, MPLS_NETWORK,
                                 SHARED_SCRIPTS, files_for)
from automation.render_topology import topology_context, validate_topology
from validate_isis import check_frr_parser, provider_devices, validate_isis
from validate_ldp import validate_ldp
from validate_l3vpn import address, opposite_pe, site_routes, validate_l3vpn
from validate_sr_mpls import validate_sr_mpls
from validate_topology import ROOT, require, validate_reference_topology


BUILD_ROOT = "generated"
BUILD_MARKER = ".automation-build-root"
BUILD_MARKER_CONTENT = b"Inventory-driven lab configuration builds\n"
TEMPLATE_NAMES = (
    "topology.clab.yml.j2", "router.conf.j2", "isis.conf.j2", "ldp.conf.j2", "vpn.conf.j2",
    "tenant.conf.j2", "ce.conf.j2", "sr.conf.j2", "daemons.j2", "label-manager.conf.j2",
)
DESCRIPTIONS = {
    "base": "The base lab relies on kernel-connected routes and host default gateways.",
    "isis": "Only the provider routers use this daemon profile.",
    "ldp": "Only provider routers in the ldp profile use these daemons.",
    "vpn-pe": "Only the two provider edge routers in the VPN profile use these daemons.",
    "sr-core": "SR-MPLS core daemons.",
    "sr-pe": "SR-MPLS edge daemons.",
}
REFERENCE_DIRS = ("base", "isis", "ldp", "l3vpn", "sr-mpls")


def template_env(templates):
    return Environment(loader=DictLoader({name: content.decode("utf-8") for name, content in templates.items()}),
                       undefined=StrictUndefined, autoescape=False, keep_trailing_newline=True,
                       trim_blocks=True, lstrip_blocks=True, newline_sequence="\n")


class Generator:
    def __init__(self, root=ROOT):
        self.root = root
        self.model = read_inventory(root)
        self.templates = {name: safe_path(root, f"templates/{name}").read_bytes() for name in TEMPLATE_NAMES}
        extras = {p.name for p in (root / "templates").iterdir()} - self.templates.keys()
        require(not extras, f"Unexpected templates: {sorted(extras)}")
        self.helpers = {name: safe_path(root, name).read_bytes() for name in SHARED_SCRIPTS}
        self.build_inputs = {**self.helpers, "requirements.txt": safe_path(root, "requirements.txt").read_bytes()}
        self.environment = template_env(self.templates)
        self.reference_configs = self.render_router_configs()
        self.builds = {profile: self.render_profile(profile) for profile in self.model.profiles}

    def render(self, template, **context):
        try:
            return self.environment.get_template(template).render(**context).encode("utf-8")
        except TemplateError as exc:
            raise ValueError(f"Template {template}: {exc}") from exc

    def router_context(self, variant, name, device):
        model = self.model
        protocol = model.runtime["protocols"]
        components = model.variants[variant]["components"]
        context = {"components": components, "name": name, "device": device, "asn": model.asn,
                   "endpoints": model.backbone_endpoints(name), "sr": model.sr,
                   "process": protocol["isis_process"], "loopback_metric": protocol["isis_loopback_metric"],
                   "fec_filter": protocol["ldp_fec_filter"],
                   "provider_prefixes": [d["loopback_ipv4"] for d in provider_devices(model.devices).values()]}
        if "isis" in components:
            context["router_id"] = address(device["loopback_ipv4"])
        if "vpn" in components:
            peer = opposite_pe(name)
            context["peer_ip"] = address(model.devices[peer]["loopback_ipv4"])
            services = []
            for vrf, policy in model.tenants.items():
                local, remote = (f"{vrf.upper()}-{group}" for group in ("LOCAL", "REMOTE"))
                here, there = model.sites[name, vrf], model.sites[peer, vrf]
                services.append({"vrf": vrf, "routes": site_routes(here, there)[0],
                                 "rd": policy["route_distinguishers"][name], "rt": policy["route_target"],
                                 "local": local, "remote": remote,
                                 "policies": [(local, here.prefixes), (remote, there.prefixes)]})
            context["services"] = services
        if "ce" in components:
            here, = [site for site in model.sites.values() if site.ce == name]
            context["ce_routes"] = site_routes(here, model.sites[opposite_pe(here.pe), here.vrf])[1]
        return context

    def render_router_configs(self):
        files = {}
        job_variants = {(variant, name) for roles in self.model.profiles.values()
                        for name, device in self.model.devices.items()
                        for variant in (roles[device["role"]],) if variant != "host"}
        for variant in sorted({variant for variant, _ in job_variants} - {"vpn-ce"}):
            path, _ = files_for(variant, "unused")
            variant_policy = self.model.variants[variant]
            add_file(files, path, self.render("daemons.j2", description=DESCRIPTIONS[variant],
                                             base_daemons=BASE_DAEMONS, enabled=variant_policy["daemons"],
                                             sr="sr" in variant_policy["components"]))
        add_file(files, files_for("base", "unused")[1], self.render("router.conf.j2", components=["base"]))
        for variant, name in sorted(job_variants):
            if variant != "base":
                device = self.model.devices[name]
                _, path = files_for(variant, device["runtime_name"])
                add_file(files, path, self.render("router.conf.j2", **self.router_context(variant, name, device)))
        add_file(files, LABEL_POLICY, self.render("label-manager.conf.j2", sr=self.model.sr))
        return files

    def render_profile(self, profile):
        context = topology_context(self.model, profile)
        files = dict(self.model.sources)
        helpers = {BASE_NETWORK, HOST_GATEWAY}
        for node in context["nodes"].values():
            for bind in node.get("binds", []):
                source = bind.split(":", 1)[0]
                if source in self.helpers:
                    helpers.add(source)
                elif source not in files:
                    add_file(files, source, self.reference_configs[source])
        if self.model.variants[self.model.profiles[profile]["provider_core"]]["staged"]:
            helpers.add(MPLS_NETWORK)
        for path in sorted(helpers):
            add_file(files, path, self.helpers[path])
        add_file(files, TOPOLOGY, self.render("topology.clab.yml.j2", **context))
        validate_topology(files[TOPOLOGY], context, files)
        add_file(files, BUILD_MANIFEST, json_bytes(build_manifest(
            profile, self.model, {f"templates/{name}": value for name, value in self.templates.items()},
            self.build_inputs, files)))
        verify_build(files, profile)
        return files

    def references(self):
        return {**self.reference_configs, TOPOLOGY: self.builds["base"][TOPOLOGY]}

    @contextmanager
    def validated_references(self, *, parser=False):
        with TemporaryDirectory(prefix="lab-config-validation-") as directory:
            root = Path(directory)
            write_tree(root, self.references())
            model = self.model
            topology = validate_topology(self.builds["base"][TOPOLOGY],
                                         topology_context(model, "base"), self.builds["base"])
            validate_reference_topology(topology, model.devices, model.topology_links,
                                        model.runtime["frrouting"]["image"])
            require(self.reference_configs["configs/base/frr.conf"].splitlines()
                    == [b"frr defaults traditional", b"service integrated-vtysh-config"],
                    "Unexpected commands in base FRR configuration")
            options = {"config_root": root, "check_diagrams": False, "report": False}
            validate_isis(model.devices, model.links, model.settings, **options)
            options["profile_model"] = (model.profiles, model.variants)
            validate_ldp(model.devices, model.links, topology, **options)
            validate_l3vpn(model.devices, model.links, model.settings, topology,
                           document={"tenants": model.tenants}, **options)
            validate_sr_mpls(model.devices, model.links, topology, plan=model.sr, **options)
            if parser:
                paths = {name: root / name for name in sorted(self.reference_configs) if name.endswith(".conf")}
                check_frr_parser(model.runtime["frrouting"]["image"], paths)
            yield root


def exchange_trees(staged, target):
    """Replace an existing tree in one Linux directory exchange or fail with it intact."""
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(libc, "renameat2", None)
    if renameat2 is None:
        raise OSError(errno.ENOSYS, "Atomic directory exchange is unavailable", str(target))
    renameat2.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    renameat2.restype = ctypes.c_int
    at_fdcwd, rename_exchange = -100, 2
    if renameat2(at_fdcwd, os.fsencode(staged), at_fdcwd, os.fsencode(target), rename_exchange) != 0:
        code = ctypes.get_errno()
        raise OSError(code, f"Atomic directory exchange failed: {os.strerror(code)}", str(target))


def publish_tree(parent, name, files, *, replace, staging_parent=None):
    """Stage a complete generated tree and publish it under the caller's lab lock."""
    target = safe_path(parent, name)
    require(target.parent == parent.absolute(), "Build publication requires a direct child")
    existing = target.exists()
    require(not existing or replace, f"Output already exists: {target}")
    if existing:
        tree_files(target)  # Never move symlinks or special files into disposable staging.
    with TemporaryDirectory(prefix=".build-", dir=staging_parent or parent) as scratch:
        staged = Path(scratch) / "new"
        staged.mkdir()
        write_tree(staged, files)
        if existing:
            exchange_trees(staged, target)
        else:
            os.replace(staged, target)


def publish_generated(generator, profiles):
    root = generator.root
    directory = safe_path(root, BUILD_ROOT)
    marker = safe_path(directory, BUILD_MARKER)
    if directory.exists():
        require(directory.is_dir() and marker.is_file() and marker.read_bytes() == BUILD_MARKER_CONTENT,
                "Refusing to replace a directory without the generated-build marker")
    if tuple(profiles) == tuple(generator.builds):
        if directory.exists():
            require(all(child.name in {BUILD_MARKER, *generator.builds} for child in directory.iterdir()),
                    "Unexpected paths in generated root. Inspect them before replacing the build.")
        files = {BUILD_MARKER: BUILD_MARKER_CONTENT}
        for profile in profiles:
            for path, data in generator.builds[profile].items():
                add_file(files, f"{profile}/{path}", data)
        publish_tree(root, BUILD_ROOT, files, replace=True)
    else:
        profile, = profiles
        if not directory.exists():
            publish_tree(root, BUILD_ROOT, {BUILD_MARKER: BUILD_MARKER_CONTENT}, replace=False)
        # Keep interrupted staging outside the generated root, whose contents are allowlisted.
        publish_tree(directory, profile, generator.builds[profile], replace=True, staging_parent=root)
