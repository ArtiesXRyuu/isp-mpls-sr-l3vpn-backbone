"""Classify the three original unittest suites without modifying their tests."""

import pytest


SUITES = {
    "test_automation_offline.py": "security",
    "test_sr_mpls_offline.py": "isolation",
    "test_resilience_offline.py": "resilience",
}


def pytest_collection_modifyitems(items):
    for item in items:
        category = SUITES.get(item.path.name)
        if category:
            for marker in ("unit", "offline", "regression", category):
                item.add_marker(getattr(pytest.mark, marker))
