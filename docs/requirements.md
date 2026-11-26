# Requirements

## Functional requirements

| ID | Requirement |
| --- | --- |
| F01 | Model one provider AS 65000 with PE1 in Ankara, PE2 in Istanbul, four core routers, four CEs, and four test hosts. |
| F02 | Connect both PEs via internally node-disjoint three-link routes. Provide a deterministic primary route and alternate route in both directions. |
| F03 | Use IS-IS Level 2 for provider IPv4 reachability, including all six provider loopbacks. |
| F04 | Provide two selectable profiles on the same topology. LDP supplies the transport labels in `ldp`, and IS-IS Prefix-SIDs supply them in `sr-mpls`. |
| F05 | Exchange IPv4 VPN routes and service labels between the PEs using MP-BGP within AS 65000. |
| F06 | Keep tenant A and B in separate VRFs. Support identical tenant IPv4 LAN and PE–CE transit prefixes at each city. |
| F07 | Restore intersite traffic for both tenants after loss of any one primary backbone link or primary transit router. Verify the forwarding path after restoration. |
| F08 | Generate topology and configuration deterministically from validated inventory and a selected profile in a later phase. |
| F09 | Automate checks for topology, control plane, forwarding, isolation, and failure recovery in a later phase. |

## Non-functional requirements

| ID | Requirement |
| --- | --- |
| N01 | Use an open-source stack based on Linux, Docker, Containerlab, FRRouting, Python, and YAML. |
| N02 | Verify and pin installable versions, build inputs, and image digests before adopting them. Record the tested host and artifact matrix. |
| N03 | Keep site identities, interface assignments, addressing, protocol choices, and tests traceable across the inventories and documentation. |
| N04 | Keep credentials and generated state outside tracked inputs. Ensure lab data traffic cannot use the management plane as a fallback. |
| N05 | Record evidence and measurable outcomes for each profile independently and make the final lab reproducible on a clean supported host. |

PART 01 delivers the design and static consistency checks. See the
[test plan](test-plan.md) for acceptance thresholds and the [roadmap](../ROADMAP.md)
for implementation sequencing.
