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
| `Makefile`, `requirements*.txt`, `pytest.ini`, `conftest.py`, `tests/`, `ci/`, `.github/workflows/`, `.gitignore`, `AGENTS.md` | Reproducibility, explicit offline discovery, locked dependencies, minimum privilege, trigger and artifact scope, and ignored local evidence. |
| `development/prompts/`, `docs/`, `diagrams/`, `README.md`, `ROADMAP.md` | Compared the previous scopes with requirements, acceptance checks, the working commands, and static and runtime evidence boundaries. |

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

The npm advisory feed reported 11 affected entries in the pinned
Node tool tree, including inherited entries. Eight were high severity,
two moderate and one low. Direct advisory evidence included Mermaid
parser/render issues, lodash-es issues inherited through the Mermaid
dependency graph, AJV's optional `$data` case, and KaTeX trust behavior.
The project parses checked-in diagrams within a timed job and does not
execute npm dependency install scripts. This limits exposure to these
tools but does not resolve their advisories. Approve a refresh of
Mermaid, AJV and affected transitive locks, then rerun parser, schema
and diagram validation. [Mermaid](https://github.com/advisories/GHSA-ghcm-xqfw-q4vr) ·
[Mermaid parsing availability](https://github.com/advisories/GHSA-6m6c-36f7-fhxh) ·
[lodash-es](https://github.com/advisories/GHSA-r5fr-rjxr-66jc) ·
[AJV](https://github.com/advisories/GHSA-2g4f-4pwh-qvx6) ·
[KaTeX](https://github.com/advisories/GHSA-238p-pmpm-9mq7)

PyPI version metadata reported advisories for pytest 8.4.2 and
Pygments 2.19.2. Published fixed versions were pytest 9.0.3 and
Pygments 2.20.0. PyPI reports that pytest 9.0.3 supports Python 3.10 or later.
Run the 3.10/3.12 matrix and regenerate wheel hashes after approval,
since language compatibility alone does not prove suite compatibility.
Preserve the pinned FRR image until a separately qualified,
approved update. Registry pin verification is not a complete
vulnerability scan of OS packages or the image. [pytest advisory](https://osv.dev/vulnerability/GHSA-6w46-j5rx-g56g) ·
[Pygments advisory](https://osv.dev/vulnerability/GHSA-5239-wwwm-4pmq)
