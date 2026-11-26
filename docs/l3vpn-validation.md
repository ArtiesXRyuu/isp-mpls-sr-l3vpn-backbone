# PART 05 validation and qualification

## Results on the managed cloud host

| Status | Check | Observed outcome |
| --- | --- | --- |
| PASS | Repository prerequisite | The PART 04 reference commit `179424f` is an ancestor of `main` through PR #4. |
| PASS | Static checks | PART 02–04 checks, VPN inventory, one configured iBGP session, four RDs, two RTs, eight expected NLRIs, static return routes, exact prefix and RT policies, daemon and mount scope, Python and shell syntax, YAML, and local links. In-memory negatives rejected incorrect RDs and RTs and a default route added to an export policy. |
| PASS | Offline topology and diagrams | All four profiles passed the Containerlab 0.72.0 schema and graphed the fourteen inventory links. Mermaid parsed all five repository diagrams. |
| PASS | Integrated FRR parser | The pinned 10.4.1 `vtysh -C` accepted all eighteen configurations across the IS-IS, LDP, and VPN profiles, including all four CE files. The image's `bgpd --version` reported 10.4.1. |
| PASS | Probe tooling | Debian's signed package index and package hash verified host iputils ping 20240905 and its `-M do` option. The pinned image's BusyBox ping passed a sourced loopback smoke test with the normal probe flags. |
| PASS | Offline capture checks | In-memory checks accepted the expected two-label stack, PHP and access delivery and rejected a wrong VPN label, unrelated ICMP sequence, and missing DF. |
| FAIL | Kernel build options | Linux 6.18.57 reported `# CONFIG_MPLS is not set`. `CONFIG_MPLS_ROUTING` and `CONFIG_MPLS_IPTUNNEL` were absent. |
| BLOCKED | Host preflight | Docker 29.9.2 was rootless. Namespace creation and raw sockets were denied. Containerlab 0.72.0, the resource check, and the management subnet check passed. The VPN deployment stopped before creating resources. |
| NOT RUN | Live PART 02–05 acceptance | No deployed acceptance, BGP session, route, ping, LFIB, packet capture, failover, or deployed-lab cleanup evidence was collected. Empty-state status and teardown passed after the deploy guard. |

## Run on a qualified host

First qualify and tear down the `base`, `isis`, and `ldp` profiles in
order using the [acceptance plan](test-plan.md). Use an authorized Linux
host with rootful Docker, working MPLS kernel support, and the pinned lab
artifacts. Install host `tcpdump`, `nsenter`, and iputils `ping`.
The host tools run in the verified Docker sandbox namespaces. iputils
supplies the DF option for the pinned image's BusyBox-based hosts.
The remaining probes use the image's existing ping command.

```sh
make validate
make validate-frr
make preflight
make deploy PROFILE=ldp-vpn
make status
make test-l3vpn
make destroy
make status
```

Use the same checkout, Docker daemon, and Containerlab executable throughout.
Test evidence goes under `runtime/<token>/l3vpn-tests-*/`.

## Control plane and label evidence

- `show bgp summary json` proves the single established neighbor carries
  only IPv4 VPN. Neighbor details verify the loopback endpoints and TCP/179.
  `show bgp ipv4 vpn json detail` records all eight NLRIs,
  the four RDs, each route's RT, VPN next hop, and service label.
- `show bgp vrf <vrf> ipv4 unicast json`, `show ip route vrf <vrf> json`,
  and the Linux VRF table prove exact imports, access-scoped statics, and
  the two-label push. The CE Linux route table proves the return path.
- `show mpls table json` and `ip -j -f mpls route show` relate the local
  VPN label to the egress VRF. The shared LDP checks match remote PE
  loopback next hops, transport bindings, and both LFIBs. They also check
  that service labels do not overlap LDP labels on the same router.
- The six provider main tables are checked for absence of customer LAN,
  probe, PE–CE, and default routes. The shared base checks verify management
  VRF forwarding policy and prohibit the management subnet in the main table.

## Connectivity and isolation matrix

| Source | Same-tenant destination | Positive expectation | Other-tenant probe target | Negative expectation |
| --- | --- | --- | --- | --- |
| HOST-A1 | HOST-A2 | 20 LAN replies, remote probe replies, 1500-byte DF delivery | HOST-B2 `172.31.102.12` | 0 replies, unresolved ingress lookup, 0 delivered probes |
| HOST-A2 | HOST-A1 | 20 LAN replies, remote probe replies, 1500-byte DF delivery | HOST-B1 `172.31.102.11` | 0 replies, unresolved ingress lookup, 0 delivered probes |
| HOST-B1 | HOST-B2 | 20 LAN replies, remote probe replies, 1500-byte DF delivery | HOST-A2 `172.31.101.12` | 0 replies, unresolved ingress lookup, 0 delivered probes |
| HOST-B2 | HOST-B1 | 20 LAN replies, remote probe replies, 1500-byte DF delivery | HOST-A1 `172.31.101.11` | 0 replies, unresolved ingress lookup, 0 delivered probes |

For each LAN direction, correlate the IPv4 endpoints, ICMP identifier and
sequence through all three backbone hops and the selected egress PE port.
The required wire stacks are transport plus VPN, swapped transport plus
the same VPN, VPN only after PHP, and IPv4 on the tenant access port.
A concurrent capture on the other access port proves overlapping addresses
reached only the intended tenant. The DF test sends a 1472-byte ICMP payload
and verifies the 1500-byte IPv4 length and DF bit in the captures.

For cross-tenant cases, capture transmitted requests at the source and
check that no matching request arrives at the target host interface.
An ingress FIB lookup on the source PE uses the tenant access interface
and confirms the other probe has no forwarding path there. This check
exercises the PE policy even when the source CE lacks a route to the other
tenant. The suite repeats route and packet checks with `P1:eth2` down,
restores the link in cleanup, and verifies the recovered primary path.
Capture or DF tool limitations leave the relevant acceptance blocked and
return a nonzero exit. PART 07 owns convergence measurements.

## PART 06 readiness

Record passing base, IS-IS, LDP, and [L3VPN acceptance](test-plan.md#part-05-mpls-l3vpn-acceptance)
on a qualified host. Retain evidence of both tenants' VPN routes and full
label stacks, overlapping-address delivery, 1500-byte DF forwarding,
negative isolation, recovery, and cleanup. A separate SR-MPLS profile
can then reuse the service policies with verified SR label forwarding,
VPN next-hop recursion, and SRGB and service-label coexistence.
