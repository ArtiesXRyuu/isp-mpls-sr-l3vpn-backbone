# Design decisions

| ID | Decision | Rationale and trade-off |
| --- | --- | --- |
| D01 | Use one private AS with direct loopback iBGP between the PEs. | Two endpoints need one session. Route reflection and inter-AS policy can be studied separately. |
| D02 | Use two internally node-disjoint paths and unequal IS-IS metrics. | The alternate survives any one transit router or backbone link failure. Predictable forwarding makes each profile easier to compare. |
| D03 | Use one Level 2 IS-IS domain and algorithm 0. | The topology only needs a flat domain. Keeping both profiles on the same IGP reduces the variables in failure tests. |
| D04 | Run LDP and SR-MPLS as separate profiles. | A packet or forwarding entry can be attributed to the selected signaling method. A profile change uses a fresh lab state to avoid stale label entries. |
| D05 | Use separate VRFs, unique per-PE/per-tenant RDs, and one RT per tenant. | The VRFs scope overlapping connected and remote routes. The RDs preserve distinct VPNv4 identities and the RTs constrain imports. |
| D06 | Use explicit static service routes and narrowly scoped exports. | The test focuses on the provider core and L3VPN. Static routes suit this small inventory and require revision if sites or prefixes change. |
| D07 | Reuse site LAN and transit addresses across tenants and assign unique probe /32s. | Overlap is exercised directly. Unique probes give the isolation test unambiguous destinations even where customer LAN and host IPs match exactly. |
| D08 | Store topology intent in YAML and qualify runtime artifacts separately. | Design can be reviewed before Containerlab schemas, image digests, and platform assumptions are verified. Later renderers should preserve a single source of endpoint and addressing data. |
| D09 | Reserve MTU headroom on backbone links. | A target IP MTU of 1500 for customer traffic and at least 1600 on backbone interfaces leaves room for transport and VPN label overhead. Effective forwarding MTU must be measured. |

The [addressing plan](ip-addressing.md), [compatibility gates](compatibility.md),
and [test plan](test-plan.md) define the checks that follow from these choices.
