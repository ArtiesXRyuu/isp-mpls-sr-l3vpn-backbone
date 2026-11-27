# Integrated Linux acceptance

The integrated runner polls protocol readiness before each profile test.
Default per-profile readiness is 120 seconds with two seconds between
samples. Override with `READINESS_TIMEOUT` and `READINESS_INTERVAL` on
`make test-runtime` or `make test-runtime-all`. Missing expected neighbors,
sessions, and routes can be pending while the deployment converges. Wrong
ownership, invalid snapshots, and structural failures stop immediately.
The profile state report records the last completed sample and attempt
count. Timeout and interruption retain the normal owned cleanup path.

Use a compatible, authorized Linux amd64 host. Follow the
[deployment prerequisites](deployment.md) for rootful local Docker,
Containerlab 0.72.0, kernel VRF and MPLS support, permissions,
namespace tools, and capture dependencies. Invoke a runtime Make
target to authorize the lab operations for that run.

```sh
make test-runtime PROFILE=base
make test-runtime PROFILE=sr-mpls
make test-runtime-all
make test-runtime-all RESILIENCE=smoke
make test-runtime-all RESILIENCE=full
make acceptance-report
```

The suite validates the inventory and references, generates all
profiles, checks drift, verifies the pinned image and parser, and runs
host preflight before any lab creation. The lab lock is held for the
live sequence. A recorded deployment or matching lab resources from
an earlier run block the campaign. The runner creates and records a
trial token before each deployment, checks health and the existing
profile acceptance, and retains evidence before attempting teardown.
It tries pending journal recovery only for deployments it created.
The final check requires no active record and no labeled lab
containers or networks.

The default is fail-fast. Set `CONTINUE_ON_FAILURE=1` for subsequent
profiles to run after a failed profile and verified cleanup. Cleanup
failure halts the sequence even when continuation is enabled.
The runner records interruptions and attempts ownership-checked
cleanup. If forced termination prevented cleanup, use `make status`
and the existing `make recover-fault` and `make destroy` commands on the
recorded deployment.

Smoke mode runs one F02 repetition on each VPN profile after profile
acceptance. Full mode preserves three repetitions and runs the F01–F10
comparison set plus the F11 partition and F12 restoration on both
profiles. It verifies the comparison summary and per-trial evidence.
Only a complete full campaign with successful teardown can record
overall runtime acceptance PASS. A single-profile or smoke campaign
can pass its requested stages while overall runtime acceptance stays
OPEN.

The Python runner exits 0 for passing requested stages, 1 for a failed
stage, 2 for blocked or incomplete requested checks, and 130 when
interrupted. Make reports nonzero for every unsuccessful execution.
The result directory under `test-results/acceptance-*/` contains the
stage summary and links to detailed evidence. Raw protocol evidence,
captures and deployment snapshots are retained locally.

[Project acceptance criteria](test-plan.md) · [Resilience methodology](convergence-methodology.md)
