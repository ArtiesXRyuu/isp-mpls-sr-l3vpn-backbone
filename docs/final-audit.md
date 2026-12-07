# Final engineering audit

The audit used the PART 09 merge as its baseline and traced the
generation, deployment, qualification and recovery chain. It used
three evidence levels: direct review of the lifecycle and gate paths,
structural validation of the complete tracked configuration graph,
and observed offline/parser execution. Live protocol and forwarding
behavior was outside the host capability.

## Scope and method

| Inspected scope | What was checked |
| --- | --- |
| `inventory/*`, `templates/*`, `configs/*`, `topology.clab.yml` | Eight inventories, ten templates, 33 tracked references, and all generated profiles. Cross-checked 14 devices, 14 data links, 28 unique endpoints, addressing, tables, daemon scope, P1/P2 primary and P3/P4 alternate paths, and 1600/1500 MTU assumptions. |
| `scripts/automation/*`, `scripts/validate_*.py`, `scripts/network_automation.py` | Unique YAML keys, SR/LDP profile separation, generated output and bind paths, archive and image pins, hashes, missing and unexpected files, and static/config parser controls. |
| `scripts/lab.py`, `scripts/fault_injection.py`, `scripts/run_acceptance.py`, `scripts/compare_resilience.py` | Lock scope, ownership, journal recovery, immutable deployment snapshots, child timeouts, ordered teardown, error exit propagation, and campaign evidence paths. |
| `scripts/test_isis.py`, `scripts/test_ldp.py`, `scripts/test_l3vpn.py`, `scripts/test_sr_mpls.py`, `scripts/test_resilience.py` | Source-bound probes, IS-IS metrics and path checks, LIB/LFIB and PHP, VPNv4 PE next-hop recursion, exact tenant directions and return routes, DF and ingress-negative checks, and absence of LDP in SR. |
| `scripts/traffic_probe.py`, `scripts/mpls_capture.py`, `scripts/mpls_forwarding.py`, `scripts/resilience_evidence.py`, `scripts/convergence_metrics.py`, `scripts/resilience_reports.py`, `scripts/run_tests.py`, `scripts/test_results.py` | Reviewed correlation keys and capture bounds, measured versus missing values, blocked status, stage isolation, evidence lifetime, and reporting contracts. Existing regression tests cover representative clock, sequence, trace and cleanup errors. |
| `Makefile`, `requirements*.txt`, `pytest.ini`, `conftest.py`, `tests/`, `ci/`, `.github/workflows/`, `.gitignore`, `AGENTS.md` (historical file) | Reproducibility, explicit offline discovery, locked dependencies, minimum privilege, trigger and artifact scope, and ignored local evidence. |
| `development/prompts/` (historical files), `docs/`, `diagrams/`, `README.md`, `ROADMAP.md` | Compared the previous scopes with requirements, acceptance checks, the working commands, and static and runtime evidence boundaries. |

All current provider sites and VRF tables remain under the existing
AS 65000 architecture. The primary metric is 30 and the alternate is
60. SRLB 15000–15999, SRGB 16000–23999, service pool 24000–65535,
and platform capacity 65536 match inventory and configuration. The
26-config parser result only confirms CLI syntax acceptance. Forwarding,
1500-byte DF, restart ordering on actual Linux, and integrated SR VPN
remain open.

## Findings

| Severity | Location | Cause and impact | Remediation and regression |
| --- | --- | --- | --- |
| High | `test_isis.primary_link_fault`, `fault_injection.checked_deployment` | Older IS-IS and MPLS tests changed an interface without a durable recovery journal. An interrupted test could leave a fault or reset an interface's original admin state. | Use the existing journal and ownership identity through the legacy tests, and recover journals in all lab profiles. Regression exercises restoration when fault mutation itself fails. |
| High | `test_l3vpn.test_l3vpn`, `test_l3vpn.check_service_data` | LDP VPN could count a blocked probe before it reached the ingress PE. | Both VPN profiles use temporary journalled routes and require source-to-ingress capture correlation. Regression rejects otherwise clean target captures without ingress correlation. |
| High | `run_acceptance.run_acceptance`, `compare_resilience.compare` | Prior success summaries lacked a release-bound receipt. A stale, altered, or partial report could be mistaken for evidence of the candidate. | Bind verified report stages, seven immutable profile/test deployments, 72 trials, image, revision, and source hashes to a signed local receipt. Test a wrong image/revision, stale scope, cleanup and tampering controls. |
| High | `preflight.sh`, `lab.local_docker`, `lab.check_docker_host` | Engine probing could contact a remote Docker endpoint before the Unix socket guard. Docker's data filesystem and raw ICMP were not qualified. | Check the Unix endpoint first, bound server inspection, probe both raw socket types, and verify checkout and Docker data capacity separately. The managed-cloud preflight was observed to stop safely. |
| Medium | `lab.locked`, `lab.run`, `lab.clab` | A symlink lock and unbounded lifecycle subprocesses could defeat safety or delay cleanup. | Open with no-follow and ordinary-file checks, use bounded Docker and Containerlab operations, and test that the lock cannot follow a foreign path. |
| Medium | `preflight.sh`, `host_setup.administrator` | Module-creating netlink requests could start with an insufficiently qualified kernel. | Verify loaded or built-in veth, VRF, and MPLS features before running disposable behavior tests. Authorization tests cover the separate explicit module command. |
| Medium | `host_setup.install_user`, `validate_ci_assets.fetch_clab` | Reproducibility depended on preinstalled tools. | Verify upstream hashes, validate locked environment versions, and make bootstrap a fresh-checkout CI step. Offline tests cover absent or wrong tool versions, repeated use, and checksum rejection. |
| Medium | `requirements-dev.txt`, `host_setup.wheel_pins` | The first fresh Ubuntu Python 3.10 job used bundled pip 23.0.1. It treated pytest-cov’s implicit coverage TOML extra as a separate unpinned requirement. | Pin the extra explicitly at the same version and hashes. Added a lock regression and verified a new Python 3.10 venv with pip 23.0.1. |
| Informational | `configs/sr-mpls/`, `resilience_evidence.py` | BFD/TI-LFA and actual core-container crash testing were optional or deferred. | Preserved their original scope and documented the runtime evidence still required. |

## Dependency review

On 2026-11-27, the post-PART 10 review compared the locks from the
PART 10 merge (`a592b51`) with the remediation locks. PyPI version JSON
was queried for every pinned Python package, including pins conditional
on Python 3.10. CVE aliases were counted once. The npm public registry
audit used Node 22.23.5 and npm 10.9.9.

| Source and measure | Before | After |
| --- | --- | --- |
| PyPI, non-withdrawn CVEs across 17 pins | 2 | 0 |
| npm audit, affected package entries including inherited findings | 11 (8 high, 2 moderate, 1 low) | 0 |
| npm audit, distinct upstream advisory IDs | 13 | 0 |

| Dependency and role | Affected lock | Remediation and advisory references |
| --- | --- | --- |
| pytest, direct development tool | 8.4.2 | 9.0.3, the published fix for unsafe temporary directory handling. Its declared Python minimum is 3.10. [Advisory](https://github.com/advisories/GHSA-6w46-j5rx-g56g) · [PyPI](https://pypi.org/project/pytest/9.0.3/) |
| Pygments, transitive through pytest | 2.19.2 | 2.20.0 fixes the affected GUID lexer expression. [Advisory](https://github.com/advisories/GHSA-5239-wwwm-4pmq) · [PyPI](https://pypi.org/project/Pygments/2.20.0/) |
| AJV, direct CI tool | 8.17.1 | 8.18.0 fixes the optional `$data` validation issue. The direct `ajv-formats` 3.0.1 entry inherited the AJV finding and its own pin remains valid. [Advisory](https://github.com/advisories/GHSA-2g4f-4pwh-qvx6) |
| Mermaid, direct CI tool | 11.12.2 | 12.2.0 resolves published Mermaid issues and allows patched KaTeX within its declared range. [State diagrams](https://github.com/advisories/GHSA-ghcm-xqfw-q4vr) · [Diagram CSS](https://github.com/advisories/GHSA-xcj9-5m2h-648r) · [Gantt](https://github.com/advisories/GHSA-6m6c-36f7-fhxh) · [Configuration CSS](https://github.com/advisories/GHSA-87f9-hvmw-gh4p) · [Configuration APIs](https://github.com/advisories/GHSA-c4c3-pg64-4m4v) · [Sibling elements](https://github.com/advisories/GHSA-6x64-9x62-f2gx) · [Architecture diagrams](https://github.com/advisories/GHSA-3rrr-jr9j-h3q3) · [XY charts](https://github.com/advisories/GHSA-2v8p-3f2j-5mp7) · [Radar diagrams](https://github.com/advisories/GHSA-rhh3-jpg6-66xh) |
| KaTeX, transitive through Mermaid | 0.16.47 | 0.18.10, above the first patched version 0.18.2. [Advisory](https://github.com/advisories/GHSA-238p-pmpm-9mq7) |
| lodash-es, transitive in Mermaid's parser graph | Three nested copies of 4.17.21 | The new parser graph removes those copies. The remaining copy is 4.18.1. The earlier `@mermaid-js/parser`, Langium, Chevrotain, Chevrotain Allstar, and Chevrotain's CST and GAST packages inherited the original findings. [Template imports](https://github.com/advisories/GHSA-r5fr-rjxr-66jc) · [Prototype pollution](https://github.com/advisories/GHSA-xxjr-mmjv-4gpg) |

Mermaid 11.16.1 removed the direct Mermaid findings in a trial lock.
That lock still reported the KaTeX finding and the inherited Mermaid
entry. Mermaid 12.2.0 is the first stable release whose dependency
range admits KaTeX 0.18.2, avoiding an out-of-range override. Its
Node 22.12 minimum is now enforced within the existing Node 22 series.
The verified Node archive pin already satisfies it.
[Mermaid 12.2.0 registry manifest](https://registry.npmjs.org/mermaid/12.2.0)

All 38 SHA-256 hashes in the updated Python lock matched published
non-yanked wheel metadata. Fresh Python 3.10 and 3.12 environments both
passed hash-required, binary-only installation and `pip check`.
The regenerated npm lock passed `npm ci --engine-strict` with package
install scripts disabled. Both interpreters passed all 124 collected
Pytest cases, with an exact match to the PART 10 test case list.
Pytest 9's JUnit suite total includes 23 successful unittest subtests,
so the suite attribute reads 147 and the XML contains 124 test case
elements. Static checks, deterministic generation and drift checks,
all 10 Mermaid diagrams, the pinned FRR parser, and all five offline
topology schemas passed.

The two feeds reported no unresolved advisories for these locks at scan
time. This review covers the pinned development packages. Host OS
packages, interpreter distributions, other standalone tools and the
FRRouting image require their own scans. The live acceptance gate
remains open.

Repeat the npm scan with
`npm --prefix ci audit --registry=https://registry.npmjs.org --json`.
For Python, compare the `vulnerabilities` field at
`https://pypi.org/pypi/{package}/{version}/json` for every version in
`requirements-dev.txt`.
