# geofence-ai

Offline AI model residency checks for Azure, AWS and GCP. Requires Python 3.11+.

```sh
pip install geofence-ai
geofence init
geofence search --jurisdiction EU --format text
geofence check --cloud gcp --model gemini-3.8-flash --jurisdiction EU --format json
```

See the [CLI reference](https://github.com/ElhoubeBrahim/geofence-ai/blob/main/docs/usage.md) for command options, policy files and report formats.

## Python API

```python
from geofence_ai import Catalog, Policy, jurisdiction, report
from geofence_ai.cache import default_catalog_dir

policy = Policy(
    models=("gemini-3.8-flash",),
    providers=("gcp",),
    processing=jurisdiction("EU"),
)
result = report(Catalog.load_directory(default_catalog_dir()), policy)
print(result["status"])
```

`Catalog.search()`, `Catalog.check()` and `evaluate()` expose individual placements and decisions.
`Catalog.discover(policy)` evaluates all matching catalog models; omit `Policy.models` to include
every model. `discovery_report(catalog, policy)` groups confirmed, unknown and excluded placements
by cloud/model. Search policies do not require model IDs; check policies do.
`Catalog.from_json()` accepts the shared snapshot format for programmatic use.
`Catalog.load_directory()` reads either a combined cached `catalog.json` or three provider files,
plus `models.json` when present. `Catalog.resolve(name)` maps a shared model name (or exact ID) to
each cloud's model IDs; policies may use shared names in `Policy.models`.
Downloaded snapshots include repository commit provenance, without changing evidence dates.

See [policy documentation](https://github.com/ElhoubeBrahim/geofence-ai/blob/main/docs/usage.md) and [coverage](https://github.com/ElhoubeBrahim/geofence-ai/blob/main/docs/providers.md).
