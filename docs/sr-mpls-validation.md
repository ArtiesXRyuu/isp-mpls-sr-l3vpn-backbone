# PART 06 SR-MPLS validation

## Managed cloud results

| Status | Check | Observed outcome |
| --- | --- | --- |
| PASS | Repository prerequisite | PR #5 merged PART 05 on `main`. Its reference commit `c5f560d` is an ancestor of the branch base. |
| PASS | Static and offline controls | Existing PART 02–05 static checks and all PART 06 checks passed. Fifteen in-memory tests exercised SID indexes, range and allocation collisions, accidental LDP activation, RT changes, forwarding actions, trace corruption, and temporary route cleanup. |
| PASS | Offline topology and diagrams | All five profiles passed the Containerlab 0.72.0 schema and graphed all fourteen inventory links. Mermaid parsed all seven repository diagrams. |
| PASS | Integrated FRR parser | The pinned FRRouting 10.4.1 `vtysh -C` accepted all 25 files across the existing and SR profiles. This included six SR provider files and the Zebra label-pool policy. |
| PASS | Offline startup controls | Mocked deployment applied MPLS settings before releasing six provider and four CE daemons, and selected BGP only on the PEs. A mocked Zebra VTY in the pinned image shell verified that the wrappers wait for the pool and reapply it on restart. |
| FAIL | Running kernel build options | Linux 6.18.57 reported `CONFIG_MPLS` disabled. `CONFIG_MPLS_ROUTING` and `CONFIG_MPLS_IPTUNNEL` were absent. |
| BLOCKED | Deployment preflight | The Docker 29.9.2 daemon was rootless. Namespace creation and raw sockets were denied. The SR deploy guard stopped before creating lab resources. |
| PASS | Empty-state lifecycle | Status and destroy reported no active deployment after the guard. There were no lab containers or management networks. |
| NOT RUN | Live PART 02–06 acceptance | Live SR reservations, adjacencies, label installation, BGP, pings, packet captures, failover, and deployed-lab teardown require a compatible host. In-memory controls and upstream reference files are offline evidence. |

## Linux command sequence

First close the [PART 02–05 criteria](test-plan.md) on an authorized Linux
amd64 host with local rootful Docker, namespace and raw socket privileges,
and working VRF, IPv4 forwarding, MPLS routing, and MPLS IP encapsulation.
Use host `tcpdump`, `nsenter`, and iputils `ping` for the capture and DF
tests. Use the same checkout, Docker daemon, and pinned image and
Containerlab release for the full lifecycle.

```sh
make validate
make validate-frr
make preflight
make deploy PROFILE=sr-mpls
make status
make test-sr-mpls
make destroy
make status
```

`make test-sr-mpls` requires a recorded `sr-mpls` deployment. It writes
JSON, CLI output, ping output, and Ethernet captures under
`runtime/<token>/l3vpn-tests-*/`. Status exposes the recorded profile.
Destroy checks ownership and verifies that lab containers and the management
network were removed before clearing the state record.

## Runtime acceptance evidence

| Area | Checks and evidence |
| --- | --- |
| Base and IS-IS | Reuse the address, MTU, neighbor MAC, VRF, and management checks. Verify six unique Level 2 adjacencies in the normal ring and all thirty sourced provider loopback pings. |
| SR database | `show isis database detail json` checks all six router LSPs at every provider, the algorithm 0 Node-SID-to-prefix mapping, the SRGB and SRLB, PHP flags, and automatically allocated Adj-SIDs. `show isis segment-routing node` provides the release's text summary. |
| Allocation and LDP | `show debugging label-table json` verifies both fixed IS-IS reservations and bounds each BGP allocation. Validate each installed label against the correct range and check process state, active config, and TCP/UDP port 646 for LDP absence. |
| Underlay forwarding | `show ip route isis json`, `show mpls table json`, and detailed Linux IPv4 and MPLS route dumps match each transport label, action, gateway, and interface. Scope Adj-SID pop actions to the corresponding local adjacency. |
| VPN control and forwarding | Require one established VPNv4 iBGP session, eight NLRIs, and two imports per PE/VRF. Match the remote PE's SR label plus VPN label to the installed VRF route. Verify that the inner label pops into the correct egress VRF. Inspect core RIB/FIB and management rules for isolation. |
| Positive data plane | Require 20/20 replies for each of the four directed same-tenant LAN flows, remote probe responses, and 1500-byte IPv4 DF delivery. Correlate the same ICMP request at ingress, transit, after PHP, and at the selected tenant access port. The concurrent capture on the other access port must be empty for the probe. |
| Negative data plane | For each other-tenant probe, add an exact temporary host route on the source CE via its own PE. Correlate 20 transmitted packets at the source and the ingress PE, require zero replies and zero deliveries at the wrong host interface, and verify the PE tenant FIB rejects the probe. The test removes the temporary route and checks removal in cleanup. |
| Fault, recovery, and teardown | Disable the P1–P2 link, qualify transport and tenant tests over the alternate 60-cost path, and restore it in a cleanup block. Verify the 30-cost path and the restored adjacency/SID view. Destroy the lab and record the empty state. |

The transport label may retain its numerical value on a swap with a common
SRGB. Validation checks the LFIB action and observed stack at each hop.
Capture or DF dependencies that are unavailable leave the corresponding
acceptance blocked and return a nonzero result.

## PART 07 readiness

Keep the current acceptance items open until the Linux run provides control
plane, kernel, capture, and teardown evidence. Record the working PART 04
LDP, PART 05 LDP VPN, and PART 06 SR VPN baselines before comparing fault
recovery. PART 07 covers additional fault scenarios and measured convergence.
