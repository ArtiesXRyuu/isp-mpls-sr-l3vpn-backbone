# Independent audit remediation

The remediation branch starts at the audited `main` revision
`95589496ca46e723b3910c123ea0cf5587e39bfc`. The tree matched the
audit input before changes. The source still identifies itself as
`v1.0.0-rc.1`. The 14 devices, 14 data links, five profiles, address
plan, routing policy, label ranges, 12 scenarios, and pinned
Containerlab 0.72.0 are unchanged.

## Finding disposition

| ID | Before | After | Implementation and independent regression |
| --- | --- | --- | --- |
| AUD-01 | OPEN | FIXED — OFFLINE VERIFIED | A one-shot health check could fail during convergence. The runner polls pending adjacency, session, route, LFIB, and valid partial SR label-reservation observations using a monotonic deadline. Failed ownership, mounts, snapshot, and structural checks stop immediately. Fake-clock and lifecycle tests cover delayed IS-IS/BGP/VRF import, timeout, interruption, final evidence, and cleanup. |
| AUD-02 | OPEN | BLOCKED | The existing FRR image contains vulnerable Alpine packages. Digest-specific scans and four candidate comparisons are recorded below. The pin remains in place pending a suitable separately approved image. |
| AUD-03 | OPEN | FIXED — OFFLINE VERIFIED | The first successful sample was selected by send order. The 250 ms versus 210 ms fixture now yields 210 ms, keeping stable recovery at 250 ms. Duplicate, late, absent, interrupted, and repeated-loss cases are covered by the old and new fixtures. |
| AUD-04 | OPEN | FIXED — OFFLINE VERIFIED | The standalone parser omitted the local-daemon guard. The shared guard inspects local context metadata first and applies Docker's context precedence. Mocked tests reject TCP, SSH, and an invalid context before any Docker server command, including when host and context conflict. |
| AUD-05 | OPEN | RUNTIME VERIFICATION REQUIRED | Sealing now rechecks recorded IS-IS paths, RIB/FIB/LFIB evidence, transport and service labels, PHP, packet delivery, DF, and cross-tenant ingress and isolation. It replays the original monotonic probe streams for all 72 trial identities and compares loss and recovery to the recorded and comparison metrics. Controls reject malformed captures, missing ingress, wrong labels and delivery, false metrics, and missing scope, including rejection before receipt creation. A qualified host must produce and seal the complete real campaign. |
| AUD-06 | OPEN | FIXED — OFFLINE VERIFIED | Publication used two renames with a gap. One Linux directory exchange preserves a complete current tree on the tested filesystem before and after abrupt process exit. Concurrency and rerun controls passed, and unexpected staging was preserved. Unsupported exchanges fail with the previous tree intact. Power-loss durability and other filesystems were not qualified. |
| AUD-07 | OPEN | FIXED — OFFLINE VERIFIED | The most recent report could be smoke. The release gate selects the newest full attempt by campaign start, ignoring smoke. A failed, mismatched, or invalid newest full attempt closes the gate. An ambiguous or corrupt report also closes it. Fixtures cover copying an older report, wrong revision or image, missing scenario, invalid HMAC, and no eligible full attempt. |

The original seven reproducers were repeated or replaced with
equivalent controls, including the interrupted publication child
process and the delayed-readiness profile fixture. These were
offline fixtures and do not constitute runtime acceptance evidence.

## FRRouting image assessment

The amd64 manifests below were resolved from the official Quay
image indexes. Trivy 0.70.0 was verified against its release archive
checksum. The vulnerability database was downloaded from
`ghcr.io/aquasecurity/trivy-db:2`, schema 2, updated
`2026-11-27T01:08:23.411024963Z`. All scans used that database and
the locally pulled exact manifest through `--image-src docker`.
Trivy detected Alpine OS packages and no language-specific package
files. Counts are package/advisory rows, including occurrences in
multiple binaries from a single package source. End-of-support
advisory coverage for Alpine 3.20 limits count comparisons across
branches. Alpine 3.20 regular support ended on 1 April 2026.
Alpine 3.22 main support runs through 1 May 2027. Trivy provided
a fixed package version for every reported row. No row in these scans
lacked a fixed version. A reported fix still needs confirmation in
the signed package repository before it can be pinned in a rebuild.
Reachability of each finding and FRR application-level
advisory coverage were not established by the scan.
[Trivy release](https://github.com/aquasecurity/trivy/releases/tag/v0.70.0) ·
[Alpine release support](https://www.alpinelinux.org/releases/)

| FRR / Alpine | Linux amd64 manifest SHA-256 | Critical / High / Medium / Low | Distinct IDs | SBOM components | Config parser |
| --- | --- | --- | ---: | ---: | --- |
| 10.4.1 / 3.20.7, current | `f1dd8182ca8ebd76421378702b95d1553fd7285d63db170640eefeb6f989c9dd` | 2 / 23 / 19 / 21 | 37 | 69 | 26/26, invalid control rejected |
| 10.4.4 / 3.22.4 | `ee2f7f462b23437a526fc1966da6e749d32afc3902e6f7abe664ca563c6a6068` | 0 / 78 / 104 / 51 | 99 | 71 | 26/26, invalid control rejected |
| 10.4.5 / 3.22.5 | `9ea3e98a2d8db743184a1c7c2cba6b4ae17c5a6e72f872f0bb37c2be48575cb5` | 0 / 46 / 62 / 26 | 54 | 71 | 26/26, invalid control rejected |
| 10.5.4 / 3.22.4 | `b3dff1f8eaf9770e99a07c2a0c667d60b020ad1c45b4fd39e1124e54a8faa941` | 0 / 78 / 104 / 51 | 99 | 71 | 26/26, invalid control rejected |
| 10.6.0 / 3.22.3 | `404beead8ae916ee2025338df091f61583e9f36bcdb4531ab1467ee1baad69d2` | 2 / 91 / 112 / 51 | 111 | 71 | 26/26, invalid control rejected |

The current image has OpenSSL libraries `3.3.4-r0`, BusyBox
`1.36.1-r29`, and zlib `1.3.1-r1`. The Alpine package metadata
documents fixes after those versions. The official 10.4.5 candidate
ships OpenSSL `3.5.7-r0`, BusyBox `1.37.0-r20`, and zlib
`1.3.2-r0`. It removes the observed critical rows and the
original OpenSSL CVE-2025-15467 finding, and retains the 10.4
release line. Its supported Alpine line and parser results make it
the best tested starting point for a patched image. The 46 remaining
high-severity rows require triage and remediation before recommending
it as the qualification pin.
[FRR 10.4.5 release](https://github.com/FRRouting/frr/releases/tag/frr-10.4.5) ·
[Alpine OpenSSL security fixes](https://github.com/alpinelinux/aports/blob/3.20-stable/main/openssl/APKBUILD#L24) ·
[Alpine BusyBox security fixes](https://github.com/alpinelinux/aports/blob/3.20-stable/main/busybox/APKBUILD#L109) ·
[Alpine zlib security fixes](https://github.com/alpinelinux/aports/blob/3.20-stable/main/zlib/APKBUILD#L13)

The 10.4.1 and 10.4.5 images have the same `tini` entry point and
`docker-start` command path. Inspection confirmed the Zebra, IS-IS,
LDP, BGP and watchfrr binaries and vtysh at the expected paths on
both images. Parser and binary checks establish offline compatibility
for the configurations and wrapper entry points.

The published 10.4.1 tag still resolves to the same amd64 manifest.
Keeping that FRR source would require a reproducible rebuild with
a supported base, pinned source and package inputs, and a new scan.
A disposable patched-base trial on the 10.4 line stopped when its
Alpine repositories were inaccessible. The trial produced no
replacement image. The cloud host could exercise the 26 integrated
configurations, including IS-IS SR, LDP, VPNv4 and label-manager
syntax, but could not verify startup wrappers, FRR runtime JSON
compatibility, kernel labels, or forwarding on a candidate image.
No replacement was approved or selected. Submit any later image
change for explicit approval as a separate PR using its exact
manifest, scan and compatibility results.

The full package inventories, CycloneDX documents and raw scan JSON
were generated in the workspace and kept untracked. CycloneDX SHA-256
values identify the observed SBOM files.

| FRR | SBOM SHA-256 |
| --- | --- |
| 10.4.1 | `7a1851be3ac9e1c5f5137a5fc6320dc3269a4e34e54c8876289c1493063a9bab` |
| 10.4.4 | `fe165a71f1bdf5da77ed8f3c81a06093a9c5efe1bd66b04a2270350f` |
| 10.4.5 | `4e22330c6f2bd715ba405fb0d1aa8c0de5113051aafbd2c857aebfeba2901ea5` |
| 10.5.4 | `42f50aab59d39db808345fbfa4ed2a88b039944caf3273a2ccf732a5f3f5a214` |
| 10.6.0 | `31370abe8a4ffd706d3f8668c295a3a1c36fdb6e77feab6eedfa01ba77e0d046` |

Reproduce the package list, SBOM and advisory comparison on a host
with access to the pinned image and a recorded Trivy database.

```sh
image=quay.io/frrouting/frr:10.4.1@sha256:f1dd8182ca8ebd76421378702b95d1553fd7285d63db170640eefeb6f989c9dd
docker pull --platform linux/amd64 "$image"
docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --entrypoint /bin/sh "$image" \
  -c 'cat /etc/os-release; apk info -v'
trivy image --image-src docker --scanners license --format cyclonedx "$image"
trivy image --image-src docker --skip-db-update --scanners vuln --format json "$image"
```

## Commit checkpoints

| Finding | Source commit |
| --- | --- |
| AUD-01 | `67be706`, `55d821a` |
| AUD-03 | `294ba03` |
| AUD-04 | `7947ffb` |
| AUD-05 | `33b0379` |
| AUD-06 | `af0a14f` |
| AUD-07 | `d81fcf1` |

The baseline checkout, image artifacts, and test logs were preserved.
No image replacement is part of these source commits.

## Regression and qualification

Local validation results appear below. The hosted jobs are linked from
the remediation pull request so they can record the exact revision
without editing the checked commit.

- Python 3.10.22 and 3.12.14 ran the static, generation, drift, Mermaid
  and Pytest suites through `make test-ci`. Both passed **161 collected
  cases**, retaining all 124 baseline case IDs and adding 37. Measured
  coverage on both was **64.15% by line** and **49.93% by branch**
  (baseline 62.62% and 48.47%). Pytest also reported 23 successful
  unittest subtests. Coverage scope still includes the production
  paths exercised only on a qualified host.
- `make test-parser` checked the unchanged pinned FRR image, all
  26 configurations and their negative control, and five Containerlab
  topology schemas and graphs.
- Both Python environments passed `pip check`. All 38 wheel hashes
  matched PyPI release metadata and the Node 22 engine-strict lock
  install passed. The Python and npm advisory rechecks found zero
  advisories in their scoped locks. The container findings remain
  separate.

Formal Ubuntu runtime qualification remains blocked on the image
decision and real-host evidence. The managed cloud uses rootless
Docker and lacks the required network-namespace, raw-socket, and
MPLS capabilities. No live protocol, forwarding, failover, and
teardown acceptance was performed. Run the qualified five-profile
campaign and the complete 72-trial comparison on the approved image,
then verify the receipt against that exact revision. Stable release
readiness remains open.
