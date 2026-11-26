# PART 05 MPLS L3VPN services

The `ldp-vpn` profile adds VPNv4 to the [existing LDP transport](mpls-ldp.md).
PE1 (`10.255.0.1`) and PE2 (`10.255.0.2`) form one iBGP session in AS 65000
over TCP/179 using their provider loopbacks. The neighbor is active only in
IPv4 VPN and sends extended communities. Each PE retains the existing IS-IS
and LDP sections. The four P routers use their LDP configurations, and the
CEs use the base daemons with static-only configurations. All router startup
in this profile waits for the shared interface and VRF setup and the
provider-only MPLS setup. The PEs then start `bgpd` as part of their daemon
profile. [FRRouting 10.4.1 L3VPN documentation](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/bgp.rst#l3vpn-vrfs)

## Tenant policy

| Tenant | VRF | Linux table | PE1 RD | PE2 RD | Import and export RT | Access port |
| --- | --- | ---: | --- | --- | --- | --- |
| A | `tenant-a` | 1001 | `65000:101` | `65000:201` | `65000:100` | `eth3` |
| B | `tenant-b` | 1002 | `65000:102` | `65000:202` | `65000:200` | `eth4` |

Both customers use LAN `192.168.10.0/24` in Ankara and
`192.168.20.0/24` in Istanbul. Their corresponding PE–CE subnets
also overlap. The four RDs distinguish routes for coincident prefixes
in the VPNv4 RIB. An import requires both the tenant RT and an exact
match for one of the two remote service prefixes. Static redistribution
and VPN export share the exact local prefix list for each VRF. Each VPN
RIB is expected to contain four local and four remote NLRIs across
the four RDs. Each tenant VRF imports two remote routes.

The management VRF remains on table 1000 and `eth0`. Tenant and management
tables use their terminal unreachable default, and the provider main table
prohibits the management subnet. PE–CE transit, management, provider,
default, and unrelated service prefixes fall outside the export policy.
P routers forward MPLS transport labels without customer routing state.
[VPN service inventory](../inventory/vpn-services.yml) and [topology](../diagrams/l3vpn-topology.mmd)

## Customer static routes

The [device inventory](../inventory/devices.yml) defines the unique probes,
the [link inventory](../inventory/links.yml) defines all IPv4 next hops,
and the [addressing inventory](../inventory/addressing.yml) defines VRF tables.
The PE routes use FRR staticd with explicit VRF scope. CE routes use staticd in
their own namespaces. Hosts use their existing CE LAN gateways.

| Device | Scoped destination prefixes | Next hop |
| --- | --- | --- |
| PE1 `tenant-a` | `192.168.10.0/24`, `172.31.101.11/32` | CE-A1 `172.16.0.2` |
| PE2 `tenant-a` | `192.168.20.0/24`, `172.31.101.12/32` | CE-A2 `172.16.1.2` |
| PE1 `tenant-b` | `192.168.10.0/24`, `172.31.102.11/32` | CE-B1 `172.16.0.2` |
| PE2 `tenant-b` | `192.168.20.0/24`, `172.31.102.12/32` | CE-B2 `172.16.1.2` |

| CE | Local probe and next hop | Remote LAN and probe | Next hop for remote routes |
| --- | --- | --- | --- |
| CE-A1 | `172.31.101.11/32` via `192.168.10.10` | `192.168.20.0/24`, `172.31.101.12/32` | PE1 `172.16.0.1` |
| CE-A2 | `172.31.101.12/32` via `192.168.20.10` | `192.168.10.0/24`, `172.31.101.11/32` | PE2 `172.16.1.1` |
| CE-B1 | `172.31.102.11/32` via `192.168.10.10` | `192.168.20.0/24`, `172.31.102.12/32` | PE1 `172.16.0.1` |
| CE-B2 | `172.31.102.12/32` via `192.168.20.10` | `192.168.10.0/24`, `172.31.102.11/32` | PE2 `172.16.1.1` |

## Transport and service labels

Each PE exports its provider loopback as the VPN next hop. Its remote PE
resolves that /32 through IS-IS and uses the matching LDP label as the outer
label. `label vpn export allocation-mode per-vrf` and
`label vpn export auto` request a dynamic Zebra label per local VRF. Both
prefixes in a local VRF share its service label. Linux programs an incoming
service label to pop and perform IP forwarding in the owning VRF.

On the first backbone link, a customer packet carries an outer LDP label
and an inner VPN label. The first P router swaps the outer label. The
penultimate P pops it. The egress PE receives the VPN label, pops it, and
looks up the destination in `tenant-a` or `tenant-b`. Each provider retains
65,536 label-table entries. The 1600-byte backbone MTU accommodates the two
four-byte labels alongside a 1500-byte IPv4 packet. The runtime suite checks
that the allocated service labels fit the table and do not collide with local
LDP labels. [Label-stack diagram](../diagrams/l3vpn-label-stack.mmd)

The service layer keeps the VPN next hop, RD, RT, and inner label independent
of how the outer label is resolved. PART 06 can reuse those service policies
after qualifying SR-MPLS as a separate transport.
