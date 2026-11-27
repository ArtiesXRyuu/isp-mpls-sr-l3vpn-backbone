# PART 09 testing validation

PART 08 was merged in PR #8 at `6c5be85`. The PART 09 suite preserves
PART 02–08 acceptance criteria. Live acceptance for PART 02–09 is open.

| Status | Check | Observed result |
| --- | --- | --- |
| PASS | Static and offline | Ran the CI command locally on CPython 3.10.22 and 3.12.14. Ruff, Python and shell syntax, ShellCheck, yamllint, actionlint, Git whitespace, local references, Jinja2, and ten Mermaid diagrams passed. |
| PASS | Pytest | All 104 tests passed, including the 78 original tests and 26 new regression cases. Offline tests exercise partial deployment, interruptions, failure and cleanup reporting, ownership and missing evidence controls. |
| PASS | Reproducible builds | Two independent runs produced identical bytes for all five profiles. Drift was empty and the 33 managed references were unchanged. |
| PASS | Pinned parser and topology | The published FRR linux/amd64 digest matched. FRR 10.4.1 parsed all 26 configurations and rejected the deliberate invalid command. The official Containerlab 0.72.0 archive and schema hashes matched. Each profile graphed all 14 devices and 14 links. |
| FAIL | Kernel qualification | Linux amd64 6.18.57 had MPLS disabled. The MPLS routing and IP encapsulation options were absent. |
| BLOCKED | Central Linux runner | Docker 29.9.2 was rootless and namespace creation and raw sockets were denied. The all-profile campaign stopped at preflight and returned nonzero. |
| NOT RUN | Live acceptance | No profile or resilience stage executed. No active record or labeled lab resources were observed after the guard. The manual runtime workflow requires a compatible authorized runner. |

## Offline coverage baseline

Coverage.py 7.10.7 measures the Python source under `scripts/`.
Both interpreter runs report approximately 64% line coverage and 51%
branch coverage. The terminal report combines statements and branches
and reports 61%. This includes unexecuted live paths. It records
offline test execution and does not qualify an MPLS deployment.

| Area | Line coverage | Branch coverage |
| --- | ---: | ---: |
| Inventory model and profile handling | 100% | 100% |
| Configuration generation | 97.4% | 89.1% |
| Manifest and hashing | 100% | 100% |
| Drift reporting | 78.5% | 59.5% |
| Lab lifecycle and ownership | 48.7% | 39.0% |
| Fault injection and recovery | 99.0% | 95.5% |
| Traffic probe module | 55.3% | 41.7% |
| Convergence metrics | 100% | 93.3% |

The exact per-run results are in Coverage XML and HTML. No coverage
threshold has been set. Stage summaries include execution status,
duration, evidence and cleanup, and are separate from the suite's raw
PCAP and protocol measurements.

## PART 10 readiness

The test framework, release pins, workflow definitions, and Linux
acceptance entry point are ready for release qualification. Before
claiming runtime readiness, retain passing profile and full resilience
reports from compatible Linux and verify that the final cleanup stage
passes.

[Testing framework](testing-framework.md) · [Linux acceptance](runtime-acceptance.md) · [CI controls](ci-security.md)
