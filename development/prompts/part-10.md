# PART 10 — Final Engineering Audit, Linux Setup Automation, Reproducibility and Release Preparation

## 1. Role

Act as a Principal Network Engineer, Service Provider Network Architect, DevOps Engineer, NetDevOps Architect, Python Software Engineer, Site Reliability Engineer, Software Quality Assurance Engineer, and Release Engineer.

## 2. Project Information

- Repository: `isp-mpls-sr-l3vpn-backbone`
- Project: MPLS/Segment Routing L3VPN Backbone Design
- Completed design phase: PART 01
- Implemented phases awaiting runtime acceptance: PART 02–09
- PART 09 reference commit: `d42b1a726e3701f7099ca9c60ecf573d15663e0b`
- PART 09 Pull Request: #9
- New development branch: `release/v1.0.0`
- Target release candidate: `v1.0.0-rc.1`
- FRRouting: 10.4.1
- Containerlab: 0.72.0
- Minimum Python: 3.10
- Verified Python series: 3.10 and 3.12
- Node.js CI series: 22
- Target platform: Linux amd64

## 3. Prerequisites and Primary Objective

Inspect the existing repository, AGENTS.md, and all source materials from the previous nine phases.

Verify that PART 09 changes have been integrated into the main branch. If integration has not occurred, report the condition and stop.

PART 10 is the final planned code development phase.

The user's primary objective is to complete all source code, configurations, automation mechanisms, testing tools, and technical documentation as thoroughly as possible before moving to the Linux computer.

Do not treat this phase as documentation-only work. Perform an actual final engineering audit and fix discovered implementation defects.

Do not defer known implementation gaps to the Linux phase. However, do not classify unexecuted systems as operational.

Do not make completed runtime acceptance a prerequisite for continued code development.

## 4. Previous Phase Scope Audit

Create a requirements traceability matrix for PART 01–09.

For every requirement, identify:

- Roadmap phase.
- Requirement ID.
- Associated source files.
- Implementation status.
- Associated static or offline test.
- Associated runtime acceptance test.
- Available validation evidence.
- Known gap or limitation.
- Final acceptance status.

Inspect the previous nine PART prompts, ROADMAP.md, docs/requirements.md, and docs/test-plan.md.

Distinguish implemented, partially implemented, optional, deferred, and unverified requirements.

Identify and safely complete missing mandatory implementation features.

Do not reclassify previously optional or compatibility-deferred features, such as BFD, TI-LFA, and actual container crash testing, as mandatory requirements.

## 5. Full Source Code Audit

Systematically inspect all tracked source files and their operational relationships.

Audit the following directories and files in particular:

- `inventory/`
- `templates/`
- `configs/`
- `scripts/`
- `scripts/automation/`
- `tests/`
- `ci/`
- `.github/workflows/`
- `topology.clab.yml`
- `Makefile`
- `requirements.txt`
- `requirements-dev.txt`
- `pytest.ini`
- `conftest.py`
- `.gitignore`
- `AGENTS.md`

Investigate the following defect classes:

- Logical errors.
- Incorrect default values.
- Missing exception handling.
- Incorrect timeout and retry behavior.
- Missing cleanup operations.
- Race conditions.
- Stale deployment state.
- Incorrect resource ownership checks.
- Incorrect profile selection.
- Incorrect parser or JSON field assumptions.
- Hard-coded values conflicting with inventory.
- Filesystem path and symlink security.
- Command injection risks.
- Incorrect exit code propagation.
- Test false positives and false negatives.
- Missing dependencies or imports.
- Inconsistent documentation.
- Invalid or outdated command examples.

Classify findings as Critical, High, Medium, Low, or Informational.

Record the file, relevant function or line, technical cause, impact, implemented remediation, and regression test for every finding.

Do not classify areas that were not actually inspected as audited.

## 6. Network Architecture and Protocol Audit

Preserve the existing fourteen-device and fourteen-data-link architecture.

Audit all five operating profiles:

- `base`
- `isis`
- `ldp`
- `ldp-vpn`
- `sr-mpls`

Verify end-to-end consistency of:

- IPv4 subnet and interface mappings.
- Management VRF and tenant VRF isolation.
- IS-IS Level 2 adjacencies and metrics.
- Primary path cost 30.
- Alternate path cost 60.
- LDP router IDs, transport addresses, and FEC filters.
- MP-BGP VPNv4 next-hop recursion.
- RD and RT policies.
- CE static routing and return paths.
- Overlapping customer IPv4 addresses.
- VPN service label allocation.
- SR Prefix-SIDs and SRGB.
- MPLS ingress, transit, and egress forwarding.
- MTU and DF packet behavior.
- Daemon startup and restart ordering.
- Zebra label manager reservations.

Preserve the following label ranges:

- SRLB: 15000–15999.
- SRGB: 16000–23999.
- SR dynamic pool: 24000–65535.
- MPLS platform label capacity: 65536.

Verify that LDP remains completely disabled in the SR-MPLS profile.

Preserve the documented experimental status of FRRouting 10.4.1 IS-IS SR-MPLS support and the open runtime risk regarding integrated VPN forwarding.

Do not classify static parser acceptance as actual packet forwarding evidence.

## 7. Runtime Orchestration and Resource Lifecycle Audit

Prioritize the following modules:

- `scripts/lab.py`
- `scripts/run_acceptance.py`
- `scripts/run_tests.py`
- `scripts/fault_injection.py`
- `scripts/traffic_probe.py`
- `scripts/convergence_metrics.py`
- `scripts/resilience_evidence.py`
- `scripts/compare_resilience.py`
- `scripts/mpls_capture.py`
- `scripts/mpls_forwarding.py`
- `scripts/test_results.py`

Inspect the following conditions in detail:

- Initial deployment.
- Partial deployment failure.
- Daemon startup failure.
- Preflight failure.
- Test timeout.
- User interruption.
- Failure during fault injection.
- Pending recovery journal.
- Cleanup failure.
- Configuration snapshot modification.
- Incorrect Docker daemon or resource ownership.
- Redeployment while an active deployment exists.
- Transition to the next profile after a failed test.
- Reuse of stale evidence as a new test result.

Cleanup and recovery operations must target only resources owned by the relevant deployment.

Do not remove unrelated Docker containers, networks, or host interfaces.

Do not use Docker system prune or broad cleanup commands affecting unrelated host resources.

## 8. Coverage and Regression Improvements

Preserve and remeasure the PART 09 baseline:

- 104 existing Pytest tests.
- Line coverage: 63.82%.
- Branch coverage: 50.99%.

Evaluate testing gaps in the following areas in particular:

- Lab lifecycle and ownership.
- Traffic probes.
- Configuration drift.
- State collection.
- Health checks.
- Acceptance runner.
- Report integrity.

Add meaningful unit, regression, and negative tests for actual testing gaps.

Create regression tests for critical defect fixes wherever practical.

Exercise live-only code paths using appropriate mocks and fixtures in offline tests.

Do not introduce meaningless tests to reach an arbitrary high coverage percentage.

Do not artificially narrow the coverage denominator.

Preserve all existing 104 tests and ensure they continue to pass.

## 9. Linux Setup Automation

Implement a centralized bootstrap and dependency setup mechanism for Linux amd64 systems.

Evaluate Ubuntu 24.04 LTS as the primary installation target. Add Debian support only if required package and version compatibility can be verified.

Detect the operating system distribution and version through `/etc/os-release`.

Fail safely on unsupported distributions or architectures.

Check the following components:

- Git.
- GNU Make.
- Bash.
- Python and venv.
- Node.js 22 and npm.
- Docker Engine.
- Containerlab 0.72.0.
- iproute2.
- util-linux and nsenter.
- procps and sysctl.
- iputils-ping.
- tcpdump.
- Required checksum and archive utilities.
- Python testing and linting dependencies.

The setup mechanism must support:

- Read-only dependency inspection of the existing system.
- Dry-run installation plan.
- User-level installation of repository dependencies.
- System dependency installation with explicit user authorization.

Default setup must not perform root-level host modifications.

Docker installation, system package installation, service activation, and kernel module loading must be separate and explicitly authorized operations.

Do not replace an existing Docker installation without controlled validation and approval.

Do not automatically add the user to the docker group. Document that Docker daemon access has root-equivalent security implications.

Do not replace the kernel, automatically reboot, disable firewalls, or modify host-wide routing settings.

## 10. Version and Artifact Verification

Use the existing `inventory/runtime.yml`, `ci/assets.json`, `ci/package-lock.json`, and Python requirements files as primary version sources.

Preserve the existing FRRouting image digest.

Verify the Containerlab 0.72.0 archive and schema against existing verified SHA-256 values.

Preserve Actionlint artifact and executable checksum validation.

Install Python development dependencies from the existing hash-locked requirements file:

`python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.txt`

Install Node.js dependencies from the existing lock file:

`npm ci --prefix ci --ignore-scripts --no-audit --no-fund`

Verify compatibility with Python 3.10 and 3.12.

Distinguish minimum Python language support from Python versions with verified hash-locked wheel compatibility.

Do not change existing pinned versions without user approval.

Report dependency and security review findings with verified sources. Provide justified recommendations for security issues requiring version changes.

## 11. Linux Kernel Qualification

Inspect the existing `scripts/preflight.sh` mechanism and address necessary gaps.

Verify checks for:

- Linux amd64.
- Local rootful Docker.
- Network namespace creation.
- Veth creation.
- VRF support.
- IPv4 forwarding.
- Raw ICMP and packet socket access.
- CONFIG_MPLS.
- CONFIG_MPLS_ROUTING.
- CONFIG_MPLS_IPTUNNEL.
- mpls_router.
- mpls_iptunnel.
- MPLS sysctl access.
- Management subnet conflict detection.
- Available RAM and disk capacity.
- Checkout and Docker data filesystem capacity.

Account for kernel features being built-in or provided as modules.

Do not treat an unavailable kernel configuration file alone as proof that a feature is missing. Use behavior-based probes where practical.

When MPLS support is unavailable, provide clear error messages, diagnostic commands, and safe distribution-specific remediation guidance.

Load kernel modules only with explicit user authorization and within an appropriate host administration context.

Do not begin deployment on a kernel without required MPLS support.

## 12. Centralized User Commands

Preserve all existing Makefile targets.

Implement the following new targets or documented equivalents:

- `make setup-check`
- `make setup-plan`
- `make setup`
- `make doctor`
- `make verify-installation`
- `make test-ci`
- `make test-parser`
- `make preflight`
- `make test-runtime-all RESILIENCE=smoke`
- `make test-runtime-all RESILIENCE=full`
- `make acceptance-report`
- `make release-check`
- `make status`
- `make recover-fault`
- `make destroy`

If system package installation is necessary, expose it through a separate command requiring explicit authorization.

Integrate Python virtual environment interpreter selection with the Makefile.

The user must not need to execute every Python script separately or manually configure individual routers.

Make setup and doctor commands reproducible and idempotent wherever practical.

## 13. Clean Checkout Reproducibility

Implement a setup and validation scenario starting from a clean Git checkout.

Verify that the project does not implicitly depend on previously installed or untracked dependencies in the development environment.

Where possible, use an isolated temporary directory or suitable container environment to test:

1. Clean repository checkout.
2. Dependency setup.
3. Virtual environment creation.
4. Locked Python dependencies.
5. Locked Node dependencies.
6. Inventory validation.
7. Configuration generation.
8. Reference configuration drift detection.
9. Static and offline testing.
10. Parser and topology validation.

Do not classify a container environment incapable of actual network deployment as full Linux runtime qualification.

Create negative tests for missing dependencies, incorrect versions, repeated installation, and download checksum failures.

## 14. Final Acceptance and Release Gate

Preserve and audit the centralized runtime acceptance runner implemented in PART 09.

Require the following evidence for complete runtime acceptance:

- Successful deployment and protocol tests for all five profiles.
- Actual MPLS forwarding.
- VPNv4 next-hop recursion.
- Tenant overlap and isolation.
- 1500-byte DF delivery.
- Absence of LDP in the SR-MPLS profile.
- Full resilience campaign.
- Twelve scenarios, two VPN profiles, and three repetitions.
- Successful fault recovery.
- Verified final resource cleanup.

Smoke testing or single-profile success is insufficient for complete acceptance.

The `make release-check` command must separately report code readiness, offline validation, and actual runtime acceptance.

Reject stale, different-revision, synthetic, incomplete, or modified evidence for release qualification.

Evidence provenance checks must account for Git revision, inventory and configuration hashes, image digest, operating profile, and test scope.

Verify acceptance report consistency and file integrity.

When runtime acceptance is incomplete, stable release readiness must remain open and the relevant gate must return a nonzero result.

## 15. Final Technical Documentation

Review all existing documentation and complete the following guides:

- Project overview.
- Network architecture.
- Physical and logical topology.
- Device and interface inventory.
- Complete IP addressing tables.
- VRF, RD, and RT assignments.
- IS-IS configuration guide.
- MPLS/LDP configuration guide.
- MP-BGP VPNv4 and L3VPN guide.
- SR-MPLS and SID allocation guide.
- Linux installation and quick-start guide.
- Configuration generation guide.
- CI/CD and automated testing guide.
- Resilience and convergence measurement guide.
- Runtime acceptance guide.
- Troubleshooting guide.
- Recovery and cleanup guide.
- Known limitations.
- Requirements traceability.
- Final source audit report.

Validate numerical documentation values against existing inventories and source files.

Distinguish expected behavior from actually observed behavior.

Validate existing diagrams and complete missing packet-flow, startup, or lifecycle diagrams where necessary.

Avoid unnecessary duplication of documentation.

## 16. Technical Interview Guide

Create an English guide containing at least 40 project-specific technical interview questions and explanatory answers.

Cover:

- Network fundamentals.
- Linux networking.
- VLAN and VRF distinctions.
- IS-IS.
- MPLS label switching.
- LDP.
- LIB and LFIB.
- MP-BGP VPNv4.
- RD and RT.
- Overlapping IPv4 addressing.
- SR-MPLS.
- SRGB, SRLB, and Prefix-SIDs.
- Label stacks and PHP.
- Network convergence.
- BFD and TI-LFA.
- Docker and Containerlab.
- Python, YAML, and Jinja2.
- Infrastructure-as-Code.
- Configuration drift.
- CI/CD.
- Automated testing.
- Troubleshooting.
- Project design decisions.
- Known technical limitations.

Base questions directly on the existing project architecture and implementation.

Do not write interview answers or CV statements claiming that the user performed runtime tests that have not occurred.

Prepare separate CV descriptions suitable for use before and after runtime acceptance.

## 17. Release Candidate Preparation

Create or update:

- `CHANGELOG.md`
- `VERSION` or equivalent version metadata.
- `docs/release-readiness.md`
- `docs/final-audit.md`
- `docs/requirements-traceability.md`
- `docs/known-limitations.md`
- `docs/linux-quickstart.md`
- `docs/troubleshooting.md`
- `docs/interview-guide.md`
- `docs/final-validation.md`
- `development/prompts/part-10.md`
- `README.md`
- `ROADMAP.md`

Create required setup, doctor, release gate, and regression test scripts using the existing repository architecture.

The target release candidate version may be documented as `v1.0.0-rc.1`.

Do not publish a stable `v1.0.0` release before runtime acceptance.

Do not create Git tags, publish GitHub Releases, or change repository visibility without user approval.

Preserve private repository visibility and do not add a license.

## 18. Final Validation

Execute all feasible checks:

- Existing static validation.
- Inventory validation.
- Deterministic generation.
- Reference configuration drift detection.
- Python syntax.
- Shell syntax.
- Ruff.
- ShellCheck.
- yamllint.
- actionlint.
- Documentation references.
- Mermaid diagrams.
- Pytest regression suite.
- New setup and release gate tests.
- Coverage measurement.
- FRRouting parser.
- Containerlab offline topology/schema validation.
- Clean checkout installation.
- Mocked lifecycle.
- Blocked-host safety.
- Git diff whitespace validation.

Verify GitHub Actions static and parser CI executions using actual run URLs and job outcomes.

Do not conceal failed checks or disable them to obtain successful results.

Preserve backward compatibility of existing workflows after introducing new tests.

## 19. Cloud Runtime Restrictions

The current cloud environment has documented rootless Docker, network namespace, raw socket, and MPLS kernel limitations.

If these limitations persist:

- Do not attempt to bypass security boundaries.
- Do not modify the host kernel.
- Do not force actual deployment.
- Complete the source audit and required remediation.
- Complete setup and validation scripts.
- Execute all feasible offline, parser, and mocked tests.
- Report runtime checks as BLOCKED or NOT RUN.
- Keep PART 02–10 runtime acceptance criteria open.
- Do not fabricate logs, PCAP files, convergence measurements, or acceptance results.

Do not defer known implementation gaps to the Linux phase.

Explicitly acknowledge that integration defects discoverable only in the actual runtime environment may still exist.

## 20. Engineering Constraints

- Preserve repository private visibility.
- Do not add a license.
- Write code, technical documentation, and commit messages in English.
- Do not change the existing network architecture without justification.
- Do not change existing pinned versions without user approval.
- Do not weaken previous acceptance criteria.
- Do not introduce unnecessary dependencies or empty placeholder files.
- Do not modify unauthorized host resources.
- Do not commit credentials or personal information.
- Do not fabricate technical evidence.
- Do not automatically merge into main.
- Do not publish a stable release or Git tag without user approval.

## 21. Final Deliverables

Provide a detailed final engineering report containing:

- PART 01–10 scope assessment.
- Inspected source files.
- Technical findings and severity classifications.
- Resolved defects.
- Remaining issues and their rationale.
- Created and modified files.
- Total Pytest test count.
- Actual measured line and branch coverage.
- Regression results for the previous 104 tests.
- Parser and topology validation.
- Actual GitHub Actions results.
- Linux setup automation.
- Kernel qualification mechanism.
- Clean checkout reproducibility results.
- Release gate behavior.
- Technical documentation scope.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Deferred runtime acceptance criteria.
- Exact command sequence for execution on Linux.
- Code delivery readiness.
- Actual runtime acceptance status.
- Stable release readiness.

Suggested commit message:

`feat: complete final engineering audit, Linux bootstrap and release candidate preparation`

Create a commit and push it to `release/v1.0.0` if supported by the execution environment.

Attempt to create a pull request. If permission is denied, provide the manual pull request link.

Stop after completing PART 10.

Do not classify the project as fully operational, production-ready, or a stable release before actual Linux acceptance is complete.