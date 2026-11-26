# PART 01 — Project Foundation and Architecture

## 1. Role

Act as a senior Service Provider Network Engineer, Network Automation Engineer, and Infrastructure-as-Code Architect.

## 2. Project Information

Repository: `isp-mpls-sr-l3vpn-backbone`

Project name: MPLS Segment Routing L3VPN Backbone Design

## 3. Project Objective

Establish the engineering foundation of a reproducible Internet Service Provider backbone laboratory using Linux, Docker, Containerlab, FRRouting, Python, YAML, and Infrastructure-as-Code principles.

The final project will implement the following technologies and capabilities:

- Traditional MPLS/LDP
- Segment Routing MPLS
- IS-IS
- MP-BGP L3VPN
- Multi-tenant VRF isolation
- Overlapping customer IP address support
- Network redundancy and failure management
- Automated configuration generation
- Automated network validation tests

## 4. Scope

Implement PART 01 only.

Do not configure active routing protocols, implement deployment automation, or proceed to subsequent development phases.

## 5. Architecture Requirements

Design a single service provider autonomous system using AS 65000.

Include the following fourteen virtual devices in the architecture:

- Provider Edge Routers: PE1 and PE2
- Provider Core Routers: P1, P2, P3, and P4
- Customer Edge Routers: CE-A1, CE-A2, CE-B1, and CE-B2
- Test hosts: HOST-A1, HOST-A2, HOST-B1, and HOST-B2

PE1 must represent Ankara, and PE2 must represent Istanbul.

Design the network architecture to provide two independent backbone paths between PE1 and PE2.

Customer A and Customer B must remain logically isolated while sharing the same service provider infrastructure.

The architecture must support overlapping customer IPv4 prefixes.

Design separate operating profiles for traditional MPLS/LDP and SR-MPLS.

## 6. Implementation Tasks

1. Inspect the existing repository and preserve relevant existing files.

2. Create a dedicated branch named `design/project-foundation` if the execution environment permits branch creation.

3. Establish the initial repository directory structure.

4. Create a professional `README.md`.

5. Create `ROADMAP.md` describing the ten development phases.

6. Create `AGENTS.md` defining development and validation rules for future coding agents.

7. Create `docs/requirements.md` containing functional and non-functional requirements.

8. Create `docs/architecture.md` describing the ISP backbone architecture.

9. Create `docs/protocols.md` explaining the planned networking protocols.

10. Create `docs/design-decisions.md` documenting technical design decisions and their rationale.

11. Create `docs/compatibility.md` documenting software versions, Linux kernel dependencies, and known FRRouting limitations.

12. Create `docs/ip-addressing.md` containing a consistent IPv4 addressing plan.

13. Create `inventory/devices.yml` defining all fourteen network devices.

14. Create `inventory/links.yml` containing the planned device-to-device and interface-to-interface mappings.

15. Create `diagrams/topology.mmd` containing a valid Mermaid network topology diagram.

16. Create `docs/test-plan.md` containing measurable acceptance criteria.

17. Save this development instruction in `development/prompts/part-01.md`.

18. Create or update `.gitignore` to exclude temporary files, generated artifacts, runtime directories, and secrets.

## 7. Engineering Constraints

- Use English for code comments, technical documentation, commit messages, and identifiers.
- Do not depend on commercial network simulation software or proprietary Cisco images.
- Do not use unverified software versions or floating `latest` image tags.
- Document version candidates and identify compatibility checks that remain necessary.
- Do not change the repository's private visibility.
- Do not add a license without user approval.
- Do not claim that the infrastructure has been deployed or runtime-tested.
- Do not fabricate terminal outputs, packet captures, performance measurements, or test results.
- Keep the project modular, maintainable, and reproducible.
- Do not introduce unnecessary dependencies or empty files.
- Clearly distinguish implemented features from planned features.
- Do not proceed to PART 02.

## 8. Validation

Validate the consistency of device names, interface mappings, IP addressing plans, topology diagrams, functional requirements, and repository file references.

Ensure that redundant backbone paths are correctly represented.

Identify unresolved technical assumptions and compatibility risks.

## 9. Final Deliverables

Provide a detailed implementation report containing:

- Created files
- Modified files
- Architectural design decisions
- Proposed software versions and compatibility status
- Validation checks actually executed
- Validation results
- Known limitations
- Remaining work
- PART 02 readiness assessment

Create a descriptive commit if supported by the execution environment.

Commit message:

`docs: establish ISP backbone architecture and project foundation`

Prepare a pull request if supported by the execution environment, but do not merge it automatically.

Stop after completing PART 01.