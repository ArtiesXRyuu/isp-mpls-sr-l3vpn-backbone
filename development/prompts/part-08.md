# PART 08 — Network Automation, Infrastructure-as-Code and Inventory-Driven Configuration Generation

## 1. Role

Act as a senior NetDevOps Engineer, Network Automation Engineer, Infrastructure-as-Code Architect, Python Software Engineer, Linux Network Engineer, and Service Provider Network Engineer.

## 2. Project Information

- Repository: `isp-mpls-sr-l3vpn-backbone`
- Completed design phase: PART 01
- Implemented phases awaiting runtime acceptance: PART 02–07
- PART 07 reference commit: `8689894d18066c28033f96bb07ce3ddc88f6a542`
- PART 07 Pull Request: #7
- New development branch: `feature/network-automation`
- Provider AS: 65000
- FRRouting: 10.4.1
- Containerlab: 0.72.0

## 3. Prerequisites and Development Strategy

Inspect the existing repository, `AGENTS.md`, and implementations from previous phases.

Verify that PART 07 changes have been integrated into the main branch. If integration has not occurred, report the condition and stop.

The user's objective is to complete all application code, configurations, deployment automation, and testing infrastructure as thoroughly as possible before moving to the Linux environment.

Deferred runtime validation must not block code development. Do not remove PART 02–07 runtime acceptance criteria or mark them as passed.

Inspect the existing inventory, configs, scripts, diagrams, Makefile, and documentation components.

Analyze dependencies among `scripts/lab.py`, `scripts/validate_topology.py`, `scripts/validate_isis.py`, `scripts/validate_ldp.py`, `scripts/validate_l3vpn.py`, `scripts/validate_sr_mpls.py`, and `scripts/compare_resilience.py` in particular.

## 4. Objective

Implement a centralized Python and Jinja2 automation system that deterministically generates the complete network topology and protocol configurations from validated YAML inventories.

Reuse existing configurations while transitioning to a Single Source of Truth architecture.

The user must not need to manually write FRRouting configurations for individual routers.

All existing operating profiles must be automatically generated, validated, deployed, tested, and removed.

Implement PART 08 only.

## 5. Preserve the Existing Technical Architecture

Preserve the following existing design values:

- 14 devices.
- 14 data links.
- 28 unique interface endpoints.
- 6 provider routers.
- 4 CE routers.
- 4 test hosts.
- Provider AS 65000.
- Primary path cost 30.
- Alternate path cost 60.
- IS-IS Level 2, CORE, area 49.0001.
- Management VRF table 1000.
- Tenant A VRF table 1001.
- Tenant B VRF table 1002.
- All existing IPv4 addresses and interface mappings.
- Existing RD and RT assignments.
- Existing Prefix-SID indexes.
- Backbone MTU 1600.
- Customer MTU 1500.
- MPLS platform label capacity 65536.
- SRLB 15000–15999.
- SRGB 16000–23999.
- SR profile dynamic label pool 24000–65535.

Preserve the five operating profiles:

- `base`
- `isis`
- `ldp`
- `ldp-vpn`
- `sr-mpls`

Preserve the disabled state of BFD and TI-LFA.

## 6. Single Source of Truth

Use the following existing inventories as primary design sources:

- `inventory/devices.yml`
- `inventory/links.yml`
- `inventory/addressing.yml`
- `inventory/vpn-services.yml`
- `inventory/segment-routing.yml`
- `inventory/failure-scenarios.yml`

Create the following complementary inventories if required:

- `inventory/runtime.yml`
- `inventory/profiles.yml`

Define existing pinned software versions, container image references, manifest digests, and platform requirements in the runtime inventory.

Define role-specific enabled daemons, protocols, and configuration components in the profile inventory.

Do not duplicate IP addresses, interface mappings, RD/RT assignments, or SID information across independent sources.

Derive runtime addressing and test expectations from the same validated model wherever practical.

Do not confuse design validation with validation of observed runtime behavior.

## 7. Inventory Model and Validation

Implement a reusable Python inventory model that loads and normalizes YAML inventories.

Support validation of:

- YAML syntax.
- Duplicate YAML keys.
- Required fields and data types.
- Unknown or unsupported fields.
- Unique device and runtime names.
- Valid device roles.
- Unique link IDs.
- Valid interface names and endpoint mappings.
- IPv4 subnet membership.
- Provider IP uniqueness.
- Intentional tenant IP overlap.
- Rejection of invalid routing-context overlap.
- VRF table ID uniqueness.
- RD uniqueness.
- Tenant RT consistency.
- Prefix-SID uniqueness.
- Label ranges and capacity.
- IS-IS metric consistency.
- MTU requirements.
- Failure scenario references.
- Profile and daemon compatibility.
- Pinned image and digest validation.

Use safe YAML loading.

Apply appropriate field validation to prevent inventory values from becoming arbitrary shell commands, FRR commands, or filesystem paths.

Return understandable error messages and nonzero exit codes for invalid inventories.

## 8. Jinja2 Template Architecture

Create reusable Jinja2 templates covering:

- Containerlab topology.
- FRRouting base configuration.
- FRRouting daemon configuration.
- IS-IS configuration.
- LDP configuration.
- MP-BGP VPNv4 configuration.
- Tenant VRF and prefix policy configuration.
- CE static routing.
- SR-MPLS configuration.
- Zebra label manager policy.

Reuse common configuration blocks through includes or macros.

Reduce independently maintained copies of IS-IS, VPN service, and static routing components across profiles.

Use Jinja2 StrictUndefined or an equivalent fail-fast approach.

Do not silently substitute empty values for missing template variables.

Ensure generated configurations are compatible with FRRouting 10.4.1.

Preserve the behavior of previously validated configurations.

## 9. Deterministic Configuration Generation

Implement a configuration generation engine supporting:

- Single-profile generation.
- All-profile generation.
- Role-specific device configuration.
- Deterministic filenames.
- Stable and reproducible output ordering.
- UTF-8 encoding.
- Consistent newline and whitespace handling.
- Duplicate output path rejection.
- Safe output directory management.
- Generation in a temporary directory followed by safe publication after validation.
- Preservation of the previous valid output following generation failure.

Two independent generations from identical inventory, template, and version inputs must produce byte-identical configuration outputs.

Do not include timestamps, random deployment tokens, or working-directory-dependent absolute paths in deterministic configuration outputs.

Separate runtime metadata and deployment manifests from deterministic build content.

## 10. Existing Configuration Migration

Inspect the existing `topology.clab.yml` and `configs/` directory.

Use existing configurations as validated reference snapshots.

Verify semantic equivalence between generated outputs and previous configurations.

Preserve the following behavior in particular:

- IS-IS adjacency scope and metrics.
- LDP FEC filters.
- LDP router IDs and transport addresses.
- PE-only BGP.
- VPNv4 import/export policies.
- Dynamic VPN label allocation.
- CE static routing.
- SR Prefix-SID assignments.
- SRGB, SRLB, and dynamic label range reservations.
- Complete absence of LDP from the SR profile.
- Management and tenant isolation.
- Linux VRF and MPLS preparation before daemon startup.
- Zebra label manager startup and restart controls.

Retain existing tracked configurations as reviewable, generator-managed reference snapshots.

By default, `make generate` must write into the gitignored `generated/` directory.

Provide a separate explicit synchronization command limited to allowlisted files when updating tracked snapshots.

Extend existing validators to independently validate generated outputs.

Do not weaken existing tests merely to match generated outputs.

## 11. Configuration Drift Detection

Implement detection of differences among inventory, templates, and reference configurations.

Support:

- Missing generated file detection.
- Unexpected additional file detection.
- Manual configuration modification detection.
- Inventory and template hash verification.
- Generated file SHA-256 verification.
- Human-readable unified diffs.
- Machine-readable drift reports.
- Nonzero exit codes when drift is detected.

Normal generator execution must not silently modify tracked files.

Do not modify configurations used by an active deployment.

Prevent stale or unvalidated configuration use before deployment.

## 12. Deployment Automation

Preserve the existing `scripts/lab.py` lifecycle architecture and integrate it with the generator.

Deployment must automatically:

1. Validate the inventory.
2. Validate the selected profile.
3. Generate required configurations.
4. Validate generated files.
5. Perform existing preflight checks.
6. Create a deployment-specific configuration snapshot.
7. Prepare the Containerlab topology.
8. Apply Linux network settings.
9. Start required daemons in the correct order.
10. Record deployment manifests and state.

The configuration snapshot used by an active deployment must remain immutable throughout its lifecycle.

Status, test, recovery, and destroy operations must use the correct deployment snapshot and ownership information.

Inspect the existing `apply_profile` implementation and profile-selection logic. Avoid multiple independent profile definitions.

Preserve existing lab locking, ownership, management bridge isolation, and fault recovery journal mechanisms.

Reject unsafe redeployment or configuration modifications when an active deployment or pending recovery journal exists.

## 13. Deployment Manifest

Create a deployment manifest recording:

- Git commit SHA.
- Dirty working tree status.
- Deployment token.
- Selected profile.
- Device and link counts.
- Management subnet.
- Inventory SHA-256 hashes.
- Template SHA-256 hashes.
- Generated configuration SHA-256 hashes.
- Container image and digest.
- FRRouting version.
- Containerlab version.
- Python version.
- Deployment timestamp.
- Runtime validation status.

Do not store secrets, authentication tokens, passwords, or host credentials in the manifest.

Separate deterministic build manifests from runtime-specific deployment metadata.

## 14. State Collection and Health Checks

Reuse existing testing helpers to implement automated network state collection and health checks.

Support collection of:

- Container and daemon state.
- Active profile.
- Interface state.
- IP addressing.
- Linux VRF and routing tables.
- IS-IS adjacencies.
- LDP sessions and label bindings.
- BGP VPNv4 session.
- VPN route imports.
- MPLS LFIB.
- SR database and label reservations.
- Existing resilience test status.
- Pending recovery journal.
- Configuration snapshot integrity.

Checks must be profile-aware.

Do not expect BGP or IS-IS sessions in the base profile.

Do not expect LDP sessions in the SR-MPLS profile.

Do not present health-check results as equivalent to comprehensive runtime acceptance.

Report expected and observed states separately.

## 15. Dependency Management

Create an explicit dependency specification for Python and Jinja2 dependencies.

Pin PyYAML, Jinja2, and all necessary direct and transitive dependencies to compatible, verified versions.

Use requirements or lock files where appropriate.

Do not invent version numbers or hashes.

Document Python virtual environment usage.

Do not perform uncontrolled package installations into the global system Python environment.

Ensure the Makefile and Python scripts consistently use the selected interpreter and virtual environment.

Document Linux system dependencies centrally to prepare for PART 10 installation automation.

Do not automatically execute unverified remote scripts with root privileges.

Do not change existing FRRouting and Containerlab versions without user approval.

## 16. Project Files

Create or update the following components as appropriate:

- `automation/inventory_model.py`
- `automation/validate_inventory.py`
- `automation/generate_configs.py`
- `automation/render_topology.py`
- `automation/manifest.py`
- `automation/collect_state.py`
- `automation/healthcheck.py`
- `automation/report.py`
- `templates/`
- `inventory/runtime.yml`
- `inventory/profiles.yml`
- `requirements.txt`
- `scripts/test_automation_offline.py`
- `scripts/lab.py`
- `docs/network-automation.md`
- `docs/inventory-schema.md`
- `docs/configuration-generation.md`
- `docs/automation-validation.md`
- `diagrams/automation-workflow.mmd`
- `development/prompts/part-08.md`
- `Makefile`
- `README.md`
- `ROADMAP.md`
- `docs/deployment.md`
- `docs/test-plan.md`
- `.gitignore`
- `AGENTS.md`

Alternative file organization may be used when more appropriate for the existing architecture. Document and justify deviations.

Do not unnecessarily rewrite existing scripts from scratch.

## 17. Management Commands

Support the following commands or documented equivalents:

- `make validate`
- `make validate-inventory`
- `make generate`
- `make generate PROFILE=sr-mpls`
- `make generate-all`
- `make check-generated`
- `make sync-generated`
- `make validate-frr`
- `make preflight`
- `make deploy PROFILE=base`
- `make deploy PROFILE=isis`
- `make deploy PROFILE=ldp`
- `make deploy PROFILE=ldp-vpn`
- `make deploy PROFILE=sr-mpls`
- `make status`
- `make collect-state`
- `make healthcheck`
- `make test-automation-offline`
- `make test-base`
- `make test-isis`
- `make test-ldp`
- `make test-l3vpn`
- `make test-sr-mpls`
- `make test-resilience`
- `make compare-resilience`
- `make recover-fault`
- `make destroy`

Preserve the behavior of existing commands.

Keep generator and validator operations executable without network administration privileges.

## 18. Static, Offline, and Regression Tests

Preserve all previous static, parser, and offline tests.

New automation tests must cover at least:

- Valid inventory loading.
- Duplicate YAML key rejection.
- Missing required fields.
- Incorrect data types.
- Unknown devices, interfaces, and profiles.
- Invalid IP addresses and subnets.
- Permitted tenant IP overlap.
- Unauthorized routing-context overlap.
- Duplicate RD and SID assignments.
- Label range collisions.
- Missing Jinja2 variables.
- Deterministic generation.
- Byte-level comparison of two independent generations.
- Configuration drift detection.
- Missing and unexpected file detection.
- Unsafe output path rejection.
- Symlink and path traversal protection.
- Rollback after invalid generation.
- Profile-specific daemon generation.
- Topology generation for all five profiles.
- Semantic equivalence with existing configurations.
- Deployment snapshot isolation.
- Manifest hash verification.
- Existing deployment ownership and fault recovery checks.
- Profile-aware health checks.
- Successful regression of previous PART 06 and PART 07 offline tests.

Apply a valid metric, loopback, or VPN policy modification within an isolated test copy of the inventory and verify that dependent outputs change correctly.

Do not permanently modify actual project inventory values for testing purposes.

Perform offline Containerlab 0.72.0 schema validation for all five profiles.

Where possible, validate all generated FRR configurations through the actual parser using the pinned FRRouting 10.4.1 image.

## 19. Runtime Acceptance Infrastructure

If an authorized Linux environment is available, first complete the previous phases' runtime acceptance criteria.

Verify deployment and teardown of all five profiles using configurations generated by the new automation system.

Preserve all previous protocol, forwarding, VPN isolation, and resilience acceptance criteria.

Verify that the active deployment matches its manifest and configuration snapshot.

Deferred runtime testing must not block completion of generator, deployment, and health-check code.

Do not defer known implementation gaps to the Linux phase.

## 20. Cloud Runtime Restrictions

The current cloud environment has documented rootless Docker, network namespace, raw socket, and CONFIG_MPLS limitations.

If these limitations persist:

- Do not attempt to bypass security boundaries.
- Do not modify the host kernel.
- Complete the code and automation scope.
- Execute all feasible static, parser, and offline tests.
- Verify automation behavior through mocked lifecycle tests.
- Report actual runtime tests as BLOCKED or NOT RUN.
- Keep PART 02–08 runtime acceptance criteria open.
- Do not fabricate runtime state, forwarding, ping, capture, or performance outputs.
- Record actual status in README and ROADMAP.

## 21. Engineering Constraints

- Preserve repository private visibility.
- Do not add a license.
- Write technical documentation, code comments, and commit messages in English.
- Do not change the existing network architecture without justification.
- Preserve existing profiles and acceptance criteria.
- Reduce configuration duplication.
- Do not change existing pinned images or software versions without user approval.
- Do not introduce unnecessary dependencies.
- Do not modify unauthorized host resources.
- Do not conceal test failures.
- Do not automatically commit generated artifacts, runtime state, captures, or credentials.
- Do not begin comprehensive PART 09 CI/CD development.
- Do not automatically merge into main.

## 22. Final Deliverables

Provide a detailed implementation report containing:

- Created and modified files.
- Inventory schema and Single Source of Truth architecture.
- Python automation components.
- Jinja2 template architecture.
- Generation results for all five operating profiles.
- Configuration drift detection mechanisms.
- Deterministic generation results.
- Equivalence results against existing configurations.
- Deployment manifest approach.
- State collection and health checks.
- Dependency management.
- Static, parser, offline, and regression test results.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Known technical limitations.
- Deferred runtime acceptance criteria.
- Commands to execute on Linux.
- Readiness assessment for PART 09 Automated Testing and CI/CD.

Suggested commit message:

`feat: implement inventory-driven network automation and deterministic configuration generation`

Create a commit and push it to the `feature/network-automation` branch if supported by the execution environment.

Attempt to create a pull request. If permission is denied, provide the manual pull request link.

Stop after completing the PART 08 scope.