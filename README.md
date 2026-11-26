# MPLS Segment Routing L3VPN Backbone Design

A reproducible, open-source ISP backbone lab designed around Linux, Docker,
Containerlab, FRRouting, Python, YAML, and Infrastructure as Code.

## Current status

PART 01 defines the architecture, IPv4 allocation, intended topology, and
acceptance criteria. The YAML inventories describe the design and serve as input
for future tooling. Containerlab deployment, router configuration, and runtime
tests are planned for later phases.

## Network design

Provider AS **65000** connects **PE1 (Ankara)** and **PE2 (Istanbul)** over two
internally node-disjoint backbone paths. The lab has two provider edge routers,
four provider core routers, four customer edge routers, and four test hosts.
Customer A and Customer B use separate VRFs on both PEs and reuse the same IPv4
space. Each transport profile uses the same topology and VPN design.

| Profile | Core reachability | Transport labels | VPN service |
| --- | --- | --- | --- |
| `ldp` | IS-IS Level 2 | MPLS/LDP | MP-BGP VPNv4 |
| `sr-mpls` | IS-IS Level 2 | SR-MPLS Prefix-SIDs | MP-BGP VPNv4 |

## Project references

| File | Contents |
| --- | --- |
| [Requirements](docs/requirements.md) | Functional and non-functional requirements |
| [Architecture](docs/architecture.md) | Device roles, paths, and isolation boundaries |
| [Topology diagram](diagrams/topology.mmd) | Mermaid view of all fourteen links |
| [Device inventory](inventory/devices.yml) and [link inventory](inventory/links.yml) | Node identities, endpoint interfaces, and IP allocations |
| [IPv4 addressing](docs/ip-addressing.md) | Provider and customer addresses, VRFs, and route policy |
| [Protocols](docs/protocols.md) | Planned underlay, label transport, and VPN control plane |
| [Design decisions](docs/design-decisions.md) | Rationale and trade-offs |
| [Compatibility](docs/compatibility.md) | Version candidates and runtime qualification gates |
| [Test plan](docs/test-plan.md) | Measurable design and runtime acceptance criteria |
| [Roadmap](ROADMAP.md) | Ten development phases |
| [Agent instructions](AGENTS.md) | Repository development and validation rules |
| [PART 01 brief](development/prompts/part-01.md) | Original development instruction |
