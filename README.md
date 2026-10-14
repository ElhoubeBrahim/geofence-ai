<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/banner-dark.svg">
  <img alt="Geofence AI: know where your AI models are allowed to run" src="assets/brand/banner-light.svg" width="100%">
</picture>

Find AI model deployments that satisfy your processing geography rules across Azure, AWS and GCP.
Reports distinguish the entry region from the processing boundary and include supporting sources.

## Quick start

Requires Python 3.11+. From the repository root:

```sh
python -m pip install ./libs
geofence init
geofence search --jurisdiction EU
```

This finds cataloged models with documented EU-only processing. No cloud credentials are needed.

Check a specific model or save a report:

```sh
geofence check --cloud gcp --model gemini-3.8-flash --jurisdiction EU
geofence search --jurisdiction EU --format json > eu.json
```

Run `geofence init --refresh` to update your local catalog. Search and checks run offline.
Results depend on evidence freshness and do not certify legal compliance.

## Where processing happens

The region you call is often not where your prompts are processed. Global deployments can run
anywhere, and some locations don't document their boundary at all:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/charts/processing-boundaries-dark.svg">
  <img alt="Share of cataloged placements per cloud by processing boundary: one country, country group, global or undocumented" src="assets/charts/processing-boundaries-light.svg" width="640">
</picture>

## Learn more

- [Command reference and policy files](docs/usage.md)
- [How decisions are made](docs/decisions.md)
- [Provider catalog notes](docs/providers.md)
- [Python library](libs/README.md)
- [Example policies](examples/README.md) · [Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md)

Licensed under [Apache-2.0](LICENSE).
