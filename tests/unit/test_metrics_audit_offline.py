import pytest

from convergence_metrics import probe_metrics
from traffic_probe import Parameters

pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.regression]


def events(*rows):
    return [{"event": kind, "ordinal": ordinal, "mono_ns": millis * 1_000_000}
            for kind, ordinal, millis in rows]


def test_reordered_replies_use_earliest_received_with_duplicate_and_late_reply():
    probes = events(("sent", 1, 10), ("sent", 2, 100), ("sent", 3, 200), ("reply", 3, 210),
                    ("reply", 3, 220), ("reply", 2, 250), ("reply", 1, 1100))
    params = Parameters(.1, 1, .5, 5, .5, 2, 3)
    result = probe_metrics(probes, 0, 300_000_000, 1_300_000_000, params)
    assert (result["first_success_ms"], result["stable_recovery_ms"]) == (210, 250)
    assert (result["sent"], result["lost"], result["duplicates"]) == (3, 1, 1)


def test_first_recovery_and_final_stability_are_distinct_after_repeated_loss():
    probes = events(("sent", 1, 10), ("sent", 2, 100), ("reply", 2, 120), ("sent", 3, 200),
                    ("sent", 4, 300), ("sent", 5, 400), ("reply", 5, 410), ("reply", 4, 450))
    result = probe_metrics(probes, 0, 500_000_000, 1_500_000_000, Parameters(.1, 1, .5, 5, .5, 2, 3))
    assert (result["first_success_ms"], result["stable_recovery_ms"], result["lost"]) == (120, 450, 2)
