# PART 03 IS-IS underlay

Provider AS 65000 uses a single IPv4 IS-IS instance, `CORE`, in area
`49.0001`. The six providers run Level 2 only, use wide metrics, and form
point-to-point circuits over the six backbone Ethernet links. Their Linux
loopbacks are passive and advertise their existing /32 addresses at metric 0.
Redistribution is disabled. The management and tenant interfaces are outside
the IS-IS process. The CEs and test hosts have no IS-IS daemon.

| Router | Loopback | NET | Backbone interfaces and Level 2 metric |
| --- | --- | --- | --- |
| PE1 | `10.255.0.1/32` | `49.0001.0000.0000.0001.00` | `eth1` to P1 (10), `eth2` to P3 (20) |
| PE2 | `10.255.0.2/32` | `49.0001.0000.0000.0002.00` | `eth1` to P2 (10), `eth2` to P4 (20) |
| P1 | `10.255.0.11/32` | `49.0001.0000.0000.0011.00` | `eth1` to PE1 (10), `eth2` to P2 (10) |
| P2 | `10.255.0.12/32` | `49.0001.0000.0000.0012.00` | `eth1` to P1 (10), `eth2` to PE2 (10) |
| P3 | `10.255.0.13/32` | `49.0001.0000.0000.0013.00` | `eth1` to PE1 (20), `eth2` to P4 (20) |
| P4 | `10.255.0.14/32` | `49.0001.0000.0000.0014.00` | `eth1` to P3 (20), `eth2` to PE2 (20) |

The primary path PE1–P1–P2–PE2 has a link cost of 30. The alternate path
PE1–P3–P4–PE2 costs 60. The expected FRR metric to the opposite PE's loopback
is each path's link cost plus the destination loopback advertisement metric
of 0. Compare the metric in FRR, then check installation, next hop, and
egress in the Linux FIB. The Linux route priority is independent of IS-IS
link metrics. See the [provider diagram](../diagrams/isis-underlay.mmd).

## Configuration and startup

The [device inventory](../inventory/devices.yml) defines the NET and /32
for each router. The [link inventory](../inventory/links.yml) defines each
port, subnet, and bidirectional link metric. The six [FRR configurations](../configs/isis/)
are reviewed as separate files and checked against those inventories by
[the validator](../scripts/validate_isis.py). The existing network script
applies the inventory addresses and the 1600-byte backbone MTU.

- `base` uses the original router mounts and daemon list. It remains the
  default profile and the profile for PART 02 acceptance.
- `isis` changes only the provider nodes' two read-only FRR mounts. CEs
  retain the base mounts. Hosts still run the idle entry command.
- The pinned image uses `watchfrr` with Zebra, `mgmtd`, and `staticd`.
  The provider daemon file adds `isisd` and binds its VTY address to
  loopback. LDP, BGP, and Segment Routing remain disabled.
- The image's startup order makes Zebra available to `isisd`. After
  Containerlab creates the data links and the network script applies
  addresses and VRFs, the deployment script waits for the provider's
  `isisd` VTY and replays its integrated configuration with
  `vtysh -d isisd -b`. The replay reads the mounted file.
- Future routing profiles can supply their own provider daemon and per-node
  configurations while reusing the base topology and Linux network setup.

The FRRouting 10.4.1 interface CLI uses `isis circuit-type level-2-only`
and `isis metric level-2 <metric>`. The runtime suite uses JSON for
neighbors, database details, IPv4 SPF topology, Zebra IS-IS routes, and
Linux route output. [FRRouting 10.4.1 IS-IS documentation](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/isisd.rst)
and [10.4.1 CLI implementation](https://github.com/FRRouting/frr/blob/frr-10.4.1/isisd/isis_cli.c)

Follow the [runtime validation workflow](isis-validation.md) to qualify the
base and IS-IS profiles and record the evidence.
