# Provider catalogs

Documented AI model availability and processing boundaries for Azure, AWS and GCP:

- `azure.json`
- `aws.json`
- `gcp.json`

Each file contains a `schema_version` and a `placements` array. A placement identifies a
model/version, entry region and deployment mode, with processing/storage boundaries and dated evidence.
Observation dates indicate when supporting sources were checked, not when files were downloaded.

Search these files from the repository root:

```sh
geofence --catalog-dir ./catalogs search --jurisdiction EU
```

See [provider catalog notes](../docs/providers.md), [CLI commands](../docs/usage.md) and
[contribution guidelines](../CONTRIBUTING.md).
