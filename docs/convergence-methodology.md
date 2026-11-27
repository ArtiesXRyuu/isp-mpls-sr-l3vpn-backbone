# Convergence measurement

Probes use IPv4 ICMP raw sockets in owned host network namespaces via
util-linux `nsenter`. The default interval is 100 ms and the default
reply deadline is 1 s. During startup the runner checks that iputils,
util-linux and tcpdump are available and that the lab namespace permits
a raw socket. Echo workers bind the inventory source address. Each
stream records the container and namespace, tenant, host, addresses,
ICMP identifier, and a random payload token. The reply must match both
addresses, the identifier, payload token and the ordinal corresponding
to the wire sequence. Missing scheduling slots are skipped, and
duplicate replies do not inflate successful packet counts. Packet
captures and isolated command probes provide separate path evidence.
The same payload token scopes the continuous capture check for
wrong-tenant delivery across both transitions.

## Time and loss

Commands and samples carry monotonic nanoseconds and wall-clock
nanoseconds. Elapsed values use the monotonic clock shared by the host
and lab network namespaces. Wall time is retained for log correlation.
A command interval records initiation and completion. For routing,
separate command envelopes bound each sampled field on each router.
The last sample of the previous state gives a conservative lower bound
from its command start, and the first sample of the new state gives the
upper bound at command completion. A lower bound can predate the fault
command. Missing or failed samples contribute no observations. The
requested poll interval defaults to 500 ms. The actual gap can be
longer under CPU contention or slow Docker, FRR and kernel queries.
Shorter transitions or BGP flaps may fall between polls. BGP connection
counters help identify a flap even when sampled states look unchanged.

The eligibility deadline is 60 seconds from fault or restoration
initiation by default and is configurable up to 300 seconds. Both
phases score the same fixed window relative to their command initiation.
The runner allows the reply deadline to expire for the last send before
scoring. A post-transition evidence check can outlast this scoring
window. A failed or interrupted trial can contain a partial window.

For each flow, loss is the number of scored sends without a timely
reply, and percentage divides that count by scored sends. Report the
minimum, mean, median, maximum, nearest-rank p95, and nearest-rank p99
with at least 100 replies. When nothing was measured the corresponding
JSON values are null and CSV cells are empty.

First success uses the earliest receive timestamp among qualifying timely
replies, even when replies arrive out of send order. Qualifying probes were
sent after the first scored loss, or after the command when there was no
scored loss. Restoration uses its own restore-command timestamp. Stable recovery
is the time by which all five consecutive sends after the last
observed loss have replied. The threshold is configurable. The report
includes the span between lost sends and, where available, the window
between the preceding successful send and the first send of the stable
sequence. These bound sampled activity. They cannot establish the exact
duration of an outage or establish continuous loss between lost samples.
For a no-loss trial the report carries the maximum observed interval
between scored sends and leaves interruption duration empty. A
partition with no stable recovery reports it as unobserved until the
restoration phase. Configuration deadlines are test limits.

## Reports

The live runner writes `report.json`, `report.csv`, and `report.md`
under `runtime/<token>/resilience-live-*/`. Per-trial directories hold
the git SHA, OS/kernel, Docker, Containerlab, FRR and digest, probe
settings and identities, operation timestamps, poll envelopes, routing
and isolation evidence, capture files, and cleanup status. The
comparison writes `comparison.json`, `comparison.csv` and
`comparison.md` along with profile-specific reports under
`runtime/resilience-comparison-*/`.

The default comparison runs F01–F10 three times each with identical
settings and a verified steady state before each trial. The Markdown
comparison shows the median across complete passing trials of the
slowest of the four LAN flows, total scored fault-window loss, and a
separate restoration measure. JSON includes individual bounds, BGP
state and counters, isolation, and sampling gaps. Comparison does not
assign values to an incomplete profile. The runtime directory is
ignored by Git. Offline fixtures use temporary directories outside it.

[Failover acceptance](failover-test-plan.md) · [LDP and SR-MPLS comparison](ldp-vs-sr-mpls.md)
