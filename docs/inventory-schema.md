# Inventory schema

The validated model reads a closed schema for eight UTF-8 YAML files.
Mappings use string keys. Duplicate keys, YAML merge keys, unsafe YAML
tags, and unexpected fields are rejected. Integer fields reject Boolean
values. References resolve within the lab design.

| Inventory | Key fields and validation |
| --- | --- |
| [devices.yml](../inventory/devices.yml) | Provider AS, canonical device and lowercase Docker names, allowed roles, location and tenant identities, provider and probe /32s, unique IS-IS NETs and Prefix-SID indexes |
| [links.yml](../inventory/links.yml) | Unique IDs, two known endpoints per link, unique data interfaces, canonical IPv4 addresses and prefixes, routing context, path, and wide IS-IS metric |
| [addressing.yml](../inventory/addressing.yml) | Management subnet, port, VRF and table, MTU by link role, and tenant table IDs. Table IDs are distinct and the management subnet is disjoint from the data plane. |
| [vpn-services.yml](../inventory/vpn-services.yml) | One shared RT per tenant and one unique RD per tenant per PE. Local and remote prefix lists, CE statics, and VRF next hops derive from the device and link inventory. |
| [segment-routing.yml](../inventory/segment-routing.yml) | SPF algorithm, three disjoint label ranges, platform capacity and the valid range for Prefix-SID indexes |
| [failure-scenarios.yml](../inventory/failure-scenarios.yml) | Approved lab links and core routers, expected path and service, rollback rules, and bounded measurement parameters |
| [profiles.yml](../inventory/profiles.yml) | Role-to-variant mapping across five profiles. Variants declare reusable FRR blocks, optional daemons, and whether startup waits for Linux network setup. Compatibility checks enforce PE-only VPNv4 and separate transports. |
| [runtime.yml](../inventory/runtime.yml) | Linux amd64 target, pinned FRR image and platform manifest digest, Containerlab release, Python reference and minimum versions, and IS-IS and MPLS baseline settings |

Each provider IPv4 address is unique within the provider context. The
two tenant contexts have identical access and LAN addressing by design.
A collision within one context, between the provider and a tenant, or
between management and any data network fails validation. The primary
IS-IS path must retain a lower total metric than the alternate path.

The layout is specific to this lab. Adding devices, new roles or other
routing contexts also requires updating the topology invariants,
diagrams and acceptance checks. Inventory values are validated as
structured names, addresses or bounded numbers before rendering. Device
names cannot contain a path separator or command delimiter, and
inventory data cannot supply shell scripts, arbitrary FRR commands, or
destination paths.

```sh
make validate-inventory
make validate
```
