# PART 09 — Automated Testing, Quality Assurance and CI/CD Infrastructure

## 1. Role

Act as a senior DevOps Engineer, NetDevOps Engineer, Software Test Automation Engineer, Site Reliability Engineer, CI/CD Architect, Python Engineer, and IP/MPLS Network Engineer.

## 2. Project Information

- Repository: `isp-mpls-sr-l3vpn-backbone`
- Completed design phase: PART 01
- Implemented phases awaiting runtime acceptance: PART 02–08
- PART 08 reference commit: `0e98549c452c4144fbb15d80eaa836051170610a`
- PART 08 Pull Request: #8
- New development branch: `feature/testing-ci`
- FRRouting: 10.4.1
- Containerlab: 0.72.0
- Minimum Python version: 3.10
- Reference Python version: 3.12.14

## 3. Prerequisites and Development Strategy

Inspect the existing repository, AGENTS.md, and all relevant implementations from previous phases.

Verify that PART 08 changes have been integrated into the main branch. If integration has not occurred, report the condition and stop.

The user's objective is to complete all application code, automation mechanisms, and testing infrastructure as thoroughly as possible before moving to the Linux environment.

Deferred runtime validation must not block code development.

Do not remove PART 02–08 runtime acceptance criteria or mark them as passed.

Inspect the following components in particular:

- `scripts/automation/`
- `scripts/network_automation.py`
- `scripts/test_automation_offline.py`
- `scripts/test_sr_mpls_offline.py`
- `scripts/test_resilience_offline.py`
- `scripts/validate_topology.py`
- `scripts/validate_isis.py`
- `scripts/validate_ldp.py`
- `scripts/validate_l3vpn.py`
- `scripts/validate_sr_mpls.py`
- `scripts/test_isis.py`
- `scripts/test_ldp.py`
- `scripts/test_l3vpn.py`
- `scripts/test_sr_mpls.py`
- `scripts/test_resilience.py`
- `scripts/compare_resilience.py`
- `scripts/fault_injection.py`
- `scripts/lab.py`
- `scripts/preflight.sh`
- `inventory/`
- `templates/`
- `requirements.txt`
- `Makefile`
- `docs/test-plan.md`
- `docs/automation-validation.md`
- `docs/deployment.md`
- `ROADMAP.md`

Account for the fact that existing automation modules are located under `scripts/automation/`. Do not introduce an unnecessary second automation package.

## 4. Objective

Integrate all existing testing and validation tools into a centralized, reproducible, and secure automated testing framework.

Implement a GitHub Actions Continuous Integration pipeline.

Clearly classify static, offline, parser, integration, end-to-end, isolation, and resilience tests.

Enable execution of all project acceptance tests through one centralized command on a compatible Linux environment.

Implement PART 09 only.

## 5. Preserve the Existing Technical Architecture

Preserve the following existing components:

- 14 devices and 14 data links.
- 28 unique interface endpoints.
- 8 YAML inventories.
- 10 Jinja2 templates.
- 33 managed reference files.
- 26 FRRouting configuration files.
- 12 resilience scenarios.
- 5 operating profiles.
- Existing IP addressing, VRF, RD, RT, Prefix-SID, and label allocation plans.
- Existing deployment snapshot, ownership, and recovery journal mechanisms.
- Pinned FRRouting image digest.
- Existing disabled state of BFD and TI-LFA.

Operating profiles:

- base
- isis
- ldp
- ldp-vpn
- sr-mpls

## 6. Existing Test Integration

Preserve the existing offline tests reported at the end of PART 08:

- 31 automation tests.
- 15 SR-MPLS offline tests.
- 32 resilience offline tests.

Enable execution of all 78 existing tests through Pytest.

Do not unnecessarily rewrite existing unittest classes.

Do not change previous acceptance criteria or artificially increase the test count.

Prevent Pytest discovery from accidentally executing actual runtime scripts as offline tests.

Explicitly select offline test files or establish a safe test collection structure.

## 7. Test Organization

Implement Pytest configuration and a marker system.

Support the following categories or documented equivalents:

- unit
- static
- offline
- regression
- parser
- integration
- runtime
- isolation
- resilience
- security

Runtime, integration, and fault injection tests must not execute automatically unless explicitly requested.

Unit and offline tests must not require a Docker daemon, root privileges, or an active deployment.

Use strict Pytest marker validation.

Keep test fixtures separate from actual runtime evidence.

Create temporary test files within isolated temporary directories.

## 8. Centralized Test Runner

Implement centralized test orchestration by reusing the existing Makefile and scripts.

Support the following modes:

- Static validation.
- Unit and offline regression.
- Parser validation.
- All offline checks.
- Single-profile runtime acceptance.
- All-profile runtime acceptance.
- Resilience smoke testing.
- Full resilience comparison.
- Final acceptance report.

Record the following information for each test stage:

- Test or stage ID.
- Associated roadmap phase.
- Executed command.
- Start and end timestamps.
- Elapsed time.
- Exit code.
- PASS, FAIL, BLOCKED, or NOT RUN status.
- Failure reason.
- Associated evidence path.

Do not classify unexecuted tests as successful.

Ensure test orchestration results are consistent with process exit codes.

Even when offline tests pass, keep overall runtime acceptance open until actual runtime criteria have been satisfied.

## 9. Static Analysis

Integrate the following quality checks:

- Python syntax compilation.
- Ruff linting.
- Shell syntax checks.
- ShellCheck.
- YAML syntax and schema validation.
- yamllint.
- Jinja2 template validation.
- Git diff whitespace checks.
- Markdown local reference validation.
- Mermaid diagram validation.
- GitHub Actions workflow validation using actionlint.

Do not apply automated formatting that changes the meaning of existing network configurations.

Make only necessary and justifiable static analysis corrections.

Do not conceal actual defects through broad lint exclusions.

Keep necessary exceptions narrow and documented.

## 10. Code Coverage

Integrate pytest-cov or an equivalent coverage tool.

Generate:

- Terminal coverage summary.
- Coverage XML.
- Coverage HTML.
- Branch coverage where applicable.

Evaluate the following modules in particular:

- Inventory validation.
- Configuration generation.
- Profile handling.
- Manifest and hashing.
- Configuration drift detection.
- Deployment ownership.
- Fault injection and recovery.
- Traffic probe parsing.
- Convergence metrics.
- Report generation.

Distinguish offline test coverage from actual runtime coverage.

Do not estimate coverage percentages that have not been measured.

Establish an actual coverage baseline before defining meaningful and practical regression thresholds.

Do not artificially improve coverage percentages by excluding critical code paths.

## 11. New Regression and Negative Tests

Analyze existing test gaps and add necessary new tests.

Cover the following conditions in particular:

- Incorrect profile selection.
- Missing deployment manifest.
- Modified configuration snapshot.
- Incorrect image digest.
- Duplicate or invalid inventory values.
- Unexpected generated file.
- Configuration drift.
- Path traversal.
- Symlink-based file access.
- Failed atomic generation.
- Incorrect Docker resource ownership.
- Pending recovery journal.
- Partial deployment failure.
- Cleanup failure.
- Incorrect daemon startup order.
- Incorrect RD or RT.
- Incorrect MPLS label stack.
- Missing forwarding label.
- Tenant isolation false-positive.
- Incorrect ICMP correlation.
- Timeout.
- Process interruption.
- Missing evidence.
- Incorrect test exit code.
- BLOCKED status incorrectly classified as PASS.
- Synthetic evidence confused with actual runtime evidence.

Test network administration operations through safe mocks and fixtures in offline tests.

## 12. FRRouting Parser and Containerlab Validation

Validate all generator-produced FRR configurations using the pinned FRRouting 10.4.1 image.

Include all existing 26 configuration files in parser validation.

Preserve the negative control demonstrating that invalid configurations are rejected.

Perform offline topology and schema validation for all five profiles using Containerlab 0.72.0.

Verify fourteen devices and fourteen data links per profile.

Do not classify parser or offline topology checks as actual network deployment tests.

Verify required artifact and image sources against official upstream releases.

## 13. GitHub Actions — Static CI

Create `.github/workflows/static-validation.yml` or an equivalent workflow.

Support the following triggers:

- Pull request.
- Push to main.
- Manual workflow dispatch.

The pipeline must include:

1. Repository checkout.
2. Compatible Python environment setup.
3. Pinned dependency installation.
4. Inventory validation.
5. Static analysis.
6. Unit and offline regression tests.
7. All-profile configuration generation.
8. Deterministic build verification.
9. Configuration drift detection.
10. Documentation and diagram validation.
11. Test report generation.
12. Test artifact upload.

Use minimum required permissions for offline validation.

Do not require actual MPLS deployment on GitHub-hosted runners.

Design a compatible Python test matrix. Cover the minimum supported Python 3.10 and reference Python 3.12 series wherever practical.

## 14. GitHub Actions — Parser CI

Create a separate workflow or independent CI job for pinned FRRouting image and Containerlab offline validation.

Support:

- Pinned image digest verification.
- Official Containerlab release artifact and checksum verification.
- Generated configuration parser validation.
- Five-profile topology validation.
- Parser negative control.
- Parser evidence artifacts.

Do not report image or dependency download failures as successful parser checks.

If CI runner capabilities are insufficient, explicitly record the BLOCKED status and reason.

Do not present an unexecuted required parser gate as successful and complete validation.

## 15. GitHub Actions Security

Implement workflows in accordance with official GitHub Actions security guidance.

- Use `contents: read` as the default token permission.
- Define only permissions that are genuinely required.
- Pin third-party and GitHub Actions dependencies to verified full-length commit SHAs.
- Do not invent action SHA values.
- Do not execute untrusted PR code through `pull_request_target`.
- Do not directly interpolate untrusted workflow inputs into shell commands.
- Disable checkout credential persistence when unnecessary.
- Define job timeouts.
- Implement appropriate concurrency control.
- Do not log secrets or credentials.
- Limit test artifact retention periods.
- Do not change repository visibility or branch protection without user approval.
- Do not introduce automatic PR approval or merging.

Validate workflow syntax using actionlint or an equivalent tool.

## 16. Runtime Integration Workflow

Create a separate runtime integration workflow for actual network testing.

Do not automatically execute the runtime workflow on PR events.

Use only explicitly authorized manual execution on a compatible Linux runner.

If a self-hosted runner is used:

- Prefer a dedicated, disposable Linux VM.
- Verify rootful Docker and required MPLS and VRF kernel support.
- Do not automatically register the user's personal computer as a runner.
- Do not execute untrusted branches or PR code.
- Permit execution only against a verified main revision.
- Minimize workflow permissions.
- Enforce preflight and deployment ownership guards.
- Implement safe cleanup after failures or interruptions.

Do not register runners or modify GitHub repository administration settings without user approval.

If no self-hosted runner is available, document the workflow as implemented but not operationally enabled.

Ensure the local Linux test runner works without self-hosted runner registration.

## 17. Integrated Linux Acceptance Runner

Implement a centralized command that qualifies all profiles sequentially on Linux.

Suggested command:

`make test-runtime-all`

Execution sequence:

1. Inventory and static validation.
2. Configuration generation.
3. Drift detection.
4. FRRouting parser validation.
5. Host preflight.
6. Empty deployment state check.
7. Base deployment, health, acceptance, and cleanup.
8. IS-IS deployment, health, acceptance, and cleanup.
9. LDP deployment, health, acceptance, and cleanup.
10. LDP-VPN deployment, health, acceptance, and cleanup.
11. SR-MPLS deployment, health, acceptance, and cleanup.
12. Final evidence collection.
13. Final resource cleanup verification.
14. Acceptance report generation.

Use existing test commands for each profile.

If a profile fails, collect evidence and perform safe cleanup.

Control whether subsequent profiles execute using an explicit fail-fast or continue-on-failure option.

Stop subsequent deployments if safe cleanup fails.

Do not automatically claim ownership of or remove a pre-existing active deployment.

## 18. Resilience Test Integration

Preserve the existing twelve failure scenarios and the `compare_resilience.py` mechanism.

Support two execution modes:

- Smoke mode: Limited representative F02 failover testing on both VPN profiles.
- Full mode: Execute the existing comparison scenarios on both VPN profiles.

Preserve the existing default of three repetitions for full comparison.

Do not present a successful smoke test as completion of all PART 07 resilience acceptance criteria.

Include resilience results in centralized acceptance reports.

Preserve recovery journal, fault restoration, and cleanup criteria.

Do not fabricate unmeasured convergence or packet-loss results.

## 19. Test Reports and Evidence

Support the following reporting formats:

- JUnit XML.
- JSON.
- Markdown.
- Coverage XML.
- Coverage HTML.
- CSV where applicable.

Record the following metadata:

- Git commit SHA.
- Test suite version.
- Python version.
- FRRouting version and image digest.
- Containerlab version.
- Operating system and kernel.
- Operating profile.
- Test category.
- Result status.
- Test duration.
- Evidence location.
- Cleanup result.

Classify actual runtime evidence, offline fixtures, and CI artifacts separately.

Explicitly represent BLOCKED and NOT RUN statuses.

If mapped to skipped tests in JUnit, preserve their actual reasons in JSON and Markdown reports.

Do not replace missing measurements with zero values.

Do not upload credentials, unnecessary personal host information, or sensitive environment variables as artifacts.

Do not automatically commit raw PCAP or log files.

## 20. Test Dependencies

Preserve existing runtime dependencies:

- PyYAML 6.0.3.
- Jinja2 3.1.6.
- MarkupSafe 3.0.3.

Manage testing and static analysis dependencies in a separate, verified, and pinned development requirements file.

Select Pytest, pytest-cov, Ruff, and other required tool versions compatible with the minimum supported Python version.

Verify required transitive dependencies and hash values.

Do not invent versions or checksums.

Preserve virtual environment usage.

Maintain interpreter and dependency consistency between CI and local Makefile execution.

## 21. Project Files

Create or update the following components as appropriate:

- `.github/workflows/static-validation.yml`
- `.github/workflows/parser-validation.yml`
- `.github/workflows/runtime-integration.yml`
- `pyproject.toml` or `pytest.ini`
- `requirements-dev.txt`
- `tests/unit/`
- `tests/integration/`
- `tests/fixtures/`
- `scripts/run_tests.py`
- `scripts/run_acceptance.py`
- `scripts/test_runner_offline.py`
- `scripts/test_reporting.py`
- `docs/ci-cd.md`
- `docs/testing-framework.md`
- `docs/runtime-acceptance.md`
- `docs/ci-security.md`
- `docs/testing-validation.md`
- `diagrams/ci-pipeline.mmd`
- `development/prompts/part-09.md`
- `Makefile`
- `README.md`
- `ROADMAP.md`
- `docs/test-plan.md`
- `.gitignore`
- `AGENTS.md`

Alternative file organization may be used when more appropriate for the existing repository architecture. Document and justify deviations.

Do not create empty placeholder files.

## 22. Management Commands

Preserve all existing Makefile commands.

Support the following new commands or documented equivalents:

- `make lint`
- `make test-unit`
- `make test-offline`
- `make test-regression`
- `make test-coverage`
- `make test-ci`
- `make validate-workflows`
- `make test-runtime PROFILE=base`
- `make test-runtime PROFILE=sr-mpls`
- `make test-runtime-all`
- `make test-runtime-all RESILIENCE=smoke`
- `make test-runtime-all RESILIENCE=full`
- `make acceptance-report`

Require explicit user authorization, compatible preflight results, and deployment ownership checks for runtime commands.

The user must not need to manually execute individual test files on the Linux environment.

## 23. Cloud Runtime Restrictions

The current cloud environment has documented rootless Docker, namespace, raw socket, and MPLS kernel restrictions.

If these limitations persist:

- Do not attempt to bypass security boundaries.
- Do not modify the host kernel.
- Complete testing and CI/CD implementation.
- Execute all feasible offline and parser tests.
- Validate the runtime acceptance runner through safe mocked tests.
- Report actual runtime checks as BLOCKED or NOT RUN.
- Keep PART 02–09 runtime acceptance criteria open.
- Do not fabricate GitHub Actions runs, workflow results, coverage reports, or network evidence.
- Distinguish workflow implementation from successful workflow execution.
- Where access permits, verify actual GitHub Actions results using run URLs and job outcomes.
- Explicitly report access limitations when applicable.

Do not defer known test orchestration or automation implementation gaps to the Linux phase.

## 24. Engineering Constraints

- Preserve repository private visibility.
- Do not add a license.
- Write technical documentation and code comments in English.
- Do not change the existing network architecture.
- Preserve previous test semantics and acceptance criteria.
- Do not change pinned images or software versions without user approval.
- Do not introduce unnecessary dependencies.
- Do not conceal test failures.
- Do not weaken CI security controls.
- Do not modify unauthorized host resources.
- Do not proceed to PART 10 final release scope.
- Do not automatically merge into main.

## 25. Final Deliverables

Provide a detailed implementation report containing:

- Created and modified files.
- Test framework architecture.
- Pytest test count.
- Regression status of the existing 78 offline tests.
- New test coverage scope.
- Actual measured coverage results.
- Static analysis results.
- GitHub Actions workflow architecture.
- Workflow security controls.
- Actual CI run results and links, if available.
- Parser and topology validation results.
- Centralized runtime acceptance runner.
- Resilience smoke and full test modes.
- Test report formats.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Known technical limitations.
- Deferred runtime acceptance criteria.
- Commands to execute on Linux.
- PART 10 readiness assessment.

Suggested commit message:

`feat: implement automated testing framework and secure CI pipelines`

Create a commit and push it to the `feature/testing-ci` branch if supported by the execution environment.

Attempt to create a pull request. If permission is denied, provide the manual pull request link.

Stop after completing the PART 09 scope.