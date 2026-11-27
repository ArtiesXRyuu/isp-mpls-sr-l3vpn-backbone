# Compatibility and version candidates

See [PART 02 runtime qualification](runtime-qualification.md) for selected
artifacts and observed host and image checks.

PART 01 records versions for qualification. The observed cloud machine ran
Debian 13 on Linux `6.18.57` (amd64) and exposed a rootless Docker daemon.
The Docker client connected to the daemon and an unprivileged
`unshare --net true` from the task shell failed with `Operation not permitted`.
Containerlab, FRR images, kernel feature support, and lab forwarding require
runtime validation. A Linux VM with authorized network administration is the
reference target if the managed cloud environment cannot wire namespaces or
enable the required features.

| Component | Candidate | Evidence and qualification |
| --- | --- | --- |
| Linux | Debian 13 amd64 with Linux 6.18.57 as an initial reference point | Version observed locally. Confirm support and availability for the target VM and record the exact kernel package and configuration used. |
| Docker Engine | 29.9.2 | [Moby release](https://github.com/moby/moby/releases/tag/docker-v29.9.2) confirmed. Client and rootless server versions observed. Qualify the Containerlab daemon and network operations on the selected host. |
| Containerlab | 0.72.0 | [Upstream release](https://github.com/srl-labs/containerlab/releases/tag/v0.72.0) confirmed. Verify the release artifact and test Linux node wiring, mounts, startup, and teardown. |
| FRRouting | 10.4.1 | [Upstream release](https://github.com/FRRouting/frr/releases/tag/frr-10.4.1) confirmed. Qualify an amd64 image or reproducible build providing `zebra`, `isisd`, `ldpd`, `bgpd`, and `staticd`. Verify the binaries and pin the image by digest. |
| Python | 3.12.14 | [CPython tag](https://github.com/python/cpython/releases/tag/v3.12.14) confirmed and interpreter observed locally. Qualify the later generator and test harness in a locked environment. |
| PyYAML | 6.0.3 | [PyPI release metadata](https://pypi.org/pypi/PyYAML/6.0.3/json) confirmed and available locally for static YAML validation. Pin a verified artifact when adding project dependencies. |

Select an open-source Linux test host image with `iproute2`, an ICMP probe
tool, and a way to capture or inspect labeled traffic on the provider side.
Verify and pin the image and packages when choosing the runtime. PART 01
commits no runtime image references.

## Linux requirements

- Verify `CONFIG_NET_NS` and `CONFIG_VETH` and any required bridge support.
  Containerlab must be able to create namespaces, attach veth pairs, and
  manipulate interfaces with authorized network administration.
- Verify `CONFIG_NET_VRF` and IPv4 multiple routing tables. Create two Linux VRF
  devices, bind the correct access ports, and confirm separate lookup tables.
- Verify `CONFIG_MPLS`, `CONFIG_MPLS_ROUTING`, and `CONFIG_MPLS_IPTUNNEL`.
  When built as modules, arrange for the host to load `mpls_router` and
  `mpls_iptunnel`. Containers share the host kernel.
- Verify namespace-scoped IPv4 forwarding, a nonzero
  `net.mpls.platform_labels` large enough to index the highest installed
  local label, and `net.mpls.conf.<interface>.input` on label-receiving links.
  The label table must cover the planned SRGB through 23999 and any dynamically
  allocated labels used in that namespace.
- Verify raw-packet access for IS-IS Ethernet frames and capture tools,
  permissions for Zebra to program route and MPLS tables, VRF-aware reverse
  path filtering behavior, and backbone MTU headroom across all veth links.

Relevant references include the Linux kernel's
[VRF documentation](https://docs.kernel.org/networking/vrf.html),
[MPLS sysctls](https://docs.kernel.org/networking/mpls-sysctl.html), and the
[versioned Containerlab installation guide](https://github.com/srl-labs/containerlab/blob/v0.72.0/docs/install.md).

## FRRouting limitations and gates

- The [10.4.1 IS-IS manual](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/isisd.rst#segment-routing)
  describes SR-MPLS support as experimental and lists limitations including
  level redistribution, Binding SIDs, SRMS, and multiple SRGBs. The profile
  uses one level, one SRGB, and algorithm 0. The SRLB documentation and
  implementation are reconciled in the release investigation below.
- The [10.4.1 BGP manual](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/bgp.rst#l3vpn-vrfs)
  documents VPN labels and describes LDP or BGP labeled unicast for transport.
  Qualify SR-MPLS independently by proving that Zebra installs the Prefix-SID
  path, BGP resolves and installs the remote VPN route through it, and the
  kernel forwards labeled tenant traffic with LDP disabled.
- BGP automatic VPN label allocation uses Zebra. Verify label allocation,
  non-conflicting SRGB reservations, per-VRF forwarding installation, and
  the actual label stack from an ingress capture. The
  [10.4.1 LDP manual](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/ldpd.rst)
  also identifies the kernel as the label forwarding plane.
- If a candidate fails any profile gate, record the smallest failing scenario
  and evaluate a documented alternate FRR build or candidate before changing
  the design. A successful IS-IS adjacency or VPN route advertisement alone
  leaves the forwarding gate open.

## FRRouting 10.4.1 SR-MPLS and VPNv4

The experimental-status note lists SRLB as a limitation. The same
release's CLI documents the optional `local-block` argument. In 10.4.1,
`isis_sr_start()` calls the Zebra label manager for the SRLB and
SRGB, and `sr_adj_sid_add_single()` allocates labels from the SRLB.
The profile uses the release's default SRLB range explicitly and
qualifies both its reservation and its installed Adj-SIDs.
[IS-IS manual](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/isisd.rst#segment-routing)
and [IS-IS SR implementation](https://github.com/FRRouting/frr/blob/frr-10.4.1/isisd/isis_sr.c)

| Stage | Release-specific behavior and acceptance gate |
| --- | --- |
| Advertisement and SPF | IS-IS encodes SR capabilities in the router LSP and the indexed Node-SID under the loopback reachability TLV. The penultimate router computes implicit-null when the no-PHP flag is clear. Check the LSDB and the algorithm 0 route label. |
| Reservation and allocation | IS-IS requests explicit SRGB and SRLB chunks. Zebra rejects conflicts and serves dynamic requests from the configured pool. The launch wrappers establish the dynamic range before clients request labels. Verify ownership and ranges with `show debugging label-table json`. |
| Route and LFIB installation | `isis_zebra_add_nexthops()` includes Prefix-SID labels on unicast route next hops and SR MPLS operations. Zebra writes the IPv4 encap and LFIB actions via Linux netlink. Check both kernel tables and the FRR view. |
| BGP next-hop tracking | `bgp_nht.c` evaluates the labeled next hop for MPLS VPN imports. Its update handler derives labeled validity from the label stack in the Zebra nexthop update. An established loopback session by itself leaves this gate open. |
| VPN stack and egress | Zebra's recursive nexthop resolution prepends the resolved transport labels to the parent VPN service label. The VPN per-VRF binding programs a service-label pop toward the VRF interface. Check the installed two-label VRF route, PHP on the final provider link, and IPv4 at the correct access port. |

Source references for the chain are [LSP generation](https://github.com/FRRouting/frr/blob/frr-10.4.1/isisd/isis_lsp.c),
[IS-IS ZAPI](https://github.com/FRRouting/frr/blob/frr-10.4.1/isisd/isis_zebra.c),
[Zebra label manager](https://github.com/FRRouting/frr/blob/frr-10.4.1/zebra/label_manager.c),
[Zebra nexthop resolution](https://github.com/FRRouting/frr/blob/frr-10.4.1/zebra/zebra_nhg.c),
[Zebra netlink encoding](https://github.com/FRRouting/frr/blob/frr-10.4.1/zebra/rt_netlink.c),
[BGP next-hop tracking](https://github.com/FRRouting/frr/blob/frr-10.4.1/bgpd/bgp_nht.c),
[BGP VPN labels](https://github.com/FRRouting/frr/blob/frr-10.4.1/bgpd/bgp_mplsvpn.c),
and [Zebra VRF label installation](https://github.com/FRRouting/frr/blob/frr-10.4.1/zebra/zapi_msg.c).

Upstream `isis_sr_topo1` covers IPv4 and IPv6 SR routes, labels, PHP
variants, invalid SID and range configuration, and changes to the ring.
`bgp_l3vpn_label_export` covers automatic VPN labels, local conflicts,
and the dynamic-block configuration in an LDP-backed topology.
The lab uses those component checks to inform its integrated, LDP-free
SR-MPLS VPN test. The joint qualification remains open on the pinned image
until the [Linux workflow](sr-mpls-validation.md) records the VRF route
and actual packet stack. A version change has no verified requirement
from the static checks. [IS-IS SR topotest](https://github.com/FRRouting/frr/tree/frr-10.4.1/tests/topotests/isis_sr_topo1)
and [VPN label topotest](https://github.com/FRRouting/frr/tree/frr-10.4.1/tests/topotests/bgp_l3vpn_label_export)
