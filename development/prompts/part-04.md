# PART 04 — Traditional MPLS/LDP Backbone Infrastructure

## 1. Role

Act as a senior Service Provider Network Engineer, IP/MPLS Backbone Engineer, Linux Network Engineer, and Network Automation Engineer.

## 2. Project Information

- Repository: `isp-mpls-sr-l3vpn-backbone`
- Completed design phase: PART 01
- Implemented phases awaiting runtime validation: PART 02 and PART 03
- PART 03 reference commit: `51933c9b6b93aca212c0c72d19c2b081583bc362`
- PART 03 Pull Request: #3
- New development branch: `feature/mpls-ldp`
- Provider AS: 65000
- FRRouting: 10.4.1
- Containerlab: 0.72.0

## 3. Prerequisites

Inspect the existing repository and `AGENTS.md`.

Verify that PART 03 changes have been integrated into the main branch. If integration has not occurred, report the condition and stop.

Inspect the following components in particular:

- `inventory/devices.yml`
- `inventory/links.yml`
- `inventory/addressing.yml`
- `topology.clab.yml`
- `configs/base/`
- `configs/isis/`
- `scripts/lab.py`
- `scripts/preflight.sh`
- `scripts/validate_topology.py`
- `scripts/validate_isis.py`
- `scripts/test_isis.py`
- `Makefile`
- `docs/compatibility.md`
- `docs/runtime-qualification.md`
- `docs/isis-underlay.md`
- `docs/isis-validation.md`
- `docs/test-plan.md`
- `ROADMAP.md`

Preserve existing device identities, addressing plans, IS-IS NET addresses, metrics, VRF configurations, MTU values, and the pinned Docker image.

The user authorizes continued implementation with deferred runtime validation. Do not remove PART 02 or PART 03 acceptance criteria or mark them as passed.

## 4. Objective

Implement a traditional IPv4 MPLS/LDP transport layer over the existing IS-IS infrastructure.

Establish the foundations for dynamic MPLS label distribution, label-switched paths, and Linux kernel MPLS forwarding across the six provider routers.

This phase will provide the transport layer for subsequent MP-BGP L3VPN services.

Implement PART 04 only.

## 5. MPLS and LDP Scope

Enable MPLS and LDP on the following devices:

- PE1
- PE2
- P1
- P2
- P3
- P4

Do not enable MPLS or LDP on CE routers or test hosts.

Enable LDP discovery and MPLS packet reception only on provider eth1 and eth2 interfaces identified as backbone interfaces in the inventory.

Exclude management interfaces, tenant VRFs, and PE–CE links from the MPLS/LDP domain.

Do not configure targeted LDP, pseudowires, VPLS, L2VPN, BGP, or Segment Routing.

## 6. LDP Router Identities

Use existing provider loopback addresses as LDP router IDs and IPv4 transport addresses.

| Router | LDP Router ID / Transport Address |
|---|---|
| PE1 | 10.255.0.1 |
| PE2 | 10.255.0.2 |
| P1 | 10.255.0.11 |
| P2 | 10.255.0.12 |
| P3 | 10.255.0.13 |
| P4 | 10.255.0.14 |

Obtain these values from the existing YAML inventory or validate them against it.

Do not manually assign fixed LDP label values. Use dynamic label allocation.

## 7. IS-IS Integration

Preserve the PART 03 IS-IS infrastructure:

- Process: CORE
- Area: 49.0001
- Level 2 Only
- Wide Metrics
- Point-to-Point backbone circuits
- Passive loopback metric: 0
- Primary path cost: 30
- Alternate path cost: 60

LDP labels and forwarding decisions must remain consistent with the next-hop information calculated by IS-IS.

Do not conceal missing dynamic routing through static routes or manually installed MPLS forwarding entries.

## 8. FRRouting Configuration

Create integrated FRRouting configurations containing IS-IS and LDP for all six provider routers.

Use official FRRouting 10.4.1 documentation and version-specific CLI syntax.

Verify the following configuration components:

- `mpls ldp`
- LDP router-id
- IPv4 address family
- IPv4 discovery transport-address
- Backbone interface declarations

Enable the LDP daemon only on provider routers.

Verify the startup order and dependencies of Zebra, isisd, ldpd, mgmtd, staticd, and watchfrr.

Ensure the integrated FRR configuration is correctly applied after Linux interfaces, loopback addresses, VRFs, and MPLS kernel settings are prepared.

Account for the existing read-only bind mount design.

## 9. Linux Kernel MPLS Data Plane

Check the following capabilities:

- CONFIG_MPLS
- CONFIG_MPLS_ROUTING
- CONFIG_MPLS_IPTUNNEL
- mpls_router
- mpls_iptunnel
- IPv4 forwarding

Account for kernel features being either built-in or provided as modules.

Configure appropriate MPLS label table capacity within provider network namespaces.

Verify that `net.mpls.platform_labels` is sufficient for dynamic FRR label allocation and the future 16000–23999 SRGB range.

Configure `net.mpls.conf.<interface>.input=1` only on MPLS-enabled backbone interfaces.

Do not enable MPLS reception on management or tenant interfaces.

Verify that MPLS sysctl operations occur within the relevant lab network namespaces rather than globally on the host.

Do not automatically install host kernel modules, perform unauthorized privilege escalation, or make persistent host system configuration changes.

Document MPLS TTL propagation, reserved labels, implicit-null, and Penultimate Hop Popping behavior.

## 10. Operating Profiles and Project Integration

Preserve the existing `base` and `isis` profiles.

Introduce a new `ldp` profile.

Record profile information in the deployment state.

Create or update the following components as appropriate:

- `configs/ldp/`
- `configs/ldp/daemons`
- `scripts/validate_ldp.py`
- `scripts/test_ldp.py`
- `scripts/lab.py`
- `scripts/preflight.sh`
- `configs/base/network.sh`
- `Makefile`
- `docs/mpls-ldp.md`
- `docs/mpls-validation.md`
- `diagrams/mpls-label-flow.mmd`
- `development/prompts/part-04.md`
- `README.md`
- `ROADMAP.md`
- `docs/protocols.md`
- `docs/deployment.md`
- `docs/test-plan.md`

Alternative file structures may be used if consistent with the existing architecture. Document and justify deviations.

Do not break daemon, forwarding, or isolation checks for existing profiles.

Refactor shared test functions for reuse where appropriate. Do not weaken existing acceptance criteria.

## 11. Management Commands

Support the following commands or documented equivalents:

- `make validate`
- `make validate-frr`
- `make preflight`
- `make deploy PROFILE=base`
- `make deploy PROFILE=isis`
- `make deploy PROFILE=ldp`
- `make status`
- `make test-base`
- `make test-isis`
- `make test-ldp`
- `make destroy`

Validate compatibility between the active profile and test commands.

Reuse previous base network and IS-IS checks appropriately within the LDP test suite.

## 12. Static Validation

Perform the following checks:

- MPLS/LDP configurations for six provider routers.
- Six unique LDP router IDs and transport addresses.
- Twelve LDP-enabled backbone interface endpoints.
- Six expected unique LDP peer pairs.
- Preservation of IS-IS configurations.
- MPLS kernel settings applied within the correct profile scope.
- Management and tenant interfaces excluded from MPLS.
- No LDP on CE routers or hosts.
- BGP and Segment Routing remain disabled.
- Existing PART 02 and PART 03 static checks pass.
- Python, shell, and YAML syntax validation.
- Documentation reference validation.
- Mermaid diagram parsing.
- Actual `vtysh -C` parser validation using the pinned FRRouting 10.4.1 image where possible.

Report actual parser validation separately from text-based validation.

## 13. Runtime Validation

If an authorized and compatible Linux environment is available, first complete PART 02 and PART 03 runtime acceptance.

Then deploy the `ldp` profile and perform the following tests:

1. Verify that isisd, ldpd, and Zebra run on all six provider routers.

2. Verify that exactly six unique IPv4 LDP peer pairs are OPERATIONAL.

3. Inspect LDP discovery, session, and label binding information.

4. Verify dynamic MPLS label distribution.

5. Compare the LIB, FRR MPLS forwarding table, and Linux kernel LFIB entries.

6. Verify that both PEs have dynamically established labeled transport paths to the remote PE loopback.

7. Perform bidirectional PE-to-PE ping tests with explicitly selected source loopback addresses.

8. Verify consistency between IS-IS next-hop information and MPLS label forwarding entries.

9. Verify MPLS ingress push, transit swap, and PHP or explicit-null behavior.

10. Capture actual MPLS packets using an appropriate packet capture tool. Correlate observed labels, source and destination IP addresses, and forwarding entries.

11. Verify that backbone traffic actually uses MPLS forwarding. Successful IP ping tests alone are insufficient.

12. Verify that management, tenant, and CE networks are excluded from the MPLS transport domain.

13. Temporarily disable the P1–P2 link and verify MPLS label forwarding over the alternate path.

14. Safely restore the link and verify that the primary path is used again.

15. Verify safe laboratory teardown.

Use the following commands according to FRRouting 10.4.1 support:

- `show mpls ldp neighbor`
- `show mpls ldp discovery`
- `show mpls ldp ipv4 interface`
- `show mpls ldp ipv4 binding`
- `show mpls table`
- `show ip route isis`
- `ip -f mpls route show`
- `ip -d -4 route show`

Use JSON output where supported. Do not invent unsupported commands or JSON fields.

Restrict packet captures to interfaces belonging to this laboratory.

If packet capture tools are unavailable in the existing image, use a verified and documented alternative. Do not unnecessarily replace the pinned image.

If MPLS packet forwarding or PHP behavior cannot be verified, report the reason. Do not use manual forwarding entries to falsely demonstrate working dynamic MPLS.

Defer comprehensive failover performance measurements to PART 07.

## 14. Runtime Restrictions

If the managed cloud environment imposes rootless Docker, namespace, kernel, or raw socket restrictions:

- Do not attempt to bypass security boundaries.
- Complete static implementation.
- Execute all feasible validation checks.
- Report unavailable tests as BLOCKED or NOT RUN.
- Keep PART 02, PART 03, and PART 04 runtime acceptance criteria open.
- Do not fabricate LDP sessions, label bindings, LFIB entries, ping results, or packet captures.
- Record the actual status in README and ROADMAP.

## 15. Engineering Constraints

- Preserve the repository's private visibility.
- Do not add a license.
- Use English for technical documentation and code comments.
- Do not change existing pinned versions without justification.
- Preserve existing IP addressing and VRF design.
- Do not introduce unnecessary dependencies.
- Do not configure MP-BGP VPNv4 or L3VPN services.
- Do not enable Segment Routing.
- Do not proceed to PART 05.
- Do not automatically merge into main.

## 16. Final Deliverables

Provide a detailed implementation report containing:

- Created and modified files.
- MPLS/LDP architecture.
- Router ID and transport address assignments.
- Per-interface LDP configurations.
- Kernel MPLS requirements.
- Daemon configurations.
- Label allocation approach.
- LIB and LFIB validation methodology.
- Static and actual parser validation results.
- Actual runtime results.
- PASS, FAIL, BLOCKED, and NOT RUN statuses.
- Known technical issues.
- Deferred runtime acceptance criteria.
- Technical prerequisites for PART 05.

Suggested commit message:

`feat: implement traditional MPLS LDP backbone transport`

If supported by the execution environment, create the commit and push it to the `feature/mpls-ldp` branch.

Attempt to create a pull request. If permission is denied, provide the manual pull request link.

Stop after completing the PART 04 scope.