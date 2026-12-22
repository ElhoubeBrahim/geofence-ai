# How decisions are made

This page explains, without reading the code, how Geofence reaches `ALLOWED`, `BLOCKED` or
`UNKNOWN`. It is written for the people who have to trust or audit a result: compliance, legal
and platform teams.

## In one paragraph

Geofence compares a documented **placement** (one model version, entry region and deployment
type on one cloud) against your **policy** (permitted clouds, permitted processing countries and
an evidence age limit). A placement is `ALLOWED` only when the provider's own documentation, checked
recently, says every country where processing may occur is in your permitted set. Anything that
cannot be confirmed is `UNKNOWN`, never `ALLOWED`. Anything documented to fall outside your rules
is `BLOCKED`.

## What a placement is

| Field | Example | Meaning |
| --- | --- | --- |
| Cloud | `aws` | Provider offering the model. |
| Model ID and version | `anthropic.claude-sonnet-4-5-20250929-v1:0` | The exact identifier you would deploy or call. |
| Entry region | `eu-west-3` | Where your request or resource is anchored. |
| Deployment type | `eu.` inference profile, `DataZoneStandard`, `regional-endpoint` | The provider's routing option. |
| Processing boundary | `geography DE,ES,FR,IE,IT,SE` | Every country where inference may run. |
| Evidence | Source URL and observation date | The documentation backing each claim. |

**The entry region is not the processing boundary.** A request sent to `eu-west-3` (Paris) through
a global inference profile can be processed anywhere. Geofence only ever judges the processing
boundary.

The same entry region can lead to very different boundaries. Under an EU processing policy:

![Under an EU policy, a request entering eu-west-3 is blocked through a global profile and allowed through the EU geographic profile or an in-region deployment](images/entry-vs-processing.svg)

## The checks, in order

Each placement is checked against every rule. Reasons are collected, not short-circuited, so
a report lists everything that is wrong with a placement.

1. **Cloud.** Is the cloud in the policy's `providers`? If not: blocked.
2. **Model.** If the policy names models, is this one of them? If not: blocked.
3. **Retirement.** Is a documented retirement date already past? If so: blocked.
4. **Evidence.** For availability, processing and (if requested) storage, is there at least one
   source, observed no more than `max_age_days` ago (default 7) and not in the future? If not:
   unknown.
5. **Processing boundary.**
   - The placement's boundary is `unknown`: unknown, even under a `GLOBAL` policy.
   - The policy is `GLOBAL`: allowed (steps 1–4 still apply).
   - The placement's boundary is global but the policy names countries: blocked.
   - Any documented country falls outside the policy: blocked, naming those countries.
   - Every documented country is inside the policy: allowed.
6. **Storage**, only when the policy sets `storage`, uses the same rules as processing.

### Combining reasons

![Every check runs and records reasons; any blocking reason gives BLOCKED, otherwise anything unresolved gives UNKNOWN, otherwise ALLOWED](images/decision-flow.svg)

A known violation outranks missing information: a global placement with stale evidence is still
`BLOCKED`, because it would be blocked whatever the fresh evidence said.

### From placements to an answer

- **`check`** asks whether **each requested model** has at least one allowed placement. A model
  with an allowed placement is `ALLOWED`. One with only blocked placements is `BLOCKED`. One
  with an unresolved placement or no placements at all is `UNKNOWN`. The overall result is
  `BLOCKED` if any model is blocked, else `UNKNOWN` if any is unknown, else `ALLOWED`.
- **`search`** asks whether **any** placement in the catalog matches. It is `ALLOWED` with at
  least one match, `UNKNOWN` if nothing matches but something is unresolved (or nothing was
  found), and otherwise `BLOCKED`.

## How geographies are compared

Every boundary is reduced to a set of ISO country codes, and decisions compare countries, not
datacenters.

| You write | Countries permitted |
| --- | --- |
| `EU` | The 27 EU member states. |
| `EEA` | EU plus Iceland, Liechtenstein and Norway. |
| `APAC` | Asia Pacific countries with an Azure, AWS or Google Cloud region: AU, HK, ID, IN, JP, KR, MY, NZ, SG, TH, TW. |
| `UK` or `GB` | United Kingdom. |
| `FR`, `CA`, … | That single country. |
| `{scope: geography, countries: [FR, DE]}` | Exactly the listed countries. |
| `GLOBAL` | Any country. |

A placement passes only if **all** its possible processing countries are permitted. Processing in
"France or Germany" passes a `[FR, DE]` policy. It fails a `FR` policy, because it may run in
Germany.

![A placement that may run in FR or DE is allowed under an FR+DE or EU policy and blocked under an FR-only policy](images/country-comparison.svg)

## How the catalog derives each boundary

Provider terms are translated into country sets when the catalog is built, so the evaluator never
interprets marketing names at decision time.

| Provider option | Boundary recorded |
| --- | --- |
| Any *global* deployment type, profile or endpoint | `global` |
| Azure EU / US Data Zone | The [EU Data Boundary](https://learn.microsoft.com/en-us/privacy/eudb/eu-data-boundary-learn): the 27 EU members plus CH, IS, LI and NO / United States |
| Azure APAC Data Zone | Every `APAC` country: Microsoft does not publish the zone's countries, so a single-country rule is blocked and an `APAC` rule passes |
| Azure Standard and Regional Provisioned | The countries of the region's [Azure geography](https://learn.microsoft.com/en-us/azure/reliability/regions-list): NL and IE for West/North Europe, SG and HK for Southeast/East Asia, otherwise the region's own country |
| AWS in-region | The country of the Region |
| AWS geographic inference profile | The countries of every destination Region AWS publishes for that model and source Region |
| AWS geographic profile without a published destination list | The caller's geography ([AWS keeps it there](https://docs.aws.amazon.com/bedrock/latest/userguide/geographic-cross-region-inference.html)): United States from a US Region, every `APAC` country from an Asia Pacific Region, else `unknown`, at least the source Region's country |
| GCP regional or multi-region endpoint | Country set from Google's data-residency table, where a US or EU multi-region checkmark also covers the regions inside it. Offered but not ticked is `global`: Google gives no residency guarantee |
| Storage, all clouds | `unknown` (see below) |

An `unknown` boundary can still list countries: those where processing is known to be possible. They
never make a placement `ALLOWED`, but one outside your policy makes it `BLOCKED`.

Each translation is stored as a dated evidence entry with its source URL, so every decision
links back to the provider's documentation. See [provider catalog notes](providers.md) for the
details per cloud.

## Why results can be `UNKNOWN`

`UNKNOWN` is a deliberate answer, not an error. It means Geofence could not confirm the
boundary from current documentation. Common causes:

- **Old catalog.** Evidence older than `max_age_days`. Run `geofence init --refresh`. Raising
  `--max-age-days` accepts older evidence but does not make it newer.
- **The boundary could not be read**, for example a new provider region that the catalog builder does
  not map to a country yet.
- **The model is not in the catalog.** Absence from the catalog never proves a model is
  unavailable.
- **A storage rule was set.** Storage depends on how you configure your own resources, so no
  documentation-based catalog can confirm it, and storage checks are currently always `UNKNOWN`.

## What a decision does not mean

- **It is not legal advice.** Geofence checks the country rules you supply. It does not decide
  which laws apply to your workload or whether the workload complies.
- **It does not describe your deployments.** It judges documented options, not what is running in
  your accounts, your quotas, or whether a region currently has capacity.
- **It does not enforce anything.** Nothing stops a request from being routed elsewhere at runtime.
- **It is only as good as the documentation.** Providers' documentation and APIs sometimes
  disagree, and the catalog is built from documentation. Report discrepancies through
  [contributing](../CONTRIBUTING.md).

## Known limitations

- Azure Standard deployments are recorded as processing in the country of their region. Some
  Azure geographies span several countries; Europe, for example, includes `westeurope` (NL) and
  `northeurope` (IE). Verify single-country Azure Standard results against Microsoft's
  data-residency documentation before relying on them.
- Retirement dates are currently captured for AWS only.
- Quota, price and live capacity are not part of the decision.

## Reproducing a decision

Every report contains what you need to reproduce it: the evaluated policy, the evaluation time,
the catalog commit (`catalog_provenance`, for catalogs downloaded with `init`), and for each placement its reasons and evidence URLs
with observation dates. Use `--format json` or `--format yaml` to keep a full record.
