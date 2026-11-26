# PART 03 — IS-IS Underlay Routing Infrastructure

## 1. Role

Act as a senior Service Provider Network Engineer, IP/MPLS Backbone Engineer, Linux Network Engineer, and Network Automation Engineer.

## 2. Project Information

- Repository: `isp-mpls-sr-l3vpn-backbone`
- Completed design phase: PART 01
- Implemented phase awaiting runtime validation: PART 02
- PART 02 reference commit: `392649732e9950281ded82abd8d959bb0a283b80`
- New development branch: `feature/isis-underlay`
- Provider AS: 65000
- FRRouting: 10.4.1
- Containerlab: 0.72.0

## 3. Prerequisites

Inspect the existing repository, `AGENTS.md`, and all relevant components implemented during previous phases.

Verify that PART 02 changes have been integrated into the main branch. If integration has not occurred, report the condition and stop.

Inspect the following files in particular:

- `inventory/devices.yml`
- `inventory/links.yml`
- `inventory/addressing.yml`
- `topology.clab.yml`
- `scripts/lab.py`
- `scripts/preflight.sh`
- `scripts/validate_topology.py`
- `configs/base/network.sh`
- `configs/base/daemons`
- `configs/base/frr.conf`
- `Makefile`
- `docs/runtime-qualification.md`
- `docs/test-plan.md`
- `ROADMAP.md`

Preserve existing IP addresses, interface mappings, VRF names, routing table IDs, MTU values, and the pinned Docker image.

Account for the fact that PART 02 runtime validation remains incomplete because of managed cloud environment permission restrictions.

The user authorizes continued static implementation and deferred runtime validation. Do not remove previous runtime acceptance criteria or mark them as passed.

## 4. Objective

Implement an IS-IS Level 2 dynamic IPv4 routing infrastructure across the six service provider routers.

All provider loopback addresses must become reachable through dynamic routing.

The IS-IS underlay must provide the foundation for subsequent MPLS/LDP, MP-BGP L3VPN, and SR-MPLS phases.

Implement PART 03 only.

## 5. IS-IS Architecture

Enable IS-IS on the following routers:

- PE1
- PE2
- P1
- P2
- P3
- P4

Do not enable IS-IS on the following devices:

- CE-A1, CE-A2, CE-B1, CE-B2
- HOST-A1, HOST-A2, HOST-B1, HOST-B2

IS-IS technical parameters:

- Process tag: CORE
- Area: 49.0001
- IS-IS level: Level 2 Only
- Metric style: Wide
- Address family: IPv4
- Backbone network type: Point-to-Point
- Loopback interfaces: Passive
- Management interface: Excluded from IS-IS
- Tenant interfaces: Excluded from IS-IS
- Route redistribution: Disabled by default

Verify that the selected configuration commands are compatible with the pinned FRRouting 10.4.1 release using official version-specific documentation and actual configuration checks where possible.

## 6. Router Identities

Preserve the following existing identities:

| Router | Loopback | NET |
|---|---|---|
| PE1 | 10.255.0.1/32 | 49.0001.0000.0000.0001.00 |
| PE2 | 10.255.0.2/32 | 49.0001.0000.0000.0002.00 |
| P1 | 10.255.0.11/32 | 49.0001.0000.0000.0011.00 |
| P2 | 10.255.0.12/32 | 49.0001.0000.0000.0012.00 |
| P3 | 10.255.0.13/32 | 49.0001.0000.0000.0013.00 |
| P4 | 10.255.0.14/32 | 49.0001.0000.0000.0014.00 |

Obtain these values from the existing inventory whenever practical. Do not introduce independent and potentially conflicting sources of truth.

## 7. Backbone Links and Metrics

Primary path:

`PE1 — P1 — P2 — PE2`

Each link must use an IS-IS metric of 10 in both directions.

Alternate path:

`PE1 — P3 — P4 — PE2`

Each link must use an IS-IS metric of 20 in both directions.

The total primary link-path cost must be 30, and the total alternate link-path cost must be 60.

Document loopback advertisement metrics separately and account for them when validating route metrics.

Under normal operating conditions, traffic between PE1 and PE2 must prefer the primary path.

The alternate path must remain reachable through dynamic routing.

Preserve the 1600-byte backbone interface MTU established in PART 02.

## 8. FRRouting Configuration

Create separate IS-IS configurations for all six provider routers.

Each configuration must include:

- Device identity and hostname.
- IS-IS process definition.
- Unique NET address.
- Level 2 Only configuration.
- Wide Metrics.
- IS-IS activation on backbone interfaces.
- Point-to-Point interface configuration.
- Interface metric assignments.
- Passive loopback advertisement.

Enable the IS-IS daemon only on provider routers.

Preserve Zebra and other required base daemons.

Do not activate LDP, BGP, Segment Routing, or other out-of-scope protocols.

Do not add static routes that artificially provide remote provider loopback reachability.

Preserve existing tenant and management VRF isolation.

## 9. Project Integration

Create or update the following components as appropriate:

- `configs/isis/`
- `configs/isis/daemons`
- `scripts/validate_isis.py`
- `scripts/test_isis.py`
- `scripts/lab.py`
- `Makefile`
- `docs/isis-underlay.md`
- `docs/isis-validation.md`
- `diagrams/isis-underlay.mmd`
- `development/prompts/part-03.md`
- `README.md`
- `ROADMAP.md`
- `docs/test-plan.md`

An alternative file structure consistent with the existing repository may be used. Document and justify any deviations.

Preserve the PART 02 base network profile and introduce an IS-IS-enabled operating profile.

Ensure profile selection remains consistent across deployment, status, testing, and teardown operations.

Record the active profile in the deployment state.

Account for existing read-only configuration bind mounts and daemon startup ordering.

Establish a structure compatible with future `ldp` and `sr-mpls` profiles without implementing those profiles during this phase.

## 10. Management Commands

Support the following commands or documented equivalents:

- `make validate`
- `make preflight`
- `make deploy PROFILE=base`
- `make deploy PROFILE=isis`
- `make status`
- `make test-base`
- `make test-isis`
- `make destroy`

Correctly handle profile awareness because the PART 02 base network test expects IS-IS daemons to be disabled.

Ensure that fundamental interface, IP, MTU, VRF, and isolation checks also apply to the IS-IS profile.

Do not silently change the semantics of existing tests or conceal failed checks.

Ensure scripts return appropriate exit codes on failure.

## 11. Static Validation

Perform the following checks:

- Six distinct provider router configurations.
- Six unique IS-IS NET addresses.
- Six correct loopback addresses.
- Six backbone links.
- Twelve IS-IS-enabled backbone interface endpoints.
- Bidirectional metric consistency.
- Level 2 and Wide Metrics consistency.
- Passive loopback configuration.
- Management and tenant interfaces excluded from IS-IS.
- No IS-IS on CE or HOST devices.
- LDP, BGP, and SR-MPLS remain disabled.
- Existing PART 02 static checks pass.
- Python and shell script syntax validation.
- Documentation reference validation.
- Actual FRRouting configuration parser validation where possible.

Do not confuse text-based configuration inspection with actual daemon parser validation.

## 12. Runtime Validation

If an authorized and compatible Linux environment is available, first verify the PART 02 runtime acceptance criteria.

Then deploy the IS-IS profile and perform the following tests:

1. Verify that isisd and required base daemons run on all six provider routers.

2. Verify exactly six unique Level 2 adjacencies. Do not double-count bidirectional neighbor records.

3. Inspect IS-IS database and topology information on all provider routers.

4. Perform all thirty directed provider loopback ping tests, explicitly selecting the source loopback addresses.

5. Verify that remote loopback routes are learned through IS-IS.

6. Compare the FRRouting RIB and Linux kernel FIB.

7. Verify that PE1 reaches the PE2 loopback through the primary path.

8. Verify that PE2 reaches the PE1 loopback through the primary path.

9. Verify that customer LAN, probe, PE–CE, and management networks do not leak into the provider IS-IS routing domain.

10. Verify that the management network cannot serve as an alternative data forwarding path.

11. If the environment permits, temporarily disable one primary backbone link and verify alternate-path forwarding. Restore the link and verify normal routing recovery.

12. Safely clean up test resources.

Use the following commands where compatible with FRRouting 10.4.1:

- `show isis neighbor`
- `show isis database`
- `show isis topology`
- `show ip route isis`
- `ip -4 route show`
- `ip -4 route get`

Use machine-readable JSON output where supported.

Defer comprehensive failover performance and convergence measurements to PART 07.

## 13. Runtime Restrictions

If the execution environment has rootless Docker, network namespace, veth, or raw socket restrictions:

- Do not attempt to bypass security boundaries.
- Complete static implementation.
- Execute all feasible static tests.
- Report unavailable runtime tests as BLOCKED or NOT RUN.
- Do not fabricate adjacencies, ping results, or routing table output.
- Keep PART 02 and PART 03 runtime acceptance criteria open.
- Record the actual status in README and ROADMAP.

## 14. Engineering Constraints

- Preserve the repository's private visibility.
- Do not add a license.
- Use English for technical documentation and code comments.
- Do not modify existing working components without justification.
- Do not compromise management or tenant isolation.
- Do not change pinned software or image versions without justification.
- Do not introduce unnecessary dependencies.
- Do not fabricate terminal output or test evidence.
- Do not begin MPLS/LDP configuration.
- Do not begin MP-BGP VPNv4 configuration.
- Do not begin Segment Routing configuration.
- Do not proceed to PART 04.
- Do not automatically merge into main.

## 15. Final Deliverables

Provide a detailed implementation report containing:

- Created files.
- Modified files.
- IS-IS technical configurations.
- Per-router and per-interface metric assignments.
- Daemon configurations.
- Static validation results.
- Actual runtime validation results.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Operating profiles and usage commands.
- Known technical issues.
- Deferred PART 02 and PART 03 runtime checks.
- PART 04 MPLS/LDP readiness conditions.

Suggested commit message:

`feat: implement IS-IS level-2 underlay routing for ISP backbone`

If supported by the execution environment, create the commit and push it to the `feature/isis-underlay` branch.

Attempt to create a pull request. If permission is denied, do not retry repeatedly; provide the manual pull request link.

Stop after completing the PART 03 scope.