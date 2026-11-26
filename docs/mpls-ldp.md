# PART 04 traditional MPLS/LDP transport

The `ldp` profile adds IPv4 LDP and Linux MPLS forwarding to the
[IS-IS underlay](isis-underlay.md) in provider AS 65000. IS-IS continues
to select the next hop for each provider loopback. The PE-to-PE
primary and alternate path costs are 30 and 60, and the backbone MTU is 1600.

| Router | LDP router ID and IPv4 transport address | LDP discovery and MPLS input |
| --- | --- | --- |
| PE1 | `10.255.0.1` | `eth1` to P1, `eth2` to P3 |
| PE2 | `10.255.0.2` | `eth1` to P2, `eth2` to P4 |
| P1 | `10.255.0.11` | `eth1` to PE1, `eth2` to P2 |
| P2 | `10.255.0.12` | `eth1` to P1, `eth2` to PE2 |
| P3 | `10.255.0.13` | `eth1` to PE1, `eth2` to P4 |
| P4 | `10.255.0.14` | `eth1` to P3, `eth2` to PE2 |

The [device inventory](../inventory/devices.yml) supplies the loopback
addresses. The [link inventory](../inventory/links.yml) supplies the
backbone ports and peer pairs. Each router uses `mpls ldp` with an
explicit `router-id`, `address-family ipv4`, and
`discovery transport-address`. Link discovery uses UDP/646 on the
backbone and sessions use TCP/646 between provider loopbacks.

`CORE-LDP` is an exact-match access list for the six provider /32s.
The local allocation and remote acceptance policies both reference
this list. Management, customer LAN, probe, PE–CE, and backbone
link subnets are outside the label policy. The CE and host daemon
profiles and the management and tenant VRFs retain their base
behavior. Targeted LDP, pseudowires, VPLS, L2VPN, BGP, and Segment
Routing are disabled. [FRRouting 10.4.1 LDP manual](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/ldpd.rst) and [policy CLI](https://github.com/FRRouting/frr/blob/frr-10.4.1/ldpd/ldp_vty_cmds.c)

## Linux forwarding and FRR startup

- Qualify Linux `CONFIG_MPLS`, `CONFIG_MPLS_ROUTING`, and
  `CONFIG_MPLS_IPTUNNEL`, with `mpls_router` and `mpls_iptunnel` built
  in or available and loaded by the host administrator. The preflight
  exercises MPLS label routes, IPv4 MPLS encapsulation, and IPv4
  forwarding in a disposable namespace.
- Each provider namespace in the `ldp` profile sets
  `net.mpls.platform_labels=65536`. This indexes labels through 65535,
  covers the 16000–23999 SRGB planned for a later phase, and gives this
  six-FEC lab room for Zebra's dynamic allocations. The runtime test
  checks the actual local labels against that capacity. The capacity
  setting does not reserve the SRGB in Zebra.
- The [LDP network script](../configs/ldp/network.sh) runs through
  `docker exec`, after the shared interface and VRF setup. It enables
  `net.mpls.conf.<interface>.input` on inventory backbone ports.
  All other MPLS input flags are set to zero. Only provider namespaces
  in the `ldp` deployment receive these settings.
- Each provider mounts its integrated config, daemon config, and
  [startup script](../configs/ldp/start.sh) read-only. The startup script
  waits for a marker created after the network and MPLS settings.
  It then launches the pinned image's `docker-start`, which runs
  `watchfrr`. The image starts or restarts Zebra before its dependent
  daemons. The lab waits for Zebra, mgmtd, staticd, isisd, and ldpd
  VTYs, then applies the integrated file with `vtysh -b`.
- `configs/base/network.sh` is shared by all profiles. The LDP-specific
  script keeps the MPLS operations in the `ldp` provider setup.

## Dynamic labels, TTL, and PHP

Zebra allocates local labels to LDP dynamically in each router. Each router
uses its IS-IS next hop to choose the corresponding downstream binding for
a forwarding equivalence class. No label values are assigned to these FECs
in the tracked configuration.

Labels 0–15 are reserved. The first four are IPv4 explicit-null (0),
Router Alert (1), IPv6 explicit-null (2), and implicit-null (3).
The egress advertises implicit-null for its connected loopback.
Label 3 is a control-plane instruction. At
the penultimate router, Linux removes the label and sends plain IPv4
on the final backbone link. IPv4 explicit-null (label 0) would carry an
actual MPLS header onto that link if explicitly enabled in a future
experiment. The [label-flow diagram](../diagrams/mpls-label-flow.mmd)
shows the expected PE1-to-PE2 actions with default PHP.

`net.mpls.ip_ttl_propagate=1` uses the uniform TTL model in provider
namespaces. MPLS ingress derives the outer TTL from the IP TTL, transit
forwarding decrements it, and the pop restores the remaining TTL to the
IP header. The existing 1600-byte backbone interfaces provide headroom
for the four-byte transport label. [Linux MPLS sysctls](https://docs.kernel.org/networking/mpls-sysctl.html) and [RFC 3032 reserved labels](https://www.rfc-editor.org/rfc/rfc3032#section-2.1)

See the [validation workflow](mpls-validation.md) for live evidence and
PART 05 readiness.
