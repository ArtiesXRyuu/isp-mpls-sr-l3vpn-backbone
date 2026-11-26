# IPv4 addressing

[Device inventory](../inventory/devices.yml) records router loopbacks, IS-IS
NETs, SR Prefix-SID indexes, and test identities. [Link inventory](../inventory/links.yml)
records both endpoints of every data link. [Runtime settings](../inventory/addressing.yml)
define the default management allocation. Preflight checks any chosen subnet
against host, Docker, and lab networks.

## Provider loopbacks and SIDs

Reserve `10.255.0.0/24` for provider infrastructure identities. Each assigned
`/32` is a router ID and passive IS-IS loopback. PE loopbacks are also the
VPNv4 session endpoints and VPN next hops. Every provider router uses IS-IS
area `49.0001` with a unique system ID and NSEL `00`. In the SR profile,
every router uses SRGB `16000–23999` and algorithm 0. The nominal label is
the SRGB base plus the node index.

| Device | Loopback IPv4 | IS-IS NET | Prefix-SID index | Nominal SR label |
| --- | --- | --- | ---: | ---: |
| PE1 | `10.255.0.1/32` | `49.0001.0000.0000.0001.00` | 1 | 16001 |
| PE2 | `10.255.0.2/32` | `49.0001.0000.0000.0002.00` | 2 | 16002 |
| P1 | `10.255.0.11/32` | `49.0001.0000.0000.0011.00` | 11 | 16011 |
| P2 | `10.255.0.12/32` | `49.0001.0000.0000.0012.00` | 12 | 16012 |
| P3 | `10.255.0.13/32` | `49.0001.0000.0000.0013.00` | 13 | 16013 |
| P4 | `10.255.0.14/32` | `49.0001.0000.0000.0014.00` | 14 | 16014 |

## Data links

Use RFC 3021 `/31` networks inside `10.0.0.0/24` on point-to-point backbone
links. Tenant A and B deliberately reuse all PE–CE and customer LAN networks
at the corresponding sites. Each PE access interface belongs to the indicated
tenant's VRF before addresses are configured. Customer LANs are local
point-to-point Ethernet segments between a CE and its host.

| Link ID | Context | Subnet | Endpoint A | IPv4 A | Endpoint B | IPv4 B |
| --- | --- | --- | --- | --- | --- | --- |
| `bb-pe1-p1` | provider | `10.0.0.0/31` | PE1 `eth1` | `10.0.0.0/31` | P1 `eth1` | `10.0.0.1/31` |
| `bb-p1-p2` | provider | `10.0.0.2/31` | P1 `eth2` | `10.0.0.2/31` | P2 `eth1` | `10.0.0.3/31` |
| `bb-p2-pe2` | provider | `10.0.0.4/31` | P2 `eth2` | `10.0.0.4/31` | PE2 `eth1` | `10.0.0.5/31` |
| `bb-pe1-p3` | provider | `10.0.0.6/31` | PE1 `eth2` | `10.0.0.6/31` | P3 `eth1` | `10.0.0.7/31` |
| `bb-p3-p4` | provider | `10.0.0.8/31` | P3 `eth2` | `10.0.0.8/31` | P4 `eth1` | `10.0.0.9/31` |
| `bb-p4-pe2` | provider | `10.0.0.10/31` | P4 `eth2` | `10.0.0.10/31` | PE2 `eth2` | `10.0.0.11/31` |
| `access-ce-a1` | tenant-a | `172.16.0.0/30` | PE1 `eth3` | `172.16.0.1/30` | CE-A1 `eth1` | `172.16.0.2/30` |
| `lan-host-a1` | tenant-a | `192.168.10.0/24` | CE-A1 `eth2` | `192.168.10.1/24` | HOST-A1 `eth1` | `192.168.10.10/24` |
| `access-ce-a2` | tenant-a | `172.16.1.0/30` | PE2 `eth3` | `172.16.1.1/30` | CE-A2 `eth1` | `172.16.1.2/30` |
| `lan-host-a2` | tenant-a | `192.168.20.0/24` | CE-A2 `eth2` | `192.168.20.1/24` | HOST-A2 `eth1` | `192.168.20.10/24` |
| `access-ce-b1` | tenant-b | `172.16.0.0/30` | PE1 `eth4` | `172.16.0.1/30` | CE-B1 `eth1` | `172.16.0.2/30` |
| `lan-host-b1` | tenant-b | `192.168.10.0/24` | CE-B1 `eth2` | `192.168.10.1/24` | HOST-B1 `eth1` | `192.168.10.10/24` |
| `access-ce-b2` | tenant-b | `172.16.1.0/30` | PE2 `eth4` | `172.16.1.1/30` | CE-B2 `eth1` | `172.16.1.2/30` |
| `lan-host-b2` | tenant-b | `192.168.20.0/24` | CE-B2 `eth2` | `192.168.20.1/24` | HOST-B2 `eth1` | `192.168.20.10/24` |

## VPN identities

The [VPN service inventory](../inventory/vpn-services.yml) defines the RDs
and RTs. Both PEs use the same VRF name and Linux table ID for a given tenant. Route
distinguishers (RDs) are unique per PE and VRF. A tenant imports and exports only
its own route target (RT).

| Tenant | VRF | Linux table ID | PE1 RD | PE2 RD | Import and export RT |
| --- | --- | ---: | --- | --- | --- |
| A | `tenant-a` | 1001 | `65000:101` | `65000:201` | `65000:100` |
| B | `tenant-b` | 1002 | `65000:102` | `65000:202` | `65000:200` |

## Test endpoints and forwarding intent

| Host | LAN IPv4 | Default gateway | Tenant-unique probe IPv4 |
| --- | --- | --- | --- |
| HOST-A1 | `192.168.10.10/24` | `192.168.10.1` | `172.31.101.11/32` |
| HOST-A2 | `192.168.20.10/24` | `192.168.20.1` | `172.31.101.12/32` |
| HOST-B1 | `192.168.10.10/24` | `192.168.10.1` | `172.31.102.11/32` |
| HOST-B2 | `192.168.20.10/24` | `192.168.20.1` | `172.31.102.12/32` |

Each test host uses its LAN gateway and owns its probe address as a
local `/32`. In the [`ldp-vpn` profile](l3vpn-services.md), its CE routes
that `/32` via the host's LAN IPv4 and uses the local PE as the next hop to the
opposite site's LAN and probe routes. On each PE,
tenant-scoped static routes point to the local CE for its LAN and probe
prefixes. Export policy permits exactly those two local prefixes per VRF.
Remote LAN and probe routes arrive over VPNv4. PE–CE transit networks stay
local to their VRFs. Each test host's source address can be selected explicitly
for probe tests.
