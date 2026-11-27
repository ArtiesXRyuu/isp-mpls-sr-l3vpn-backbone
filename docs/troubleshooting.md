# Troubleshooting and recovery

| Symptom | Check and recovery |
| --- | --- |
| Unsupported distribution or Python version | Read `/etc/os-release` and run `python3 --version`. The bootstrap targets Ubuntu 24.04 amd64 with verified wheels on Python 3.10 and 3.12. |
| An existing venv is incompatible | Use `make setup-check` and inspect `.venv/pyvenv.cfg`. Move the previous project venv aside yourself before running setup using the selected interpreter. |
| Tool checksum mismatch | Preserve the diagnostic. Inspect the source and local copy. Re-obtain the pinned official artifact before retrying. |
| Rootless or remote Docker | Inspect `docker context show` and `docker context inspect`. Use an authorized local rootful daemon on a dedicated VM. |
| Docker data disk or checkout full | Inspect `df -h .` and the local Docker data path reported by `docker info`. Provision adequate capacity without pruning shared resources. |
| MPLS, VRF, or veth unavailable | Inspect the running kernel configuration and use `modinfo mpls_router`, `modinfo mpls_iptunnel`, and `modinfo vrf` to check modular support. Built-in features may appear only in the kernel configuration or `modules.builtin`. Use the authorized module command when the installed kernel provides the modules. |
| Kernel built without MPLS | Use an explicitly administered VM kernel with the required build flags. For Ubuntu, verify the running flavor and corresponding official kernel modules packages against Canonical's package listings. Setup does not replace the kernel or reboot. |
| Management subnet conflict | Inspect `ip -4 route show table all` and the networks on the selected local daemon. Set a disjoint RFC1918 `MGMT_SUBNET` after checking the inventory. |
| Parser or configuration drift | Run `make validate-frr` or `make check-generated REPORT_FORMAT=json`. Review inventory and template changes before synchronizing tracked snapshots. |
| Traffic passes with missing captures or timeouts | Check `tcpdump`, `nsenter`, iputils ping, kernel namespace access, and the per-stage logs. Retain the BLOCKED or FAIL status until real evidence exists. |
| Release gate rejected a receipt | Confirm the checkout is clean and at the same Git revision. Use the owning account on the original host and retain report files, deployment directories, trial captures, and the private key. Run the full campaign again if any evidence is stale, missing, or edited. |

## Recover an interrupted deployment

1. Run `make status` in the original checkout with the same local Docker context.
2. Run `make recover-fault` when status reports a journal. Verify that the recorded interface or route changes were restored.
3. Run `make destroy` only after recovery succeeds. It verifies deployment ownership, the topology snapshot, and removal of the owned resources.
4. Run `make status` again. Preserve logs, state, and the journal if ownership, container identity, or snapshot verification fails.

Recovery checks the journal's deployment token, namespace, and interface
identity. An altered or missing snapshot, restarted target, or foreign
Docker resource requires operator investigation. Keep unrelated resources
untouched. [Lifecycle and recovery details](resilience.md)
