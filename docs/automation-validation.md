# PART 08 automation validation

| Status | Check | Result |
| --- | --- | --- |
| PASS | PART 07 prerequisite | PR #7 merged into `main` at `661e83d`. Commit `8689894` is an ancestor of the automation branch. |
| PASS | Inventory and deterministic generation | Eight inventories, 14 nodes, 14 links, five profiles, and 12 failure scenarios. Independent builds in separate directories were byte-identical. |
| PASS | Reference equivalence | All 33 managed reference files matched byte for byte. Existing independent validators checked the generated commands. |
| PASS | Pinned FRR parser | FRRouting 10.4.1 accepted all 26 generated FRR configuration files, including the base configuration and Zebra policy. |
| PASS | Offline topology and diagrams | All five generated profiles passed the Containerlab 0.72.0 schema and each graphed all 14 links. Mermaid 11.12.2 parsed all nine tracked diagrams. |
| PASS | Offline regression | 31 automation tests, 15 SR-MPLS tests and 32 resilience tests. The automation tests mocked deployment and teardown for each profile and verified snapshot ownership, first-use validation, startup order and blocked preflight. |
| FAIL | Running kernel | Linux amd64 6.18.57 had `CONFIG_MPLS` disabled and lacked the MPLS routing and IP encapsulation options. |
| BLOCKED | Host preflight | Docker 29.9.2 was rootless. Mount/network namespace creation and raw sockets were denied. |
| PASS | Blocked-host safety | An SR-MPLS deploy stopped at preflight. The checkout had no active deployment or labeled lab containers and networks. State and health returned NOT RUN. |
| NOT RUN | Live PART 02–08 acceptance | Live generated deployments, state collection, protocol and resilience tests, and teardown require a compatible Linux host. |

## Linux sequence

Install the pinned Python requirements in a virtual environment. Verify
the host and then qualify each profile with its existing acceptance
target, collecting state and testing health before teardown.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
make validate
make generate-all
make check-generated
make validate-frr
make preflight

make deploy PROFILE=sr-mpls
make status
make collect-state
make healthcheck
make test-sr-mpls
make destroy
make status
```

Repeat with the ordered profiles and tests in the
[deployment guide](deployment.md). On both VPN profiles, retain the
PART 07 resilience evidence and verify fault recovery guard behavior.
Preserve the deployment manifest, live health evidence, test output,
and a clean final status for each profile.

## PART 09 readiness

The inventory, deterministic builds, drift exit codes, and offline
regressions provide entry points for PART 09 automated testing and
CI/CD. The Linux acceptance evidence remains open. No CI/CD workflow
was introduced in this phase.

[Acceptance plan](test-plan.md) · [Configuration generation](configuration-generation.md)
