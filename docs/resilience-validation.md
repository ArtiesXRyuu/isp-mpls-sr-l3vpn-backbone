# PART 07 validation record

| Status | Check | Result |
| --- | --- | --- |
| PASS | PART 06 prerequisite | PR #6 merged as `1839825`. `e37a92b` is an ancestor of the PART 07 base. |
| PASS | Static and offline checks | Existing PART 02–06 checks, scenario and inventory validation, documentation links, syntax, and 32 in-memory resilience tests. |
| PASS | Integrated FRR parser | `make validate-frr` parsed all 25 configurations with pinned FRRouting 10.4.1. |
| PASS | Offline topology and diagrams | Containerlab 0.72.0 schema and fourteen links in each of five profiles. Mermaid 11.12.2 parsed all eight diagrams. |
| FAIL | Running kernel | Linux amd64 6.18.57 had `CONFIG_MPLS` disabled. MPLS routing and IP encapsulation options were absent. |
| BLOCKED | Runtime preflight | Docker 29.9.2 was rootless. Mount/network namespace creation and raw sockets were denied. |
| PASS | Blocked-host safety | The comparison guard wrote BLOCKED reports without creating any lab resources. Fault and recovery commands rejected the missing deployment. |
| NOT RUN | PART 02–07 live acceptance | Link/router isolation, live transitions, forwarding, customer probes, measurements, capture and network teardown require the compatible Linux environment. |

Offline and mocked results qualify the automation. Runtime metric and
capture fields remain unavailable. The cloud session has no active lab.

## Linux qualification and execution

Complete [PART 02–06](test-plan.md) on an authorized Linux amd64 host
with rootful local Docker, Containerlab 0.72.0, working Linux VRF and
MPLS routing and IP encapsulation, host iproute2, util-linux, iputils,
tcpdump, and Python 3 with PyYAML. Use privileges that allow namespace
entry and raw ICMP and packet sockets. Then run:

```sh
make validate
make validate-frr
make preflight
make deploy PROFILE=ldp-vpn
make status
make test-resilience PROFILE=ldp-vpn
make destroy
make deploy PROFILE=sr-mpls
make status
make test-resilience PROFILE=sr-mpls SCENARIO=F02 REPETITIONS=1
make test-resilience PROFILE=sr-mpls
make destroy
make compare-resilience
make status
```

Use `SCENARIO="F11 F12" REPETITIONS=1` to focus on partition and
restoration. `INTERVAL`, `PROBE_TIMEOUT`, `WARMUP`, `RECOVERY_WINDOW`,
`POLL_INTERVAL`, and `STABLE_PROBES` override the scenario defaults.
If cleanup indicates pending resources, run `make recover-fault`
before running another trial or destroying the lab.

## PART 08 readiness

The resilience code is available for review. Keep the live acceptance
criteria open through the Linux run and retain the two sets of profile
evidence. PART 08 inventory-driven generation is a separate roadmap
phase.

[Acceptance](failover-test-plan.md) · [Measurement](convergence-methodology.md) · [Resilience design](resilience.md)
