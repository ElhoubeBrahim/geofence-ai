"""Placement facts verified by hand against provider documentation, checked against the real catalog.

Each row in tests/fixtures/verified-placements.json records where the provider docs say one
model x region x deployment type processes data. The catalog must agree with every verified row,
and each row also generates a few policies whose expected decision follows from those countries.
Rows with "verified_at": null are drafts and are skipped until someone checks them.
"""

import json
from pathlib import Path

import pytest

from geofence_ai import Catalog, Policy
from geofence_ai.constants import EEA_COUNTRIES, EU_COUNTRIES
from geofence_ai.models import Boundary, Placement
from geofence_ai.policy import evaluate

ROOT = Path(__file__).resolve().parents[2]
ROWS = json.loads((ROOT / "tests" / "fixtures" / "verified-placements.json").read_text())[
    "placements"
]
GROUPS = {"EU": EU_COUNTRIES, "EEA": EEA_COUNTRIES}


def row_id(row: dict) -> str:
    version = f"@{row['model_version']}" if row.get("model_version") else ""
    return f"{row['provider']} {row['model']}{version} {row['region']} {row['deployment_type']}"


def expected_boundary(row: dict) -> str | frozenset[str]:
    """ "GLOBAL", "UNKNOWN", or the set of countries; group names like "EU" are expanded."""
    value = row["processing"]
    if isinstance(value, str):
        return value.upper()
    return frozenset(country for item in value for country in GROUPS.get(item, (item,)))


def actual_boundary(boundary: Boundary) -> str | frozenset[str]:
    # Region vs geography is only a label; the decision depends on the countries.
    if boundary.scope in ("global", "unknown"):
        return boundary.scope.upper()
    return frozenset(boundary.countries)


def matches(catalog: Catalog, row: dict) -> list[Placement]:
    return [
        item
        for item in catalog.snapshot.placements
        if item.provider == row["provider"]
        and item.model_id == row["model"]
        and item.source_region == row["region"]
        and item.deployment_type == row["deployment_type"]
        and row.get("model_version") in (None, item.model_version)
    ]


def variants(row: dict) -> list[tuple[str, Boundary, str]]:
    """Policies to apply to the row, with the decision its documented countries imply."""
    expected = expected_boundary(row)
    if expected == "UNKNOWN":
        return [
            ("EU", Boundary(scope="geography", countries=EU_COUNTRIES), "UNKNOWN"),
            ("GLOBAL", Boundary(scope="global"), "UNKNOWN"),
        ]
    if expected == "GLOBAL":
        return [
            ("EU", Boundary(scope="geography", countries=EU_COUNTRIES), "BLOCKED"),
            ("GLOBAL", Boundary(scope="global"), "ALLOWED"),
        ]
    countries = sorted(expected)
    outside = next(code for code in ("US", "CA", "JP") if code not in expected)
    found = [
        ("exact boundary", Boundary(scope="geography", countries=countries), "ALLOWED"),
        (f"only {outside}", Boundary(scope="region", countries=(outside,)), "BLOCKED"),
        (
            "EU",
            Boundary(scope="geography", countries=EU_COUNTRIES),
            "ALLOWED" if expected <= set(EU_COUNTRIES) else "BLOCKED",
        ),
        ("GLOBAL", Boundary(scope="global"), "ALLOWED"),
    ]
    if len(countries) > 1:
        # Dropping one documented country must block: processing may happen there.
        found.append(
            (
                f"without {countries[0]}",
                Boundary(scope="geography", countries=countries[1:]),
                "BLOCKED",
            )
        )
    return found


def skip_drafts(row: dict) -> None:
    if not row.get("verified_at"):
        pytest.skip("Draft: verify against the sources, then set verified_at")


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load_directory(ROOT / "catalogs")


@pytest.mark.parametrize("row", ROWS, ids=row_id)
def test_catalog_matches_verified_fact(catalog, row):
    skip_drafts(row)
    found = matches(catalog, row)
    if not row["offered"]:
        assert not found, f"Docs say not offered, catalog lists {[item.id for item in found]}"
        return
    assert found, "Docs say offered, catalog has no such placement"
    expected = expected_boundary(row)
    for item in found:
        actual = actual_boundary(item.processing)
        assert actual == expected, (
            f"{item.id}: catalog says {sorted(actual) if isinstance(actual, frozenset) else actual}"
        )


@pytest.mark.parametrize(
    ("row", "name", "boundary", "expected"),
    [
        pytest.param(row, name, boundary, expected, id=f"{row_id(row)} | {name}")
        for row in ROWS
        if row["offered"]
        for name, boundary, expected in variants(row)
    ],
)
def test_policy_variant(catalog, row, name, boundary, expected):
    skip_drafts(row)
    policy = Policy(
        models=(row["model"],),
        providers=(row["provider"],),
        processing=boundary,
        max_age_days=36500,
    )
    found = matches(catalog, row)
    assert found, "Docs say offered, catalog has no such placement"
    for item in found:
        decision = evaluate(item, policy)
        assert decision.status == expected, f"{item.id}: {decision.reasons}"
