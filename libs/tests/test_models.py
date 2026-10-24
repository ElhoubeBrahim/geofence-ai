import json
from pathlib import Path
from urllib.error import HTTPError

import pytest
from pydantic import ValidationError

from geofence_ai import Catalog, ModelIndex, Policy, jurisdiction, report
from geofence_ai.cache import initialize
from geofence_ai.cli import run

CATALOGS = Path(__file__).resolve().parents[2] / "catalogs"
NOW = max(
    evidence.observed_at
    for item in Catalog.load_directory(CATALOGS).snapshot.placements
    for evidence in item.evidence
)


@pytest.fixture(scope="module")
def catalog():
    return Catalog.load_directory(CATALOGS)


def test_shared_name_resolves_to_each_cloud_id(catalog):
    assert catalog.resolve("claude-sonnet-4-5") == {
        "aws": ("anthropic.claude-sonnet-4-5-20250929-v1:0",),
        "gcp": ("claude-sonnet-4-5",),
    }
    assert set(catalog.resolve("llama-3.3-70b-instruct")) == {"azure", "aws", "gcp"}


def test_cloud_specific_id_stays_on_its_cloud(catalog):
    assert catalog.resolve("Llama-3.3-70B-Instruct") == {"azure": ("Llama-3.3-70B-Instruct",)}
    assert catalog.resolve("openai.gpt-5.5") == {"aws": ("openai.gpt-5.5",)}
    assert catalog.resolve("not-a-model") == {}


def test_search_matches_shared_names(catalog):
    providers = {item.provider for item in catalog.search("claude-sonnet-4-5")}
    assert providers == {"aws", "gcp"}


def test_report_groups_results_by_requested_name(catalog):
    policy = Policy(models=("claude-sonnet-4-5",), processing=jurisdiction("EU"))
    value = report(catalog, policy, now=NOW)
    clouds = {item["placement"]["provider"] for item in value["results"]}
    assert clouds == {"aws", "gcp"}
    assert set(value["model_statuses"]) == {"claude-sonnet-4-5"}
    assert value["model_resolution"]["claude-sonnet-4-5"]["gcp"] == ["claude-sonnet-4-5"]
    assert all(item["model"] == "claude-sonnet-4-5" for item in value["results"])
    # GCP europe-west1 keeps processing in Belgium, so the model is usable under the policy.
    assert value["model_statuses"]["claude-sonnet-4-5"] == "ALLOWED"


def test_unknown_name_gets_suggestions(catalog):
    policy = Policy(models=("claude-sonet-4-5",), processing=jurisdiction("EU"))
    value = report(catalog, policy, now=NOW)
    assert value["missing_models"] == ["claude-sonet-4-5"]
    assert "claude-sonnet-4-5" in value["suggestions"]["claude-sonet-4-5"]


def test_index_rejects_an_id_under_two_names():
    with pytest.raises(ValidationError, match="listed under both"):
        ModelIndex.model_validate(
            {
                "models": {
                    "a": {"publisher": "x", "ids": {"aws": ["same"]}},
                    "b": {"publisher": "x", "ids": {"aws": ["same"]}},
                }
            }
        )


def test_models_command(capsys):
    assert run(["--catalog-dir", str(CATALOGS), "models", "sonnet-4-5"]) == 0
    output = capsys.readouterr().out
    assert "claude-sonnet-4-5 (anthropic)" in output
    assert "anthropic.claude-sonnet-4-5-20250929-v1:0" in output
    assert "azure  not offered" in output
    assert run(["--catalog-dir", str(CATALOGS), "models", "zzz-none"]) == 1


def test_check_accepts_shared_name(capsys):
    args = ["--catalog-dir", str(CATALOGS), "check", "--model", "gpt-5.5", "--jurisdiction", "US"]
    run(args + ["--format", "json"])
    value = json.loads(capsys.readouterr().out)
    assert set(value["model_resolution"]["gpt-5.5"]) == {"azure", "aws"}


def test_init_without_models_file(tmp_path, monkeypatch):
    def fetch(url):
        if url.startswith("https://api.github.com/"):
            return json.dumps({"sha": "b" * 40})
        if url.endswith("models.json"):
            raise HTTPError(url, 404, "Not Found", None, None)
        return (CATALOGS / url.rsplit("/", 1)[-1]).read_text()

    monkeypatch.setattr("geofence_ai.cache.download", fetch)
    catalog = initialize(tmp_path)
    assert not catalog.models.models
    assert not (tmp_path / "models.json").exists()
