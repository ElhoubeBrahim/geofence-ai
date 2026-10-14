import json
from pathlib import Path
from urllib.error import URLError

import pytest

from geofence_ai import Catalog, CatalogSource
from geofence_ai.cache import MAX_DOWNLOAD_BYTES, initialize
from geofence_ai.cli import run

CATALOGS = Path(__file__).resolve().parents[2] / "catalogs"
COMMIT = "a" * 40


def test_provider_catalogs_fit_download_limit():
    assert all(path.stat().st_size < MAX_DOWNLOAD_BYTES for path in CATALOGS.glob("*.json"))


def downloader(url):
    if url.startswith("https://api.github.com/"):
        return json.dumps({"sha": COMMIT})
    assert f"/{COMMIT}/catalogs/" in url
    return (CATALOGS / url.rsplit("/", 1)[-1]).read_text()


def test_init_pins_commit_and_preserves_evidence(tmp_path, monkeypatch):
    calls = []

    def fetch(url):
        calls.append(url)
        return downloader(url)

    monkeypatch.setattr("geofence_ai.cache.download", fetch)
    catalog = initialize(tmp_path)
    assert len(calls) == 5
    assert catalog.snapshot.provenance.commit == COMMIT
    assert catalog.snapshot.placements == Catalog.load_directory(CATALOGS).snapshot.placements
    assert Catalog.load_directory(tmp_path).snapshot == catalog.snapshot
    initialize(tmp_path)
    assert len(calls) == 5


@pytest.mark.parametrize("failure", ["network", "invalid", "wrong-provider", "bad-commit"])
def test_failed_refresh_keeps_previous_cache(tmp_path, monkeypatch, failure):
    monkeypatch.setattr("geofence_ai.cache.download", downloader)
    initialize(tmp_path)
    previous = (tmp_path / "catalog.json").read_bytes()

    def broken(url):
        if failure == "bad-commit":
            return json.dumps({"sha": "not-a-commit"})
        if url.endswith("gcp.json"):
            if failure == "network":
                raise URLError("offline")
            if failure == "wrong-provider":
                return (CATALOGS / "aws.json").read_text()
            return "{}"
        return downloader(url)

    monkeypatch.setattr("geofence_ai.cache.download", broken)
    with pytest.raises((ValueError, URLError)):
        initialize(tmp_path, refresh=True)
    assert (tmp_path / "catalog.json").read_bytes() == previous


def test_missing_cache_explains_initialization(tmp_path):
    with pytest.raises(FileNotFoundError, match="geofence init"):
        Catalog.load_directory(tmp_path)


def test_init_does_not_write_into_canonical_directory():
    with pytest.raises(ValueError, match="separate cache directory"):
        initialize(CATALOGS)


def test_catalog_directory_flag_before_or_after_command(capsys):
    assert run(["--catalog-dir", str(CATALOGS), "search", "nova", "--format", "json"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert run(["search", "nova", "--catalog-dir", str(CATALOGS), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out) == first


def test_provenance_roundtrip():
    source = CatalogSource(
        repository="https://github.com/ElhoubeBrahim/geofence-ai",
        commit=COMMIT,
        downloaded_at="2026-10-14T12:00:00Z",
    )
    catalog = Catalog(Catalog.load_directory(CATALOGS).snapshot.placements, provenance=source)
    assert Catalog.from_json(catalog.to_json()).snapshot.provenance == source
