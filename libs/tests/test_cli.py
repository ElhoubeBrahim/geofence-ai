import json
from datetime import timedelta
from pathlib import Path

import pytest
import yaml

from geofence_ai import Catalog, Policy, discovery_report, jurisdiction, report
from geofence_ai.cli import colorize, main, run
from geofence_ai.constants import APAC_COUNTRIES, EU_COUNTRIES
from geofence_ai.report import text_report

CATALOGS = Path(__file__).resolve().parents[2] / "catalogs"
NOW = max(
    evidence.observed_at
    for item in Catalog.load_directory(CATALOGS).snapshot.placements
    for evidence in item.evidence
)


@pytest.fixture(autouse=True)
def local_catalog(monkeypatch):
    monkeypatch.setattr("geofence_ai.cli.default_catalog_dir", lambda: CATALOGS)


@pytest.mark.parametrize("provider", ["azure", "aws", "gcp"])
def test_root_catalog_has_sourced_placements(provider):
    placements = Catalog.load_directory(CATALOGS).search(provider=provider)
    assert placements
    assert all(item.evidence for item in placements)
    assert all(item.availability == "listed" for item in placements)


def test_catalog_covers_provider_matrices_and_source_blockers():
    catalog = Catalog.load_directory(CATALOGS)
    model_counts = {
        provider: len({item.model_id for item in catalog.search(provider=provider)})
        for provider in ("azure", "aws", "gcp")
    }
    # Floors rather than exact counts so the daily catalog refresh can add models; a parser
    # that silently stops matching a documentation table drops far below these.
    assert all(count >= 90 for count in model_counts.values()), model_counts

    azure_apac = [
        item
        for item in catalog.search(provider="azure")
        if item.deployment_type.startswith("DataZone")
        and item.source_region
        in {"australiaeast", "japaneast", "koreacentral", "southeastasia", "southindia"}
    ]
    assert azure_apac
    assert all(item.processing.countries == APAC_COUNTRIES for item in azure_apac)

    aws_unmapped = [
        item for item in catalog.search(provider="aws") if item.deployment_type == "GEO"
    ]
    assert aws_unmapped
    # Without published destinations, a request is only known to stay in its own geography.
    geographies = {"us": ("US",), "ap": APAC_COUNTRIES}
    assert all(
        item.processing.countries == geographies[item.source_region[:2]] for item in aws_unmapped
    )

    # Cells showing only "EOL: <date>" are available models with a scheduled retirement.
    sonnet = catalog.search("anthropic.claude-sonnet-4-5", provider="aws")
    assert sonnet
    assert all(item.retirement_at is not None for item in sonnet)

    gcp = catalog.search("gemini-3.8-flash", provider="gcp")
    assert any(
        item.source_region == "eu" and item.processing.countries == tuple(sorted(EU_COUNTRIES))
        for item in gcp
    )
    assert any(item.source_region == "global" and item.processing.scope == "global" for item in gcp)


@pytest.mark.parametrize("output", ["json", "yaml", "text"])
def test_cli_policy_and_formats(tmp_path, capsys, monkeypatch, output):
    monkeypatch.setattr(
        "geofence_ai.cli.report", lambda catalog, policy: report(catalog, policy, now=NOW)
    )
    path = tmp_path / "policy.yaml"
    path.write_text("providers: [gcp]\nmodels: [gemini-3.8-flash]\nprocessing: EU\n")
    assert run(["check", "--policy", str(path), "--format", output]) == 0
    rendered = capsys.readouterr().out
    if output == "text":
        assert "ALLOWED" in rendered
        assert "checked" in rendered
    else:
        value = json.loads(rendered) if output == "json" else yaml.safe_load(rendered)
        assert value["status"] == "ALLOWED"
        assert value["results"]
        assert value["policy"]["providers"] == ["gcp"]


def test_check_text_lists_allowed_first_and_summarizes_the_rest():
    catalog = Catalog.load_directory(CATALOGS)
    policy = Policy(models=("claude-sonnet-4-5",), processing=jurisdiction("EU"))
    rendered = text_report(report(catalog, policy, now=NOW))
    allowed = rendered.index("\nAllowed:")
    unresolved = rendered.index("\nUnresolved (not confirmed matches):")
    blocked = rendered.index("\nBlocked by policy:")
    assert allowed < unresolved < blocked
    # Only allowed placements are shown in full; the others are one line per cloud model.
    assert "\nBLOCKED " not in rendered
    assert "\nALLOWED " in rendered[allowed:unresolved]
    for line in rendered[unresolved:].splitlines():
        assert line.count("Processing may occur outside policy") <= 1


def test_unknown_model_is_not_unavailable(capsys):
    assert (
        run(
            [
                "check",
                "--cloud",
                "aws",
                "--model",
                "not-in-catalog",
                "--jurisdiction",
                "EU",
                "--format",
                "json",
            ]
        )
        == 3
    )
    value = json.loads(capsys.readouterr().out)
    assert value["missing_models"] == ["not-in-catalog"]
    assert not value["results"]


def test_storage_is_not_inferred_and_stale_catalog_is_unknown():
    catalog = Catalog.load_directory(CATALOGS)
    policy = Policy(
        models=("gemini-2.5-flash",),
        providers=("gcp",),
        processing=jurisdiction("EU"),
        storage=jurisdiction("EU"),
    )
    assert report(catalog, policy, now=NOW)["status"] == "UNKNOWN"
    assert (
        report(
            catalog,
            policy.model_copy(update={"storage": None}),
            now=NOW + timedelta(days=31),
        )["status"]
        == "UNKNOWN"
    )


def test_azure_only_lists_supported_modes():
    placements = tuple(
        item
        for item in Catalog.load_directory(CATALOGS).search("gpt-5", provider="azure")
        if item.model_id == "gpt-5"
    )
    assert not any(item.deployment_type == "Standard" for item in placements)
    assert any(item.deployment_type == "GlobalStandard" for item in placements)


def test_all_requested_models_need_a_candidate():
    policy = Policy(
        models=("gemini-2.5-flash", "absent"), providers=("gcp",), processing=jurisdiction("EU")
    )
    assert report(Catalog.load_directory(CATALOGS), policy, now=NOW)["status"] == "UNKNOWN"


def test_invalid_input_has_no_report_on_stdout(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["geofence", "check", "--model", "gpt-5"])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 1
    assert not capsys.readouterr().out


def test_policy_cannot_be_combined_with_flags(tmp_path):
    path = tmp_path / "policy.json"
    path.write_text("{}")
    with pytest.raises(ValueError, match="not both"):
        run(["check", "--policy", str(path), "--model", "gpt-5"])


def test_processing_discovery_not_entry_region():
    policy = Policy(processing=jurisdiction("SG"))
    evaluations = Catalog.load_directory(CATALOGS).discover(policy, now=NOW)
    allowed = [item.placement for item in evaluations if item.decision.status == "ALLOWED"]
    assert allowed
    assert all(item.processing.countries == ("SG",) for item in allowed)
    singapore_entries = [
        item
        for item in evaluations
        if item.placement.source_region in ("southeastasia", "ap-southeast-1")
    ]
    assert singapore_entries
    assert any(item.decision.status == "ALLOWED" for item in singapore_entries)
    assert all(
        item.decision.status != "ALLOWED"
        for item in singapore_entries
        if item.placement.processing.countries != ("SG",)
    )


@pytest.mark.parametrize("output", ["json", "yaml", "text"])
def test_discovery_cli_formats(capsys, monkeypatch, output):
    monkeypatch.setattr(
        "geofence_ai.cli.discovery_report",
        lambda catalog, policy, query: discovery_report(catalog, policy, query, now=NOW),
    )
    assert run(["search", "--jurisdiction", "SG", "--format", output]) == 0
    rendered = capsys.readouterr().out
    if output == "text":
        assert "entry=asia-southeast1" in rendered
        assert "processing=region SG" in rendered
        assert "Unresolved (not confirmed matches)" in rendered
    else:
        value = json.loads(rendered) if output == "json" else yaml.safe_load(rendered)
        assert value["geography_basis"] == "processing"
        assert value["policy"]["models"] == []
        assert value["policy"]["providers"] == ["azure", "aws", "gcp"]
        matches = [(item["provider"], item["model_id"]) for item in value["matches"]]
        assert ("gcp", "gemini-2.5-flash") in matches
        assert all(
            placement["placement"]["processing"]["countries"] == ["SG"]
            for item in value["matches"]
            for placement in item["placements"]
        )
        # Every documented boundary is known, so fresh evidence leaves nothing unresolved.
        assert value["unknown"] == []
        assert value["excluded"]


def test_discovery_policy_without_models(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(
        "geofence_ai.cli.discovery_report",
        lambda catalog, policy, query: discovery_report(catalog, policy, query, now=NOW),
    )
    path = tmp_path / "discovery.yaml"
    path.write_text("providers: [gcp]\nprocessing: SG\n")
    assert run(["search", "--policy", str(path), "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert all(
        group["provider"] == "gcp"
        for section in ("matches", "unknown", "excluded")
        for group in data[section]
    )


def test_discovery_unknown_stale_and_query_filters():
    catalog = Catalog.load_directory(CATALOGS)
    policy = Policy(processing=jurisdiction("SG"), providers=("aws", "gcp"))
    missing = discovery_report(catalog, policy, "absent", now=NOW)
    assert missing["status"] == "UNKNOWN"
    assert not missing["matches"]
    stale = discovery_report(catalog, policy, now=NOW + timedelta(days=31))
    assert stale["status"] == "UNKNOWN"
    assert not stale["matches"]
    gemini = discovery_report(catalog, policy, "GEMINI", now=NOW)
    assert all(
        group["provider"] == "gcp"
        for section in ("matches", "unknown", "excluded")
        for group in gemini[section]
    )


def test_search_rejects_unapplied_geography_options():
    with pytest.raises(ValueError, match="require --jurisdiction"):
        run(["search", "--storage", "SG"])


def test_colorize_only_on_terminals_without_no_color(monkeypatch):
    text = "ALLOWED aws\nBLOCKED gcp\nUNKNOWN azure\nUNKNOWNS stay plain"
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr("sys.stdout.isatty", lambda: False)
    assert colorize(text) == text
    monkeypatch.setattr("sys.stdout.isatty", lambda: True)
    colored = colorize(text)
    assert "\033[32mALLOWED\033[0m" in colored
    assert "\033[31mBLOCKED\033[0m" in colored
    assert "\033[90mUNKNOWN\033[0m azure" in colored
    assert "UNKNOWNS stay plain" in colored
    monkeypatch.setenv("NO_COLOR", "1")
    assert colorize(text) == text
