"""Azure AI Foundry models sold directly by Azure: one availability matrix per deployment type."""

from .common import EU, Context, boundary, placement, supported
from .html import row_text
from .markdown import parse_tables

SOURCE = (
    "https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/"
    "models-sold-directly-by-azure-region-availability"
)
# The same page as Markdown, which is steadier to parse than the rendered HTML. Evidence still
# cites SOURCE, the page people read.
MARKDOWN = SOURCE + "?accept=text/markdown"

# Azure region -> ISO country. Add new regions here when Microsoft adds them to the matrix;
# unmapped regions are recorded with an unknown processing boundary and reported as warnings.
COUNTRIES = {
    "brazilsouth": "BR",
    "canadacentral": "CA",
    "canadaeast": "CA",
    "centralus": "US",
    "eastus": "US",
    "eastus2": "US",
    "northcentralus": "US",
    "southcentralus": "US",
    "westcentralus": "US",
    "westus": "US",
    "westus2": "US",
    "westus3": "US",
    "francecentral": "FR",
    "germanywestcentral": "DE",
    "italynorth": "IT",
    "northeurope": "IE",
    "norwayeast": "NO",
    "polandcentral": "PL",
    "spaincentral": "ES",
    "swedencentral": "SE",
    "switzerlandnorth": "CH",
    "switzerlandwest": "CH",
    "uksouth": "GB",
    "ukwest": "GB",
    "westeurope": "NL",
    "australiaeast": "AU",
    "japaneast": "JP",
    "japanwest": "JP",
    "koreacentral": "KR",
    "southeastasia": "SG",
    "southindia": "IN",
    "southafricanorth": "ZA",
    "uaenorth": "AE",
}

# Section heading in the documentation -> catalog deployment type.
MODES = {
    "Global Standard": "GlobalStandard",
    "Data Zone Standard": "DataZoneStandard",
    "Standard/Regional": "Standard",
    "Global Provisioned Managed": "GlobalProvisionedManaged",
    "Data Zone Provisioned Managed": "DataZoneProvisionedManaged",
    "Regional Provisioned Managed": "RegionalProvisionedManaged",
    "Global Batch": "GlobalBatch",
    "Data Zone Batch": "DataZoneBatch",
}


def _processing(heading: str, region: str) -> tuple[dict, str]:
    country = COUNTRIES.get(region)
    if heading.startswith("Global"):
        return boundary("global"), (
            "Global deployment types can process prompts and responses in any Azure region "
            "where the model is deployed."
        )
    if heading.startswith("Data Zone"):
        if country == "US":
            return boundary("geography", ("US",)), (
                "US Data Zone processing stays within the United States."
            )
        if country in EU:
            return boundary("geography", EU), (
                "EU Data Zone processing stays within EU member nations."
            )
        return boundary(), (
            "APAC Data Zone is documented only as any Asia Pacific nation; the schema cannot "
            "represent that changing/undefined country set safely."
        )
    processing = boundary("region", (country,)) if country else boundary()
    return processing, (
        "Standard/regional deployment processing occurs in the Azure region associated with "
        "the deployment."
    )


def build(ctx: Context) -> list[dict]:
    placements = []
    unmapped = set()
    for table in parse_tables(ctx.fetch(MARKDOWN)):
        heading = table["headings"].get("h2")
        mode = MODES.get(heading)
        if not mode or not table["rows"]:
            continue
        header = row_text(table["rows"][0])
        for row in map(row_text, table["rows"][1:]):
            if len(row) < 2:
                continue
            model, version = row[:2]
            for region, cell in zip(header[2:], row[2:], strict=False):
                if not supported(cell):
                    continue
                if region not in COUNTRIES:
                    unmapped.add(region)
                processing, description = _processing(heading, region)
                evidence = [
                    ctx.evidence(
                        "availability",
                        SOURCE,
                        f"Official availability matrix lists {model} {version} in {region} "
                        f"for {heading}.",
                    ),
                    ctx.evidence("processing", SOURCE, description),
                ]
                placements.append(
                    placement("azure", model, version, region, mode, processing, evidence)
                )
    if unmapped:
        ctx.warnings.append(
            f"Azure regions without a country mapping in azure.py: {', '.join(sorted(unmapped))}"
        )
    return placements
