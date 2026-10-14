import json
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from geofence_ai import Boundary, Catalog, Placement, Policy, evaluate, jurisdiction

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
CORPUS = json.loads((FIXTURES / "policy-cases.json").read_text())
NOW = datetime.fromisoformat(CORPUS["now"])


@pytest.mark.parametrize("case", CORPUS["cases"], ids=lambda case: case["name"])
def test_policy_corpus(case):
    raw = {**CORPUS["placement"], **case["placement"]}
    if "observed_at" in case:
        raw["evidence"] = [{**item, "observed_at": case["observed_at"]} for item in raw["evidence"]]
    placement = Placement.model_validate(raw)
    policy = Policy.model_validate(
        {
            "processing": jurisdiction(case["jurisdiction"]),
            **case.get("policy", {}),
        }
    )
    decision = evaluate(placement, policy, now=NOW)
    assert decision.status == case["expected"]
    assert decision.reasons
    assert decision.evidence == placement.evidence


def test_invalid_policy_and_timezone_are_rejected():
    with pytest.raises(ValidationError):
        Policy(processing=Boundary())
    with pytest.raises(ValidationError):
        Placement.model_validate({**CORPUS["placement"], "retirement_at": "2026-10-01T00:00:00"})
    with pytest.raises(ValidationError):
        jurisdiction("A1")


def test_catalog_roundtrip_and_duplicates():
    placement = Placement.model_validate(CORPUS["placement"])
    original = Catalog((placement,))
    assert Catalog.from_json(original.to_json()).snapshot == original.snapshot
    with pytest.raises(ValidationError):
        Catalog((placement, placement))


def test_diff_ignores_refresh_timestamp_but_tracks_boundaries():
    placement = Placement.model_validate(CORPUS["placement"])
    refreshed = Placement.model_validate(
        {
            **CORPUS["placement"],
            "evidence": [
                {**item, "observed_at": "2026-10-14T10:00:00Z"}
                for item in CORPUS["placement"]["evidence"]
            ],
        }
    )
    assert Catalog((refreshed,)).diff(Catalog((placement,)))["changed"] == []
    changed = placement.model_copy(update={"processing": Boundary(scope="global")})
    assert Catalog((changed,)).diff(Catalog((placement,)))["changed"] == [placement.id]
