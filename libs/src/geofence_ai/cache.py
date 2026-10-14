import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .catalog import MODELS_FILE, Catalog
from .models import CatalogSource, ModelIndex

REPOSITORY = "ElhoubeBrahim/geofence-ai"
DEFAULT_REF = "main"
MAX_DOWNLOAD_BYTES = 16 * 1024 * 1024
DOWNLOAD_TIMEOUT_SECONDS = 15


def default_catalog_dir() -> Path:
    cache_root = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
    return cache_root / "geofence-ai"


def download(url: str) -> str:
    request = Request(url, headers={"User-Agent": "geofence-ai", "Accept": "application/json"})
    with urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
        data = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise ValueError("Catalog download exceeds the size limit")
    return data.decode("utf-8")


def initialize(
    directory: Path,
    *,
    refresh: bool = False,
    ref: str = DEFAULT_REF,
) -> Catalog:
    target = directory / "catalog.json"
    if target.exists() and not refresh:
        return Catalog.load_directory(directory)
    if any((directory / f"{provider}.json").exists() for provider in ("azure", "aws", "gcp")):
        raise ValueError("Use a separate cache directory, not the canonical provider directory")
    payload = json.loads(
        download(f"https://api.github.com/repos/{REPOSITORY}/commits/{quote(ref, safe='')}")
    )
    commit = payload.get("sha") if isinstance(payload, dict) else None
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Repository response has no valid commit SHA")
    placements = []
    for provider in ("azure", "aws", "gcp"):
        url = f"https://raw.githubusercontent.com/{REPOSITORY}/{commit}/catalogs/{provider}.json"
        snapshot = Catalog.from_json(download(url)).snapshot
        if not snapshot.placements or any(
            item.provider != provider for item in snapshot.placements
        ):
            raise ValueError(
                f"Downloaded {provider} catalog must be nonempty and provider-specific"
            )
        placements.extend(snapshot.placements)
    models = None
    try:
        models = ModelIndex.model_validate_json(
            download(
                f"https://raw.githubusercontent.com/{REPOSITORY}/{commit}/catalogs/{MODELS_FILE}"
            )
        )
    except HTTPError as error:
        if error.code != 404:  # revisions from before shared model names have no models.json
            raise
    catalog = Catalog(
        tuple(placements),
        provenance=CatalogSource(
            repository=f"https://github.com/{REPOSITORY}",
            commit=commit,
            downloaded_at=datetime.now(UTC),
        ),
        models=models,
    )
    models_target = directory / MODELS_FILE
    if models is None:
        models_target.unlink(missing_ok=True)
    else:
        Catalog.write_atomic(models_target, models.model_dump_json(indent=2))
    catalog.save(target)
    return catalog
