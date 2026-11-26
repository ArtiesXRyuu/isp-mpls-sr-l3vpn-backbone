# PART 05 — MP-BGP VPNv4 and MPLS L3VPN Customer Services

## 1. Role

Act as a senior Service Provider Network Engineer, MPLS L3VPN Engineer, BGP Specialist, Linux Network Engineer, and Network Automation Engineer.

## 2. Project Information

- Repository: `isp-mpls-sr-l3vpn-backbone`
- Completed design phase: PART 01
- Implemented phases awaiting runtime validation: PART 02, PART 03, and PART 04
- PART 04 reference commit: `179424f301d19afeb86cdc9c9e52d532534358d1`
- PART 04 Pull Request: #4
- New development branch: `feature/l3vpn-services`
- Provider AS: 65000
- FRRouting: 10.4.1
- Containerlab: 0.72.0

## 3. Prerequisites

Inspect the existing repository and `AGENTS.md`.

Verify that PART 04 changes have been integrated into the main branch. If integration has not occurred, report the condition and stop.

Inspect the following components in particular:

- `inventory/devices.yml`
- `inventory/links.yml`
- `inventory/addressing.yml`
- `configs/base/`
- `configs/isis/`
- `configs/ldp/`
- `scripts/lab.py`
- `scripts/preflight.sh`
- `scripts/validate_ldp.py`
- `scripts/test_ldp.py`
- `scripts/test_isis.py`
- `scripts/mpls_capture.py`
- `Makefile`
- `docs/ip-addressing.md`
- `docs/mpls-ldp.md`
- `docs/mpls-validation.md`
- `docs/compatibility.md`
- `docs/test-plan.md`
- `ROADMAP.md`

Preserve existing IP addresses, interface mappings, VRF identities, IS-IS parameters, MPLS/LDP configurations, MTU values, and pinned images.

Do not remove previous runtime acceptance criteria or mark them as passed. Manage code implementation and runtime acceptance separately.

## 4. Objective

Implement the infrastructure required to provide IPv4 MPLS L3VPN services to two customers over the existing IS-IS and MPLS/LDP backbone.

Each customer must be able to communicate between its Ankara and Istanbul sites while remaining isolated from the other customer.

Customers must be able to reuse identical IPv4 LAN and PE–CE subnets.

Implement PART 05 only.

## 5. MP-BGP VPNv4 Architecture

Enable MP-BGP only on PE1 and PE2.

- Provider AS: 65000
- PE1 BGP router ID: 10.255.0.1
- PE2 BGP router ID: 10.255.0.2
- PE1 BGP peer: 10.255.0.2
- PE2 BGP peer: 10.255.0.1
- Session type: iBGP
- Update source: provider loopback
- Address family: IPv4 VPN
- BGP transport: TCP 179

Activate only the required VPNv4 address family. Do not activate global IPv4 unicast or other unnecessary address families for the peer.

Verify that VPN route-target extended communities are transmitted.

Do not enable BGP on P1, P2, P3, P4, or CE devices.

Do not configure route reflectors, eBGP, Internet BGP, or IPv6 VPN services.

## 6. VRF, RD, and RT Assignments

Preserve the existing Linux VRF design.

| Tenant | VRF | Table | PE1 RD | PE2 RD | Import/Export RT |
|---|---|---|---|---|---|
| A | tenant-a | 1001 | 65000:101 | 65000:201 | 65000:100 |
| B | tenant-b | 1002 | 65000:102 | 65000:202 | 65000:200 |

On both PEs, eth3 must remain in tenant-a and eth4 must remain in tenant-b.

Preserve the management VRF, routing table 1000, and eth0 isolation.

RD values must be unique for each PE and VRF combination.

RT import/export policies must permit only VPN routes belonging to the relevant customer.

Do not implement direct route leaking between tenant VRFs.

## 7. VPN Label Allocation

Use dynamic VPN label allocation compatible with FRRouting 10.4.1.

Use and verify an appropriate per-VRF label allocation method for each tenant VRF.

Use the following commands after verifying release-specific compatibility:

- `rd vpn export`
- `rt vpn import`
- `rt vpn export`
- `label vpn export auto`
- `import vpn`
- `export vpn`
- `route-map vpn export`

Ensure VPN service labels are allocated by Zebra.

Do not hard-code label values.

Check for local MPLS label collisions and verify the existing 65,536-entry kernel label table capacity.

Document the distinction between transport and VPN labels.

## 8. PE–CE and Customer Routing

Use static routing according to the existing design in `docs/ip-addressing.md`.

Customer LAN networks:

- Ankara: 192.168.10.0/24
- Istanbul: 192.168.20.0/24

Preserve identical subnet usage across both customers.

Tenant-unique probe addresses:

- HOST-A1: 172.31.101.11/32
- HOST-A2: 172.31.101.12/32
- HOST-B1: 172.31.102.11/32
- HOST-B2: 172.31.102.12/32

On each CE, create the appropriate static route to its local host's probe /32.

On each CE, create static routes to the remote site's LAN and probe prefixes belonging to the same tenant through the local PE.

Within the appropriate VRF on each PE, route the local customer LAN and probe prefixes through the connected CE.

Do not install customer static routes in the global routing table.

Do not use eBGP for PE–CE routing.

Verify that correct return routes exist.

## 9. Route Import/Export Policies

Permit exactly two local service prefixes per tenant on each PE to be exported into VPNv4:

- The local customer LAN prefix.
- The local customer's unique probe /32 prefix.

Restrict static route redistribution into the BGP VRF RIB using exact prefix filters.

Prevent management, provider backbone, provider loopback, PE–CE transit networks, default routes, and other customers' prefixes from being exported through an incorrect VRF.

Each VRF must import VPN routes only when they carry the corresponding tenant RT.

Preserve unreachable defaults, VRF boundaries, and management isolation.

## 10. MPLS Transport Integration

Preserve the PART 04 LDP infrastructure.

Verify that VPNv4 next-hop values resolve through the appropriate remote PE loopback.

Implement the configuration required for actual MPLS forwarding of VPN routes using LDP transport labels.

Do not introduce bypass configurations that permit IPv4 VPN service traffic to use an alternative unlabeled forwarding path.

Prevent P routers from learning customer routes. P routers must perform only provider underlay and MPLS transit functions.

Design the VPN service configuration for reuse with Segment Routing in PART 06, but do not enable Segment Routing.

## 11. Operating Profiles

Preserve existing profiles:

- `base`
- `isis`
- `ldp`

Introduce a new profile:

- `ldp-vpn`

The `ldp-vpn` profile must include IS-IS, LDP, and MP-BGP VPNv4 services.

Do not change the meaning of existing PART 04 transport-only tests in the `ldp` profile.

Provider core routers may reuse existing LDP configurations.

Enable bgpd and VPN service configurations on PE routers.

Use only the required static routing components on CE routers.

Prepare Linux interfaces, VRFs, and MPLS settings before starting the required daemons.

Preserve existing read-only bind mounts and controlled daemon startup architecture.

Record the profile in deployment state.

## 12. Project Files

Create or update the following components as appropriate:

- `inventory/vpn-services.yml`
- `configs/l3vpn/`
- `scripts/validate_l3vpn.py`
- `scripts/test_l3vpn.py`
- `scripts/mpls_capture.py`
- `scripts/lab.py`
- `Makefile`
- `docs/l3vpn-services.md`
- `docs/l3vpn-validation.md`
- `diagrams/l3vpn-topology.mmd`
- `diagrams/l3vpn-label-stack.mmd`
- `development/prompts/part-05.md`
- `README.md`
- `ROADMAP.md`
- `docs/protocols.md`
- `docs/deployment.md`
- `docs/test-plan.md`
- `docs/ip-addressing.md`

Do not introduce independent addressing sources that conflict with the existing inventory.

Document the rationale for any alternative file structure.

## 13. Management Commands

Support the following commands or documented equivalents:

- `make validate`
- `make validate-frr`
- `make preflight`
- `make deploy PROFILE=base`
- `make deploy PROFILE=isis`
- `make deploy PROFILE=ldp`
- `make deploy PROFILE=ldp-vpn`
- `make status`
- `make test-base`
- `make test-isis`
- `make test-ldp`
- `make test-l3vpn`
- `make destroy`

The new VPN tests must reuse appropriate shared checks from the existing base, IS-IS, and LDP test suites.

Daemon scope, MPLS table checks, and prefix validation must account for the new profile's differences.

Do not weaken existing acceptance criteria.

## 14. Static Validation

Perform the following checks:

- MP-BGP configuration on two PEs.
- One expected VPNv4 iBGP session.
- Four PE/VRF combinations.
- Four unique RDs.
- Two customer RT values.
- Eight expected VPN service NLRIs.
- Correct VRF routing table mappings.
- Preservation of overlapping LAN and PE–CE subnets.
- Static routing and return route consistency.
- VPN prefix import/export policies.
- No BGP on P routers or CEs.
- Management isolation.
- Preservation of MPLS/LDP and IS-IS configurations.
- Segment Routing remains disabled.
- Existing static tests pass.
- Python, YAML, and shell syntax validation.
- Mermaid diagram validation.
- Documentation reference validation.
- Actual `vtysh -C` parser validation using pinned FRRouting 10.4.1 wherever possible.

Add negative static tests for incorrect RDs, incorrect RTs, and unauthorized prefix exports.

## 15. Runtime Validation

If an authorized and compatible Linux environment is available, first complete PART 02–04 runtime acceptance.

Then deploy the `ldp-vpn` profile and perform the following validation:

1. Verify that one VPNv4 BGP session between PE1 and PE2 reaches Established.

2. Verify that each PE originates four local service NLRIs and learns four remote service NLRIs.

3. Verify that each PE VRF imports exactly two remote service routes with the correct RT.

4. Verify that identical LAN prefixes are distinguished by different RDs in the VPNv4 table.

5. Verify VPN route next-hop resolution through the remote PE loopback.

6. Correlate VPN service labels with BGP, Zebra, and Linux MPLS forwarding entries.

7. Verify bidirectional same-tenant intersite LAN connectivity for both customers. Require twenty successful ICMP replies in each direction.

8. Verify reachability of each customer's remote same-tenant probe address.

9. Perform negative tests against the other customer's unique probe addresses. Verify zero replies, absence of the corresponding imported VRF route, and no data-plane delivery to the target customer interface.

10. Prove that overlapping LAN addresses reach the correct customer using egress interfaces, packet captures, or unique destination identities.

11. Verify that customer LAN and probe prefixes are absent from P router RIB/FIB tables.

12. Capture actual MPLS packets from both customers. Verify ingress transport and VPN labels, transit label operations, and the remaining VPN label following PHP.

13. Verify that the VPN service label on the egress PE delivers packets into the correct customer forwarding context.

14. Verify bidirectional forwarding of 1500-byte IPv4 packets with the DF bit set for both customers.

15. Verify that management networking cannot provide an alternative forwarding path for customer traffic.

16. If the environment permits, temporarily disable the primary P1–P2 link. Verify L3VPN service availability and preserved tenant isolation over the alternate path. Restore the link.

17. Safely remove the laboratory and verify cleanup.

Use release-compatible CLI commands and supported JSON outputs. Examples include:

- `show bgp ipv4 vpn`
- `show bgp vrf tenant-a ipv4 unicast`
- `show bgp vrf tenant-b ipv4 unicast`
- `show ip route vrf tenant-a`
- `show ip route vrf tenant-b`
- `show mpls table`
- `ip -f mpls route show`

Do not invent unsupported commands or JSON fields.

Defer comprehensive failover performance testing to PART 07.

## 16. Cloud Runtime Restrictions

The current managed cloud environment has reported rootless Docker, namespace and raw socket restrictions, and missing CONFIG_MPLS support.

If these limitations persist:

- Do not attempt to bypass security boundaries.
- Do not attempt to replace the host kernel.
- Complete static implementation.
- Execute all feasible tests.
- Report runtime checks as BLOCKED or NOT RUN.
- Keep all previous runtime acceptance criteria open.
- Do not fabricate BGP sessions, VPN routes, ping results, label tables, or packet captures.
- Record the actual status in README and ROADMAP.

## 17. Engineering Constraints

- Preserve repository private visibility.
- Do not add a license.
- Use English for technical documentation and code comments.
- Do not change existing pinned versions without justification.
- Do not introduce unnecessary dependencies.
- Do not break existing operating profiles.
- Do not weaken customer isolation.
- Do not configure Segment Routing.
- Do not proceed to PART 06.
- Do not automatically merge into main.

## 18. Final Deliverables

Provide a detailed implementation report containing:

- Created and modified files.
- MP-BGP and VPNv4 architecture.
- VRF, RD, and RT assignments.
- Customer static routing tables.
- Prefix import/export policies.
- VPN label allocation approach.
- Transport and VPN label stack validation methodology.
- Static and actual parser test results.
- Runtime test results.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Customer connectivity and isolation matrix.
- Deferred runtime acceptance criteria.
- Known technical issues.
- PART 06 SR-MPLS readiness conditions.

Suggested commit message:

`feat: implement MP-BGP VPNv4 and multi-tenant MPLS L3VPN services`

Create a commit and push it to `feature/l3vpn-services` if supported by the execution environment.

Attempt to create a pull request. If permission is denied, provide the manual pull request link.

Stop after completing the PART 05 scope.