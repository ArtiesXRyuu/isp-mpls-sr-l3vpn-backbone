# MPLS Segment Routing L3VPN Backbone Design

An ISP backbone laboratory for comparing MPLS/LDP and SR-MPLS transport
with MP-BGP VPNv4 services. It uses Linux, Docker, Containerlab and FRRouting,
with YAML inventories and Python automation for reproducible configuration.

## Current status

Source candidate: `v1.0.0-rc.1`. All ten development phases have delivered
source code and documentation. Static checks and the pinned FRR integrated
parser passed in the recorded validation environment. Live acceptance for
PART 02–10 remains open: the managed cloud host lacks the required MPLS
kernel and networking capabilities.

## Getting started

Use the [Ubuntu 24.04 quick start](docs/linux-quickstart.md) for host setup
and the [deployment guide](docs/deployment.md) for lifecycle commands.

- `make validate`: static validation.
- `make validate-frr`: integrated FRR configuration parser.
- `make preflight`: host and runtime qualification.
- `make deploy PROFILE=base`: deploy the base profile on a qualified host.
- `make test-base`: check the base deployment.
- `make status` and `make destroy`: inspect and remove the owned deployment
  before switching profiles.

The `isis`, `ldp`, `ldp-vpn`, and `sr-mpls` profiles have dedicated acceptance
commands (`make test-isis`, `make test-ldp`, `make test-l3vpn`, and
`make test-sr-mpls`). The [test framework](docs/testing-framework.md),
[resilience validation](docs/resilience-validation.md), and [automation guide](docs/network-automation.md)
explain offline checks, runtime evidence and generated configuration.
See [final validation](docs/final-validation.md), [release readiness](docs/release-readiness.md)
and [known limitations](docs/known-limitations.md) for the qualification boundary.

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
| [Original development prompts](development/prompts/) | Ten historical task specifications used during AI-assisted development; retained for requirements traceability |
| [Requirements traceability](docs/requirements-traceability.md) | Mapping from original task requirements to implementation and evidence |

## License

[MIT License](LICENSE). Original lab automation, configuration, tests and documentation only. FRRouting, Containerlab, Linux, container images and third-party dependencies retain their own terms. See [license scope](LICENSE-SCOPE.md). All third-party terms remain applicable.
