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
apps/web/                         Next.js application
catalogs/                         Canonical provider catalogs
libs/pyproject.toml               Python packaging and executable entry points
libs/src/geofence_ai/             Importable library and CLI
libs/tests/                       Python regression tests
tests/fixtures/                   Policy regression corpus
examples/                         User-facing JSON/YAML policies
docs/                             Command reference and cloud coverage
```

Root npm scripts forward to `apps/web`. The Python package reads external catalog files. Use
`geofence --catalog-dir ./catalogs search --jurisdiction EU` for local development.

## Library and CLI boundaries

Keep argument parsing and terminal output in CLI modules. Reuse the catalog, policy and report APIs
for other command-line integrations or services instead of duplicating evaluation rules.
Register executable entry points in `libs/pyproject.toml` under `[project.scripts]`.
Importing the library must not run commands or make network requests.

`init` fetches the root `catalogs/` files from a repository commit. Publish reviewed catalog changes
by committing and pushing them to the chosen repository revision before downloading that revision.

Catalog changes need official source links, honest observation dates and explicit boundaries.
Do not infer processing/storage residency from region names alone.
Update [coverage](docs/providers.md) when adding models/modes, and add regression cases.
Never commit tokens, cloud credentials or customer data. Contributions use Apache-2.0.
