# ISP backbone architecture

The lab models a single service provider in private AS **65000**. **PE1**
represents Ankara and **PE2** represents Istanbul. The same physical topology
model serves both transport profiles.

| Layer | Devices | Purpose |
| --- | --- | --- |
| Provider edge | PE1, PE2 | Terminate the tenant VRFs, originate VPN routes, and impose or dispose of MPLS labels |
| Provider core | P1, P2, P3, P4 | Form the IS-IS backbone and forward transport labels |
| Customer edge | CE-A1, CE-A2, CE-B1, CE-B2 | Route between the local customer LAN and its PE attachment |
| Customer endpoint | HOST-A1, HOST-A2, HOST-B1, HOST-B2 | Verify service forwarding and tenant isolation |

## Backbone paths

- The primary path runs PE1 → P1 → P2 → PE2. Each link has a symmetric IS-IS
  metric of 10, for an end-to-end link cost of 30.
- The alternate path runs PE1 → P3 → P4 → PE2. Each link has a symmetric
  metric of 20, for an end-to-end link cost of 60.

The paths share the endpoint PEs only. A failed backbone link or transit router
leaves another backbone path between the PEs. Each PE and its four local data
links are modeled in one city. Customer attachments and PEs are single points of
failure for their local sites, and a single virtualization host can affect both
paths.

## Customer separation

Each PE attaches to one CE per tenant. Each CE attaches to one test host.
Tenant A and tenant B each have one site in each city. Separate PE VRFs bind
the local access ports and control VPN imports. Distinct RDs disambiguate
identical prefixes in the VPNv4 control plane. Tenant-specific RTs control
which VRF imports those routes. The core transit routers hold provider
reachability and MPLS forwarding entries. Customer access and LAN ports carry
unlabeled IPv4.

Data links use `eth1` and higher. The base topology assigns `eth0` to a
dedicated management VRF on an internal Docker bridge, with no forwarding
between management and data planes. The [deployment guide](deployment.md)
describes the isolation configuration and runtime checks.

## Design inputs

The [device inventory](../inventory/devices.yml) maps canonical names to
lowercase runtime names and records tenant and site membership. The
[link inventory](../inventory/links.yml) assigns interfaces and addresses.
The [topology diagram](../diagrams/topology.mmd) shows the fourteen devices and
all data links. Its edge labels list the two interface names in endpoint order.
