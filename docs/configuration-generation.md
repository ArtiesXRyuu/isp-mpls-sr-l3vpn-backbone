# Configuration generation and drift

The renderer uses a shared FRR header, an IS-IS underlay include, separate
LDP and SR transport includes, and shared VPNv4, tenant policy and CE
static blocks. The daemon template selects each role's daemons and the
SR startup wrappers. Separate templates render the Containerlab
topology and Zebra policy. The existing Linux shell helpers remain
maintained source files and are included by hash and copied as needed.
Generated files use UTF-8 with LF and stable traversal order.

```sh
make generate                     # all five profiles
make generate PROFILE=sr-mpls    # replace only the SR-MPLS build
make generate-all
make check-generated
make check-generated PROFILE=sr-mpls REPORT_FORMAT=json
```

Builds are placed under the ignored `generated/<profile>/` hierarchy.
The output lists, route policy, daemon flags and mount paths are
deterministic. The build manifest hashes the inventory, templates, helper
sources, dependency specification, and every rendered or copied
configuration. The build manifest has no deployment UUID, absolute
checkout path, timestamp, or dirty flag. Those belong to the separate
deployment manifest.

Generation validates a staged candidate with the existing protocol
validators. It checks read-only bind sources and rejects duplicate
output paths, symlinks, and traversal. The generator stages the complete
tree before publishing it under the existing lab lock. Existing trees
are replaced using Linux directory exchange. Interruption before the
exchange leaves the old tree available. Interruption after it leaves the
new tree available. Unsupported exchanges fail with the old tree
intact. Interrupted staging can be left under an ignored checkout-local
`.build-*` directory for inspection. A subsequent generation uses fresh
staging. The generated root has an ownership
marker. A directory without this marker is rejected rather than replaced.

## Reference updates

The base topology, FRR configurations, and daemon files in the repository
are managed review snapshots. The original 33 files match the generator
byte for byte. `make check-generated` compares both the generated tree
and the tracked snapshots with a fresh render. It reports modified,
missing, and unexpected files with unified diffs. Set
`REPORT_FORMAT=json` for machine-readable results. It returns nonzero
on drift.

To update the tracked snapshots after an intentional design edit:

```sh
make sync-generated
make generate-all
make check-generated
make validate
make validate-frr
```

Synchronization uses an allowlist of the expected reference paths and
refuses to proceed with an active deployment or pending fault recovery.
Review the tracked diff and keep generated manifests, runtime evidence
and logs out of commits. Update architecture documents and diagrams
when their design inputs change. Profile builds remain separate from
the snapshot mounted by a running lab.

[Schema](inventory-schema.md) · [Automation layout](network-automation.md)
