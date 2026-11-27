# Final validation record

The candidate is `v1.0.0-rc.1` and its source starts at the merged
PART 09 revision `9edf949`. PART 02–10 live acceptance remains open.

| Status | Layer | Observed evidence |
| --- | --- | --- |
| PASS | Local static and offline | CPython 3.10.22 and 3.12.14 each passed the static suite, including Ruff, ShellCheck, yamllint, actionlint, Git whitespace, references and Mermaid. All 124 Pytest tests passed. This includes the 104 PART 09 regressions and 20 new tests. |
| PASS | Clean checkout and lock | A fresh detached clone installed the hash-locked Python packages and the Node lock, then passed code, offline and parser gates. Python 3.10 with bundled pip 23.0.1 also installed the corrected lock from a fresh environment. |
| PASS | Build | The eight inventories, five profiles and independently reproduced generation passed. The 33 tracked configuration and topology references matched byte for byte. |
| PASS | Verified runtime artifacts | Containerlab and Node archive hashes were checked against their published releases. Containerlab schema and executable hashes and Actionlint checksums remain enforced. |
| FAIL | Cloud kernel support | Linux 6.18.57 reports MPLS disabled and lacks MPLS routing and encapsulation build options. |
| BLOCKED | Cloud runtime | Docker 29.9.2 is rootless. The host denies namespace creation and both raw ICMP and packet socket access. No lab deployment was performed. |
| BLOCKED | Cloud bootstrap | The managed host is Debian 13. The production bootstrap intentionally qualifies Ubuntu 24.04 only. |
| NOT RUN | Live acceptance | The full five-profile and 72-trial suite, live SR VPN, DF and actual tear-down remain open. |

Offline branch-enabled Coverage XML measured 62.59% lines and 48.40%
branches on both interpreters. The measured scope includes the new
setup and gate code. The PART 09 baseline was 63.82% lines and
50.99% branches. Live-only branches remain in both denominators.

The static workflow verifies a fresh Ubuntu checkout and uses the
bootstrap on both Python series. The separate parser workflow checks
all 26 generated FRR files, its invalid negative control, the pinned
release and schema, and the five 14-node, 14-link graphs. Refer to the
candidate pull request's checks for the actual hosted job outcomes.
The manual runtime workflow remains separate.

[Final audit](final-audit.md) · [Traceability](requirements-traceability.md) ·
[Release gate](release-readiness.md) · [Linux quick start](linux-quickstart.md)
