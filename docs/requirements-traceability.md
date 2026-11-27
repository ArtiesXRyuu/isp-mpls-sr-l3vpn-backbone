# PART 01–09 requirements traceability

The original prompts remain the authoritative detailed requirements. The
project IDs below come from [requirements](requirements.md). A prompt ID
of the form `08.12–14` covers each requirement in the named sections of
the [original phase brief](../development/prompts/part-08.md). Standard
acceptance IDs are recorded separately below. “Open” means that live
evidence is still required. Optional and compatibility-deferred items keep
their original scope. Source filenames without a directory are under
`inventory/` for YAML and `scripts/` for Python and shell.

## Project requirements

| ID | Phase | Implementation | Static, mock, or parser evidence | Live acceptance | Delivery | Final acceptance |
| --- | --- | --- | --- | --- | --- | --- |
| F01 | 01 | devices.yml, topology.clab.yml | S01, topology schema | B02 | Implemented | Design verified |
| F02 | 01,03,07 | links.yml, test_isis.py | S02, graph and metrics | I05/I07, F01–F12 | Implemented | Open |
| F03 | 03 | configs/isis/, test_isis.py | I01, parser | I02–I08 | Implemented | Open |
| F04 | 04,06 | profiles.yml, templates/ldp.conf.j2, templates/sr.conf.j2 | L01/SR01, parser | L02–L06, SR02–SR07 | Implemented | Open |
| F05 | 05 | templates/vpn.conf.j2, test_l3vpn.py | V01, parser | V02–V06 | Implemented | Open |
| F06 | 02,05,06 | vpn-services.yml, templates/tenant.conf.j2 | S03/V01, negative RT and trace checks | B04, V05, SR06 | Implemented | Open |
| F07 | 07 | failure-scenarios.yml, test_resilience.py | Scenario inventory and fake-clock regressions | F01–F12 on both VPN profiles | Implemented | Open |
| F08 | 08 | scripts/automation/, templates/ | Determinism and drift regression | Generated mounts and profile health | Implemented | Open |
| F09 | 09 | run_tests.py, run_acceptance.py, .github/workflows/ | Offline regression, actionlint and hosted gates | Full centralized runtime suite | Implemented | Open |
| N01 | 01–09 | runtime.yml, requirements.txt, topology.clab.yml | Inventory and provenance checks | B01 and full deployment | Implemented | Open |
| N02 | 02,08,09 | runtime.yml, ci/assets.json, locks, workflows | SHA and parser verification | Host preflight and all profiles | Implemented | Open |
| N03 | 01–09 | inventory/, diagrams/, docs/ | S01–S05 and local links | Profile health and observed interface checks | Implemented | Design verified |
| N04 | 02,05,09 | configs/base/network.sh, lab.py, .gitignore | Ownership and ignore rules | B04, V05, SR06 | Implemented | Open |
| N05 | 02,07–09 | reports, run_acceptance.py, automation/manifest.py | Synthetic reporting and clean builds | Full campaign and final cleanup | Implemented | Open |

## Phase requirements

| Prompt IDs | Requirement scope | Source | Available evidence | Remaining acceptance or limit |
| --- | --- | --- | --- | --- |
| [01.05–06](../development/prompts/part-01.md) | Architecture, addressing, topology, scope and docs | inventory/, diagrams/, docs/architecture.md | Implemented. S01–S04 | B02/I05 |
| [01.07–09](../development/prompts/part-01.md) | English, safe private repo, source provenance, reporting | AGENTS.md, .gitignore, docs/requirements.md | Implemented. S05, whitespace, links | Runtime evidence open |
| [02.03–06](../development/prompts/part-02.md) | Prerequisites, base links/addresses, VRFs, gateways and MTU | configs/base/, configs/hosts/, lab.py | Implemented. S01–S03, profile schema | B02–B04 |
| [02.07](../development/prompts/part-02.md) | Host and kernel qualification, pinned releases and capacity | preflight.sh, runtime.yml, ci/assets.json | Implemented. SHA checks and preflight guard | B01 |
| [02.08–13](../development/prompts/part-02.md) | Containerlab, lifecycle, commands, validation and cleanup evidence | topology.clab.yml, lab.py, Makefile | Implemented. Snapshot and mocked lifecycle tests | B01–B05 |
| [03.03–07](../development/prompts/part-03.md) | Merge gate, CORE Level 2, NETs, six point-to-point links and metrics | configs/isis/, inventory/ | Implemented. I01, schema | I02–I06 |
| [03.08–11](../development/prompts/part-03.md) | IS-IS config, daemon scope, profiles and commands | validate_isis.py, configs/isis/daemons, Makefile | Implemented. I01, parser, syntax | I02 |
| [03.12–15](../development/prompts/part-03.md) | Adjacencies, LSDB/FIB, scoped probes, alternate path and cleanup | test_isis.py, fault_injection.py | Implemented. Journal regression, topology checks | I02–I08 |
| [04.03–08](../development/prompts/part-04.md) | MPLS transport, LDP identity, ports, FEC filter and configuration | configs/ldp/, validate_ldp.py | Implemented. L01, parser | L02/L03 |
| [04.09–12](../development/prompts/part-04.md) | Input and label capacity, startup sequencing, integration/commands | configs/ldp/network.sh, lab.py, Makefile | Implemented. Kernel-scope/static cases, parser | L02/L04 |
| [04.13–16](../development/prompts/part-04.md) | Labels, hop capture, failover, reporting and cleanup | test_ldp.py, mpls_capture.py | Implemented. State consistency and mock recovery | L03–L06 |
| [05.03–09](../development/prompts/part-05.md) | VPNv4, VRFs/RDs/RTs, service labels, scoped statics and import/export | configs/l3vpn/, vpn-services.yml, validate_l3vpn.py | Implemented. V01, wrong-RT/route tests | V02/V03 |
| [05.10–14](../development/prompts/part-05.md) | LDP integration, profiles, generation, commands and baseline checks | templates/vpn.conf.j2, Makefile, validate_l3vpn.py | Implemented. V01, parser, drift | V03 |
| [05.15–18](../development/prompts/part-05.md) | Traffic/DF and ingress isolation, failure/restore, cleanup and reporting | test_l3vpn.py, mpls_capture.py | Implemented. Correlated trace and legacy ingress regression | V04–V06 |
| [06.03–09](../development/prompts/part-06.md) | SR architecture/SIDs, upstream qualification, no LDP and reserved ranges | segment-routing.yml, configs/sr-mpls/, docs/compatibility.md | Implemented. SR01, parser and allocation cases | SR02/SR03 |
| [06.10–14](../development/prompts/part-06.md) | VPN recursion and profile parity, controls, commands, static checks | validate_sr_mpls.py, templates/, Makefile | Implemented. SR01 and 15 SR offline tests | SR04 |
| [06.15–19](../development/prompts/part-06.md) | Forwarding, cleanup, LDP comparison and acceptance evidence | test_sr_mpls.py, docs/sr-mpls-validation.md | Implemented. Push/stack/PHP/DF/negative trace cases | SR02–SR07 |
| [07.03–07](../development/prompts/part-07.md) | Fault inventory, route expectations and scope | failure-scenarios.yml, failover-test-plan.md | Implemented. Catalog tests | F01–F12 |
| [07.08–09](../development/prompts/part-07.md) | Fault ownership, link/VRF mutations, interruption and recovery journal | fault_injection.py, lab.py | Implemented. Ownership, mutation and rollback tests | Owned fault recovery |
| [07.10–13](../development/prompts/part-07.md) | Concurrent sourced traffic, timing, dataplane evidence and isolation | traffic_probe.py, convergence_metrics.py, resilience_evidence.py | Implemented. Nonce/clock/RTT/trace regressions | F01–F12, raw logs and captures |
| [07.14,16–20](../development/prompts/part-07.md) | LDP/SR comparison, evidence, commands, acceptance and tests | compare_resilience.py, test_resilience.py, resilience_reports.py | Implemented. Mocked comparison and CSV/JSON cases | 72 trials and cleanup |
| [07.15](../development/prompts/part-07.md) | BFD and TI-LFA investigation | docs/resilience.md, docs/compatibility.md | Deferred. Documentation and disabled daemon check | Compatibility-deferred |
| [07.08,21–23](../development/prompts/part-07.md) | Core outage method, cloud restrictions and delivery | fault_injection.py, docs/resilience-validation.md | Optional. Core isolation fault-plan mocks | Core container restart optional |
| [08.03–08](../development/prompts/part-08.md) | Model validation, profile semantics, source pins and Jinja2 composition | scripts/automation/, inventory/, templates/ | Implemented. Inventory and generation regressions | Five generated deployments |
| [08.09–11](../development/prompts/part-08.md) | Stable generation, snapshot equivalence, drift checks and safe sync | generate_configs.py, automation/report.py | Implemented. Deterministic, failed publish and traversal cases | Read-only mounted snapshot check |
| [08.12–14](../development/prompts/part-08.md) | Deployment integration, manifest and state/health reporting | lab.py, automation/manifest.py, healthcheck.py | Implemented. Mock lifecycle and profile health cases | Verify manifest and health across five profiles |
| [08.15–18](../development/prompts/part-08.md) | Dependencies, commands, offline validation and generated configs | requirements.txt, Makefile, test_automation_offline.py | Implemented. Hashes, syntax, parser, schema | See existing protocol checks |
| [08.19–22](../development/prompts/part-08.md) | Cloud status, runtime acceptance and publication guard | docs/automation-validation.md, docs/test-plan.md | Implemented. Mocked acceptance | Five profiles and teardown |
| [09.03–07](../development/prompts/part-09.md) | Test architecture, existing unittest preservation and strict marks | pytest.ini, conftest.py, tests/ | Implemented. 78 original regressions retained | Live targets opt-in |
| [09.08–11](../development/prompts/part-09.md) | Central stage reports, lint, coverage, new negative cases | run_tests.py, test_results.py, tests/unit/ | Implemented. 104-test baseline and coverage | Accept stages and cleanup |
| [09.12–15](../development/prompts/part-09.md) | Parser controls, topology schema, static/parser CI and security | validate_ci_assets.py, ci/, .github/workflows/ | Implemented. Official SHA checks and hosted jobs | Offline only |
| [09.16–19](../development/prompts/part-09.md) | Manual main-only CI, Linux runner, resilience, structured evidence | runtime-integration.yml, run_acceptance.py | Implemented. Mocked blocked, interruption and comparison cases | All five profiles plus full workload |
| [09.20–25](../development/prompts/part-09.md) | Wheel locks, commands, honest runtime status and PR | requirements-dev.txt, Makefile, docs/testing-validation.md | Implemented. Two Python series and hosted jobs | Runtime-capable runner unprovisioned |

## Formal acceptance IDs

| ID | Requirements and result |
| --- | --- |
| S01 | Design verified. F01, N03; YAML parses without duplicate mapping keys. Exactly 14 devices have unique canonical and runtime names. Role counts are 2 PEs, 4 Ps, 4 CEs, and 4 hosts. Site and tenant assignments match the architecture. |
| S02 | Design verified. F02, N03; Exactly 14 bidirectional links have 28 unique device/interface endpoints. Six backbone links form two three-link paths between the PEs. Their internal nodes and links are disjoint, with costs 30 and 60. Removing any single backbone edge or core router leaves the PEs connected. |
| S03 | Design verified. F03, F04, F06, N03; Endpoint IPv4s belong to their stated networks. Provider loopbacks, NETs, and SID indexes are unique. Duplicate address blocks occur only in isolated tenant contexts. Default gateways and unique probe addresses agree with the inventory. RD and RT assignments are unique at the intended scope. |
| S04 | Design verified. N03; A Mermaid parser accepts the diagram. Its node set and oriented interface labels match all inventory endpoints. Local Markdown links, file references, and roadmap entries resolve. |
| S05 | Design verified. N01, N02, N04; The design records upstream-backed version candidates, compatibility gates, and ignore rules for generated state and secrets. The diff contains only PART 01 deliverables. |
| B01 | Open on Ubuntu. `make preflight` passes host namespace, veth, VRF, MPLS, IPv4 forwarding, raw socket, resources, and subnet checks. |
| B02 | Open on Ubuntu. `make test-base` finds all fourteen running containers, twenty-eight expected data interfaces, IPv4 addresses and loopbacks, correct VRF tables and interface memberships, and the intended MTU and forwarding settings. |
| B03 | Open on Ubuntu. The test runs twenty-eight directed directly connected probes over the fourteen data links, with the PE access probes bound to the tenant VRF. Each neighbor MAC matches the expected peer. |
| B04 | Open on Ubuntu. Each test host can reach the PE1 management address from its management VRF and fails to reach it from its data port. Every node has the expected management and data routing policies and a sole attachment to the project's internal Docker bridge. |
| B05 | Open on Ubuntu. Only the owned lab resources are removed by `make destroy`. The scripts report no recorded deployment afterward and the next deployment can start from the tracked topology. |
| I01 | Static/parser observed. Static validation finds six provider configurations and NETs, correct passive /32s, six symmetric links and twelve Level 2 wide-metric endpoints, and no IS-IS on management or tenant interfaces. The pinned FRR integrated parser accepts all six configurations. |
| I02 | Open on Ubuntu. The shared base network checks pass in the IS-IS profile. Zebra, mgmtd, staticd, watchfrr, and isisd run on the six providers. The CEs and hosts have no isisd. LDP, BGP, and Segment Routing remain disabled. |
| I03 | Open on Ubuntu. Six unique Level 2 adjacencies are Up, with matching directed records at both endpoints. Every provider sees all six LSP origins and an IPv4 SPF tree. |
| I04 | Open on Ubuntu. All 30 directed pings use the provider source loopback. Every remote loopback is selected and installed through IS-IS, and FRR's next hops and interfaces match the Linux FIB. |
| I05 | Open on Ubuntu. The normal sourced PE lookups and pings use the primary gateways in both directions. The selected FRR loopback metric is 30. |
| I06 | Open on Ubuntu. The LSDB, IS-IS RIB and FIB contain only provider infrastructure prefixes. The management VRF remains reachable from management, the main table prohibits the management subnet, and data-port probes cannot reach it. |
| I07 | Open on Ubuntu. Bringing down P1's port to P2 switches both PE directions to the alternate gateways with FRR metric 60. Source-loopback pings pass. When the link is restored, normal routing and pings recover in both directions. |
| I08 | Open on Ubuntu. Teardown removes the owned deployment and status reports an empty state. Record all observed results and keep acceptance open for blocked or unexecuted checks. |
| L01 | Static/parser observed. All six integrated configurations retain PART 03 IS-IS and pass the pinned FRR parser. IDs, link discovery, MPLS input, and the label policy match inventory. |
| L02 | Open on Ubuntu. Shared base and IS-IS steady-state checks pass. Zebra, isisd, and ldpd run on the six providers. Only provider backbones receive MPLS, and the label table covers the assigned labels and planned SRGB. |
| L03 | Open on Ubuntu. Six unique IPv4 LDP peer pairs are operational. Each IS-IS next hop supplies the mapping in use for its remote provider loopback FEC. LIB and LFIB entries exclude management and tenant prefixes. |
| L04 | Open on Ubuntu. Match the LIB local and downstream labels to FRR and Linux LFIB entries and to the Linux IPv4 push route. Verify both source-loopback PE pings. Correlate the same echo requests across ingress push, transit swap, and egress delivery after PHP. |
| L05 | Open on Ubuntu. Fault the P1–P2 link and verify bidirectional transport and packet evidence over the alternate route. Restore the link and verify the primary label forwarding path and the six peer pairs. |
| L06 | Open on Ubuntu. Safely destroy the owned LDP lab and confirm an empty state. Retain route, packet, isolation, and cleanup evidence. |
| V01 | Static/parser observed. The static configuration passes the pinned integrated parser. Only the PEs have BGP. The four unique RDs, two RTs, exact import and export prefix lists, and site-scoped statics match inventory. Negative RD, RT, and prefix-export controls are rejected. |
| V02 | Open on Ubuntu. Shared base and underlay checks pass. One iBGP session reaches Established for IPv4 VPN only. Each PE has exactly four local and four remote NLRIs. Both overlapping LANs appear in distinct tenant RDs. |
| V03 | Open on Ubuntu. Each VRF imports exactly two site-remote prefixes with its own RT. The remote PE loopback resolves via IS-IS and LDP. Each PE has a distinct local service label per VRF, within the label capacity and disjoint from local LDP labels. The Linux service LFIB pops to the correct VRF. |
| V04 | Open on Ubuntu. Every directed same-tenant LAN flow returns 20 of 20 replies. Remote unique probes pass, as do 1500-byte IPv4 DF packets in each direction. Captures correlate the LDP and VPN labels, PHP, and the intended access port. |
| V05 | Open on Ubuntu. Other-tenant unique probes yield zero replies and no delivery at the target. Ingress PE lookups reject those destinations and imported routes match the local tenant only. The provider main tables contain no customer routes and management cannot forward service traffic. |
| V06 | Open on Ubuntu. Fault the P1–P2 link and verify labeled services and tenant isolation over the alternate path. Restore it and verify services on the primary path. Destroy the owned lab and record the empty state. |
| SR01 | Static/parser observed. All six SR configurations and the Zebra label-pool policy pass the pinned FRR parser. Duplicate and out-of-range indexes, overlapping blocks, LDP activation, wrong RTs, and mislabeled or misdirected captures are rejected offline. |
| SR02 | Open on Ubuntu. Shared base and IS-IS checks pass. All six Level 2 adjacencies and six unique algorithm 0 Node-SIDs are verified. All 30 directed provider loopback probes pass. LDP config, daemon, port 646 sockets, and LDP labels are absent. |
| SR03 | Open on Ubuntu. Zebra reserves the configured SRGB and SRLB. The IPv4 FIB and MPLS LFIB match the Prefix-SID and Adj-SID actions. MPLS input is limited to the twelve backbone endpoints. Dynamic service labels fit the 65536-entry table and do not overlap IS-IS reservations or Adj-SIDs. |
| SR04 | Open on Ubuntu. Exactly one VPNv4 session, eight service NLRIs, and two imports per PE/VRF. BGP's remote PE next hop resolves over its IS-IS Node-SID. The VPN service LFIB maps the inner label to the correct VRF. Provider main tables exclude customer routes and management forwarding remains isolated. |
| SR05 | Open on Ubuntu. Four same-tenant LAN directions deliver 20 of 20 replies and their unique probe and 1500-byte DF checks pass. Per-hop captures prove SR push and transit forwarding, the VPN label after PHP, and IPv4 on the selected tenant access port. |
| SR06 | Open on Ubuntu. In each cross-tenant case, a temporary route via the source CE's PE delivers the sourced probe to the ingress PE. Capture 20 requests there, verify zero replies and zero target-interface delivery, and remove the temporary route. |
| SR07 | Open on Ubuntu. Fault P1–P2, verify the alternate SR and VPN paths and repeat isolation. Restore the link, verify the primary forwarding path and rebuilt adjacency/SID state, then destroy the lab and verify owned-resource cleanup. |

Collect the live protocol tests, all resilience trials, and final cleanup
using the [runtime acceptance guide](runtime-acceptance.md). Compare the
results with the [test plan](test-plan.md) and [final audit](final-audit.md).
