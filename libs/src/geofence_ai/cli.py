import argparse
import json
import os
import re
import sys
from pathlib import Path

import yaml

from .cache import DEFAULT_REF, default_catalog_dir, initialize
from .catalog import Catalog
from .models import Policy
from .policy import jurisdiction
from .report import discovery_report, report, text_discovery_report, text_report


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="geofence", description="Offline AI residency checks")
    root.add_argument("--catalog-dir", type=Path, default=default_catalog_dir())
    commands = root.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Download the maintained repository catalog")
    init.add_argument(
        "--refresh", action="store_true", help="Replace an existing cache after validation"
    )
    init.add_argument(
        "--ref", default=DEFAULT_REF, help="Repository branch, tag or commit (default: main)"
    )
    search = commands.add_parser("search", help="Search locally cached model placements")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--cloud", action="append", choices=("azure", "aws", "gcp"))
    search.add_argument("--policy", type=Path)
    search.add_argument("--jurisdiction", help="Discover models by processing geography")
    search.add_argument("--storage", help="Optional storage boundary")
    search.add_argument("--max-age-days", type=int)
    search.add_argument("--format", choices=("text", "json", "yaml"), default="text")
    check = commands.add_parser("check", help="Evaluate a JSON/YAML policy or inline conditions")
    check.add_argument("--policy", type=Path)
    check.add_argument("--cloud", action="append", choices=("azure", "aws", "gcp"))
    check.add_argument("--model", action="append")
    check.add_argument(
        "--jurisdiction", help="Processing boundary: EU, EEA, APAC, UK, GLOBAL or country"
    )
    check.add_argument("--storage", help="Optional storage boundary")
    check.add_argument("--max-age-days", type=int)
    check.add_argument("--format", choices=("text", "json", "yaml"), default="text")
    models = commands.add_parser(
        "models", help="Show the model IDs each cloud uses for a model (shared model names)"
    )
    models.add_argument("query", nargs="?", default="", help="Shared name or model ID text")
    models.add_argument("--cloud", action="append", choices=("azure", "aws", "gcp"))
    models.add_argument("--format", choices=("text", "json", "yaml"), default="text")
    for command in (init, search, check, models):
        command.add_argument("--catalog-dir", type=Path, default=argparse.SUPPRESS)
    return root


def read_policy(args: argparse.Namespace) -> Policy:
    models = getattr(args, "model", None)
    if args.policy:
        if any(
            value is not None
            for value in (args.cloud, models, args.jurisdiction, args.storage, args.max_age_days)
        ):
            raise ValueError("Use --policy or inline conditions, not both")
        data = yaml.safe_load(args.policy.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Policy must be a JSON or YAML object")
        for field in ("processing", "storage"):
            if isinstance(data.get(field), str):
                data[field] = jurisdiction(data[field])
        return Policy.model_validate(data)
    if not args.jurisdiction or (args.command == "check" and not models):
        raise ValueError("Provide --policy, or --model and --jurisdiction")
    return Policy(
        models=tuple(models or ()),
        providers=tuple(args.cloud or ("azure", "aws", "gcp")),
        processing=jurisdiction(args.jurisdiction),
        storage=jurisdiction(args.storage) if args.storage else None,
        max_age_days=args.max_age_days if args.max_age_days is not None else 7,
    )


def model_listing(catalog: Catalog, query: str, clouds: list[str] | None) -> dict:
    """Shared names matching the query, plus matching model IDs that have no shared name."""
    providers = tuple(clouds or ("azure", "aws", "gcp"))
    counts: dict[tuple[str, str], int] = {}
    for item in catalog.snapshot.placements:
        if item.provider in providers:
            counts[item.provider, item.model_id] = counts.get((item.provider, item.model_id), 0) + 1
    needle = query.lower()
    shared = []
    for name, family in sorted(catalog.models.models.items()):
        ids = {p: i for p, i in catalog.resolve(name).items() if p in providers}
        texts = [name, *(model_id.lower() for values in ids.values() for model_id in values)]
        if ids and any(needle in text for text in texts):
            shared.append(
                {
                    "model": name,
                    "publisher": family.publisher,
                    "clouds": {
                        provider: [
                            {"id": model_id, "placements": counts[provider, model_id]}
                            for model_id in ids[provider]
                        ]
                        for provider in providers
                        if provider in ids
                    },
                    "not_offered": [provider for provider in providers if provider not in ids],
                }
            )
    named = {
        (provider, model_id)
        for family in catalog.models.models.values()
        for provider, ids in family.ids.items()
        for model_id in ids
    }
    other = [
        {"cloud": provider, "id": model_id, "placements": count}
        for (provider, model_id), count in sorted(counts.items())
        if needle in model_id.lower() and (provider, model_id) not in named
    ]
    return {"query": query, "shared": shared, "cloud_specific": other}


def text_model_listing(value: dict) -> str:
    lines = []
    for entry in value["shared"]:
        lines.append(f"{entry['model']} ({entry['publisher']})")
        for provider, ids in entry["clouds"].items():
            for item in ids:
                lines.append(f"  {provider:<6} {item['id']}  ({item['placements']} placements)")
        for provider in entry["not_offered"]:
            lines.append(f"  {provider:<6} not offered")
    if value["cloud_specific"]:
        if lines:
            lines.append("")
        lines.append("Without a shared name (use the exact ID with --model):")
        for item in value["cloud_specific"]:
            lines.append(f"  {item['cloud']:<6} {item['id']}  ({item['placements']} placements)")
    if not lines:
        lines.append(f"No models match {value['query']!r}.")
    return "\n".join(lines)


# Standard terminal colors for the three decisions: green, red and gray.
STATE_COLORS = {"ALLOWED": "32", "BLOCKED": "31", "UNKNOWN": "90"}
STATE_WORDS = re.compile(r"\b(ALLOWED|BLOCKED|UNKNOWN)\b")


def colorize(text: str) -> str:
    """Color decision words when writing to a terminal, unless NO_COLOR is set."""
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return text
    return STATE_WORDS.sub(lambda m: f"\033[{STATE_COLORS[m.group(1)]}m{m.group(1)}\033[0m", text)


def emit(value: object, output_format: str) -> None:
    if output_format == "json":
        print(json.dumps(value, indent=2))
    elif output_format == "yaml":
        print(yaml.safe_dump(value, sort_keys=False, allow_unicode=True).rstrip())


def run(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "init":
        catalog = initialize(args.catalog_dir, refresh=args.refresh, ref=args.ref)
        print(f"Catalog ready: {args.catalog_dir / 'catalog.json'}")
        print(f"{len(catalog.snapshot.placements)} placements")
        if catalog.snapshot.provenance:
            print(f"Repository commit: {catalog.snapshot.provenance.commit}")
        print("Evidence dates are unchanged. Use init --refresh to request an update.")
        return 0
    catalog = Catalog.load_directory(args.catalog_dir)
    if args.command == "models":
        value = model_listing(catalog, args.query, args.cloud)
        if args.format == "text":
            print(text_model_listing(value))
        else:
            emit(value, args.format)
        return 0 if value["shared"] or value["cloud_specific"] else 1
    if args.command == "search":
        if args.policy or args.jurisdiction:
            value = discovery_report(catalog, read_policy(args), args.query)
            if args.format == "text":
                print(colorize(text_discovery_report(value)))
            else:
                emit(value, args.format)
            return {"ALLOWED": 0, "BLOCKED": 2, "UNKNOWN": 3}[value["status"]]
        if args.storage is not None or args.max_age_days is not None:
            raise ValueError("Geography options require --jurisdiction or --policy")
        placements = tuple(
            item
            for item in catalog.search(args.query)
            if not args.cloud or item.provider in args.cloud
        )
        if args.format == "text":
            for item in placements:
                shared = catalog.family(item)
                print(
                    f"{item.provider} {item.model_id} {item.model_version or ''} "
                    + (f"[{shared}] " if shared and shared != item.model_id else "")
                    + f"entry={item.source_region} {item.deployment_type} "
                    f"processing={item.processing.scope} {','.join(item.processing.countries)}"
                )
            print(f"{len(placements)} placements")
            print(
                "Entry region does not guarantee processing residency; use --jurisdiction to check."
            )
        else:
            emit(
                {
                    "geography_basis": "not_evaluated",
                    "catalog_provenance": (
                        catalog.snapshot.provenance.model_dump(mode="json")
                        if catalog.snapshot.provenance
                        else None
                    ),
                    "notice": "source_region is the entry region, not a processing guarantee",
                    "placements": [item.model_dump(mode="json") for item in placements],
                },
                args.format,
            )
        return 0
    value = report(catalog, read_policy(args))
    if args.format == "text":
        print(colorize(text_report(value)))
    else:
        emit(value, args.format)
    return {"ALLOWED": 0, "BLOCKED": 2, "UNKNOWN": 3}[value["status"]]


def main() -> None:
    try:
        status = run()
    except (OSError, ValueError, yaml.YAMLError) as error:
        print(f"geofence: {error}", file=sys.stderr)
        status = 1
    raise SystemExit(status)
