# PART 07 — Network Resilience, Fault Automation, Failover and Convergence Measurement

## 1. Role

Act as a senior Service Provider Network Engineer, Network Reliability Engineer, IP/MPLS Backbone Engineer, Segment Routing Specialist, Site Reliability Engineer, and Network Automation Engineer.

## 2. Project Information

- Repository: `isp-mpls-sr-l3vpn-backbone`
- Completed design phase: PART 01
- Implemented phases awaiting runtime validation: PART 02–06
- PART 06 reference commit: `e37a92b6911dd864eb2d5a47454399e1f5ceb337`
- PART 06 Pull Request: #6
- New development branch: `feature/network-resilience`
- Provider AS: 65000
- FRRouting: 10.4.1
- Containerlab: 0.72.0

## 3. Development Strategy and Prerequisites

Inspect the existing repository and `AGENTS.md`.

Verify that PART 06 changes have been integrated into the main branch. If integration has not occurred, report the condition and stop.

The user's objective is to complete the project's code, configuration, automation, testing, and documentation scope before moving to the Linux environment.

Deferred runtime validation must not block code development.

Do not remove PART 02–06 runtime acceptance criteria or mark them as passed.

Inspect the following components in particular:

- `inventory/devices.yml`
- `inventory/links.yml`
- `inventory/addressing.yml`
- `inventory/vpn-services.yml`
- `inventory/segment-routing.yml`
- `configs/base/`
- `configs/isis/`
- `configs/ldp/`
- `configs/l3vpn/`
- `configs/sr-mpls/`
- `scripts/lab.py`
- `scripts/preflight.sh`
- `scripts/test_isis.py`
- `scripts/test_ldp.py`
- `scripts/test_l3vpn.py`
- `scripts/test_sr_mpls.py`
- `scripts/test_sr_mpls_offline.py`
- `scripts/mpls_forwarding.py`
- `scripts/mpls_capture.py`
- `scripts/validate_sr_mpls.py`
- `Makefile`
- `docs/test-plan.md`
- `docs/ldp-vs-sr-mpls.md`
- `docs/sr-mpls-validation.md`
- `ROADMAP.md`

## 4. Objective

Implement a comprehensive, automated, measurable, and safely reversible network failure testing system for the existing MPLS/LDP and SR-MPLS L3VPN infrastructures.

The system must support link and core-router failure injection, routing transition observation, customer service interruption and recovery measurement, and safe restoration of all changes.

Implement PART 07 only.

## 5. Preserve the Existing Architecture

Preserve the existing fourteen devices, fourteen links, IP addresses, VRF identities, RD/RT assignments, Prefix-SID values, MTU settings, and management isolation.

Primary path:

`PE1 — P1 — P2 — PE2`

Total cost: 30.

Alternate path:

`PE1 — P3 — P4 — PE2`

Total cost: 60.

Preserve existing operating profiles:

- base
- isis
- ldp
- ldp-vpn
- sr-mpls

Use ldp-vpn and sr-mpls as the primary profiles for performance and customer service comparisons.

## 6. Failure Scenario Inventory

Create an inventory-derived, machine-readable failure scenario catalog.

Support the following scenarios:

F01: PE1–P1 link failure.

F02: P1–P2 link failure.

F03: P2–PE2 link failure.

F04: PE1–P3 link failure.

F05: P3–P4 link failure.

F06: P4–PE2 link failure.

F07: P1 router failure.

F08: P2 router failure.

F09: P3 router failure.

F10: P4 router failure.

F11: Controlled dual failure that disconnects both PE-to-PE backbone paths.

F12: Restoration of failed links or routers and return to normal forwarding.

Each scenario must include:

- Unique scenario ID.
- Fault type.
- Target device or link.
- Compatible operating profiles.
- Expected routing behavior.
- Expected service availability.
- Prerequisites.
- Measurement parameters.
- Recovery and cleanup operations.

Obtain interface and device names from the existing inventory.

## 7. Expected Network Behavior

Expect alternate-path forwarding after a single primary backbone link or intermediate-router failure.

Expect primary-path preservation after a single alternate backbone failure.

Verify IS-IS metrics and actual next-hop information during failures.

For the LDP profile, verify transport-label forwarding entries adapt to the new path.

For the SR-MPLS profile, verify Prefix-SID forwarding entries adapt to the new path.

For both profiles, inspect VPNv4 routes and VPN service label state.

Do not assume the BGP session remains uninterrupted. Observe actual session state and re-establishment events.

In a dual failure scenario, intersite service loss may be expected. Tenant and management isolation must remain intact.

Document that PE1 and PE2 are single points of failure in the existing topology.

## 8. Fault Injection Infrastructure

Implement a safe and automated fault injection mechanism.

For link failures, support controlled administrative shutdown of relevant lab interfaces.

For core-router failures, support at least simultaneous isolation of all data-plane interfaces belonging to the target router.

Explicitly classify this method as router isolation. Do not present it as equivalent to an actual process or container crash.

Where practical and safe, implement a separate actual core-container stop/start failure mode.

Investigate how container restart affects Containerlab veth links, addressing, VRFs, daemon startup, and MPLS namespace settings.

If router restart requires a reliable reconstruction mechanism, implement it in code or document it as an explicit technical limitation.

Record existing device state before fault injection.

Verify ownership and active deployment state before performing fault operations.

Operate only on containers, namespaces, and interfaces belonging to this project.

Reject arbitrary host interfaces and unrelated Docker containers.

## 9. Fault Restoration and Safe Cleanup

Implement exception-safe fault injection operations.

Use context managers, try/finally blocks, and controlled signal handling where appropriate.

Perform restoration after timeouts, command failures, failed tests, or user interruption.

Preserve the original interface state.

Do not accidentally enable interfaces that were already disabled.

Implement rollback for partially completed fault injection operations.

If restoration fails, report the error and remaining affected resources explicitly.

Implement a persistent recovery journal and a safe recovery command for use following forced process termination.

Reuse the project's existing deployment ownership and locking mechanisms.

## 10. Continuous Traffic Generation

Implement simultaneous bidirectional continuous ICMP probe traffic for both tenants.

Support the following four primary service flows:

- HOST-A1 to HOST-A2.
- HOST-A2 to HOST-A1.
- HOST-B1 to HOST-B2.
- HOST-B2 to HOST-B1.

Explicitly select source IP addresses.

Also verify reachability to remote unique same-tenant probe addresses.

Use device identity, tenant identity, ICMP identifier, sequence number, and source namespace to prevent incorrect correlation caused by overlapping customer addresses.

Initially target a 100 ms continuous probe interval. Verify that the selected tools and environment support this interval.

Make probe interval, timeout, warm-up duration, recovery window, and repetition count configurable.

Verify version compatibility of host iputils and namespace tools.

Ensure safe termination of temporary processes and packet capture operations.

## 11. Measurement Methodology

Implement a measurement system that calculates:

- Fault command initiation and completion timestamps.
- Observable control-plane failure detection time bounds.
- Observed IS-IS adjacency or route transition time.
- FIB/LFIB update time.
- Data-plane recovery.
- Service interruption.
- Restoration time.
- Probe packet loss count.
- Packet loss percentage.
- Minimum RTT.
- Mean RTT.
- Median RTT.
- Maximum RTT.
- RTT p95.
- RTT p99 when sample size is sufficient.
- BGP session transitions.
- Selected primary or alternate forwarding path.
- Tenant isolation results.

Use monotonic clocks for elapsed-time measurements.

Use wall-clock timestamps only for event correlation and reporting.

Document the effects of probe sampling intervals and command polling frequency on measurement precision.

Do not treat the first successful packet alone as stable recovery.

By default, confirm stable recovery using five consecutive successful probes. Make this threshold configurable.

Report first successful recovery and stable recovery times separately.

For failures without observed packet loss, report measurement resolution rather than claiming zero interruption.

Do not estimate unobserved durations and present them as measurements.

## 12. Control-Plane and Data-Plane Evidence

Collect appropriate network state before, during, and after each fault.

Common evidence:

- IS-IS neighbor information.
- IS-IS database and topology.
- Provider RIB and Linux FIB.
- VPNv4 BGP session state.
- VPN routes and VRF routing tables.
- Zebra MPLS forwarding table.
- Linux MPLS LFIB.
- Active PE-to-PE next hop.
- Customer probe results.
- Management isolation state.

LDP-specific evidence:

- LDP discovery.
- LDP session transitions.
- Label bindings.
- Transport-label forwarding changes.

SR-MPLS-specific evidence:

- IS-IS SR database.
- Prefix-SID forwarding entries.
- SRGB and SRLB reservations.
- Dynamic VPN label pool.
- Continued absence of LDP.
- SR and VPN label-stack behavior.

Reuse existing `mpls_capture.py` and `mpls_forwarding.py` infrastructure where appropriate.

## 13. Tenant Isolation

Verify isolation between the two tenants before, during, and after faults.

Reuse the temporary CE route approach developed in PART 06.

Ensure negative isolation probes reach the ingress PE and are rejected within the correct tenant forwarding context rather than merely failing at the source CE.

Check that overlapping customer IPv4 LAN addresses cannot cause delivery through the wrong tenant interface.

Verify that management networking cannot provide an alternative forwarding path.

Safely remove temporary test routes and terminate capture processes.

Distinguish temporary VPN route withdrawal during failure from incorrect import into another tenant.

## 14. LDP and SR-MPLS Comparison Infrastructure

Execute identical failure scenarios on both profiles using equivalent probe intervals, timeouts, traffic flows, and measurement methods.

Support F01–F10 on both profiles as the primary comparison set.

Make the number of repetitions configurable. Initially use three repetitions for comparison.

Verify normal steady-state operation before each repetition.

Prevent residual state from a previous trial from influencing subsequent trials.

Run LDP and SR-MPLS as separate deployments.

Generate comparison reports covering:

- Per-scenario recovery time.
- Packet loss.
- Service interruption.
- Control-plane convergence observations.
- Restoration time.
- BGP session stability.
- Isolation result.
- Measurement precision and known limitations.

Do not derive conclusions from unmeasured performance values.

Do not assume SR-MPLS is always faster than LDP.

## 15. BFD and TI-LFA Evaluation

Investigate FRRouting 10.4.1 support for BFD, IS-IS BFD, and TI-LFA using official documentation and tagged upstream source code.

Evaluate the suitability of the existing topology for link and node protection.

If release and architectural compatibility can be sufficiently established, implement an optional, disabled-by-default experimental operating mode for BFD or TI-LFA.

Do not change the default behavior of existing ldp-vpn and sr-mpls baseline profiles.

If compatibility cannot be established, do not introduce unsupported configurations.

Do not provide unverified performance guarantees such as sub-50-ms recovery.

The absence of BFD or TI-LFA must not block the core PART 07 failure automation and measurement scope.

## 16. Reporting and Evidence Management

Generate machine-readable JSON and CSV reports.

Generate human-readable Markdown summary reports.

For every test execution, record:

- Git commit SHA.
- Operating profile.
- Scenario ID.
- Repetition number.
- Operating system and kernel version.
- Docker version.
- Containerlab version.
- FRRouting version and image digest.
- Probe and polling parameters.
- Actual measured values.
- Control-plane evidence.
- Data-plane evidence.
- Cleanup result.
- PASS, FAIL, BLOCKED, or NOT RUN status.

Represent missing measurements using null values or explicit status fields.

Do not record missing measurements as zero.

Keep real runtime evidence and synthetic test fixtures in separate directories.

Do not automatically commit raw logs and PCAP files into the repository.

## 17. Project Files

Create or update the following components as appropriate:

- `inventory/failure-scenarios.yml`
- `scripts/fault_injection.py`
- `scripts/traffic_probe.py`
- `scripts/convergence_metrics.py`
- `scripts/test_resilience.py`
- `scripts/compare_resilience.py`
- `scripts/test_resilience_offline.py`
- `scripts/lab.py`
- `docs/resilience.md`
- `docs/failover-test-plan.md`
- `docs/convergence-methodology.md`
- `docs/resilience-validation.md`
- `docs/ldp-vs-sr-mpls.md`
- `diagrams/failover-topology.mmd`
- `development/prompts/part-07.md`
- `Makefile`
- `README.md`
- `ROADMAP.md`
- `docs/deployment.md`
- `docs/test-plan.md`

Adapt the file structure to the existing repository architecture where appropriate. Justify deviations.

Do not introduce unnecessary dependencies or empty files.

## 18. Management Commands

Support the following commands or documented equivalents:

- `make validate`
- `make validate-frr`
- `make preflight`
- `make deploy PROFILE=ldp-vpn`
- `make deploy PROFILE=sr-mpls`
- `make test-resilience PROFILE=ldp-vpn`
- `make test-resilience PROFILE=sr-mpls`
- `make test-resilience PROFILE=sr-mpls SCENARIO=F02`
- `make test-resilience-offline`
- `make compare-resilience`
- `make recover-fault`
- `make status`
- `make destroy`

Allow scenario selection, repetition count, and probe parameters to be configured through automation.

Ensure fault injection commands fail safely when no valid active deployment exists.

The user must not need to manually connect to routers and issue fault or recovery commands on the Linux host.

## 19. Static and Offline Tests

Preserve all previous static and parser validation.

Execute offline tests covering:

- Failure scenario inventory validation.
- Duplicate scenario ID rejection.
- Unknown device and interface rejection.
- Unauthorized host interface target rejection.
- Incorrect deployment ownership rejection.
- Incorrect active profile rejection.
- Mocked fault injection command validation.
- Partial fault injection rollback.
- Restoration after exceptions.
- Restoration after timeouts.
- Signal handling and recovery journal.
- Preservation of previously disabled interfaces.
- Probe sequence correlation.
- Duplicate packet handling.
- Packet loss calculation.
- RTT percentile calculation.
- Monotonic timestamp handling.
- No-packet-loss scenario.
- Never-recovered scenario.
- Missing measurement handling.
- Comparison report generation.
- Separation of synthetic fixtures and real runtime evidence.
- Python, YAML, and shell syntax validation.
- Containerlab offline profile validation.
- Mermaid diagram validation.
- Documentation reference validation.

Verify statistical calculations using known synthetic datasets.

Do not present mocked fault injection tests as evidence of real network resilience.

## 20. Runtime Acceptance Infrastructure

If an authorized and compatible Linux environment is available, first complete PART 02–06 runtime acceptance.

Execute steady-state acceptance tests for both profiles.

For each failure scenario, implement the following sequence:

1. Verify initial steady-state conditions.
2. Start continuous customer traffic.
3. Record baseline evidence.
4. Inject the fault.
5. Observe control-plane and data-plane transitions.
6. Measure convergence, packet loss, and recovery.
7. Verify the expected forwarding path.
8. Verify tenant isolation.
9. Restore the fault.
10. Verify normal forwarding and service recovery.
11. Clean up test processes and temporary resources.
12. Record results.

Do not confuse expected connectivity loss during a dual failure with a failed test.

Treat any tenant isolation violation as a failure under all conditions.

Document maximum recovery timeout values. Do not present them as measured service-level guarantees.

## 21. Cloud Runtime Restrictions

The current cloud environment has documented rootless Docker, namespace, raw socket, and CONFIG_MPLS limitations.

If these restrictions persist:

- Do not attempt to bypass security boundaries.
- Do not modify the host kernel.
- Complete the code and automation scope.
- Execute all feasible offline tests.
- Report runtime fault injection and performance measurements as BLOCKED or NOT RUN.
- Keep PART 02–07 runtime acceptance criteria open.
- Do not fabricate failover times, packet loss values, ping results, logs, or PCAP files.
- Do not defer known implementation gaps to the Linux phase.

Aim to ensure that when the user moves to Linux, only installation, deployment, and automated testing remain wherever practical.

## 22. Engineering Constraints

- Preserve repository private visibility.
- Do not add a license.
- Write technical documentation and code comments in English.
- Do not change pinned software and image versions without user approval.
- Preserve previous network profiles and acceptance criteria.
- Do not weaken existing test semantics.
- Do not introduce unnecessary dependencies.
- Do not modify host resources outside the laboratory.
- Do not provide unmeasured performance guarantees.
- Do not conceal test failures.
- Do not proceed to PART 08.
- Do not automatically merge into main.

## 23. Final Deliverables

Provide a detailed implementation report containing:

- Created and modified files.
- Failure scenario inventory.
- Fault injection architecture.
- Recovery and rollback mechanisms.
- Continuous traffic probe system.
- Convergence measurement methodology.
- LDP and SR-MPLS comparison approach.
- BFD and TI-LFA compatibility assessment.
- Report formats.
- Static, parser, and offline test results.
- Actual runtime results, if available.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Known technical limitations.
- Deferred runtime acceptance criteria.
- Commands to execute on Linux.
- Readiness assessment for PART 08 Network Automation.

Suggested commit message:

`feat: implement automated network resilience and convergence testing`

Create a commit and push it to the `feature/network-resilience` branch if supported by the execution environment.

Attempt to create a pull request. If permission is denied, provide the manual pull request link.

Stop after completing the PART 07 scope.