# Acceptance test plan

## PART 01 design checks

| Check | Requirement | Acceptance criteria |
| --- | --- | --- |
| S01 | F01, N03 | YAML parses without duplicate mapping keys. Exactly 14 devices have unique canonical and runtime names. Role counts are 2 PEs, 4 Ps, 4 CEs, and 4 hosts. Site and tenant assignments match the architecture. |
| S02 | F02, N03 | Exactly 14 bidirectional links have 28 unique device/interface endpoints. Six backbone links form two three-link paths between the PEs. Their internal nodes and links are disjoint, with costs 30 and 60. Removing any single backbone edge or core router leaves the PEs connected. |
| S03 | F03, F04, F06, N03 | Endpoint IPv4s belong to their stated networks. Provider loopbacks, NETs, and SID indexes are unique. Duplicate address blocks occur only in isolated tenant contexts. Default gateways and unique probe addresses agree with the inventory. RD and RT assignments are unique at the intended scope. |
| S04 | N03 | A Mermaid parser accepts the diagram. Its node set and oriented interface labels match all inventory endpoints. Local Markdown links, file references, and roadmap entries resolve. |
| S05 | N01, N02, N04 | The design records upstream-backed version candidates, compatibility gates, and ignore rules for generated state and secrets. The diff contains only PART 01 deliverables. |

## PART 02 base acceptance

Run the checks with `PROFILE=base` on an authorized Linux amd64 host using the
[deployment workflow](deployment.md).

| Check | Acceptance criteria |
| --- | --- |
| B01 | `make preflight` passes host namespace, veth, VRF, MPLS, IPv4 forwarding, raw socket, resources, and subnet checks. |
| B02 | `make test-base` finds all fourteen running containers, twenty-eight expected data interfaces, IPv4 addresses and loopbacks, correct VRF tables and interface memberships, and the intended MTU and forwarding settings. |
| B03 | The test runs twenty-eight directed directly connected probes over the fourteen data links, with the PE access probes bound to the tenant VRF. Each neighbor MAC matches the expected peer. |
| B04 | Each test host can reach the PE1 management address from its management VRF and fails to reach it from its data port. Every node has the expected management and data routing policies and a sole attachment to the project's internal Docker bridge. |
| B05 | Only the owned lab resources are removed by `make destroy`. The scripts report no recorded deployment afterward and the next deployment can start from the tracked topology. |

## PART 03 IS-IS acceptance

Qualify PART 02 first. Deploy `PROFILE=isis` and record the results using
the [IS-IS validation workflow](isis-validation.md).

| Check | Acceptance criteria |
| --- | --- |
| I01 | Static validation finds six provider configurations and NETs, correct passive /32s, six symmetric links and twelve Level 2 wide-metric endpoints, and no IS-IS on management or tenant interfaces. The pinned FRR integrated parser accepts all six configurations. |
| I02 | The shared base network checks pass in the IS-IS profile. Zebra, mgmtd, staticd, watchfrr, and isisd run on the six providers. The CEs and hosts have no isisd. LDP, BGP, and Segment Routing remain disabled. |
| I03 | Six unique Level 2 adjacencies are Up, with matching directed records at both endpoints. Every provider sees all six LSP origins and an IPv4 SPF tree. |
| I04 | All 30 directed pings use the provider source loopback. Every remote loopback is selected and installed through IS-IS, and FRR's next hops and interfaces match the Linux FIB. |
| I05 | The normal sourced PE lookups and pings use the primary gateways in both directions. The selected FRR loopback metric is 30. |
| I06 | The LSDB, IS-IS RIB and FIB contain only provider infrastructure prefixes. The management VRF remains reachable from management, the main table prohibits the management subnet, and data-port probes cannot reach it. |
| I07 | Bringing down P1's port to P2 switches both PE directions to the alternate gateways with FRR metric 60. Source-loopback pings pass. When the link is restored, normal routing and pings recover in both directions. |
| I08 | Teardown removes the owned deployment and status reports an empty state. Record all observed results and keep acceptance open for blocked or unexecuted checks. |

## PART 04 MPLS/LDP acceptance

Close the base and IS-IS runtime criteria first. Deploy `PROFILE=ldp`
and record observations with the [MPLS/LDP validation workflow](mpls-validation.md).

| Check | Acceptance criteria |
| --- | --- |
| L01 | All six integrated configurations retain PART 03 IS-IS and pass the pinned FRR parser. IDs, link discovery, MPLS input, and the label policy match inventory. |
| L02 | Shared base and IS-IS steady-state checks pass. Zebra, isisd, and ldpd run on the six providers. Only provider backbones receive MPLS, and the label table covers the assigned labels and planned SRGB. |
| L03 | Six unique IPv4 LDP peer pairs are operational. Each IS-IS next hop supplies the mapping in use for its remote provider loopback FEC. LIB and LFIB entries exclude management and tenant prefixes. |
| L04 | Match the LIB local and downstream labels to FRR and Linux LFIB entries and to the Linux IPv4 push route. Verify both source-loopback PE pings. Correlate the same echo requests across ingress push, transit swap, and egress delivery after PHP. |
| L05 | Fault the P1–P2 link and verify bidirectional transport and packet evidence over the alternate route. Restore the link and verify the primary label forwarding path and the six peer pairs. |
| L06 | Safely destroy the owned LDP lab and confirm an empty state. Retain route, packet, isolation, and cleanup evidence. |

## PART 05 MPLS L3VPN acceptance

Close the base, IS-IS, and LDP transport criteria first. Deploy `PROFILE=ldp-vpn`
and record the results using the [L3VPN validation workflow](l3vpn-validation.md).

| Check | Acceptance criteria |
| --- | --- |
| V01 | The static configuration passes the pinned integrated parser. Only the PEs have BGP. The four unique RDs, two RTs, exact import and export prefix lists, and site-scoped statics match inventory. Negative RD, RT, and prefix-export controls are rejected. |
| V02 | Shared base and underlay checks pass. One iBGP session reaches Established for IPv4 VPN only. Each PE has exactly four local and four remote NLRIs. Both overlapping LANs appear in distinct tenant RDs. |
| V03 | Each VRF imports exactly two site-remote prefixes with its own RT. The remote PE loopback resolves via IS-IS and LDP. Each PE has a distinct local service label per VRF, within the label capacity and disjoint from local LDP labels. The Linux service LFIB pops to the correct VRF. |
| V04 | Every directed same-tenant LAN flow returns 20 of 20 replies. Remote unique probes pass, as do 1500-byte IPv4 DF packets in each direction. Captures correlate the LDP and VPN labels, PHP, and the intended access port. |
| V05 | Other-tenant unique probes yield zero replies and no delivery at the target. Ingress PE lookups reject those destinations and imported routes match the local tenant only. The provider main tables contain no customer routes and management cannot forward service traffic. |
| V06 | Fault the P1–P2 link and verify labeled services and tenant isolation over the alternate path. Restore it and verify services on the primary path. Destroy the owned lab and record the empty state. |

## PART 06 SR-MPLS acceptance

Qualify PART 02–05 first. Deploy `PROFILE=sr-mpls` and record evidence
using the [SR-MPLS validation workflow](sr-mpls-validation.md).

| Check | Acceptance criteria |
| --- | --- |
| SR01 | All six SR configurations and the Zebra label-pool policy pass the pinned FRR parser. Duplicate and out-of-range indexes, overlapping blocks, LDP activation, wrong RTs, and mislabeled or misdirected captures are rejected offline. |
| SR02 | Shared base and IS-IS checks pass. All six Level 2 adjacencies and six unique algorithm 0 Node-SIDs are verified. All 30 directed provider loopback probes pass. LDP config, daemon, port 646 sockets, and LDP labels are absent. |
| SR03 | Zebra reserves the configured SRGB and SRLB. The IPv4 FIB and MPLS LFIB match the Prefix-SID and Adj-SID actions. MPLS input is limited to the twelve backbone endpoints. Dynamic service labels fit the 65536-entry table and do not overlap IS-IS reservations or Adj-SIDs. |
| SR04 | Exactly one VPNv4 session, eight service NLRIs, and two imports per PE/VRF. BGP's remote PE next hop resolves over its IS-IS Node-SID. The VPN service LFIB maps the inner label to the correct VRF. Provider main tables exclude customer routes and management forwarding remains isolated. |
| SR05 | Four same-tenant LAN directions deliver 20 of 20 replies and their unique probe and 1500-byte DF checks pass. Per-hop captures prove SR push and transit forwarding, the VPN label after PHP, and IPv4 on the selected tenant access port. |
| SR06 | In each cross-tenant case, a temporary route via the source CE's PE delivers the sourced probe to the ingress PE. Capture 20 requests there, verify zero replies and zero target-interface delivery, and remove the temporary route. |
| SR07 | Fault P1–P2, verify the alternate SR and VPN paths and repeat isolation. Restore the link, verify the primary forwarding path and rebuilt adjacency/SID state, then destroy the lab and verify owned-resource cleanup. |

## PART 07 resilience acceptance

The [PART 07 plan](failover-test-plan.md) defines link and core-router
isolation, partition and restoration criteria. Verify routing and
label transitions, tenant and management isolation, and source-bound
probe behavior on both VPN profiles. Store the measured results and
verify cleanup and return to primary forwarding. All live criteria
remain open. See the [validation record](resilience-validation.md).

## PART 08 automation acceptance

Qualify generated deployments and teardown for all five profiles.
Verify the manifest, read-only mounts, candidate parser results, Linux
interface and VRF setup, profile-specific health, and each existing
protocol and resilience criterion. Retain separate evidence for
offline generation and live acceptance. The live criteria remain
open. See the [validation record](automation-validation.md).

## PART 09 integrated testing acceptance

Run the static, offline, and pinned parser checks and retain their
reports. On a compatible Linux host, run all profiles sequentially
with the PART 07 full campaign and verify final cleanup. The
[centralized runner](runtime-acceptance.md) preserves the acceptance
criteria above and records unmet or unexecuted checks explicitly.

## PART 10 release qualification

Run the full [Linux campaign](linux-quickstart.md) and verify the
[evidence-bound release gate](release-readiness.md). Preserve
per-profile configurations, packet correlation, all 72 resilience
trials and final cleanup proof for the same clean revision.

## Future runtime checks

Execute VPN steady-state and failure checks independently in clean
`ldp-vpn` and `sr-mpls` labs. Run transport-only LDP checks in the
`ldp` profile. Record the kernel, artifact versions and digests, profile,
effective protocol timers, commands, timestamps, and evidence. Thresholds
below are design targets. Runtime validation is scheduled in the
[roadmap](../ROADMAP.md).

| Check | Requirement | Acceptance criteria |
| --- | --- | --- |
| R01 | F01, N01, N02, N04 | All 14 nodes and 14 data links match the inventory. Verify every interface peer and IP, both VRF devices per PE, IPv4 forwarding, MPLS sysctls, and that test traffic has no management path. Customer IP MTU is 1500 and backbone interfaces have MTU of at least 1600. |
| R02 | F02, F03 | Exactly six unique IS-IS adjacencies reach Level 2 Up. All 30 ordered provider loopback pairs are reachable. PE-to-PE lookups in both directions use the primary path before any fault. |
| R03 | F04 | For `ldp`, exactly six unique LDP peer pairs are operational. Each PE has an installed LDP-based labeled path to the opposite PE loopback. SR signaling is disabled. |
| R04 | F04 | For `sr-mpls`, six unique provider Prefix-SIDs are visible to each PE, counting its own. Both PEs resolve the remote loopback through the corresponding installed SR label. There are zero active LDP sessions. |
| R05 | F05, F06 | One VPNv4 session is Established. Each PE originates four service NLRIs and learns four remote service NLRIs. Each PE installs exactly two imported service routes per VRF. The common LAN prefix from a given city exists in VPNv4 under two distinct RDs. Imported routes use only the tenant RT. Both profiles resolve the remote VPN next hop over their own transport. |
| R06 | F04, F05, F06 | After warm-up, deliver 20 of 20 IPv4 ICMP probes in each direction for each same-tenant LAN pair. Capture a labeled packet from each tenant on the first backbone hop and match outer transport and inner VPN labels to the control and forwarding state. Deliver a 1500-byte IPv4 packet with DF set in each direction for each tenant. |
| R07 | F06, N04 | Reach each remote same-tenant probe /32 before testing isolation. From every host, send 20 probes to the other tenant's unique probe /32 at the remote site and receive zero replies. Verify there is no route import for that probe and no cross-tenant data-plane delivery at the destination. |
| R08 | F02, F07 | Fault one primary link or one primary transit router at a time, covering all three primary links and both primary transit routers in separate runs. Monitor all four directed same-tenant LAN flows with 100 ms probes. Within 15 seconds of each observed fault, recover each flow to 20 consecutive replies and verify the alternate path in both directions. Repeat R07 during alternate forwarding. |
| R09 | F02, F07 | Restore each single fault and confirm both directions return to the primary path and pass R06 and R07. With both backbone paths broken at the same time, confirm neither tenant receives any of 20 intersite probe replies per direction. |
| R10 | F08, F09, N03, N05 | Generate each profile twice from identical inputs and compare file hashes. Reject duplicate endpoints and invalid addressing. Exercise the profile suites through one documented entry point and produce machine-readable results with pass, fail, and skip statuses. Repeat the build and test on a clean supported host. |

In failure tests, start the probes before applying a fault. Measure from the
observed fault timestamp to the first reply in the qualifying recovery
sequence. Collect route and interface evidence to distinguish continued
reachability over the intended alternate path from management or local
addressing shortcuts.
