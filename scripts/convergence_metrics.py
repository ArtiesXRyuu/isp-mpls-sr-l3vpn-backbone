"""Compute bounded observations from monotonic sample times."""

import math
from statistics import fmean, median


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(fraction * len(ordered)) - 1]


def probe_samples(events, timeout):
    sent = {}
    replies = {}
    duplicates = 0
    for event in events:
        ordinal = event.get("ordinal")
        if event["event"] == "sent":
            sent.setdefault(ordinal, event["mono_ns"])
        elif event["event"] == "reply" and ordinal in sent:
            elapsed = event["mono_ns"] - sent[ordinal]
            if not 0 <= elapsed <= timeout * 1e9:
                continue
            if ordinal in replies:
                duplicates += 1
            else:
                replies[ordinal] = event["mono_ns"]
    return [(ordinal, when, replies.get(ordinal)) for ordinal, when in sorted(sent.items())], duplicates


def stable_sequence(samples, count):
    good = []
    for ordinal, sent, received in samples:
        if received is None or (good and ordinal != good[-1][0] + 1):
            good.clear()
        if received is not None:
            good.append((ordinal, sent, received))
            if len(good) == count:
                return good[0], max(sample[2] for sample in good)
    return None, None


def ms(value):
    return value / 1e6 if value is not None else None


def probe_metrics(events, start, end, observed, params):
    """Only score transmissions whose reply deadline fell within evidence collection."""
    samples, _ = probe_samples(events, params.probe_timeout)
    scored = [s for s in samples if start <= s[1] < end and s[1] + params.probe_timeout * 1e9 <= observed]
    lost = [s for s in scored if s[2] is None]
    rtts = [ms(received - sent) for _, sent, received in scored if received is not None]
    ids = {s[0] for s in scored}
    _, duplicates = probe_samples([e for e in events if e.get("ordinal") in ids], params.probe_timeout)
    first_loss = lost[0][1] if lost else None
    recovery = [s for s in scored if first_loss is None or s[1] > first_loss]
    first = min((reply for _, _, reply in recovery if reply is not None), default=None)
    last_loss = lost[-1][1] if lost else None
    stable_candidates = [s for s in recovery if last_loss is None or s[1] > last_loss]
    stable_first, stable = stable_sequence(stable_candidates, params.stable_probes)
    previous = max((sent for _, sent, received in samples if first_loss is not None
                    and sent < first_loss and received is not None), default=None)
    gaps = [b[1] - a[1] for a, b in zip(scored, scored[1:])]
    return {
        "sent": len(scored), "received": len(rtts), "duplicates": duplicates,
        "lost": len(lost) if scored else None, "loss_percent": 100 * len(lost) / len(scored) if scored else None,
        "rtt_ms": {"min": min(rtts, default=None), "mean": fmean(rtts) if rtts else None,
                   "median": median(rtts) if rtts else None, "max": max(rtts, default=None),
                   "p95": percentile(rtts, 0.95), "p99": percentile(rtts, 0.99) if len(rtts) >= 100 else None},
        "probe_interval_ms": params.interval * 1000, "max_observed_probe_gap_ms": ms(max(gaps, default=None)),
        "interruption": ("missing" if not scored else "no-loss-observed" if not lost else
                         "observed" if stable is not None else "recovery-not-observed"),
        "first_success_ms": ms(first - start) if first is not None else None,
        "stable_recovery_ms": ms(stable - start) if stable is not None else None,
        "first_loss_send_ms": ms(first_loss - start) if first_loss is not None else None,
        "lost_send_span_ms": ms(last_loss - first_loss) if lost else None,
        "bracketing_send_window_ms": ms(stable_first[1] - previous)
        if lost and previous is not None and stable_first is not None else None,
    }


def transition_bounds(samples, field, matches, origin):
    """Bound a state transition using command envelopes, skipping unavailable samples."""
    last_old = None
    for sample in samples:
        state = sample["state"].get(field)
        if state is None:
            continue
        if matches(state):
            return {"lower_ms": ms(last_old - origin) if last_old is not None else None,
                    "upper_ms": ms(sample["finished"]["mono_ns"] - origin)}
        last_old = sample["started"]["mono_ns"]
    return None


def changes(samples, key, origin):
    events = []
    for sample in samples:
        value = sample["state"].get(key)
        if value is not None and (not events or value != events[-1]["state"]):
            events.append({"observed_ms": ms(sample["finished"]["mono_ns"] - origin), "state": value})
    return events
