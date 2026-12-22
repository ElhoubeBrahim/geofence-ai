"""Azure AI Foundry models sold directly by Azure: one availability matrix per deployment type."""

from .common import APAC, EU, Context, boundary, placement, supported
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

# Standard and Regional Provisioned may process anywhere in the region's Azure geography. Only
# these geographies span countries; every other one is the region's own country.
# https://learn.microsoft.com/en-us/azure/reliability/regions-list
GEOGRAPHIES = {
    "northeurope": ("IE", "NL"),
    "westeurope": ("IE", "NL"),
    "eastasia": ("HK", "SG"),
    "southeastasia": ("HK", "SG"),
}

# The EU Data Zone follows Microsoft's EU Data Boundary: the EU and the four EFTA countries.
# https://learn.microsoft.com/en-us/privacy/eudb/eu-data-boundary-learn
EU_DATA_BOUNDARY = (*EU, "CH", "IS", "LI", "NO")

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
        if country in EU_DATA_BOUNDARY:
            return boundary("geography", EU_DATA_BOUNDARY), (
                "EU Data Zone processing stays within the EU Data Boundary: EU and EFTA countries."
            )
        if country in APAC:
            return boundary("geography", APAC), (
                "APAC Data Zone processing can occur in any Asia Pacific region. Microsoft does not "
                "list its countries, so every Asia Pacific country with a cloud region is recorded."
            )
        return boundary("unknown", (country,) if country else ()), (
            "Microsoft does not document which Data Zone this region belongs to."
        )
    if region in GEOGRAPHIES:
        processing = boundary("geography", GEOGRAPHIES[region])
    else:
        processing = boundary("region", (country,)) if country else boundary()
    return processing, (
        "Standard/regional deployment processing stays within the Azure geography of the "
        "deployment and can move between its regions."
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
