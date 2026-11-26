# PART 04 validation and qualification

## Results on the managed cloud host

| Status | Check | Observed outcome |
| --- | --- | --- |
| PASS | Repository prerequisite | PART 03 reference commit `51933c9` is an ancestor of `main` through PR #3. |
| PASS | Static validation | YAML and PART 02 topology checks, existing IS-IS checks, six LDP router identities, six expected peer pairs, twelve LDP interfaces, /32 policy, daemon and namespace setup scope, Python and shell syntax, and local links. |
| PASS | Offline topology and diagrams | The three profiles passed the Containerlab 0.72.0 schema and each graphed all fourteen links offline. Mermaid parsed all three tracked diagrams. |
| PASS | Pinned integrated parser | The real FRRouting 10.4.1 `vtysh -C` parser accepted all six IS-IS and all six LDP configurations in network-disabled standalone containers. The image's `ldpd --version` reported 10.4.1. |
| PASS | Offline capture tooling | Debian's signed package index and package hashes verified tcpdump 4.99.5 and libpcap 1.10.5. The unpacked tools compiled the Ethernet MPLS/ICMP capture filter offline. In-memory decoder controls detected a wrong label and an unrelated ICMP sequence. |
| FAIL | Running kernel MPLS build options | Linux amd64 6.18.57 reported `# CONFIG_MPLS is not set`. Its `CONFIG_MPLS_ROUTING` and `CONFIG_MPLS_IPTUNNEL` options were absent. |
| BLOCKED | Host preflight | Docker 29.9.2 was rootless. Namespace creation and raw sockets were denied in the task shell. Containerlab 0.72.0, the resource check, and management subnet conflict check passed. |
| PASS | Deployment guards | The `base`, `isis`, and `ldp` deploy commands exited nonzero at preflight. No lab container, management network, or active state was created. Status and destroy reported an empty checkout. |
| NOT RUN | PART 02 and PART 03 deployed acceptance | The full base and IS-IS suites require an authorized, compatible host. |
| NOT RUN | PART 04 deployed acceptance | LDP sessions, dynamic bindings, data-plane labels, wire captures, alternate forwarding, restoration, and teardown of a deployed lab remain open. |

## Run on a qualified host

Run [PART 02 base acceptance](test-plan.md#part-02-base-acceptance), then
[PART 03 IS-IS acceptance](test-plan.md#part-03-is-is-acceptance) and
tear down that deployment. From the same checkout and authorized
administrative shell, use local rootful Docker, the pinned artifacts,
and an MPLS-capable Linux kernel. Install the distribution's host
`tcpdump` and `nsenter` for capture. The pinned FRR image lacks
`tcpdump`. The host capture process enters the owned container's
network namespace through its Docker sandbox path and observes only
inventory backbone interfaces. It saves Ethernet pcap in the checkout
using the pinned image for the containers. Inspect a saved file with
`tcpdump -nn -vvv -r <capture.pcap>`.

```sh
make validate
make validate-frr
make preflight
make deploy PROFILE=ldp
make status
make test-ldp
make destroy
make status
```

`make test-ldp` checks the recorded profile. It retains the shared
addressing, MTU, VRF, neighbor MAC, management isolation, and IS-IS
checks, including all 30 source-loopback tests. The suite exits nonzero
on a failed check or if host capture is blocked.

## Runtime evidence

Evidence goes under `runtime/<token>/ldp-tests-*/`.

| Evidence | Acceptance check |
| --- | --- |
| `show mpls ldp neighbor json` | Twelve directed operational IPv4 records form exactly six unique sessions. Each transport address matches the peer loopback. |
| `show mpls ldp ipv4 discovery detail json`, `show mpls ldp ipv4 interface json` | Each router has its inventory identity and two active backbone ports, with one link hello per port. Targeted discovery is empty. |
| `show mpls ldp ipv4 binding json` | LIB contains the six provider /32s. Each remote FEC has a dynamic local label and a mapping in use from the IS-IS next-hop neighbor. The mapping agrees with that neighbor's local label. |
| `show ip route isis json`, `ip -j -d -4 route show table main`, `ip -j -d nexthop show` | Zebra and Linux select the same backbone gateway and device. The IPv4 route pushes the downstream label when the next hop expects MPLS. An implicit-null next hop leaves the IPv4 route unencapsulated. |
| `show mpls table json`, `ip -j -f mpls route show` | Match the incoming label to the LIB local label and the outgoing action to the downstream label. Confirm the same device and IPv4 gateway in FRR and the Linux LFIB. Confirm the penultimate pop by the absence of a replacement stack in Linux. |
| MPLS sysctls and PCAP | The six providers alone have a nonzero label capacity and backbone input enabled. Outbound captures for each sourced PE ping correlate the exact ICMP identifier and sequence across ingress push, transit swap, and the final IPv4 hop after PHP. |

The suite repeats the transport and capture checks after bringing down
`P1:eth2`, then restores the link in a cleanup block and verifies the
primary path and all six sessions again. Dynamically assigned numeric
labels can coincide on adjacent routers. A swap is established by the
per-hop LFIB action and correlated observed stack. Record the kernel,
image digest, tool versions, route evidence, captures, and cleanup
result. Convergence timing and exhaustive faults belong to PART 07.

## PART 05 readiness

Close the PART 02, PART 03, and [PART 04 criteria](test-plan.md#part-04-mplsldp-acceptance)
on the qualified host. Preserve evidence of bidirectional PE /32
transport, dynamic label installation, actual labeled forwarding and PHP,
management and tenant isolation, alternate forwarding, recovery, and
cleanup. PART 05 can then validate VPNv4 next-hop resolution over the
proven LDP transport and introduce tenant VPN labels and service routing.
