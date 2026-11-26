# Routing protocols

## IS-IS underlay

The [IS-IS profile](isis-underlay.md) configures a single Level 2 area
`49.0001` on the six provider routers with point-to-point circuits, wide
metrics, and passive provider IPv4 loopbacks. Symmetric primary and alternate
costs provide deterministic routing after SPF. Qualify adjacency timers
during runtime bring-up and report effective settings with convergence results.

## MPLS transport profiles

| Property | `ldp` | `sr-mpls` |
| --- | --- | --- |
| Underlay | IS-IS Level 2 | IS-IS Level 2 |
| Transport signaling | LDP on the six backbone links | IS-IS SR extensions and Prefix-SIDs |
| Transport to a remote PE | LDP label for its loopback FEC | Algorithm 0 Prefix-SID for its loopback |
| Forwarding evidence | LDP bindings, Linux MPLS routes, and packets using the installed transport label | SR advertisements, Linux MPLS routes, and packets using the remote PE's Prefix-SID |
| Other transport disabled | SR-MPLS | LDP |

In `ldp`, LDP discovery uses UDP/646 and sessions use TCP/646. Use provider
loopbacks as LDP router IDs and session transport addresses. The LDP
forwarding equivalence class (FEC) for each remote PE loopback follows the
active IS-IS route. The implemented profile allocates and accepts labels
only for provider /32s. See the [MPLS/LDP configuration and data plane](mpls-ldp.md).

The [`sr-mpls` profile](segment-routing.md) uses a common SRGB and the
unique index on each provider loopback. IS-IS carries the SR information.
The selected shortest path to the remote PE determines forwarding for
its Node-SID. The [compatibility gates](compatibility.md) cover SR
installation and MP-BGP VPNv4 next-hop recursion.

## MP-BGP L3VPN

The [`ldp-vpn` and `sr-mpls` profiles](l3vpn-services.md) peer PE1 and PE2 over their
loopbacks in AS 65000 and activates only the IPv4 VPN peer address family.
Each PE exports only the local LAN and test probe routes
from each VRF, with that VRF's RD, RT, service label, and the PE loopback
as VPN next hop. The import policy requires the tenant RT and exact remote
service prefixes. A resolvable labeled next hop is required for delivery.
Two PEs need only one direct iBGP session.

The ingress PE normally pushes a VPN service label and an outer transport
label. Core routers use the outer label for forwarding and may perform
penultimate-hop popping. The egress PE uses the service label to reach the
correct tenant context. A packet sampled after a pop may carry one label.
Use the ingress backbone link for a two-label check. Enable per-interface
MPLS input on core-facing ports that receive labels.

## Customer access

Use static routes at the PE–CE boundary and at the hosts. This keeps the
experiment focused on provider transport and VPN behavior and avoids
additional BGP AS assignments. See [forwarding intent](ip-addressing.md#test-endpoints-and-forwarding-intent)
for route scope and next hops. Use per-VRF export allowlists for the two
local service prefixes and symmetric tenant-only RT import policies.

## Standards

- [RFC 3021](https://www.rfc-editor.org/rfc/rfc3021) defines IPv4 /31 links.
- [RFC 1195](https://www.rfc-editor.org/rfc/rfc1195) covers IS-IS for IP.
- [RFC 3031](https://www.rfc-editor.org/rfc/rfc3031) and
  [RFC 5036](https://www.rfc-editor.org/rfc/rfc5036) define MPLS architecture and LDP.
- [RFC 8402](https://www.rfc-editor.org/rfc/rfc8402) and
  [RFC 8667](https://www.rfc-editor.org/rfc/rfc8667) cover Segment Routing and its IS-IS extensions.
- [RFC 4364](https://www.rfc-editor.org/rfc/rfc4364) defines BGP/MPLS IP VPNs.
