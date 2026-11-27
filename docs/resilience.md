# Network resilience

PART 07 exercises the two existing VPN profiles on their six-router
provider ring. PE1–P1–P2–PE2 costs 30 and PE1–P3–P4–PE2 costs 60. Each
intermediate router has two backbone interfaces. A single backbone link
or core router can be bypassed, but each PE is a single point of failure
for the local sites. A two-path partition disconnects the customer
sites. The management network stays available for lab administration.

[Failover diagram](../diagrams/failover-topology.mmd) ·
[Scenario inventory](../inventory/failure-scenarios.yml) ·
[Runtime test plan](failover-test-plan.md)

## Injection and recovery

The runner acquires the existing deployment lock and validates the VPN
profile, local Docker daemon, deployment token, Containerlab labels,
container membership, and internal management network. It resolves each
target from the checked inventory and verifies the endpoint's namespace,
interface index, IPv4 address, veth type, and unenslaved state. Mutations
execute in an owned container's network namespace and use a bounded
command. There is no free-form Docker container or interface option.

For link failures, the runner administratively disables both inventoried
ends. For core-router isolation, one iproute2 batch disables both data
ports in the core router's namespace. Kernel operations in a batch apply
in order and the fault command's time envelope covers the batch. The
container, daemon processes, and management port remain running.

The runner records the original flags and stores the undo record before
making changes. It uses the same journal for exact temporary CE routes
used to prove negative isolation. It restores the original flags,
including interfaces that started down, and removes only the matching
temporary routes. It restores on errors, timeouts, and SIGINT, SIGTERM,
or SIGHUP. If the runner is forcibly terminated, the journal remains at
`runtime/<token>/fault-recovery.json`. The recovery command reacquires
the lock and verifies the deployment, container start time, namespace
and interface identity before undoing each recorded action. It retains
entries for resources it could not restore. Status exposes the journal
and destroy stops while recovery is pending.

```sh
make status
make recover-fault
make status
```

Schedule one operator or automation per deployment. The checkout lock
coordinates the repository commands. External changes to the same lab
can invalidate the journal's identity checks. If recovery reports a
mismatch, keep the journal and investigate the named resources before
retrying.

## Container restart limitation

F07–F10 are router isolation tests. Docker stop/start is outside the
automation because Containerlab 0.72.0 documents in its Docker runtime
source that added data veth pairs are lost on restart. A replacement
namespace needs the link pairs, addressing, VRFs, management controls,
and MPLS sysctls installed again. The shared MPLS startup script also
waits for the deployment readiness marker before starting FRR. Full
deployment recreates these resources. An in-place core restart would
need to rewire and requalify the affected node and peers.

[Containerlab Docker runtime](https://github.com/srl-labs/containerlab/blob/v0.72.0/runtime/docker/docker.go#L655) ·
[Shared MPLS startup](../configs/ldp/start.sh) · [Deployment code](../scripts/lab.py)

## FRRouting 10.4.1 BFD and TI-LFA assessment

FRR 10.4.1 provides single-hop BFD and IS-IS interface commands
`isis bfd` and `isis bfd profile`. The IS-IS integration updates the
adjacency when a monitored BFD session goes down. BFD needs the
`bfdd` daemon and a suitable session on both peers. This is applicable
to detecting a silent path fault while carrier is up. An administrative
veth shutdown can already notify the adjacent node through link state
and provides limited evidence about BFD detection.

[FRR BFD manual](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/bfd.rst) ·
[IS-IS BFD source](https://github.com/FRRouting/frr/blob/frr-10.4.1/isisd/isis_bfd.c) ·
[IS-IS interface CLI source](https://github.com/FRRouting/frr/blob/frr-10.4.1/isisd/isis_cli.c) ·
[BFD IS-IS topotest](https://github.com/FRRouting/frr/tree/frr-10.4.1/tests/topotests/bfd_isis_topo1)

The release also exposes `isis fast-reroute ti-lfa level-2` with
optional `node-protection` and `link-fallback`. Its repair calculation
uses Prefix-SIDs and Adj-SIDs to build a backup label stack. The ring
offers a disjoint path around any single transit link or core node.
TI-LFA would need checks for the preinstalled repair stack, usable
label depth and headroom for the carried VPN label, and the transition
from local repair to the converged path. It cannot repair a dual-path
partition or protect a customer from loss of its only PE. The LDP
baseline has no SR repair segments.

[FRR IS-IS manual](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/isisd.rst) ·
[TI-LFA implementation](https://github.com/FRRouting/frr/blob/frr-10.4.1/isisd/isis_lfa.c) ·
[TI-LFA topotest](https://github.com/FRRouting/frr/tree/frr-10.4.1/tests/topotests/isis_tilfa_topo1)

BFD and TI-LFA remain disabled. The tagged implementation and upstream
tests establish feature availability. Operation with the pinned image,
this lab's combined VPN forwarding stack, and its Linux kernel requires
a dedicated qualification run. No recovery time guarantee follows from
the CLI or topology.
