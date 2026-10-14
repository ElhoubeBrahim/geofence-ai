# Catalog coverage

The catalog contains documented availability and processing boundaries for the models below.
Evidence was checked on 2026-10-14. Each placement includes source URLs and observation dates.
Use `geofence init --refresh` to retrieve the maintained catalog, or read the
[provider JSON files](../catalogs/) directly with `--catalog-dir ./catalogs`.

| Cloud | Included models | Placement coverage |
| --- | --- | --- |
| Azure | GPT-4.1 (2025-04-14), GPT-4o (2024-11-20), GPT-5 (2025-08-07) | Documented Standard, Global Standard and Data Zone Standard combinations; 143 placements. |
| AWS | Nova Pro (`amazon.nova-pro-v1:0`) | In-region and geographic inference profiles, including all documented destinations; 28 placements. |
| GCP | Gemini 3.8 Flash; Gemini 2.5 Flash, Pro and Flash-Lite | Model-specific global, US/EU multi-region and listed regional endpoints; 59 placements. |

Coverage is limited to these models and deployment modes. An absent entry means unknown coverage,
not worldwide unavailability. Catalog observation dates describe when documentation was checked,
not a live deployment guarantee. Model lifecycle/retirement coverage is not comprehensive.

## Azure

Availability depends on the model version **and** deployment SKU. GPT-5 is not given a Standard
placement merely because it has a Global Standard listing.

Global processing is unrestricted. EU Data Zone uses Microsoft's EU Data Boundary, which can
include EFTA countries, so it is not treated as strict EU-only. US Data Zone is US-only.
For Standard processing, Microsoft's availability page says in-region, while its deployment
overview describes Azure-geography processing. Until this discrepancy is resolved, Standard
placements are listed but their processing boundary is unknown; the source region is not
promoted into a single-country guarantee.
Storage remains unknown because the catalog does not specify the full resource/storage setup.

Sources: [model/SKU/region availability](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-sold-directly-by-azure-region-availability),
[deployment processing boundaries](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/deployment-types).

## AWS

The entry region of a geographic inference profile does not bound processing.
Records include every documented destination country for that source region.
For example, the EU Nova Pro profile called from Frankfurt can process in Germany,
Sweden, Ireland or France. The same profile called from Israel also includes Israel;
the `eu.` prefix alone is not proof of EU-only processing.
Other models and global profiles are outside this catalog's current coverage.
Storage is not inferred from the inference entry region.

Source: [Nova Pro availability and destination tables](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-pro.html).

## GCP

Endpoint availability is joined to Google's model-specific processing commitments.
Global endpoints are unrestricted; EU multi-region excludes the UK and Switzerland.
A regional endpoint is not automatically proof of in-country processing.
Where context-size variants share a model ID, only guarantees common to all listed variants
are represented. Other regional processing boundaries remain unknown.
The Gemini 2.5 residency table lists US/EU commitments, but the current endpoint table
does not list those models at US/EU endpoints; no multi-region placements are inferred for them.
Storage is customer-selected and separate from the endpoint, so it remains unknown.

Sources: [endpoint availability](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/locations),
[model-specific data residency](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/data-residency).

## Decision scope

The evaluator checks location conditions supplied by the user, not which legislation applies
or whether an entire workload is legally compliant.
