# PART 06 IS-IS SR-MPLS and VPNv4

The `sr-mpls` profile uses the IPv4 IS-IS Level 2 process `CORE` in area
`49.0001`. It uses wide metrics, point-to-point backbone circuits, SPF
algorithm 0, and passive provider loopbacks at metric 0. The primary
PE1–P1–P2–PE2 path costs 30 and the alternate PE1–P3–P4–PE2 path costs 60.
The twelve provider backbone endpoints use MTU 1600 and accept MPLS
packets. Management, PE–CE, and customer LAN interfaces stay outside
the MPLS input and IS-IS SR domain. [SR topology](../diagrams/sr-mpls-topology.mmd)

## Prefix-SID identities

| Router | Advertised prefix | SID index | Nominal label |
| --- | --- | ---: | ---: |
| PE1 | `10.255.0.1/32` | 1 | 16001 |
| PE2 | `10.255.0.2/32` | 2 | 16002 |
| P1 | `10.255.0.11/32` | 11 | 16011 |
| P2 | `10.255.0.12/32` | 12 | 16012 |
| P3 | `10.255.0.13/32` | 13 | 16013 |
| P4 | `10.255.0.14/32` | 14 | 16014 |

The [device inventory](../inventory/devices.yml) defines the prefix and
index. The nominal label is the SRGB lower bound plus the index.
Each provider config applies `segment-routing global-block 16000 23999
local-block 15000 15999`, `segment-routing on`, and
`segment-routing prefix <loopback>/32 index <index>` under `router isis CORE`.
FRR sets the Node flag for a loopback-associated indexed Prefix-SID. The
profile leaves the no-PHP and explicit-null flags clear. The penultimate
router therefore uses the implicit-null action for the outer label.
[FRR 10.4.1 IS-IS manual](https://github.com/FRRouting/frr/blob/frr-10.4.1/doc/user/isisd.rst#segment-routing)

## Label ownership and startup

| Block | Inclusive range | Owner and use |
| --- | --- | --- |
| SRLB | 15000–15999 | IS-IS reserves the block. FRR allocates local Adj-SIDs to active links. |
| SRGB | 16000–23999 | IS-IS reserves the block and computes indexed Prefix-SID labels. |
| Dynamic | 24000–65535 | Zebra allocates chunks for dynamic clients. BGP uses this pool for the per-VRF service labels. |

The [SR inventory](../inventory/segment-routing.yml) defines all three
ranges. The provider network setup applies a 65,536-entry MPLS table
and uniform TTL propagation inside each provider namespace. Its
interface settings are shared with the LDP profiles.

The existing startup gate releases the provider and CE routers after
addressing and VRFs are ready and provider MPLS sysctls have been applied.
For providers, the Zebra launch wrapper applies the read-only label-pool
policy to Zebra and confirms it in the running configuration. The
`isisd` and `bgpd` wrappers wait for that exact live policy before
launching. The pinned `watchfrr` startup and restart jobs use these
wrappers. IS-IS then makes fixed requests for the SRGB and SRLB, while
BGP's dynamic requests are bounded to the separate pool regardless of
client start order. The lab applies each router's read-only integrated
configuration automatically. [Zebra 10.4.1 label manager](https://github.com/FRRouting/frr/blob/frr-10.4.1/zebra/label_manager.c)
and [FRR daemon startup](https://github.com/FRRouting/frr/blob/frr-10.4.1/tools/frrcommon.sh.in)

The shared startup and namespace scripts retain their original paths under
`configs/ldp/`. They apply the wait gate and kernel MPLS settings used by
both transports. [Startup gate](../configs/ldp/start.sh) and
[namespace MPLS settings](../configs/ldp/network.sh)

The dedicated SR daemon files enable `isisd` on all providers and
`bgpd` on the two PEs. Both set `ldpd=no`. The configurations contain
IS-IS SR and, on PEs, the original PART 05 service section. The CEs
reuse the PART 05 static-only configs. The test suite checks running
configuration, processes, TCP/UDP port 646, allocation ownership, and
LFIB origin.

## VPN recursion and label stack

The PEs retain AS 65000, their VPNv4 session over the provider loopbacks,
four RDs, two RTs, exact route policies, and dynamic per-VRF VPN labels.
The remote PE loopback resolves via IS-IS SPF. The installed IS-IS
next hop supplies the outer Prefix-SID, and BGP supplies the inner
VPN label. With the common SRGB, the first transit router can
execute a swap that preserves the numerical outer label. The
penultimate P pops that outer label. The egress PE uses the remaining
service label to select the tenant VRF and sends IPv4 on its access port.
The implementation qualifies this chain using the IS-IS RIB and SR
database, Zebra reservations and MPLS table, Linux FIB and LFIB, and
per-hop packet captures. [VPN service policy](l3vpn-services.md) and
[label stack](../diagrams/sr-mpls-label-stack.mmd)

The [compatibility investigation](compatibility.md#frrouting-1041-sr-mpls-and-vpnv4)
links version-specific code and tests. The [runtime workflow](sr-mpls-validation.md)
records the available evidence and open acceptance criteria.
