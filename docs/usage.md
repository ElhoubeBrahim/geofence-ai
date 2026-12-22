# CLI reference

Geofence searches documented model deployments and evaluates where their processing may occur.
Use `init` to prepare a local catalog, `search` to discover models, and `check` to evaluate specific models.

- [init](#init): download or update the catalog.
- [search](#search): list models or discover processing matches.
- [check](#check): evaluate selected models.
- [models](#models): find the model IDs each cloud uses for a model.
- [Policy files](#policy-files): define processing and storage rules in JSON or YAML.
- [Reports](#reports): interpret results and exit codes.
- [Catalog directories](#catalog-directories): use a custom cache or local dataset.

## init

Download a catalog for subsequent offline searches and checks.

```sh
geofence init [--refresh] [--ref REVISION] [--catalog-dir DIRECTORY]
```

### Options

| Option | Meaning | Default |
| --- | --- | --- |
| `--refresh` | Download a replacement for an existing catalog. | Reuse an existing valid catalog. |
| `--ref REVISION` | Select a repository branch, tag or commit. | `main` |
| `--catalog-dir DIRECTORY` | Choose where to save the catalog. | [Default cache directory](#catalog-directories) |

### Examples

Prepare the default catalog:

```sh
geofence init
```

Update it, or select a particular repository revision:

```sh
geofence init --refresh
geofence init --refresh --ref COMMIT_SHA
```

Replace `COMMIT_SHA` with an actual repository commit. Changing the revision of an existing cache
requires `--refresh`.

### Behavior

The command prints the saved path, placement count and repository commit. All provider files
are validated before the existing cache is replaced; a failed download or invalid dataset leaves
the previous cache intact. An existing valid cache is reused without downloading unless
`--refresh` is supplied.

Downloads require internet access to GitHub, but no cloud credentials. Network errors, GitHub
rate limits or inaccessible revisions cause the command to fail.

Refreshing retrieves the catalog stored at the selected repository revision. It does not make
its underlying evidence newer: source observation dates remain unchanged.

## search

List catalog entries or find models whose documented processing satisfies a geography rule.

```sh
geofence search [QUERY] [--cloud CLOUD] [--jurisdiction GEOGRAPHY]
                [--storage GEOGRAPHY] [--max-age-days DAYS]
                [--policy FILE] [--format FORMAT] [--catalog-dir DIRECTORY]
```

### Options

| Option | Meaning | Default |
| --- | --- | --- |
| `QUERY` | Case-insensitive substring of a model ID, such as `gemini`. | All cataloged models. |
| `--cloud CLOUD` | Restrict results to `azure`, `aws` or `gcp`. Repeat to select multiple clouds. | All three clouds. |
| `--jurisdiction GEOGRAPHY` | Require processing within the specified country or country group. | List entries without evaluating a policy. |
| `--storage GEOGRAPHY` | Also require storage within the specified boundary. Requires a processing rule. | Storage is not checked. |
| `--max-age-days DAYS` | Maximum accepted age of required evidence. Requires a processing rule. | `7` |
| `--policy FILE` | Read geography rules and optional model selections from JSON or YAML. | Use inline options. |
| `--format FORMAT` | Output `text`, `json` or `yaml`. | `text` |
| `--catalog-dir DIRECTORY` | Read a different local catalog. | [Default cache directory](#catalog-directories) |

Do not combine `--policy` with `--cloud`, `--jurisdiction`, `--storage` or `--max-age-days`.
You can still use `QUERY`, `--format` and `--catalog-dir` with a policy file.

### Examples

Find EU-only processing options across all clouds:

```sh
geofence search --jurisdiction EU
```

Restrict discovery to Gemini models on GCP, or to selected clouds:

```sh
geofence search gemini --cloud gcp --jurisdiction EU
geofence search --cloud azure --cloud aws --jurisdiction EU
```

Use a policy file or save a structured report:

```sh
geofence search --policy examples/eu.discovery.yaml --format yaml
geofence search --jurisdiction EU --format json > eu.json
```

List model entries without evaluating a geography rule:

```sh
geofence search gemini --cloud gcp
```

### Results

Geographic discovery groups placements by cloud and model:

- `matches`: confirmed placements satisfying the requested rules and evidence age limit.
- `unknown`: unresolved placements, not confirmed matches.
- `excluded`: placements that violate the rules or are documented as unavailable or retired.

The entry region is where a request or resource is anchored. The processing boundary describes
where inference may occur. An entry region in the EU with global processing or processing outside
EU member countries does not satisfy EU-only processing. Missing or stale evidence never counts
as a confirmed match.

Discovery succeeds when at least one placement matches. If none match, the result is `UNKNOWN`
when any candidate is unresolved or no candidates were found; otherwise it is `BLOCKED` within
the evaluated catalog. Neither outcome establishes worldwide unavailability.

Text displays matches and summarizes unresolved/excluded placements. JSON and YAML include
their full details, reasons and evidence. Without a processing rule, search returns a listing,
not a policy decision.

## check

Evaluate specific model IDs against processing and optional storage rules.

```sh
geofence check --model MODEL_ID --jurisdiction GEOGRAPHY [--cloud CLOUD]
               [--storage GEOGRAPHY] [--max-age-days DAYS]
               [--format FORMAT] [--catalog-dir DIRECTORY]
geofence check --policy FILE [--format FORMAT] [--catalog-dir DIRECTORY]
```

### Options

| Option | Meaning | Default |
| --- | --- | --- |
| `--model MODEL_ID` | Shared model name (for example `claude-sonnet-4-5`) or exact cloud model ID. Repeat to select multiple models. | Required for inline rules. |
| `--jurisdiction GEOGRAPHY` | Permitted processing country or country group. | Required for inline rules. |
| `--cloud CLOUD` | Restrict candidates to `azure`, `aws` or `gcp`. Repeat to select multiple clouds. | All three clouds. |
| `--storage GEOGRAPHY` | Also require storage within the specified boundary. | Storage is not checked. |
| `--max-age-days DAYS` | Maximum accepted age of required evidence. | `7` |
| `--policy FILE` | Read selected models and geography rules from JSON or YAML. | Use inline options. |
| `--format FORMAT` | Output `text`, `json` or `yaml`. | `text` |
| `--catalog-dir DIRECTORY` | Read a different local catalog. | [Default cache directory](#catalog-directories) |

Use either a policy file or inline model/geography options, not both.
A shared model name checks that model on every cloud that offers it; an exact cloud ID checks only
that cloud's model. Use [`models`](#models) to look names up. Unknown names get suggestions.

### Examples

Check a model for EU-only processing:

```sh
geofence check --cloud gcp --model gemini-3.8-flash --jurisdiction EU
```

Also require EU-only storage:

```sh
geofence check --cloud gcp --model gemini-3.8-flash --jurisdiction EU --storage EU
```

Check several models or use a policy file:

```sh
geofence check --cloud gcp --model gemini-3.8-flash --model gemini-2.5-pro --jurisdiction EU
geofence check --policy examples/eu.policy.yaml --format json
```

### Results

Reports include each candidate placement, its decision, reasons and supporting sources.
Each requested model needs at least one allowed placement for that model to be `ALLOWED`.
The overall check is `ALLOWED` only when every requested model has an allowed placement.
If any model is blocked, the overall check is `BLOCKED`; otherwise an unresolved model makes
the overall check `UNKNOWN`. A missing model ID is unknown, not proof of unavailability.

Unlike discovery, checking several models asks whether **each selected model** has a suitable
placement, not whether any model in the catalog does.

Text output shows allowed placements first, in full, with their sources. Unresolved and blocked
placements follow as one summary line per cloud model with their combined reasons. JSON and YAML
contain every placement in full. See [how decisions are made](decisions.md) for the rules.

## models

Show the model IDs each cloud uses for the same model, and how many placements each has.

```sh
geofence models [QUERY] [--cloud CLOUD] [--format FORMAT] [--catalog-dir DIRECTORY]
```

```console
$ geofence models sonnet-4-6
claude-sonnet-4-6 (anthropic)
  aws    anthropic.claude-sonnet-4-6  (53 placements)
  gcp    claude-sonnet-4-6  (4 placements)
  azure  not offered
```

Shared names come from the curated `catalogs/models.json`; IDs are matched only when a maintainer
has confirmed they are the same model, never by name similarity. Models offered by only one cloud,
or not yet confirmed, are listed under "Without a shared name" and are checked by exact ID.
`search` also matches shared names, so `search claude-sonnet-4-5` finds the AWS placements too.
Exit status is `1` when nothing matches.

## Policy files

Both JSON and YAML accept the same fields. A discovery policy can omit model IDs:

```yaml
providers: [azure, aws, gcp]
processing: EU
max_age_days: 7
```

A check policy must select at least one exact model ID:

```yaml
providers: [gcp]
models: [gemini-3.8-flash]
processing: EU
storage: EU
max_age_days: 7
```

| Field | Meaning | Default |
| --- | --- | --- |
| `providers` | Nonempty list of permitted clouds. | `[azure, aws, gcp]` |
| `models` | Exact model IDs. Required for `check`; optional filter for `search`. | All models for discovery. |
| `processing` | Permitted processing boundary. | Required. |
| `storage` | Permitted at-rest boundary. Needs separate storage evidence. | Not checked. |
| `max_age_days` | Nonnegative age limit for required evidence, in days. | `7` |

Geography shortcuts accept `EU`, `EEA`, `APAC`, `UK`, `GLOBAL` or a two-letter country code such as `FR`.
`EU` covers the 27 member countries; `EEA` adds Iceland, Liechtenstein and Norway;
`APAC` covers the Asia Pacific countries with an Azure, AWS or Google Cloud region (AU, HK, ID, IN, JP,
KR, MY, NZ, SG, TH and TW); `UK` aliases `GB`.
`GLOBAL` permits unrestricted geography, but availability and evidence checks still apply.

To define a custom country group, use an explicit boundary:

```json
{
  "providers": ["azure", "aws", "gcp"],
  "processing": {
    "scope": "geography",
    "countries": ["FR", "DE"]
  },
  "max_age_days": 7
}
```

Every documented possible processing country must be permitted. This example accepts
France-only or Germany-only processing, and processing spanning both, but not a wider boundary.

Explicit scopes are `region`, `geography` or `global`. Country-based scopes require a nonempty
country list. Evaluation compares countries, not exact datacenter regions; `region` does not
enforce a particular cloud region. `unknown` is a catalog value, not a permitted policy requirement.

Omitting `storage` leaves storage out of the decision. Increasing `max_age_days` accepts older
evidence; it does not refresh it. Required evidence that is stale or future-dated yields `UNKNOWN`
unless a known violation already makes the placement blocked.

## Reports

### Decisions

| Decision | Meaning |
| --- | --- |
| `ALLOWED` | Required fresh evidence and documented boundaries satisfy the supplied rules. |
| `BLOCKED` | A documented boundary violates a rule, or a placement is unavailable or retired. |
| `UNKNOWN` | A model is absent or required facts/evidence are missing, stale or insufficient. |

A known violation takes precedence over unresolved facts for the same placement.
These decisions apply to documented placement options, not verified running deployments.

### Output formats

All searches and checks support `--format text`, `--format json` and `--format yaml`.
JSON and YAML contain the same information. Reports go to stdout; errors go to stderr.

In a terminal, text reports show `ALLOWED` in green, `BLOCKED` in red and `UNKNOWN` in gray.
Colors are omitted when output is redirected or the `NO_COLOR` environment variable is set.

Discovery reports contain `matches`, `unknown` and `excluded` groups. Check reports contain
individual `results`, `model_statuses` and `missing_models`. Both include the evaluated policy,
evaluation time, placement counts and catalog snapshot note.

`source_region` identifies the entry region. `processing` identifies its documented processing
boundary. `evidence` contains source URLs, observation dates and descriptions of supported claims.
For evaluated reports, `geography_basis` is `processing`; unevaluated listings use `not_evaluated`.

Downloaded catalogs include `catalog_provenance`: repository URL, commit and download time.
Local provider files without provenance report this field as `null`. Download time is not the
date when the evidence was observed.

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Successful initialization/listing, or an allowed discovery/check. |
| `1` | Input, catalog, download or file-access error. |
| `2` | Evaluated candidates are blocked under the requested rules. |
| `3` | The result is unknown. |

## Catalog directories

The default cache is `$XDG_CACHE_HOME/geofence-ai/`, or `~/.cache/geofence-ai/` when
`XDG_CACHE_HOME` is unset. Initialization stores a combined `catalog.json` there.

Use the same custom directory for initialization and subsequent commands:

```sh
geofence init --catalog-dir ./local-cache
geofence search --catalog-dir ./local-cache --jurisdiction EU
geofence check --catalog-dir ./local-cache --model gemini-3.8-flash --jurisdiction EU
```

You can also read the provider files supplied in a repository checkout directly:

```sh
geofence --catalog-dir ./catalogs search --jurisdiction EU
```

`--catalog-dir` works before or after the command. A directory must contain either a combined
`catalog.json` or all three provider files: `azure.json`, `aws.json` and `gcp.json`.
The combined file takes precedence when both forms exist. Initialization refuses to write into
a directory containing provider files; choose a separate cache directory instead.

Search and check make no network requests and need no cloud credentials. They require a local
catalog prepared with `init` or selected with `--catalog-dir`.

## Terminology and limits

| Term | Meaning |
| --- | --- |
| Jurisdiction | Country or country group permitted by your geography rule. |
| Policy | Cloud/model selections, permitted processing/storage boundaries and evidence age limit. |
| Placement | One model/version, entry region and deployment mode combination. |
| Catalog | Dataset of documented placements and their evidence. |
| Snapshot | Serialized catalog with `schema_version`, `placements` and optional `provenance`. |
| Evidence | A dated source supporting availability, processing or storage claims. |

The evaluator checks supplied country rules, not which laws apply or whether a workload is legally
compliant. It does not enforce geography or verify runtime routing.
See [how decisions are made](decisions.md) and [provider catalog notes](providers.md) before
relying on a result.
