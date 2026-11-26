# MPLS Segment Routing L3VPN Backbone Design

A reproducible, open-source ISP backbone lab designed around Linux, Docker,
Containerlab, FRRouting, Python, YAML, and Infrastructure as Code.

## Current status

PART 02 implements the base Containerlab topology and inventory-driven Linux
configuration. PART 03 adds an IPv4 IS-IS Level 2 underlay for the six
providers. Static checks and the pinned FRR integrated parser passed.
Runtime acceptance for both parts remains open because the managed cloud
host could not provide the required Docker and network privileges.

Run `make validate` for static checks and `make validate-frr` for the
integrated FRR parser. Use `make deploy PROFILE=base` and `make test-base`
for base qualification, then `make deploy PROFILE=isis` and `make test-isis`
for the underlay. Run `make preflight` first, and use `make status` and
`make destroy` with the recorded deployment. See the [deployment guide](docs/deployment.md)
and [PART 03 validation record](docs/isis-validation.md).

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
| `ldp` | IS-IS Level 2 | MPLS/LDP | MP-BGP VPNv4 | Planned |
| `sr-mpls` | IS-IS Level 2 | SR-MPLS Prefix-SIDs | MP-BGP VPNv4 | Planned |

## Project references

| File | Contents |
| --- | --- |
| [Requirements](docs/requirements.md) | Functional and non-functional requirements |
| [Architecture](docs/architecture.md) | Device roles, paths, and isolation boundaries |
| [Topology diagram](diagrams/topology.mmd) | Mermaid view of all fourteen links |
| [IS-IS underlay](docs/isis-underlay.md) and [provider diagram](diagrams/isis-underlay.mmd) | Level 2 identities, link costs, and provider profile |
| [Device inventory](inventory/devices.yml) and [link inventory](inventory/links.yml) | Node identities, endpoint interfaces, and IP allocations |
| [IPv4 addressing](docs/ip-addressing.md) | Provider and customer addresses, VRFs, and route policy |
| [Protocols](docs/protocols.md) | IS-IS underlay, planned label transport and VPN control plane |
| [Design decisions](docs/design-decisions.md) | Rationale and trade-offs |
| [Compatibility](docs/compatibility.md) | Version candidates and runtime qualification gates |
| [Test plan](docs/test-plan.md) | Measurable design and runtime acceptance criteria |
| [Roadmap](ROADMAP.md) | Ten development phases |
| [Agent instructions](AGENTS.md) | Repository development and validation rules |
| [PART 01 brief](development/prompts/part-01.md), [PART 02 brief](development/prompts/part-02.md), and [PART 03 brief](development/prompts/part-03.md) | Original development instructions |
