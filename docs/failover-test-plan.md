# PART 07 failover test plan

All criteria below are open until recorded on an authorized Linux amd64
host with the privileges and dependencies in the
[deployment guide](deployment.md). Qualify the [PART 02–06 baselines](test-plan.md)
first. Run the same fault set and parameters on separate `ldp-vpn` and
`sr-mpls` deployments.

| Scenario | Fault | Expected verified behavior |
| --- | --- | --- |
| F01 | PE1–P1 | Alternate path, 60, VPN service recovers |
| F02 | P1–P2 | Alternate path, 60, VPN service recovers |
| F03 | P2–PE2 | Alternate path, 60, VPN service recovers |
| F04 | PE1–P3 | Primary path, 30, VPN service available |
| F05 | P3–P4 | Primary path, 30, VPN service available |
| F06 | P4–PE2 | Primary path, 30, VPN service available |
| F07 | P1 data-plane isolation | Alternate path, 60, VPN service recovers |
| F08 | P2 data-plane isolation | Alternate path, 60, VPN service recovers |
| F09 | P3 data-plane isolation | Primary path, 30, VPN service available |
| F10 | P4 data-plane isolation | Primary path, 30, VPN service available |
| F11 | P1–P2 and P3–P4 | No PE-to-PE path, verified intersite outage |
| F12 | Stage F11, then restore | Both paths return, primary selected, service recovers |

Each repetition starts with all six Level 2 adjacencies and a verified
primary path. Eight sourced Echo streams run concurrently. Four carry
the overlapping customer LAN flows and four address the paired unique
same-tenant probes. Verify baseline, fault, and restoration snapshots.
For F11 and the staging step of F12, confirm the removal of PE-to-PE
RIB, kernel FIB and transport LFIB entries and uninstalled remote VPN
routes. Evaluate loss after the expected partition takes effect. BGP
can retain a session state or control-plane route until its timers or
next-hop tracking trigger. Use the sampled state and connection counters.

For reachable phases, verify the selected links, metrics, and next hops
in both directions. Check FRR and Linux label actions at the PEs and
transit routers along the selected path. For LDP, correlate the selected
binding with the downstream label and observe discovery and sessions.
For SR, record the SR database and label reservations, check the
transport label against the remote PE Prefix-SID, and verify continued
LDP absence. Check the VPNv4 session, RTs and imports, the service label,
and both labels at ingress, outer-label PHP, and correct LAN delivery
using packet captures. Primary-path preservation is also checked in
polls during alternate-only failures.

In every phase, prove that each unique other-tenant probe is transmitted
and arrives at the source PE's tenant access port, then is rejected by
the ingress lookup and absent at the target host. The CE's matching
temporary host route is removed and checked after each test. Check
that overlapping LAN requests do not appear on the wrong tenant access
interface. Verify policy and the management VRF, interface and rules
against an alternative forwarding path. A wrong-tenant delivery or
import fails the trial under every scenario.

After each fault, restore all recorded changes and independently
qualify the primary path and service. A failed trial terminates the
campaign and leaves pending trials marked NOT RUN. The comparison
removes each deployment before starting the next and keeps the
reports. An incomplete rollback keeps the journal for recovery.

[Scenario inventory](../inventory/failure-scenarios.yml) ·
[Methodology](convergence-methodology.md) · [Validation record](resilience-validation.md)
