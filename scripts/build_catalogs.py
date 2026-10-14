"""Rebuild catalogs/{azure,aws,gcp}.json from official provider documentation.

Examples (from the repository root, with ./libs installed):

    python scripts/build_catalogs.py                      # fetch, rebuild, report changes
    python scripts/build_catalogs.py --provider aws       # one provider only
    python scripts/build_catalogs.py --cache-dir .sources # keep the downloaded pages
    python scripts/build_catalogs.py --cache-dir .sources --offline  # replay saved pages

A provider file is rewritten only when its placements changed, or when its evidence is older
than --refresh-after-days (re-stamping dates of sources that were fetched and parsed in this run).
Exit status: 0 on success, 1 if any provider failed (other providers are still written).
"""

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from geofence_ai import Catalog, Snapshot

from catalog_builder import PROVIDERS
from catalog_builder.aliases import review
from catalog_builder.common import Context, Fetcher

ROOT = Path(__file__).resolve().parent.parent
LIST_LIMIT = 25


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Rebuild the provider catalogs from official documentation.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("\n\n", 1)[1],
    )
    parser.add_argument(
        "--provider",
        action="append",
        choices=sorted(PROVIDERS),
        help="Provider to rebuild (repeatable; default: all)",
    )
    parser.add_argument("--output-dir", type=Path, default=ROOT / "catalogs")
    parser.add_argument(
        "--cache-dir", type=Path, help="Save downloaded pages here (or read them with --offline)"
    )
    parser.add_argument(
        "--offline", action="store_true", help="Read pages from --cache-dir only; no network"
    )
    parser.add_argument(
        "--observed-at",
        help="Evidence timestamp, e.g. 2026-10-14T10:42:25Z (default: now)",
    )
    parser.add_argument(
        "--refresh-after-days",
        type=float,
        default=5,
        help="Re-stamp unchanged catalogs whose evidence is at least this old (default: 5)",
    )
    parser.add_argument(
        "--max-removed",
        type=float,
        default=0.1,
        help="Refuse to write a provider losing more than this share of placements (default 0.1)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Report changes without writing any files"
    )
    parser.add_argument("--summary", type=Path, help="Also write the Markdown report here")
    return parser.parse_args(argv)


def timestamp(value: str | None) -> str:
    moment = datetime.fromisoformat(value) if value else datetime.now(UTC)
    if moment.utcoffset() is None:
        raise ValueError("--observed-at must include a timezone, e.g. a trailing Z")
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def dedupe(provider: str, placements: list[dict], warnings: list[str]) -> list[dict]:
    counts = Counter(item["id"] for item in placements)
    duplicates = sorted(key for key, count in counts.items() if count > 1)
    if duplicates:
        warnings.append(
            f"{provider}: {len(duplicates)} duplicate placement IDs kept once: "
            + ", ".join(duplicates[:LIST_LIMIT])
        )
    return sorted({item["id"]: item for item in placements}.values(), key=lambda x: x["id"])


def describe(processing) -> str:
    if processing.scope in ("global", "unknown"):
        return processing.scope
    countries = processing.countries
    shown = ",".join(countries) if len(countries) <= 5 else f"{len(countries)} countries"
    return f"{processing.scope} {shown}"


def boundary_changes(new: Catalog, old: Catalog, changed: list[str]) -> list[str]:
    lines = []
    old_items = {item.id: item for item in old.snapshot.placements}
    new_items = {item.id: item for item in new.snapshot.placements}
    for key in changed:
        before, after = old_items[key].processing, new_items[key].processing
        if before == after:
            continue
        widened = after.scope == "global" and before.scope != "global"
        widened |= bool(set(after.countries) - set(before.countries)) and before.scope != "global"
        marker = " **(wider)**" if widened else ""
        lines.append(f"`{key}`: {describe(before)} → {describe(after)}{marker}")
    return lines


def bullet_list(title: str, items: list[str]) -> list[str]:
    if not items:
        return []
    lines = [f"<details><summary>{title} ({len(items)})</summary>", ""]
    lines += [f"- {item}" if "`" in item else f"- `{item}`" for item in items[:LIST_LIMIT]]
    if len(items) > LIST_LIMIT:
        lines.append(f"- … and {len(items) - LIST_LIMIT} more")
    return [*lines, "", "</details>", ""]


def oldest_evidence(catalog: Catalog) -> datetime | None:
    dates = [e.observed_at for item in catalog.snapshot.placements for e in item.evidence]
    return min(dates, default=None)


def build_provider(provider: str, args, fetcher: Fetcher, observed_at: str) -> dict:
    target = args.output_dir / f"{provider}.json"
    old = Catalog.load(target) if target.is_file() else Catalog()
    known = {item.model_id for item in old.snapshot.placements}
    ctx = Context(fetcher, observed_at, known_models=known)
    placements = dedupe(provider, PROVIDERS[provider](ctx), ctx.warnings)
    document = {"schema_version": 1, "placements": placements}
    new = Catalog(Snapshot.model_validate(document).placements)
    if not placements or any(item["provider"] != provider for item in placements):
        raise ValueError(f"{provider} build must produce nonempty {provider}-only placements")
    diff = new.diff(old)
    old_count = len(old.snapshot.placements)
    if old_count and len(diff["removed"]) > args.max_removed * old_count:
        raise ValueError(
            f"{provider} would remove {len(diff['removed'])} of {old_count} placements, more than "
            f"--max-removed {args.max_removed:.0%}. A documentation layout change is the likely "
            "cause; check the parser, or rerun with a higher --max-removed if the removal is real."
        )

    oldest = oldest_evidence(old)
    observed = datetime.fromisoformat(observed_at)
    stale = oldest is None or observed - oldest >= timedelta(days=args.refresh_after_days)
    data_changed = any(diff.values())
    if data_changed:
        action = "updated"
    elif stale:
        action = "re-stamped"
    else:
        action = "unchanged"
    if action != "unchanged" and not args.dry_run:
        text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return {
        "model_ids": {item["model_id"] for item in placements},
        "action": action,
        "before": old_count,
        "after": len(placements),
        "diff": diff,
        "boundaries": boundary_changes(new, old, diff["changed"]),
        "warnings": ctx.warnings,
        "oldest": oldest,
    }


def model_name_review(results: dict, output_dir: Path) -> list[str]:
    """Report section for catalogs/models.json: stale mappings and suggested additions."""
    models_path = output_dir / "models.json"
    if not models_path.is_file():
        return []
    models = json.loads(models_path.read_text(encoding="utf-8"))["models"]
    catalog_ids = {}
    for provider in PROVIDERS:
        result = results.get(provider, {})
        if "model_ids" in result:
            catalog_ids[provider] = result["model_ids"]
        elif (output_dir / f"{provider}.json").is_file():
            catalog = Catalog.load(output_dir / f"{provider}.json")
            catalog_ids[provider] = {item.model_id for item in catalog.snapshot.placements}
    stale, suggestions = review(models, catalog_ids)
    if not stale and not suggestions:
        return []
    return [
        "### Shared model names",
        "",
        "Not applied automatically: confirm each one and edit `catalogs/models.json`.",
        "",
        *bullet_list("Mappings to models no longer in the catalog", stale),
        *bullet_list("Possible cross-cloud matches", suggestions),
    ]


def report(results: dict, observed_at: str, sources: int, dry_run: bool, output_dir: Path) -> str:
    lines = [
        "## Catalog refresh",
        "",
        f"Sources checked: {sources} pages at {observed_at}." + (" (dry run)" if dry_run else ""),
        "",
        "| Provider | Result | Placements | Added | Removed | Changed |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for provider, result in results.items():
        if "error" in result:
            lines.append(f"| {provider} | **failed** | – | – | – | – |")
            continue
        diff = result["diff"]
        lines.append(
            f"| {provider} | {result['action']} | {result['before']} → {result['after']} | "
            f"{len(diff['added'])} | {len(diff['removed'])} | {len(diff['changed'])} |"
        )
    lines.append("")
    for provider, result in results.items():
        details = []
        if "error" in result:
            details += [f"**Error:** {result['error']}", ""]
        else:
            if result["action"] == "re-stamped":
                oldest = result["oldest"].strftime("%Y-%m-%d") if result["oldest"] else "none"
                details += [
                    f"No data changes; evidence dates refreshed (oldest was {oldest}).",
                    "",
                ]
            details += bullet_list("Processing boundary changes", result["boundaries"])
            details += bullet_list("Added", result["diff"]["added"])
            details += bullet_list("Removed", result["diff"]["removed"])
            details += bullet_list("Changed", result["diff"]["changed"])
            details += [f"> [!WARNING]\n> {warning}\n" for warning in result["warnings"]]
        if details:
            lines += [f"### {provider}", "", *details]
    lines += model_name_review(results, output_dir)
    lines.append(
        "Review boundary changes against the linked sources before merging. "
        "Rows marked **(wider)** allow processing in more places than before."
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    observed_at = timestamp(args.observed_at)
    fetcher = Fetcher(args.cache_dir, offline=args.offline)
    results = {}
    for provider in args.provider or sorted(PROVIDERS):
        print(f"Building {provider}…", file=sys.stderr)
        try:
            results[provider] = build_provider(provider, args, fetcher, observed_at)
        except Exception as error:  # report every provider, then fail
            results[provider] = {"error": f"{type(error).__name__}: {error}"}
    summary = report(results, observed_at, len(fetcher.pages), args.dry_run, args.output_dir)
    print(summary)
    if args.summary:
        args.summary.write_text(summary, encoding="utf-8")
    return 1 if any("error" in result for result in results.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
