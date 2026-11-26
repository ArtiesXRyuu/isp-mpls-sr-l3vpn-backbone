# PART 03 validation and qualification

## Results on the managed cloud host

| Status | Check | Outcome |
| --- | --- | --- |
| PASS | `make validate` | PART 02 topology, addressing and VRF checks, six provider FRR files, unique NETs and /32s, six backbone links with twelve IS-IS endpoints, symmetric metrics, protocol and interface scope, diagram inventory, local documentation references, and Python and shell syntax. |
| PASS | Offline topology and diagrams | Both deployment topologies passed the Containerlab 0.72.0 schema and produced the fourteen inventory links offline. Mermaid parsed both tracked diagrams. |
| PASS | `make validate-frr` | The pinned FRRouting 10.4.1 image accepted all six integrated configurations through the real `vtysh -C` parser in network-disabled standalone containers. An unknown command was rejected in a separate parser control. |
| BLOCKED | `isisd -C` daemon dry run | The pinned daemon failed during capability initialization. The managed container lacked `CAP_SYS_ADMIN`. |
| BLOCKED | `make preflight` | Linux amd64 kernel 6.18.57, Containerlab 0.72.0, and Docker 29.9.2 were available. Docker was rootless. Network and mount namespace creation and raw packet sockets were denied in the task shell. The management subnet and resource checks passed. |
| PASS | Deployment guards and empty lifecycle | Both profile deployments exited nonzero at preflight and left no deployment record, lab containers, or management network. Status and teardown reported an empty state. |
| NOT RUN | Veth, VRF, IPv4 forwarding, and MPLS mutation probes | These preflight probes require a disposable network namespace. |
| NOT RUN | PART 02 base runtime acceptance | Preflight prevented the fourteen-node deployment. All deployed-lab acceptance criteria remain open. |
| NOT RUN | PART 03 runtime acceptance | No live adjacency, LSDB, SPF, ping, RIB, FIB, isolation, failover, restoration, or deployed-lab cleanup results were collected. |

## Run on a qualified host

Run the [base qualification](runtime-qualification.md) before deploying
the IS-IS profile. Use the same checkout, Docker daemon, and Containerlab
executable throughout each lab lifecycle.

```sh
make validate
make validate-frr
make preflight
make deploy PROFILE=base
make status
make test-base
make destroy
make status

make deploy PROFILE=isis
make status
make test-isis
make destroy
make status
```

`make validate` needs Python and PyYAML. `make validate-frr` additionally
needs Docker and access to the pinned image. It checks integrated CLI syntax
offline. The runtime suite exercises daemon startup, SPF, and forwarding
with the configured interfaces.

`make status` displays the active profile and `make destroy` uses the
recorded profile and topology. Supplying `PROFILE` on either command requires
it to match an existing deployment. `make test-base` requires `base`.
`make test-isis` requires `isis` and first reruns the same interface,
address, MTU, VRF, neighbor MAC, forwarding, and management isolation checks
with provider-only `isisd` expected. Both test commands exit nonzero for a
failed check.

## Runtime evidence

`make test-isis` records the following output for every provider router
under the deployment's `runtime/<token>/isis-tests-*/` directory.

| Command | Acceptance evidence |
| --- | --- |
| `show isis neighbor json` | Twelve directed records for the expected Level 2 Up neighbors, representing six distinct adjacencies. |
| `show isis database detail json` | The six Level 2 router LSPs, provider backbone /31s and loopback /32s only, with the inventory link metrics and passive /32 metric of 0. |
| `show isis topology level-2 json` | All six providers appear in the IPv4 Level 2 SPF tree. |
| `show ip route isis json` | Every router has five selected and installed remote loopback routes. IS-IS routes contain only provider prefixes. |
| `ip -j -4 route show table main` | Every remote loopback has a Linux IS-IS route with next hop and interface matching Zebra. The earlier base network checks verify that the main table prohibits the management subnet and has no management egress. |
| `ip -j -4 route get <target> from <source>` | Both PE directions use the expected backbone port and gateway, with an FRR metric of 30 during normal operation. |

The suite also records all 30 directed pings using explicit source loopback
addresses. The shared base network checks include positive probes inside the
management VRF and negative probes from the hosts' data ports.

After the steady-state checks, the suite brings down `P1:eth2` on the
P1–P2 link in the owned lab. It checks PE forwarding in both directions
with the alternate gateway and an FRR metric of 60, then restores the link
in a cleanup block and verifies both primary routes and pings again. Each
path check allows up to 60 seconds for the expected route. PART 07 covers
measured convergence, all single-fault cases, and traffic continuity.
Preserve the evidence and record the host, versions, profile, command
results, and cleanup confirmation.

## PART 04 readiness

Close the [PART 02 base criteria](test-plan.md#part-02-base-acceptance) and
the [PART 03 IS-IS criteria](test-plan.md#part-03-is-is-acceptance) with
observations from the qualified host. Preserve proof of PE loopback
reachability over both paths, management and tenant isolation, and the
kernel MPLS preflight results. These are the runtime inputs to MPLS/LDP
implementation and transport-label validation.
