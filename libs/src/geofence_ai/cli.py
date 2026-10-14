import argparse
import json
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
    check.add_argument("--jurisdiction", help="Processing boundary: EU, EEA, UK, GLOBAL or country")
    check.add_argument("--storage", help="Optional storage boundary")
    check.add_argument("--max-age-days", type=int)
    check.add_argument("--format", choices=("text", "json", "yaml"), default="text")
    for command in (init, search, check):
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
    if args.command == "search":
        if args.policy or args.jurisdiction:
            value = discovery_report(catalog, read_policy(args), args.query)
            if args.format == "text":
                print(text_discovery_report(value))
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
                print(
                    f"{item.provider} {item.model_id} {item.model_version or ''} "
                    f"entry={item.source_region} {item.deployment_type} "
                    f"processing={item.processing.scope} {','.join(item.processing.countries)}"
                )
            print(f"{len(placements)} placements; curated catalog, not exhaustive")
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
        print(text_report(value))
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
