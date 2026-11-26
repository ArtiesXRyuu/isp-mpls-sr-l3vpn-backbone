# PART 02 — Runtime Qualification, Network Topology and IP Addressing

## 1. Role

Act as a senior Service Provider Network Engineer, Linux Network Engineer, Container Networking Engineer, and Infrastructure-as-Code specialist.

## 2. Project Information

Repository: `isp-mpls-sr-l3vpn-backbone`

Completed phase: PART 01

PART 01 reference commit: `fbb1414176f1bbe76e34652ffee6365981f47746`

New development branch: `feature/network-topology`

## 3. Prerequisites

Inspect the existing repository and `AGENTS.md`.

Verify that PART 01 changes have been integrated into the main branch. If integration has not occurred, do not begin development from an incomplete main branch. Report the condition and stop.

Treat the following files as the existing project design sources:

- `inventory/devices.yml`
- `inventory/links.yml`
- `docs/architecture.md`
- `docs/ip-addressing.md`
- `docs/design-decisions.md`
- `docs/compatibility.md`
- `docs/requirements.md`
- `docs/test-plan.md`
- `ROADMAP.md`

Do not change existing IP addresses, device names, interface mappings, VRF identities, or SID values without justification.

## 4. Objective

Implement the code-based foundational topology of the fourteen-device ISP network designed in PART 01.

Use Linux, Docker, Containerlab, and FRRouting.

The project must be reproducibly deployable and safely removable in a compatible Linux environment.

Do not activate IS-IS, LDP, MP-BGP VPNv4, or Segment Routing protocols during this phase.

## 5. Network Topology

Create the following devices according to the existing inventory:

- PE1, PE2
- P1, P2, P3, P4
- CE-A1, CE-A2, CE-B1, CE-B2
- HOST-A1, HOST-A2, HOST-B1, HOST-B2

Preserve exactly fourteen devices and fourteen data links.

Primary backbone path:

`PE1 — P1 — P2 — PE2`

Alternate backbone path:

`PE1 — P3 — P4 — PE2`

Preserve the mappings between canonical and runtime device names defined in the inventory.

Define all connections in `topology.clab.yml`.

Separate management networking from data-plane traffic.

Prevent the management network from becoming an alternative forwarding path for customer data traffic.

Check for address conflicts with existing Docker and host networks when selecting the management subnet. Make the management subnet configurable.

## 6. IP Addressing and Base Configuration

Use all existing IP addresses defined in the inventory.

Implement the following requirements:

- Use /31 subnets for backbone links.
- Use /30 subnets for PE–CE links.
- Use /24 subnets for customer LAN links.
- Use /32 addresses for provider router loopbacks.
- Use /32 addresses for customer probe identities.
- Enable IPv4 forwarding on router devices.
- Configure test host LAN addresses and default gateways.
- Do not activate unnecessary customer-side routing protocols.
- Configure customer LAN IP MTU to 1500.
- Configure backbone interface MTU to at least 1600.

Create the following Linux VRF devices on each PE:

- tenant-a: routing table 1001
- tenant-b: routing table 1002

On PE1 and PE2, bind eth3 to tenant-a and eth4 to tenant-b.

Enslave the relevant interfaces to their VRF devices before assigning overlapping PE–CE IP addresses.

Do not implement route leaking between VRFs.

## 7. Software and Kernel Compatibility

Review the software version candidates documented in PART 01.

Verify that the selected Containerlab and FRRouting versions are actually available and compatible with the relevant node kinds.

Define Docker images using pinned versions and verified digests whenever available.

Do not use floating `latest` tags.

Do not invent or estimate unverified image digests.

Create a preflight script checking:

- Linux operating system and architecture
- Kernel version
- Docker availability
- Containerlab availability
- Network namespace creation privileges
- Veth creation privileges
- VRF kernel support
- MPLS kernel support
- mpls_router and mpls_iptunnel modules or equivalent built-in kernel support
- IPv4 forwarding support
- Raw socket access
- Available disk space and memory
- Management subnet conflicts

Clean up temporary resources created during compatibility tests.

Qualify MPLS kernel capabilities but defer active MPLS transport configuration to subsequent phases.

Do not attempt to bypass security boundaries if the execution environment lacks the required permissions.

## 8. Implementation Deliverables

Create the following components as appropriate:

- `topology.clab.yml`
- `inventory/addressing.yml`
- `configs/base/`
- `configs/hosts/`
- `scripts/preflight.sh`
- `scripts/deploy.sh`
- `scripts/teardown.sh`
- `scripts/validate_topology.py`
- `scripts/validate_runtime.sh`
- `Makefile`
- `docs/deployment.md`
- `docs/runtime-qualification.md`
- `development/prompts/part-02.md`

Do not introduce an independent and conflicting second source of addressing information. New inventory files must supplement or be deterministic outputs of the existing inventory.

Update README.md, ROADMAP.md, and relevant documentation according to the actual implementation status.

## 9. Management Commands

Support the following commands or documented equivalents:

- `make preflight`
- `make validate`
- `make deploy`
- `make status`
- `make test-base`
- `make destroy`

Ensure scripts return appropriate exit codes on failures.

Use a safe and reproducible deployment approach.

Remove only networking and container resources belonging to this project.

Do not delete unrelated host Docker containers, networks, or user files.

## 10. Static Validation

Perform the following checks:

- YAML syntax and duplicate mapping key validation.
- Exactly fourteen devices.
- Exactly fourteen links.
- Twenty-eight unique interface endpoints.
- Containerlab topology matches the inventory.
- IP addresses belong to their intended subnets.
- Provider loopback addresses are unique.
- VRF table IDs and interface mappings are correct.
- Intentional overlapping customer addresses are preserved.
- Script syntax validation.
- Documentation reference validation.

## 11. Runtime Validation

If an authorized and compatible Linux environment is available, deploy the laboratory and perform the following checks:

- All fourteen devices are created.
- All fourteen data links connect the correct devices.
- Interfaces are UP.
- IP addresses match the inventory.
- Bidirectional directly connected neighbor reachability across all six backbone links.
- Bidirectional reachability across all four PE–CE links within the appropriate VRF contexts.
- Bidirectional reachability across all four CE–HOST links.
- Correct loopback address assignments.
- Correct VRF devices and routing tables.
- Correct MTU values.
- No alternative customer forwarding path through the management network.

Intersite customer connectivity and remote provider loopback reachability are not required during this phase. These capabilities belong to subsequent routing protocol phases.

If runtime testing is prohibited by the execution environment, complete the static implementation and report runtime checks as BLOCKED or NOT RUN.

## 12. Engineering Constraints

- Preserve the repository's private visibility.
- Do not add a license.
- Write technical documentation in English.
- Do not introduce unnecessary dependencies or empty files.
- Preserve previous architectural decisions.
- Do not report unexecuted tests as successful.
- Do not fabricate terminal output, logs, or image digests.
- Do not proceed to PART 03.
- Do not automatically merge into main.

## 13. Final Implementation Report

Provide a detailed report containing:

- Created and modified files.
- Software and image versions.
- Verified image digests.
- Topology and addressing status.
- Static validation results.
- Actual runtime validation results.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Kernel and Docker compatibility.
- Known issues and proposed solutions.
- PART 03 readiness conditions.

Do not mark PART 02 as fully validated until its runtime acceptance criteria have been satisfied.

Suggested commit message:

`feat: implement base containerlab topology and runtime qualification`

If supported by the execution environment, create the commit and push it to the development branch.

Attempt to create a pull request. If permission is denied, do not retry repeatedly; provide the manual pull request link.

Stop after completing PART 02.