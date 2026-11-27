# PART 06 — Segment Routing MPLS and SR-MPLS-Based L3VPN

## 1. Role

Act as a senior Service Provider Network Engineer, Segment Routing Architect, MPLS L3VPN Engineer, FRRouting Specialist, Linux Network Engineer, and Network Automation Engineer.

## 2. Project Information

- Repository: `isp-mpls-sr-l3vpn-backbone`
- Completed design phase: PART 01
- Implemented phases awaiting runtime validation: PART 02–05
- PART 05 reference commit: `c5f560d007c0d80f958643307db8f8435566d41f`
- PART 05 Pull Request: #5
- New development branch: `feature/segment-routing`
- Provider AS: 65000
- FRRouting: 10.4.1
- Containerlab: 0.72.0

## 3. Development Strategy and Prerequisites

Inspect the existing repository and AGENTS.md.

Verify that PART 05 changes have been integrated into the main branch. If integration has not occurred, report the condition and stop.

The user's primary objective is to complete the project's code, configurations, deployment automation, testing infrastructure, and documentation as thoroughly as possible before moving to the Linux environment.

Deferred runtime validation must not block code development. However, previous runtime acceptance criteria must not be removed or marked as passed.

Inspect the following components in particular:

- `inventory/devices.yml`
- `inventory/links.yml`
- `inventory/addressing.yml`
- `inventory/vpn-services.yml`
- `configs/base/`
- `configs/isis/`
- `configs/ldp/`
- `configs/l3vpn/`
- `scripts/lab.py`
- `scripts/preflight.sh`
- `scripts/validate_isis.py`
- `scripts/validate_ldp.py`
- `scripts/validate_l3vpn.py`
- `scripts/test_isis.py`
- `scripts/test_ldp.py`
- `scripts/test_l3vpn.py`
- `scripts/mpls_capture.py`
- `docs/compatibility.md`
- `docs/ip-addressing.md`
- `docs/l3vpn-validation.md`
- `docs/test-plan.md`
- `Makefile`
- `ROADMAP.md`

## 4. Objective

Implement an SR-MPLS transport infrastructure over the existing IS-IS backbone without using LDP.

Reuse the two-tenant MPLS L3VPN services implemented in PART 05 over the SR-MPLS transport layer.

Preserve the same topology, IP addresses, VRFs, VPN policies, and customer routing.

Implement PART 06 only.

## 5. Segment Routing Architecture

Enable SR-MPLS on the following six provider routers:

- PE1
- PE2
- P1
- P2
- P3
- P4

Technical parameters:

- Segment Routing type: SR-MPLS
- IGP: IS-IS Level 2
- Process: CORE
- Area: 49.0001
- Metric style: Wide
- SPF Algorithm: 0
- SRGB: 16000–23999
- Passive loopback metric: 0
- Primary path cost: 30
- Alternate path cost: 60

Exclude management, tenant, PE–CE, and customer LAN interfaces from the IS-IS SR domain.

Do not implement SRv6, Binding SID, Flex-Algo, SR Policy, PCEP, or advanced traffic engineering capabilities.

Defer TI-LFA and BFD development to the subsequent resilience phase.

## 6. Prefix-SID Plan

Preserve the existing device inventory assignments:

| Router | Prefix | SID Index | Nominal Label |
|---|---|---|---|
| PE1 | 10.255.0.1/32 | 1 | 16001 |
| PE2 | 10.255.0.2/32 | 2 | 16002 |
| P1 | 10.255.0.11/32 | 11 | 16011 |
| P2 | 10.255.0.12/32 | 12 | 16012 |
| P3 | 10.255.0.13/32 | 13 | 16013 |
| P4 | 10.255.0.14/32 | 14 | 16014 |

Obtain Prefix-SID values from the existing inventory/devices.yml file or validate them against that file.

Verify unique Node-SID indexes and SRGB boundaries.

Do not introduce independent and conflicting sources of addressing information.

## 7. FRRouting Release Compatibility

Inspect the official FRRouting 10.4.1 IS-IS, BGP, and Zebra documentation, relevant upstream source code, and existing upstream topotest scenarios.

Account for the experimental status of IS-IS Segment Routing support.

Verify release-specific syntax for the following commands:

- `segment-routing on`
- `segment-routing global-block 16000 23999`
- `segment-routing prefix <prefix> index <index>`

Use the default SPF algorithm.

Verify and document Node-SID and PHP flag behavior.

Do not enable explicit-null or no-PHP behavior unless necessary.

Do not treat parser acceptance alone as proof that a feature works.

Investigate the following implementation chain in particular:

1. IS-IS Prefix-SID advertisement.
2. SRGB reservation.
3. Zebra label allocation.
4. IS-IS route label attachment.
5. Linux MPLS forwarding installation.
6. BGP VPN next-hop tracking and recursion.
7. VRF FIB installation with transport and service labels.

Document known SR-MPLS VPNv4 next-hop resolution limitations or incompatibilities with source references.

Implement applicable code and configuration changes required to address problems within the existing FRRouting release.

If a version change is genuinely necessary, separately report the verified alternative version, technical rationale, required changes, and impact on every profile. Do not replace the existing pinned image without user approval.

## 8. Eliminate LDP from the SR Profile

Within the SR-MPLS operating profile:

- The ldpd daemon must be disabled.
- MPLS LDP configuration must be absent.
- LDP discovery must be disabled.
- No LDP sessions may exist.
- No LDP-distributed transport label bindings may exist.
- No LDP transport fallback may be introduced.

Preserve the existing ldp and ldp-vpn profiles.

Transport labels in the SR-MPLS profile must be provided by IS-IS SR mechanisms.

Do not compensate for missing SR forwarding behavior using manually installed MPLS routes, static transport labels, or hidden LDP fallback.

## 9. Linux Kernel and MPLS Label Management

Preserve the existing 65,536-entry MPLS platform label capacity.

Enable MPLS input only on the twelve provider backbone interface endpoints.

Keep MPLS input disabled on management and customer-facing interfaces.

Implement mechanisms to verify that SRGB reservation does not conflict with dynamic VPN label allocation.

If FRRouting automatically allocates adjacency SIDs, include those labels in allocation and collision checks.

Do not hard-code dynamically allocated labels.

Treat SRGB, Prefix-SIDs, Adj-SIDs, and VPN service labels as distinct concepts.

Investigate Zebra label-manager startup and reservation ordering.

Evaluate potential label allocation race conditions during IS-IS SR and BGP VPN daemon startup and implement a safe startup approach.

Preserve existing namespace-scoped MPLS settings, uniform TTL propagation, and the 1600-byte backbone MTU.

## 10. Reuse MP-BGP and VPN Services

Preserve the PART 05 VPN architecture:

- One PE1–PE2 VPNv4 iBGP session.
- Provider AS 65000.
- Four PE/VRF combinations.
- Four unique RDs.
- Two tenant RT values.
- Eight expected VPN service NLRIs.
- Dynamic per-VRF VPN label allocation.

| Tenant | VRF | Table | PE1 RD | PE2 RD | RT |
|---|---|---|---|---|---|
| A | tenant-a | 1001 | 65000:101 | 65000:201 | 65000:100 |
| B | tenant-b | 1002 | 65000:102 | 65000:202 | 65000:200 |

Preserve customer LAN addresses, probe /32 addresses, PE–CE transit addresses, and static routing plans.

Preserve the PART 05 exact prefix import/export policies.

Ensure BGP VPN next-hop resolution uses the SR Prefix-SID transport label.

Aim to make VPN service configurations reusable across LDP and SR-MPLS profiles.

Do not introduce BGP or customer routes on P routers.

## 11. Operating Profiles

Preserve existing profiles:

- `base`
- `isis`
- `ldp`
- `ldp-vpn`

Introduce a new operating profile:

- `sr-mpls`

The new profile must include:

- IS-IS Level 2.
- SR-MPLS transport.
- PE-only MP-BGP VPNv4.
- Existing customer VRF and static routing configurations.
- Existing tenant import/export policies.
- Dynamic VPN service label allocation.
- LDP completely disabled.

All required configurations in the new operating profile must be applied automatically.

The user must not need to connect to devices manually and enter IS-IS, MPLS, or BGP commands.

Preserve existing read-only bind mounts and controlled daemon startup architecture.

Ensure Linux addressing, VRFs, and MPLS kernel settings are prepared before FRR startup.

## 12. Project Files

Create or update the following components as appropriate:

- `inventory/segment-routing.yml`
- `configs/sr-mpls/`
- `scripts/validate_sr_mpls.py`
- `scripts/test_sr_mpls.py`
- `scripts/test_l3vpn.py`
- `scripts/mpls_capture.py`
- `scripts/lab.py`
- `scripts/preflight.sh`
- `Makefile`
- `docs/segment-routing.md`
- `docs/sr-mpls-validation.md`
- `docs/ldp-vs-sr-mpls.md`
- `docs/compatibility.md`
- `diagrams/sr-mpls-topology.mmd`
- `diagrams/sr-mpls-label-stack.mmd`
- `development/prompts/part-06.md`
- `README.md`
- `ROADMAP.md`
- `docs/protocols.md`
- `docs/deployment.md`
- `docs/test-plan.md`

Reuse existing PART 05 testing infrastructure wherever practical.

Separate LDP-dependent test functions from general MPLS forwarding and VPN validation functions where necessary.

Ensure the SR-MPLS profile does not incorrectly fail because tests expect LDP sessions or bindings.

Do not weaken existing LDP acceptance criteria while making these changes.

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
- `make deploy PROFILE=sr-mpls`
- `make status`
- `make test-base`
- `make test-isis`
- `make test-ldp`
- `make test-l3vpn`
- `make test-sr-mpls`
- `make destroy`

Verify compatibility between the active profile and test commands.

Deployment, testing, and teardown of the SR-MPLS infrastructure on Linux must be possible through one documented command sequence.

## 14. Static and Offline Validation

Perform the following checks:

- Six provider SR-MPLS configurations.
- Six unique Prefix-SID indexes.
- SRGB and nominal label calculations.
- Label table capacity.
- Preservation of IS-IS parameters.
- Twelve MPLS-enabled backbone endpoints.
- No ldpd in the SR profile.
- No LDP configuration.
- PE-only bgpd scope.
- Preservation of VPNv4 and VRF policies.
- CE static routing consistency.
- Validation of all five operating profiles.
- Existing static tests pass.
- Python, Shell, and YAML syntax validation.
- Mermaid diagram parsing.
- Documentation reference validation.
- Pinned FRRouting 10.4.1 vtysh parser tests.
- Containerlab offline topology and schema validation.

Add negative tests for:

- Duplicate Prefix-SID indexes.
- SID indexes outside the SRGB.
- SRGB and dynamic label allocation collisions.
- Accidental LDP activation in the SR profile.
- Incorrect VPN RT.
- Incorrect transport label.
- Incorrect VPN service label.
- Missing or malformed label stack.
- Incorrect customer egress interface.
- Unlabeled forwarding instead of MPLS forwarding.

Do not report in-memory tests or sample data as runtime evidence captured from a real network.

## 15. Runtime Validation Infrastructure

Fully implement all the following tests in code.

Execute them if an authorized and compatible Linux environment is available. Otherwise, prepare the test scripts and keep the corresponding acceptance criteria open.

1. Verify six IS-IS Level 2 adjacencies.
2. Verify six Prefix-SIDs and their router prefix mappings.
3. Inspect SRGB reservations on every provider router.
4. Verify zero active LDP sessions and disabled ldpd.
5. Inspect the IS-IS SR database and SID information.
6. Compare FRRouting RIB, Zebra MPLS table, and Linux FIB/LFIB entries.
7. Perform thirty source-loopback ping tests among the six routers.
8. Verify remote PE loopback routes resolve through SR transport labels.
9. Verify one VPNv4 BGP session reaches Established.
10. Verify eight VPN service NLRIs.
11. Verify exactly two remote service routes are imported per PE/VRF.
12. Verify no collisions among dynamic VPN service labels, SRGB reservations, and Adj-SIDs.
13. Verify bidirectional intersite LAN connectivity for both customers with 20/20 ICMP replies per direction.
14. Verify same-tenant remote unique probe reachability.
15. Verify other-tenant probe addresses are unreachable and packets are not delivered to the incorrect tenant interface.
16. Prevent false-positive isolation results caused by missing source CE routes. Where necessary, use a controlled, temporary, reversible test route to prove that the packet reaches the ingress PE and is blocked there.
17. Capture actual ingress packets containing SR transport and VPN service labels.
18. Verify SR MPLS forwarding actions on transit routers.
19. Verify that the VPN service label remains after PHP.
20. Verify that the egress PE delivers the IPv4 packet into the correct tenant VRF and access interface.
21. Perform 1500-byte IPv4 DF packet tests in all four directions.
22. Verify customer prefixes are absent from P router routing tables.
23. Verify management networking cannot provide a bypass path.
24. Temporarily disable the P1–P2 link and verify SR-MPLS and VPN forwarding over the alternate path.
25. Restore the link and verify return to the primary path.
26. Safely remove the laboratory and verify cleanup.

When using the same SRGB, the numeric transit label may remain unchanged. Tests must validate forwarding actions and observed packets rather than requiring a numeric label change.

Use release-supported FRR CLI commands and JSON fields.

Defer comprehensive fault scenarios and performance measurements to PART 07.

## 16. LDP and SR-MPLS Comparison

Create a technical comparison document.

Compare the following topics:

- Control plane.
- Label distribution.
- Transport label allocation.
- Prefix-SIDs and SRGB.
- VPN service label allocation.
- MPLS label stack.
- Protocol session requirements.
- Next-hop recursion.
- Failover behavior.
- Configuration complexity.
- Compatibility limitations.
- Traffic engineering potential.

Do not report unmeasured convergence time, latency, throughput, or packet loss as actual results.

Separate expected behavior from observed results.

## 17. Cloud Runtime Restrictions

The current managed cloud environment has documented rootless Docker, network namespace, raw socket, and CONFIG_MPLS restrictions.

If these limitations persist:

- Do not attempt to bypass security boundaries.
- Do not replace the host kernel.
- Complete the code and configuration scope.
- Execute all feasible static, parser, and offline tests.
- Fully implement executable runtime test scripts.
- Report runtime tests as BLOCKED or NOT RUN.
- Keep PART 02–06 runtime acceptance criteria open.
- Do not fabricate SID database, BGP, LFIB, ping, or PCAP output.
- Record the actual status in README and ROADMAP.

When the user moves to Linux, only installation, deployment, and testing should remain wherever practical. Do not defer known missing implementation code to the Linux phase.

## 18. Engineering Constraints

- Preserve repository private visibility.
- Do not add a license.
- Use English for technical documentation and code comments.
- Preserve existing IP addresses, VRF identities, RD values, and RT values.
- Do not replace pinned images without user approval.
- Do not introduce unnecessary dependencies.
- Do not break existing operating profiles.
- Do not weaken customer isolation.
- Do not conceal test failures.
- Do not proceed to PART 07.
- Do not automatically merge into main.

## 19. Final Deliverables

Provide a detailed implementation report containing:

- Created and modified files.
- SR-MPLS architecture.
- Prefix-SID and SRGB plan.
- Daemon configurations.
- Label reservation and allocation approach.
- VPN next-hop recursion methodology.
- FRRouting release compatibility investigation.
- Upstream sources and topotest references.
- LDP and SR-MPLS comparison.
- Static, parser, and offline test results.
- Runtime validation infrastructure.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Known technical risks.
- Deferred runtime acceptance criteria.
- Commands to execute on Linux.
- PART 07 readiness assessment.

Suggested commit message:

`feat: implement IS-IS SR-MPLS transport and L3VPN service integration`

Create a commit and push it to the `feature/segment-routing` branch if supported by the execution environment.

Attempt to create a pull request. If permission is denied, provide the manual pull request link.

Stop after completing the PART 06 scope.