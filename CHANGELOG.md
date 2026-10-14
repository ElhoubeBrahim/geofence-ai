# Changelog

## 0.1.0 — Unreleased

### Added

- Discover cataloged Azure, AWS and GCP models by permitted processing country or country group.
- Check specific models against processing and optional storage rules using CLI options or
  JSON/YAML policy files.
- Download and update a local catalog with `geofence init` and `geofence init --refresh`;
  search and check offline without cloud credentials.
- Use a custom dataset with `--catalog-dir` or select a repository revision with `init --ref`.
- Export text, JSON or YAML reports with `ALLOWED`, `BLOCKED` and `UNKNOWN` decisions,
  explanations, dated sources and catalog commit information when available.
- Distinguish request entry regions from processing boundaries, with confirmed matches
  separated from unresolved and excluded placements.
- Evaluate catalogs programmatically through the Python library. Requires Python 3.11+.
  placements per cloud model.

### Limitations

- Catalog coverage includes selected models and deployment modes, not every cloud offering.
- Geography checks compare countries, not exact datacenter regions, and do not certify legal compliance.
- Missing, stale or insufficient evidence cannot establish a confirmed match. Storage rules
  require separate evidence; downloading a catalog does not refresh its evidence dates.
