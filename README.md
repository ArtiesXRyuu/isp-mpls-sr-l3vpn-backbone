# MPLS Segment Routing L3VPN Backbone Design

A reproducible, open-source ISP backbone lab designed around Linux, Docker,
Containerlab, FRRouting, Python, YAML, and Infrastructure as Code.

## Current status

PART 02 implements the base Containerlab topology and inventory-driven Linux
configuration. PART 03 adds an IPv4 IS-IS Level 2 underlay for the six
providers. PART 04 adds traditional IPv4 MPLS/LDP transport for their
loopbacks. PART 05 adds IPv4 L3VPN services for the two customers.
PART 06 adds an IS-IS SR-MPLS profile for those services.
Static checks and the pinned FRR integrated parser passed.
Runtime acceptance for PART 02 through PART 06 remains open. The managed
cloud host has rootless Docker, denied network namespace and raw socket
operations, and a kernel built without MPLS support.

Run `make validate` for static checks and `make validate-frr` for the
integrated FRR parser. Use `make deploy PROFILE=base` and `make test-base`
for base qualification, then deploy and qualify `isis` with
`make test-isis`, `ldp` with `make test-ldp`, `ldp-vpn` with
`make test-l3vpn`, and `sr-mpls` with `make test-sr-mpls`. Run `make preflight`
first. Use `make status` and `make destroy` with the recorded deployment
before switching profiles. See the [deployment guide](docs/deployment.md),
[PART 03 validation record](docs/isis-validation.md),
[PART 04 validation record](docs/mpls-validation.md),
[PART 05 validation record](docs/l3vpn-validation.md), and
[PART 06 validation record](docs/sr-mpls-validation.md).

PART 07 adds inventory-scoped link and core-router isolation tests,
recovery, and LDP versus SR-MPLS convergence reporting. Run
`make test-resilience-offline` for the synthetic checks. The live
commands and their remaining acceptance criteria are in the
[PART 07 validation record](docs/resilience-validation.md).

PART 08 generates all five profiles from validated YAML and checks
tracked reference drift. Deployments use a read-only, hashed
configuration snapshot. See the [automation guide](docs/network-automation.md)
and [PART 08 validation record](docs/automation-validation.md).
Runtime acceptance for PART 02–08 remains open.

PART 09 adds the Pytest regression suite, offline coverage, and
separate static, parser, and authorized Linux runtime workflows.
Runtime acceptance for PART 02–09 remains open. See the
[testing framework](docs/testing-framework.md) and
[PART 09 validation record](docs/testing-validation.md).

PART 10 prepares the `v1.0.0-rc.1` source candidate with an Ubuntu
bootstrap, final audit and evidence-bound release gate. Live Linux
acceptance remains open. [Linux quick start](docs/linux-quickstart.md) ·
[Final validation](docs/final-validation.md) · [Known limitations](docs/known-limitations.md)

## Network design

Provider AS **65000** connects **PE1 (Ankara)** and **PE2 (Istanbul)** over two
internally node-disjoint backbone paths. The lab has two provider edge routers,
four provider core routers, four customer edge routers, and four test hosts.
Customer A and Customer B use separate VRFs on both PEs and reuse the same IPv4
space. Each transport profile uses the same topology and VPN design.

| Profile | Core reachability | Transport labels | VPN service | Availability |
| --- | --- | --- | --- | --- |
| `base` | Directly connected IPv4 | None | None | Default |
| `isis` | IS-IS Level 2 | None | None | Implemented |
| `ldp` | IS-IS Level 2 | MPLS/LDP | None | Implemented transport |
| `ldp-vpn` | IS-IS Level 2 | MPLS/LDP | MP-BGP VPNv4 | Implemented |
| `sr-mpls` | IS-IS Level 2 | SR-MPLS Prefix-SIDs | MP-BGP VPNv4 | Implemented |

## Project references

| File | Contents |
| --- | --- |
| [Requirements](docs/requirements.md) | Functional and non-functional requirements |
| [Architecture](docs/architecture.md) | Device roles, paths, and isolation boundaries |
| [Topology diagram](diagrams/topology.mmd) | Mermaid view of all fourteen links |
| [IS-IS underlay](docs/isis-underlay.md) and [provider diagram](diagrams/isis-underlay.mmd) | Level 2 identities, link costs, and provider profile |
| [MPLS/LDP transport](docs/mpls-ldp.md) and [label flow](diagrams/mpls-label-flow.mmd) | Router IDs, label policy, Linux data plane, and PHP |
| [MPLS L3VPN services](docs/l3vpn-services.md), [VPN topology](diagrams/l3vpn-topology.mmd), and [label stack](diagrams/l3vpn-label-stack.mmd) | VPNv4 routing, tenant statics, RDs, RTs, and two-label forwarding |
| [Segment Routing](docs/segment-routing.md), [SR topology](diagrams/sr-mpls-topology.mmd), and [SR label stack](diagrams/sr-mpls-label-stack.mmd) | Node-SIDs, label reservations, and SR-backed VPNv4 forwarding |
| [LDP and SR-MPLS comparison](docs/ldp-vs-sr-mpls.md) | Expected transport behavior and compatibility gates |
| [Device inventory](inventory/devices.yml) and [link inventory](inventory/links.yml) | Node identities, endpoint interfaces, and IP allocations |
| [IPv4 addressing](docs/ip-addressing.md) | Provider and customer addresses, VRFs, and route policy |
| [Protocols](docs/protocols.md) | IS-IS, MPLS/LDP, SR-MPLS, and VPNv4 |
| [Design decisions](docs/design-decisions.md) | Rationale and trade-offs |
| [Compatibility](docs/compatibility.md) | Version candidates and runtime qualification gates |
| [Test plan](docs/test-plan.md) | Measurable design and runtime acceptance criteria |
| [Roadmap](ROADMAP.md) | Ten development phases |
| [Agent instructions](AGENTS.md) | Repository development and validation rules |
| [PART 01 brief](development/prompts/part-01.md), [PART 02 brief](development/prompts/part-02.md), [PART 03 brief](development/prompts/part-03.md), [PART 04 brief](development/prompts/part-04.md), [PART 05 brief](development/prompts/part-05.md), and [PART 06 brief](development/prompts/part-06.md) | Original development instructions |

## License

[MIT License](LICENSE). Original lab automation, configuration, tests and documentation only. FRRouting, Containerlab, Linux, container images and third-party dependencies retain their own terms. See [license scope](LICENSE-SCOPE.md). All third-party terms remain applicable.
