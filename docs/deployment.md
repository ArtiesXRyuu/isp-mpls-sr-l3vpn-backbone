# Deploy the lab

PART 02 defines a fourteen-node Containerlab lab with point-to-point IPv4
links, provider loopbacks, two tenant VRFs per PE, and customer host addressing.
FRRouting runs its base daemons on the routers in all available profiles.
The `isis` profile adds the [IS-IS underlay](isis-underlay.md) on the six
provider routers. The `ldp` profile adds [MPLS/LDP transport](mpls-ldp.md)
to their underlay. The `ldp-vpn` profile adds [VPNv4 and customer services](l3vpn-services.md).
The `sr-mpls` profile runs the same services over [IS-IS SR-MPLS](segment-routing.md).

## Prerequisites

Use an authorized Linux amd64 host or VM with local rootful Docker, the
required kernel networking features, and permissions for Containerlab's host
namespace and veth operations. Install GNU Make, Bash, iproute2, util-linux,
procps, a Python 3.10 or later interpreter with venv support, and Containerlab 0.72.0. Use the verified release
artifact and image in the [qualification record](runtime-qualification.md).
Containerlab's host operations should run from an authorized administrative
shell. The project commands do not invoke privilege escalation.

Install the locked Python dependencies in a virtual environment.
Generation and the offline test suite use PyYAML, Jinja2 and MarkupSafe.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

Activate the environment in the same shell that runs Make, or set
`PYTHON=/absolute/path/to/.venv/bin/python` when invoking Make.
Install tcpdump and iputils for the VPN capture and resilience tests.
The [automation guide](network-automation.md) covers snapshot and
health checks.

Run the commands from the repository root using the same checkout and Docker
daemon throughout the lab lifecycle.

```sh
make validate
make preflight
make deploy PROFILE=base
make status
make test-base
make destroy
```

`make validate` is static and needs no Docker daemon. The topology and
addressing checks run from [the validator](../scripts/validate_topology.py).
`make preflight` tests the host in a disposable namespace and reports blocked
and failed prerequisites. Use `CLAB_BIN=/path/to/containerlab` if the executable
is outside `PATH`. Keep that value available for teardown. Ensure the Docker
data filesystem can hold the image and lab state if it differs from the
checkout filesystem checked by preflight.

`make deploy` defaults to `base`. To qualify PART 03 on the same host,
first complete and destroy the base deployment. Then run
`make deploy PROFILE=isis` and `make test-isis`, followed by `make destroy`.
See the [IS-IS runtime workflow](isis-validation.md).

After qualifying and tearing down the IS-IS deployment, run
`make deploy PROFILE=ldp`, `make test-ldp`, and `make destroy`.
The LDP test uses host `tcpdump` and `nsenter` to record labeled frames
inside the owned provider namespaces. See the [MPLS/LDP runtime workflow](mpls-validation.md).

After qualifying and tearing down that transport-only lab, use
`make deploy PROFILE=ldp-vpn`, `make test-l3vpn`, and `make destroy`.
The VPN test uses the same capture tools plus host iputils `ping` for
DF probes. Its test target requires the recorded `ldp-vpn` profile.
See the [L3VPN runtime workflow](l3vpn-validation.md).

After qualifying and tearing down the LDP VPN lab, run
`make deploy PROFILE=sr-mpls`, `make status`, `make test-sr-mpls`, and
`make destroy`. This profile uses the same host capture and DF tools.
The [SR-MPLS validation workflow](sr-mpls-validation.md) describes the
label reservations, temporary isolation probe routes, and collected evidence.

## Management overrides and scope

The default management subnet is `10.254.250.0/27`. Select a free RFC 1918
block of at least 30 usable addresses when the default conflicts. Both
preflight and deployment check host IPv4 addresses and routes, Docker IPAM
pools, and lab network allocations. The default route is excluded from the
host overlap check.

```sh
export MGMT_SUBNET=10.254.251.0/27
make preflight
make deploy
```

Deployment creates a dedicated internal Docker bridge and renders
[the topology](../topology.clab.yml) into `runtime/` with the chosen subnet,
absolute config bind mounts, and a deployment ownership label. Each
container's `eth0` goes into a management VRF on table 1000. The script removes
the Docker gateway route, disables forwarding on the management interface and
VRF, and prohibits management-subnet routing from the main table. Tenant VRFs
also use an unreachable default to prevent fallback. The four hosts use their
respective CE addresses as their data-plane default gateways. Management access
is available through `docker exec` and between management VRFs on the internal
bridge. The topology publishes no host service ports.

## Status, tests, and cleanup

`make status` shows the active profile and the state of the recorded
deployment's containers and management network. `make test-base` requires
the `base` profile and fails if any node or
interface is missing, a VRF or address differs, a probe reaches the wrong peer,
or the management isolation checks fail. See the [base acceptance matrix](test-plan.md#part-02-base-acceptance).

Lifecycle commands serialize operations in a checkout. The local
`runtime/active.json` records the owning Docker daemon, deployment, and profile.
Older deployment records are treated as `base`. Keep
this file and the rendered topology until cleanup finishes. When deployment
stops partway, inspect with `make status`, then use `make destroy` before
retrying. Teardown checks exact container names, the topology path, and
ownership labels. It passes only owned nodes to Containerlab and removes the
verified internal network by ID. Docker refuses removal if another container
is still attached. Generated diagnostics stay under `runtime/`. A checkout
without a deployment record has nothing to destroy.

## Fault testing and recovery

Use the VPN profiles with `make test-resilience PROFILE=ldp-vpn` or
`make test-resilience PROFILE=sr-mpls SCENARIO=F02`. The runner needs
host iproute2, util-linux `nsenter`, iputils and tcpdump, and access to
raw ICMP and packet sockets in the lab namespaces. The checkout lock
serializes testing, recovery, deployment and destruction.

Use `make compare-resilience` from an empty deployment state. It
qualifies the host, runs one profile per deployment, and destroys
each before switching profiles. Keep report and packet capture files
under the ignored runtime directory. If `make status` shows a pending
journal after interruption, run `make recover-fault`. The journal
lists any resources that require further recovery.

[PART 07 procedure](resilience-validation.md) · [Safety and restart limitations](resilience.md)

## Generated configuration and health

Deploy renders and validates the profile before applying changes. The
active deployment reads from its owned configuration snapshot.
`make status` verifies the snapshot and shows pending fault recovery.
Use `make collect-state` and `make healthcheck` for read-only observations.
The full protocol test remains necessary for each profile.

[Generation and drift](configuration-generation.md) · [Linux acceptance sequence](automation-validation.md)
