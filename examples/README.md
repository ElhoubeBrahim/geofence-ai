# Example policies

These are input policies for checks against the local real-provider catalog. Initialize it once with `geofence init`.
From a checkout you can instead add `--catalog-dir ./catalogs` to each command.

```sh
geofence check --policy examples/eu.policy.yaml --format text
geofence check --policy examples/eu.policy.json --format json
geofence check --policy examples/eu.policy.yaml --format yaml
geofence search --policy examples/eu.discovery.yaml --format text
```

The EU files express the same processing rule for Gemini 3.8 Flash.
`eu.discovery.yaml` searches all cataloged models for EU-only processing.
Omit `models` to discover models; include exact model IDs to check specific models.
Copy one and change `providers`, `models` and allowed countries.
See [policy fields and exit codes](../docs/usage.md).
