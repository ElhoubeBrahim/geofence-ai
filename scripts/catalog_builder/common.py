"""Shared helpers for turning provider documentation into catalog placements."""

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from geofence_ai.constants import APAC_COUNTRIES, EU_COUNTRIES

EU = EU_COUNTRIES
APAC = APAC_COUNTRIES
USER_AGENT = "geofence-ai-catalog-builder (+https://github.com/ElhoubeBrahim/geofence-ai)"


class Fetcher:
    """Download documentation pages, optionally saving or replaying them from a cache directory.

    Cached pages live at ``<cache_dir>/<host>/<path>.html`` (``.md`` or ``.md.txt`` for Markdown
    pages) so a run can be inspected or replayed with ``--offline``.
    """

    def __init__(self, cache_dir: Path | None = None, *, offline: bool = False) -> None:
        if offline and cache_dir is None:
            raise ValueError("--offline requires --cache-dir")
        self.cache_dir = cache_dir
        self.offline = offline
        self.pages: dict[str, str] = {}

    def cache_path(self, url: str) -> Path:
        parsed = urlparse(url)
        path = Path(parsed.netloc) / parsed.path.strip("/")
        suffix = ".md" if "accept=text/markdown" in parsed.query else ".html"
        if path.suffix not in (".html", ".md", ".txt"):
            path = path.with_name(path.name + suffix)
        return self.cache_dir / path

    def __call__(self, url: str) -> str:
        if url not in self.pages:
            self.pages[url] = self._read(url)
        return self.pages[url]

    def _read(self, url: str) -> str:
        if self.offline:
            path = self.cache_path(url)
            if not path.is_file():
                raise FileNotFoundError(f"{url} is not cached at {path}; run without --offline")
            return path.read_text(encoding="utf-8", errors="replace")
        text = self._download(url)
        if self.cache_dir is not None:
            path = self.cache_path(url)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return text

    @staticmethod
    def _download(url: str, attempts: int = 3) -> str:
        markdown = url.endswith((".md", ".md.txt")) or "accept=text/markdown" in url
        accept = "text/markdown" if markdown else "text/html"
        request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
        for attempt in range(1, attempts + 1):
            try:
                with urlopen(request, timeout=30) as response:
                    return response.read().decode("utf-8", errors="replace")
            except OSError as error:
                if attempt == attempts:
                    raise OSError(f"Could not download {url}: {error}") from error
                time.sleep(2**attempt)
        raise AssertionError("unreachable")


@dataclass
class Context:
    fetch: Fetcher
    observed_at: str
    # Model IDs already in the committed catalog, so warnings can focus on what is new.
    known_models: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)

    def evidence(self, kind: str, source: str, description: str) -> dict:
        return {
            "kind": kind,
            "source": source,
            "observed_at": self.observed_at,
            "description": description,
        }


def supported(value: str) -> bool:
    low = value.lower()
    return (
        ("supported" in low and "not-supported" not in low and "not supported" not in low)
        or "checkmark" in low
        or "legacy" in low
        # AWS marks available models with a scheduled retirement as just "EOL: <date>".
        or re.match(r"eol:\s*\d{4}-\d{2}-\d{2}", low) is not None
        or value == "✅"
        # The Google Cloud data-residency Markdown marks supported cells "Yes".
        or low == "yes"
    )


def boundary(scope: str = "unknown", countries: tuple[str, ...] | list[str] = ()) -> dict:
    return {"scope": scope, "countries": sorted(set(countries))}


def _safe(value: object) -> str:
    return quote(str(value), safe=".:_-")


def placement(
    provider: str,
    model: str,
    version: str | None,
    region: str,
    mode: str,
    processing: dict,
    evidence: list[dict],
    retirement: str | None = None,
) -> dict:
    key = "/".join(_safe(part) for part in (provider, region, model, version or "-", mode))
    item = {
        "id": key,
        "provider": provider,
        "model_id": model,
        "model_version": version,
        "source_region": region,
        "deployment_type": mode,
        "availability": "listed",
        "processing": processing,
        # Inference placement never establishes where customer data is stored.
        "storage": boundary(),
        "evidence": evidence,
    }
    if retirement:
        item["retirement_at"] = retirement
    return item
