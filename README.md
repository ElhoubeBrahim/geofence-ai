# Geofence AI

Check AI model placements against processing and storage geography rules.
Runs offline using bundled Azure, AWS and GCP catalogs. No cloud credentials required.

```sh
python -m pip install ./libs/python
geofence search gemini --cloud gcp
geofence check --cloud gcp --model gemini-2.5-flash --jurisdiction EU
geofence check --policy examples/eu.policy.yaml --format json
```

Reports support `text`, `json` and `yaml`, with decisions, reasons and dated sources.
The catalog is curated, not exhaustive; missing or insufficient evidence returns `UNKNOWN`.
A decision checks your geography rules, not overall legal compliance.

- [CLI and policies](docs/usage.md)
- [Catalog coverage and cloud limitations](docs/providers.md)
- [Python library](libs/python/README.md) · [JavaScript library](libs/js/README.md)
- [Contributing](CONTRIBUTING.md)

Licensed under [Apache-2.0](LICENSE).
