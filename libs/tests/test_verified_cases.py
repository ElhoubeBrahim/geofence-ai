"""Decisions verified by hand against provider documentation, checked against the real catalog.

Each case in tests/fixtures/verified-cases.json gives a policy and the result the provider docs
support. A catalog refresh or code change that contradicts one of them fails here, and the daily
catalog refresh runs these tests before opening its pull request.
"""

import json
from pathlib import Path

import pytest

from geofence_ai import Catalog, Policy, discovery_report, jurisdiction, report

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads((ROOT / "tests" / "fixtures" / "verified-cases.json").read_text())["cases"]


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load_directory(ROOT / "catalogs")


def policy_for(case: dict) -> Policy:
    data = dict(case["policy"])
    for field in ("processing", "storage"):
        if isinstance(data.get(field), str):
            data[field] = jurisdiction(data[field])
    data.setdefault("max_age_days", 36500)
    return Policy.model_validate(data)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_verified_case(catalog, case):
    policy = policy_for(case)
    # With models the case is a check; without, it is a search across the catalog.
    value = report(catalog, policy) if policy.models else discovery_report(catalog, policy)
    assert value["status"] == case["expected"], (
        f"{value['summary']}; docs say: {case.get('why')} {case.get('sources')}"
    )
