# Network automation

PART 08 generates all five operating profiles from eight validated YAML
inventories. The inventories define device and link identities, addressing,
VPN policy, Segment Routing, resilience scenarios, runtime pins, and
profile composition. The generator supplies these values to Jinja2 using
`StrictUndefined`. The layout under [scripts/automation](../scripts/automation)
keeps the package on the import path of the existing Python entry points
and allows both `make` and direct script invocation.

[Inventory schema](inventory-schema.md) ·
[Generation and drift](configuration-generation.md) ·
[Workflow diagram](../diagrams/automation-workflow.mmd)

## Deployment and immutable inputs

The existing lab lifecycle lock covers validation and deployment.
Deployment rejects tracked reference drift or unresolved recovery,
generates the selected profile in memory, checks the candidate with the
existing IS-IS, LDP, VPN, and SR validators, and runs preflight. It then
uses the pinned image to parse the selected FRR files, snapshots the
validated inputs, and prepares the runtime topology. Containerlab mounts
FRR files and startup helpers from the snapshot as read-only. Linux
network setup also reads its scripts from this snapshot. The existing
startup markers, order of MPLS namespace setup, and SR Zebra label-pool
wrappers apply to the generated configurations.

A deployment uses these separate outputs:

| Path under `runtime/<token>/` | Contents |
| --- | --- |
| `snapshot/` | Read-only profile files, hashed build manifest, and copies of all eight inventories |
| `topology.clab.yml` | Tokenized management bridge, ownership label, and absolute snapshot bind paths |
| `deployment.json` | Git SHA and dirty flag, token, profile and counts, management subnet, source and generated hashes, image digest, pinned FRR and Containerlab versions, Python version, UTC deploy time, and runtime acceptance status |

The active state anchors the deployment manifest hash. The manifest
anchors the runtime topology and the build manifest. Verification also
checks every generated file, including the frozen inventories. The
status, test, recovery, and destroy operations use the recorded
deployment and shared ownership checks. Existing deployment records
that predate snapshots remain readable and report snapshot integrity
as NOT RUN. A corrupted snapshot fails verification. Preserve the
record and restore the original snapshot files before running cleanup
against a modified runtime topology.

## State collection and health

`make collect-state` returns JSON containing expected and observed
states for each owned node. It collects container and daemon state,
mounts, IPv4 interfaces and routes, Linux VRFs, and protocol observations
for each profile and role. Depending on the profile this includes IS-IS
adjacencies, LDP sessions and bindings, VPNv4 and VRF route imports,
Zebra and Linux LFIBs, and the SR database and label ledger. It includes
available resilience campaign summaries and the pending-journal state.

`make healthcheck` checks the recorded deployment, membership of its
internal bridge, snapshot integrity, expected daemon and interface
scope, and selected protocol observations. The base profile has no
expected IS-IS or BGP sessions. SR-MPLS checks that LDP is absent from
the daemon set. Health probes are read-only. Health checks report their
own status and leave the runtime acceptance field open. Use
`make healthcheck REPORT_FORMAT=json` for structured output. With no
active deployment the collectors report NOT RUN and return nonzero.

[Deployment guide](deployment.md) · [Acceptance criteria](test-plan.md)
