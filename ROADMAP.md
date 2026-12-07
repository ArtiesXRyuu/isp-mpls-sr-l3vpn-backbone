# Development roadmap

This table records the ten delivered source-development phases and their
acceptance boundaries. The original phase specifications are historical development records from revision `b4ad46ed6169f2bac456d55ae7c8ef3874a55aef`, not current installation instructions or proof of live acceptance.
For current operation, use the [README](README.md) and [deployment guide](docs/deployment.md).

| Part | Phase | Completion condition | Status |
| --- | --- | --- | --- |
| 01 | Project foundation and architecture | Device and link inventory, addressing, topology diagram, and acceptance criteria agree | Delivered |
| 02 | Runtime qualification and base topology | Pin verified runtime artifacts and qualify a Linux target. Instantiate the fourteen devices and verify all base runtime acceptance checks. | Implemented, runtime blocked in cloud |
| 03 | IS-IS underlay | Form six Level 2 adjacencies and verify loopback reachability and primary and alternate routes. | Implemented, static and integrated parser passed, [runtime blocked in cloud](docs/isis-validation.md) |
| 04 | MPLS/LDP transport | Establish six LDP sessions and verify label forwarding to both PE loopbacks. | Implemented, static and integrated parser passed, [runtime blocked in cloud](docs/mpls-validation.md) |
| 05 | VPNv4 and customer access | Connect both sites for each tenant using MP-BGP, VRFs, and scoped static routes. Prove isolation with overlapping prefixes. | Implemented, static and integrated parser passed, [runtime blocked in cloud](docs/l3vpn-validation.md) |
| 06 | SR-MPLS transport | Validate Prefix-SID forwarding and VPNv4 next-hop resolution using only SR transport labels. | Implemented, static and integrated parser passed, [runtime blocked in cloud](docs/sr-mpls-validation.md) |
| 07 | Resilience and failure testing | Measure link and intermediate-router failover and verify restoration without losing isolation. | Implemented, [runtime blocked in cloud](docs/resilience-validation.md) |
| 08 | Inventory-driven generation | Render deterministic topology and configuration from validated YAML with explicit profile selection. | Implemented, [runtime blocked in cloud](docs/automation-validation.md) |
| 09 | Automated validation | Run inventory, protocol, forwarding, isolation, and failure checks with reproducible results. | Implemented, [runtime blocked in cloud](docs/testing-validation.md) |
| 10 | Reproducibility and project release | Rebuild from a clean target using pinned artifacts and publish instructions and measured results. | Candidate code delivered, live acceptance open |
