# Project-specific technical interview guide

This reference explains the design and implementation of the lab. Distinguish
personal contributions from AI-assisted implementation, and distinguish
observed test outcomes from expected network behavior. The current acceptance
boundary is documented in [known limitations](known-limitations.md).

## Architecture and Linux

1. **Why fourteen nodes?** Six provider routers create two distinct backbone paths. Four CEs and four hosts let both tenants use two sites and overlapping address space with separate traffic endpoints.
2. **Why two three-link PE paths?** Each path has two transit routers. The architecture can exercise ingress push, transit swap and penultimate-hop pop and route around any single transit link or core-router fault.
3. **Where are the single points of failure?** PE1 and PE2 provide sole customer access at their sites. A standby transit path cannot replace a failed customer-facing PE.
4. **What do the /31 networks accomplish?** They conserve IPv4 space on point-to-point backbone links and give each router a directly connected next hop.
5. **Why use loopbacks for router identities?** A loopback remains stable when one link fails and gives IS-IS, LDP and BGP a consistent address for transport and identity.
6. **How does a VLAN differ from a VRF?** A VLAN separates Layer 2 broadcast domains. A VRF separates Layer 3 routing tables and lookups. This lab uses Linux VRFs for shared tenant addresses.
7. **Why separate the management VRF?** Table 1000 and the internal Docker bridge carry control access. The lab filters or prohibits data-plane use of management paths so successful probes must use the intended route.
8. **Which tenant tables are used?** Tenant A uses table 1001 and tenant B uses table 1002. PE access ports and route lookups are associated with the corresponding Linux VRF.
9. **What does a veth pair do here?** Its endpoints act as a virtual cable. Containerlab moves each end into the router or host namespace that owns that endpoint.
10. **Why does each namespace need separate MPLS input configuration?** Linux MPLS behavior is namespace scoped, with input enabled on selected interfaces. The lab restricts MPLS data-plane input to backbone endpoints.
11. **Why use a 1600-byte backbone MTU?** It leaves room for MPLS headers while delivering the 1500-byte customer IP packet. The live tests use DF probes to detect fragmentation or insufficient headroom.

## Routing and MPLS

12. **Why IS-IS Level 2 only?** This is a single provider area. One Level 2 domain avoids inter-level policy and gives the six providers a shared topology for SPF.
13. **What is the preferred IS-IS path?** Primary links total 30 through P1 and P2. The alternate totals 60 through P3 and P4 and takes over if the primary is broken.
14. **How are IS-IS adjacencies distinguished from forwarding?** An adjacency establishes control-plane connectivity. The project separately compares the LSDB, selected route and actual Linux forwarding entries.
15. **Where does IS-IS run?** It runs on the six provider routers and exchanges adjacency traffic on backbone links. Provider loopbacks are passive. Management and tenant ports do not participate.
16. **What is an MPLS label swap?** A router uses an incoming LFIB entry to replace or pop a label and forward out a selected interface. Packet correlation checks that each observed action matches the expected hop.
17. **What is a FEC?** It is a set of packets that receive the same forwarding treatment. The LDP profile restricts transport FECs to provider /32 loopbacks.
18. **How do the LIB and LFIB differ?** The LIB holds label mappings. The LFIB holds selected forwarding actions. A mapping learned by LDP is not proof that Linux installed or used it.
19. **What role does LDP play in the older transport?** It distributes downstream label bindings for eligible FECs. The route selected by IS-IS determines which downstream binding is used.
20. **Why use an explicit LDP router ID and transport address?** Both are tied to the provider loopback, giving stable identities when the underlying links reconverge.
21. **What happens if IS-IS reconverges before LDP labels are usable?** The IP route may change before the expected labeled path exists. The test records control-plane and data-plane behavior separately instead of inferring labeled forwarding from IP reachability.
22. **What is PHP?** Penultimate-hop popping removes the outer transport label one hop before the egress. In the VPN profiles, the inner service label still identifies the correct egress VRF.
23. **Why inspect raw captures after PHP?** A successful echo could use an unintended path. Capturing the same packet at the ingress, transit and penultimate stages proves the intended stack change.
24. **What is SR-MPLS changing?** IS-IS advertises Node-SIDs and link-state information. The transport can then use a SID label without relying on a parallel LDP mapping exchange.
25. **What are the project label ranges?** SRLB is 15000–15999, SRGB is 16000–23999, and the dynamic service pool is 24000–65535. The platform has 65536 label entries.
26. **What is the difference between a Prefix-SID and an Adj-SID?** A Prefix-SID identifies a routed prefix such as a provider loopback. A local adjacency SID identifies a specific neighbor link at its advertising router.
27. **How does the SR profile prove it avoids LDP?** Static config excludes LDP. Live tests check daemon state, active config, port 646 and forwarding behavior to demonstrate that SR supplies the transport.
28. **Why is the integrated SR VPN still a risk?** FRRouting 10.4.1 lists IS-IS SR-MPLS as experimental. Parser acceptance does not exercise installed Linux labels, next-hop recursion or the actual packet path.

## VPNv4 and resilience

29. **Why use VPNv4 instead of ordinary IPv4 unicast?** The PEs must distinguish the two copies of an IPv4 prefix and advertise the VPN label and extended communities. The two PEs exchange that information under MP-BGP.
30. **What is the difference between an RD and an RT?** An RD makes a VPN NLRI unique. An RT determines which VRFs are allowed to import or export routes. They solve separate problems.
31. **How does the lab support overlapping IPv4?** It reuses the same LAN and PE–CE ranges in the two tenant contexts. Separate VRFs, distinguishable VPN NLRIs and different RT policies keep the routes isolated.
32. **How is the labeled VPN next hop selected?** BGP advertises the remote PE loopback. It recurses into the transport route supplied by IS-IS and gets an LDP transport label or an SR Node-SID.
33. **How are CE return routes handled?** Site-scoped static routes use the local PE–CE link. Their intent and selected prefixes are checked against inventory and probed from both directions.
34. **Why require cross-tenant traffic to reach the ingress PE?** If the source CE drops the packet, the observed loss says nothing about PE isolation. A temporary journalled route ensures the ingress PE sees the packet before the wrong tenant's lack of delivery is evaluated.
35. **How do you distinguish routing convergence and recovery?** Polling brackets control-plane changes, while continuous source-bound echoes measure first and stable usable service. Loss and gaps remain separate outcomes.
36. **Why report first and stable recovery separately?** One successful probe can occur during transient reconvergence. Requiring successive responses verifies that service remained usable over the configured confirmation interval.
37. **What does F11 verify?** It isolates both routes, so intersite traffic should fail while tenant and management isolation remain intact. F12 verifies restoration of the chosen paths.
38. **Are BFD and TI-LFA enabled?** No. They remain deferred until the specific FRRouting, kernel and topology behavior can be qualified. Ordinary SPF and labeled forwarding are the baseline.
39. **How does core-router isolation differ from a crash?** Both router data interfaces are administratively isolated while the container exists. A true restart could also lose namespace-facing veths and needs separate verification.

## Automation, validation and troubleshooting

40. **Why generate from YAML and Jinja2?** The inventoried addresses, roles, paths and policies are the source of truth. Strict templates and model validation catch missing values before configuration is sent to a parser.
41. **How does deterministic generation help?** The same inventories and templates produce the same bytes. An independent build and tracked-reference comparison reveal accidental changes.
42. **Why use per-deployment immutable snapshots?** They separate a running lab from later checkout edits. The manifest binds the generated configuration to the deployment token and revision.
43. **How are offline tests, parser checks and live checks different?** Offline fixtures confirm program logic. FRR and Containerlab checks verify accepted configuration and topology structure. Live tests prove behavior on a qualified host.
44. **Why pin Actions, Python wheels and tool artifacts?** Commit IDs and checksums constrain the code and binaries that run. Runtime image and schema verification make the recorded build reproducible.
45. **What should you check after a failed failover test?** Inspect the stage log and existing journal, then verify daemon ownership and network state. Recover the temporary mutation before destroying the deployment.
46. **What makes the stable release gate pass?** The current clean revision needs passing static, offline and parser checks plus full five-profile and 72-trial runtime evidence, verified cleanup and a current authenticated integrity receipt.

## CV descriptions

**Before live acceptance.** Designed an inventory-driven service-provider
MPLS/SR-MPLS L3VPN lab with overlapping customer IPv4, Python/Jinja2
generation, multi-profile validation, fault recovery and secure CI.
Verified the generated configurations, schema, and offline regression
coverage. Live Linux qualification is pending.

**After recorded live acceptance.** Designed and qualified all five lab
profiles on compatible Linux, verifying MPLS label forwarding, tenant
isolation and VPN recovery. Executed the full resilience matrix and
retained protocol, capture, timing and cleanup evidence. Include measured
values only when the corresponding reports support them.
