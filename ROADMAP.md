# Roadmap

Geofence aims to let a team say "model X, this much throughput, processing must stay in
jurisdiction Z" and get a deployment that stays inside that boundary, including when something
fails.

The first release answers the question everything else depends on: **where can this model legally
run?** This page lists what comes next. Phases are ordered by dependency, not by date, and their
contents may change based on feedback. Open an issue to tell us what matters to you.

## Now: residency lookup (0.1)

Offline, credential-free answers from a catalog of provider documentation.

- `geofence check`: can these models run under my processing rules, and where?
- `geofence search`: which models can run in this jurisdiction?
- `geofence models`: the same model's ID on each cloud.
- Azure, AWS Bedrock and Google Cloud, with about 8,000 placements rebuilt daily from official
  documentation and reviewed before publishing.
- `EU`, `EEA`, single-country and custom country-group rules, in JSON or YAML policy files.
- `ALLOWED` / `BLOCKED` / `UNKNOWN`, with reasons and dated sources for every placement.
  Anything unconfirmed is `UNKNOWN`, never `ALLOWED`.
- Text, JSON and YAML reports, with exit codes for CI.

See [how decisions are made](docs/decisions.md).

## Next: trustworthy coverage, still no credentials

Making the lookup more accurate and complete without asking for access to your accounts.

- **Accuracy fixtures.** Hand-verified decisions for tricky cases (cross-border profiles,
  multi-country geographies, preview models), checked on every catalog refresh so a parsing
  change cannot silently turn `BLOCKED` into `ALLOWED`.
- **Fewer `UNKNOWN`s.** Resolve Azure APAC Data Zone, AWS geographic profiles without a published
  destination list, and Google Cloud locations that aren't in the residency tables.
- **Retirement dates for every cloud.** Today they are captured for AWS only. Warn when a model is
  close to retiring and show which replacements meet your rules.
- **Change alerts.** "These placements changed since last week": new regions, removed regions,
  boundary changes and retirements for the models you use.
- **Easy installation.** Release on PyPI (`pipx install geofence-ai`) and publish versioned catalogs.
- **CI integration.** A GitHub Action and pre-commit hook that fail a pull request when a
  configured model no longer meets your policy.
- **Richer policies.** Exclude providers by parent-company jurisdiction (for example "no
  US-parented provider"), and allow-lists and deny-lists per model family.
- **More catalog data.** List prices per placement where providers publish them.

## Later: your own accounts (opt-in)

Credentials are always optional. These features read only from your own cloud accounts.

- **Live verification.** Compare the catalog with each provider's APIs from your account. The
  documentation and APIs sometimes disagree, and the APIs usually list new models first.
- **Quota.** Show your available quota per placement, and prepare quota-increase requests.
- **Drift detection.** Flag deployments in your accounts that no longer meet your policy, or that
  were changed outside your usual process.

## Vision: from lookup to enforcement

- **Planner.** Pick placements for a model and a throughput target, optimizing cost, latency and
  redundancy, with at least two failure domains inside the boundary.
- **Provisioner.** Generate Terraform for those placements to apply in your own cloud accounts. You
  keep your quota and contracts, and Geofence never sits in the data path.
- **Self-hosted fallback.** Where no provider offers a model in your jurisdiction, propose an
  equivalent open-weight model on GPUs in an allowed region, with a quality-gap warning.
- **Gateway per jurisdiction.** An OpenAI-compatible endpoint that you can host yourself, whose
  retries and failover never leave the boundary, and which keeps logs, caches and keys in the
  region.
- **Lifecycle.** Run your evaluation suite on replacement models before switching, ahead of
  retirements.
- **Compliance evidence.** A per-request record of where processing happened and why, plus
  documentation for audits.

## Out of scope

- **Legal advice.** Geofence checks the rules you define, not which laws apply to you.
- **Creating capacity.** If no provider serves a model in your jurisdiction, Geofence can say so and
  suggest alternatives, but cannot make the model available there.
