# Provider catalog notes

The catalog mirrors the model/version, entry-region and deployment combinations listed in the
official provider availability matrices. Each placement
contains source URLs and observation dates. Use `geofence init --refresh` to retrieve the
maintained catalog, or read the [provider JSON files](../catalogs/) directly with
`--catalog-dir ./catalogs`.

| Cloud | Models | Placement coverage |
| --- | ---: | --- |
| Azure | 105 model IDs | Standard, provisioned-managed and batch deployment matrices; 5,274 placements. |
| AWS | 144 model IDs | Bedrock Runtime and Mantle in-region, geographic and global inference options; 2,525 placements. |
| GCP | 97 model IDs | Google, partner and open-model global, multi-region and regional endpoints; 454 placements. |

Catalog observation dates describe when documentation was checked, not a live deployment
guarantee. Availability can also depend on account eligibility, quotas, preview access, terms,
and provider-side lifecycle state.

## How the catalog is built

The catalog is rebuilt from the providers' documentation every day and reviewed before it reaches
you. Searches and checks then run entirely on your machine.

![Provider docs are rebuilt daily into a catalog, tested and reviewed as a pull request, merged to main, then downloaded with geofence init for offline checks](images/catalog-pipeline.svg)

A provider that fails to rebuild does not block the others, and the previous catalog stays in
place until a rebuilt one passes the tests and review.

## Azure

Availability is recorded for every supported cell in Microsoft's standard, provisioned-managed
and batch matrices. Global deployment types have a global processing boundary. US Data
Zone entries stay in the US; EU Data Zone entries use Microsoft's EU Data Boundary (the EU plus CH,
IS, LI and NO). Standard and Regional Provisioned Managed entries use every country of the selected
region's Azure geography.

Microsoft does not list the countries of its APAC Data Zone, only that it covers several Asia Pacific
regions. Those placements are recorded with every `APAC` country, so they pass only a rule that
accepts all of Asia Pacific. Storage
remains `unknown` because resource/storage configuration is separate from inference placement.

Source: [model/version/SKU/region availability and processing rules](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-sold-directly-by-azure-region-availability).

## AWS

In-region entries use the country containing the selected AWS Region. Geographic inference
entries use every destination Region published for that model and source Region; the entry
Region or profile prefix is never treated as the processing boundary by itself. Global profiles
have a global processing boundary. Runtime and Mantle availability are recorded separately when
their model IDs or endpoint support differ. Legacy EOL dates are captured when the regional
matrix exposes them.

The consolidated matrix marks some geographic source/model rows as supported while the linked model
cards omit a matching source-to-destination profile mapping. These rows are retained with deployment
type `GEO`. From US Regions, including GovCloud, they are recorded as US, and from Asia Pacific
Regions as every `APAC` country, because AWS documents that those requests stay in their geography.
From other Regions the boundary is `unknown`, with the source Region's
country as a known minimum.
Storage is not inferred from either the source or destination Regions.

Sources: [regional model availability](https://docs.aws.amazon.com/bedrock/latest/userguide/models-region-compatibility.html)
and the model cards linked from each availability matrix.

## GCP

The endpoint matrices for Google, partner and open models are joined to Google's model-specific
data-residency matrices. Global endpoints have a global processing boundary. A US/EU multi-region
or regional endpoint receives a country boundary only when the matching residency table ticks that
model and location; a US or EU multi-region tick also covers the regions inside it. A model offered
without a tick has no residency guarantee, so its processing boundary is `global`. Partner display
names are resolved to the invocation IDs published on their model cards.

The location matrix names Chirp 3 HD Voices and Instant Custom Voice without a single fixed model
ID: HD voices are selected by locale/voice names, while Instant Custom Voice uses a generated
voice-cloning key. Those feature-family rows cannot be represented as `model_id` placements and
are not converted into invented IDs. Generic text and multimodal embedding rows are expanded to
the exact model IDs documented by their model API pages.

Storage remains `unknown`: endpoint selection and the sources used here do not fully describe the
customer's storage configuration.

Sources: [endpoint availability](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/locations),
[model-specific data residency](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/data-residency),
and linked model cards.

## Decision scope

The evaluator checks location conditions supplied by the user, not which legislation applies or
whether an entire workload is legally compliant.
