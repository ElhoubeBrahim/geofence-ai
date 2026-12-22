# Contributing

Keep changes focused on catalog data and explainable residency rules.
The Python package exposes reusable catalog and policy APIs as well as the `geofence` CLI.

```sh
python -m pip install -e './libs[dev]'
pre-commit install
```

Run checks before submitting changes:

```sh
ruff check libs
ruff format libs
pytest libs/tests
pre-commit run --all-files
```

Tests and pre-commit checks run in separate workflows.

## Layout

```text
catalogs/                         Canonical provider catalogs
libs/pyproject.toml               Python packaging and executable entry points
libs/src/geofence_ai/             Importable library and CLI
libs/tests/                       Python regression tests
scripts/                          Catalog builder (build_catalogs.py)
tests/fixtures/                   Rule cases and hand-verified decisions
examples/                         User-facing JSON/YAML policies
docs/                             Command reference, decision rules and cloud coverage
assets/                           Logo, banners and social preview
```

The Python package reads external catalog files. Use
`geofence --catalog-dir ./catalogs search --jurisdiction EU` for local development.

## Library and CLI boundaries

Keep argument parsing and terminal output in CLI modules. Reuse the catalog, policy and report APIs
for other command-line integrations or services instead of duplicating evaluation rules.
Register executable entry points in `libs/pyproject.toml` under `[project.scripts]`.
Importing the library must not run commands or make network requests.

`init` fetches the root `catalogs/` files from a repository commit. Publish reviewed catalog changes
by committing and pushing them to the chosen repository revision before downloading that revision.

## Fixing a wrong decision

When a result disagrees with the provider's documentation, fix the catalog builder or the
evaluator, then record what the documentation says: one placement in
`tests/fixtures/verified-placements.json`, or a whole `check` or `search` answer in
`tests/fixtures/verified-cases.json`. See [the fixtures guide](tests/fixtures/README.md). The
row then runs on every test run and every catalog refresh.

## Refreshing catalogs

`scripts/build_catalogs.py` rebuilds `catalogs/` from the official provider documentation and
prints a Markdown report of added, removed and changed placements and processing boundary changes.

```sh
python scripts/build_catalogs.py --dry-run                     # report changes only
python scripts/build_catalogs.py --cache-dir .catalog-sources  # rebuild, keeping fetched pages
python scripts/build_catalogs.py --cache-dir .catalog-sources --offline  # replay saved pages
```

A provider file is rewritten only when its placements change or its evidence is at least five
days old (`--refresh-after-days`). Builds that would remove more than 10% of a provider's
placements are refused (`--max-removed`), since that usually means the documentation layout
changed. Region-to-country maps and GCP partner model aliases live in
`scripts/catalog_builder/{azure,aws,gcp}.py`; the report warns when they need new entries.

The [catalog refresh workflow](.github/workflows/catalog-refresh.yml) runs daily and opens or
updates one pull request on `automation/catalog-refresh`. Review processing boundary changes,
especially rows marked **(wider)**, against the linked sources before merging. It can also be run
manually, with an option to refresh evidence dates. For the workflow to open pull requests, enable
"Allow GitHub Actions to create and approve pull requests" in the repository's Actions settings.

`catalogs/models.json` maps one shared model name to the ID each cloud uses. It is edited by hand:
the refresh report suggests possible cross-cloud matches and flags mappings whose models left the
catalog, but only add a mapping after confirming the IDs are the same model (not a different
snapshot, quantized build or variant).

Catalog changes need official source links, honest observation dates and explicit boundaries.
Do not infer processing/storage residency from region names alone.
Update [coverage](docs/providers.md) when adding models/modes, and add
[verified cases](tests/fixtures/README.md) for decisions you checked by hand.
Never commit tokens, cloud credentials or customer data. Contributions use Apache-2.0.
