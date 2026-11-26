# PART 02 runtime qualification

## Selected artifacts

| Component | Version and evidence |
| --- | --- |
| Linux | Debian 13, amd64, kernel `6.18.57` observed in the managed cloud task. A compatible VM with authorized network administration is still needed. |
| Docker | Client and server `29.9.2`. The observed daemon is rootless. A standalone container ran with `--network none`, which exercises the image without qualifying host veth wiring. |
| Containerlab | `0.72.0`, commit `60c9eee8a`. The amd64 archive matched upstream SHA-256 `dc2abed956687df276a66e3cd8ce75aac0fc65f16957cc1671a4f64159bd0c4c`. The binary parsed and graphed the topology offline. [Release and checksums](https://github.com/srl-labs/containerlab/releases/tag/v0.72.0) |
| FRRouting | `quay.io/frrouting/frr:10.4.1`. The same Linux image supplies router daemons and the host tools. The amd64 manifest digest is `sha256:f1dd8182ca8ebd76421378702b95d1553fd7285d63db170640eefeb6f989c9dd`. The registry's versioned manifest list advertised that platform digest, and Docker pulled and verified the exact reference. `zebra --version` reported `10.4.1_git`, `ip -Version` reported `iproute2-6.9.0`, and the image's IPv4 loopback ping succeeded. [Registry manifests](https://quay.io/v2/frrouting/frr/manifests/10.4.1) |
| Validation tools | Python `3.12.14` and PyYAML `6.0.3` available in the cloud environment. |

The FRR digest pins the **Linux amd64 platform manifest**, not the multi-arch
index. Containerlab and Docker select the Linux kind for all nodes. The
FRR image's default command starts `watchfrr` on routers using the base
configuration. Test hosts override the command to an idle process and use
the same image's networking tools.

## Observed checks

| Status | Check | Outcome |
| --- | --- | --- |
| PASS | Static source checks | Fourteen devices, fourteen links, twenty-eight unique endpoints, inventory-derived addresses and VRF bindings, deliberate tenant overlap, script syntax, and local documentation references. |
| PASS | Containerlab offline topology parsing | The topology passed the upstream schema and Containerlab 0.72.0 produced fourteen graph edges. |
| PASS | Image and Docker smoke check | Pinned digest pulled. FRR binaries and iproute2 were present. The standalone IPv4 loopback ping passed. |
| PASS | Management conflict guard | Default `10.254.250.0/27` was clear in the observed environment. An override of `172.17.0.0/24` was rejected because Docker's `bridge` uses `172.17.0.0/16`. |
| BLOCKED | Overall host preflight | The rootless Docker daemon does not qualify for this deployment. Namespace creation and raw packet sockets from the task shell returned `Operation not permitted`. |
| PASS | Deployment guard and empty-state commands | The deploy target stopped at preflight without creating lab resources. Status and teardown completed with no recorded deployment. |
| NOT RUN | Namespace mutation probes | Veth, VRF, IPv4 forwarding, MPLS label routing and MPLS IP encapsulation require an authorized network namespace. |
| NOT RUN | Full deployment and base runtime suite | Host compatibility gates prevented creating the fourteen-node lab. Interface wiring, VRF-scoped probes, management isolation, and teardown of a deployed lab remain unverified. |

## Runtime qualification order

Run `make preflight`, `make deploy PROFILE=base`, and `make test-base` on the authorized
target. The preflight checks the behavior of the MPLS router and IP tunnel
features regardless of whether the target kernel builds them in or provides
`mpls_router` and `mpls_iptunnel` as modules. If the kernel does not expose the
needed features, have the host administrator select or configure a compatible
kernel and repeat preflight. Verify resource cleanup with `make destroy`
and repeat the deployment from its tracked inputs. Keep the software versions
and observed results with the acceptance record. Once the base criteria pass
and its resources are removed, use the [PART 03 workflow](isis-validation.md)
to qualify the IS-IS deployment separately. PART 02 and PART 03 runtime
acceptance remain open.
