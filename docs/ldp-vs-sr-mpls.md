# Traditional LDP and SR-MPLS transport comparison

The comparison uses the same two-tenant VPN service intent and physical
topology for `ldp-vpn` and `sr-mpls`. It describes the expected behavior
from configuration and release-specific source inspection. The runtime
acceptance for both profiles is open.

| Topic | LDP transport | SR-MPLS transport |
| --- | --- | --- |
| Control plane | IS-IS distributes IPv4 reachability. LDP distributes transport bindings. | IS-IS carries IPv4 reachability and SR information. |
| Label distribution | Each router advertises its label mapping for a FEC to LDP peers. | An origin floods its Node-SID index with the prefix and advertises its SRGB. |
| Transport label allocation | Zebra allocates dynamic local labels to LDP. Neighbor label values can differ. | IS-IS calculates indexed labels from the local or downstream SRGB. The shared SRGB gives the same numerical label for a destination across transit hops. |
| Prefix-SIDs and SRGB | Forwarding uses LDP FEC bindings. | One algorithm 0 Node-SID per loopback and an SRGB of 16000–23999. Local Adj-SIDs come from 15000–15999. |
| VPN service labels | BGP obtains one dynamic Zebra label per local VRF. | BGP uses the same per-VRF method in a dedicated dynamic pool above the SRGB. |
| Label stack | The outer LDP label identifies the remote PE FEC. PHP removes that label before the egress PE. | The outer label identifies the remote PE's Node-SID. PHP removes the outer label before the egress PE. |
| Sessions | Six IS-IS adjacencies, six LDP peer pairs, and one PE VPNv4 session. | Six IS-IS adjacencies and one PE VPNv4 session. LDP is disabled. |
| Next-hop recursion | The remote PE loopback resolves through IS-IS with the selected LDP FEC label. | The remote PE loopback resolves through an IS-IS route with its Prefix-SID label. |
| Failover intent | IS-IS shifts the path to the alternate links. Zebra uses the eligible LDP mapping for the new next hop. | IS-IS SPF shifts the path while the remote PE's Node-SID stays constant. |
| Configuration | Provider LDP identities, discovery ports, and FEC policy in addition to IS-IS. | SRGB, SRLB, Prefix-SID indexes, and guarded Zebra label-pool setup in addition to IS-IS. |
| Compatibility | Qualify LDP bindings, Linux LFIB actions, and MPLS VPN recursion on the pinned release. | Qualify experimental IS-IS SR, range reservations, SR label installation, and VPN recursion together. |
| Traffic engineering potential | This profile follows the IGP shortest path. | Segments can represent nodes or adjacencies. This phase uses shortest-path Node-SIDs and defers explicit segment policies and local repair features. |

Measurements of convergence, latency, throughput, and loss require
live runs. Static validations and preflight results are recorded in the
[LDP validation](mpls-validation.md), [LDP VPN validation](l3vpn-validation.md),
and [SR-MPLS validation](sr-mpls-validation.md) records.

PART 07 uses `make compare-resilience` to run identical F01–F10
link and core-router isolation trials across separate deployments.
Compare matched per-flow loss and recovery samples, control-plane
bounds, BGP observations, and restoration. No runtime ranking is
available.

[Measurement method](convergence-methodology.md) · [Validation status](resilience-validation.md)
