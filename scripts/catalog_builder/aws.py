"""Amazon Bedrock: the consolidated regional matrix joined with each linked model card."""

import re
from pathlib import Path

from .common import APAC, Context, boundary, placement, supported
from .html import row_text
from .markdown import parse_tables

USERGUIDE = "https://docs.aws.amazon.com/bedrock/latest/userguide/"
SOURCE = USERGUIDE + "models-region-compatibility.html"

# AWS Region -> ISO country. Regions missing here make geographic boundaries unknown.
COUNTRIES = {
    "af-south-1": "ZA",
    "ap-east-2": "TW",
    "ap-northeast-1": "JP",
    "ap-northeast-2": "KR",
    "ap-northeast-3": "JP",
    "ap-south-1": "IN",
    "ap-south-2": "IN",
    "ap-southeast-1": "SG",
    "ap-southeast-2": "AU",
    "ap-southeast-3": "ID",
    "ap-southeast-4": "AU",
    "ap-southeast-5": "MY",
    "ap-southeast-6": "NZ",
    "ap-southeast-7": "TH",
    "ca-central-1": "CA",
    "ca-west-1": "CA",
    "eu-central-1": "DE",
    "eu-central-2": "CH",
    "eu-north-1": "SE",
    "eu-south-1": "IT",
    "eu-south-2": "ES",
    "eu-west-1": "IE",
    "eu-west-2": "GB",
    "eu-west-3": "FR",
    "il-central-1": "IL",
    "me-central-1": "AE",
    "me-south-1": "BH",
    "mx-central-1": "MX",
    "sa-east-1": "BR",
    "us-east-1": "US",
    "us-east-2": "US",
    "us-gov-east-1": "US",
    "us-gov-west-1": "US",
    "us-west-1": "US",
    "us-west-2": "US",
}
UNLINKED = {
    "Ray V2:0": ("model-card-luma-ai-ray2.html", None),
    "Rerank": ("rerank-supported.html", "amazon.rerank-v1:0"),
}
REGION = re.compile(r"\b((?:af|ap|ca|eu|il|me|mx|sa|us)-(?:gov-)?[a-z]+-\d)\b")
GEO_PROFILE = re.compile(r"\b((?:us-gov|us|eu|apac|jp|au|in|ca)\.[a-z0-9][a-z0-9._:-]*)\b", re.I)
GLOBAL_PROFILE = re.compile(r"\b(global\.[a-z0-9][a-z0-9._:-]*)\b", re.I)


def card_url(href: str) -> str:
    return USERGUIDE + Path(href).stem + ".html"


def markdown_url(url: str) -> str:
    """Every user guide page has a Markdown twin, steadier to parse; evidence cites the HTML."""
    return url.removesuffix(".html") + ".md"


def _card(ctx: Context, href: str, caption: str):
    """Read model IDs per endpoint and geographic source->destination mappings from a card."""
    tables = parse_tables(ctx.fetch(markdown_url(card_url(href))))
    program = next(
        (t for t in tables if t["rows"] and "Model ID" in row_text(t["rows"][0])),
        None,
    )
    by_endpoint: dict[str, str] = {}
    geo_ids: list[str] = []
    global_ids: list[str] = []
    if program:
        header = row_text(program["rows"][0])
        for row in map(row_text, program["rows"][1:]):
            data = dict(zip(header, row, strict=False))
            model_id = data.get("Model ID", "")
            if model_id not in ("N/A", "Not supported", ""):
                by_endpoint[data.get("Endpoint", "")] = model_id.split()[0]
            geo_ids.extend(GEO_PROFILE.findall(data.get("Geo inference ID", "")))
            global_ids.extend(GLOBAL_PROFILE.findall(data.get("Global inference ID", "")))
    direct = re.search(r"—\s*([a-z0-9][a-z0-9._:-]+)", caption, re.I)
    if direct:
        by_endpoint["bedrock-runtime"] = direct.group(1)

    # Each geo profile has its own "Source Region / Destination Regions" table, in card order.
    source_tables = [
        t
        for t in tables
        if t["rows"] and row_text(t["rows"][0])[:2] == ["Source Region", "Destination Regions"]
    ]
    geo_map: dict[str, list[tuple[str, list[str]]]] = {}
    for profile, table in zip(geo_ids, source_tables, strict=False):
        for row in map(row_text, table["rows"][1:]):
            source = REGION.search(row[0])
            destinations = REGION.findall(row[1]) if len(row) > 1 else []
            if source:
                geo_map.setdefault(source.group(1), []).append((profile, destinations))

    fallback = next(iter(by_endpoint.values()), None)
    if not fallback and geo_ids:
        fallback = geo_ids[0].split(".", 1)[1]
    if not fallback and global_ids:
        fallback = global_ids[0].split(".", 1)[1]
    return by_endpoint, geo_map, global_ids, fallback


def _documented(ctx: Context, href: str, model_id: str):
    """A model with no card: In-Region only, under the ID its documentation page lists."""
    if model_id not in ctx.fetch(markdown_url(card_url(href))):
        return None
    return {"bedrock-runtime": model_id}, {}, [], model_id


def _entries(column, region, endpoint, geo_map, global_ids, caption, unmapped_geo):
    """Return (deployment type, processing boundary, description) tuples for a matrix cell."""
    if column.startswith("In-Region"):
        country = COUNTRIES.get(region)
        processing = boundary("region", (country,)) if country else boundary()
        mode = "ON_DEMAND" if endpoint == "bedrock-runtime" else "MANTLE"
        return [
            (
                mode,
                processing,
                "The official matrix defines In-Region requests as processed entirely within "
                "the selected AWS Region.",
            )
        ]
    if column.startswith("Geo"):
        entries = []
        for profile, destinations in geo_map.get(region, []):
            countries = [COUNTRIES[d] for d in destinations if d in COUNTRIES]
            complete = countries and len(countries) == len(destinations)
            entries.append(
                (
                    profile,
                    boundary("geography", countries) if complete else boundary(),
                    "Documented destination Regions for this source Region and geographic "
                    "inference profile are represented explicitly.",
                )
            )
        if entries:
            return entries
        country = COUNTRIES.get(region)
        if country == "US":
            return [
                (
                    "GEO",
                    boundary("geography", ("US",)),
                    "The linked model card does not publish destination Regions, but AWS documents "
                    "that a geographic inference request made within the US is kept within the AWS "
                    "Regions in the US.",
                )
            ]
        if country in APAC:
            return [
                (
                    "GEO",
                    boundary("geography", APAC),
                    "The linked model card does not publish destination Regions, but AWS documents "
                    "that geographic inference stays within its geography, here Asia Pacific.",
                )
            ]
        unmapped_geo.append(f"{caption} from {region}")
        return [
            (
                "GEO",
                boundary("unknown", (country,) if country else ()),
                "The consolidated matrix marks geographic inference as supported, but the linked "
                "model card does not publish a matching source-to-destination profile mapping. "
                "Processing is therefore unknown.",
            )
        ]
    if column.startswith("Global"):
        return [
            (
                global_ids[0] if global_ids else "GLOBAL",
                boundary("global"),
                "Global cross-Region inference can route to supported commercial AWS Regions "
                "worldwide.",
            )
        ]
    return []


def build(ctx: Context) -> list[dict]:
    placements = []
    unresolved: list[str] = []
    unmapped_geo: list[str] = []
    skipped: list[str] = []
    for table in parse_tables(ctx.fetch(markdown_url(SOURCE))):
        caption, href = table["caption"], table["href"]
        if not caption or not table["rows"]:
            continue
        documented = None
        if not href:
            if caption not in UNLINKED:
                skipped.append(caption)
                continue
            href, documented = UNLINKED[caption]
        header = row_text(table["rows"][0])
        card = _documented(ctx, href, documented) if documented else _card(ctx, href, caption)
        if card is None:
            skipped.append(f"{caption} ({documented} no longer on {card_url(href)})")
            continue
        by_endpoint, geo_map, global_ids, fallback = card
        for row in map(row_text, table["rows"][1:]):
            match = REGION.search(row[0]) if row else None
            if not match:
                continue
            region = match.group(1)
            for column, cell in zip(header[1:], row[1:], strict=False):
                if not supported(cell):
                    continue
                endpoint_match = re.search(r"(bedrock-(?:runtime|mantle))", column)
                endpoint = endpoint_match.group(1) if endpoint_match else "bedrock-runtime"
                model = by_endpoint.get(endpoint) or fallback
                if not model:
                    unresolved.append(f"{caption} ({endpoint})")
                    continue
                eol = re.search(r"EOL:\s*(\d{4}-\d{2}-\d{2})", cell)
                retirement = f"{eol.group(1)}T00:00:00Z" if eol else None
                for mode, processing, description in _entries(
                    column, region, endpoint, geo_map, global_ids, caption, unmapped_geo
                ):
                    evidence = [
                        ctx.evidence(
                            "availability",
                            SOURCE,
                            f"Official regional matrix lists {caption} from {region} using "
                            f"{column}.",
                        ),
                        ctx.evidence("processing", card_url(href), description),
                    ]
                    placements.append(
                        placement(
                            "aws", model, None, region, mode, processing, evidence, retirement
                        )
                    )
    if unresolved:
        ctx.warnings.append(
            f"AWS: skipped {len(unresolved)} matrix cells with no resolvable model ID: "
            + "; ".join(sorted(set(unresolved)))
        )
    if skipped:
        ctx.warnings.append(
            "AWS: matrix tables skipped because no model card or documented model ID was found "
            "(add them to UNLINKED in aws.py if they are still offered): " + "; ".join(skipped)
        )
    if unmapped_geo:
        ctx.warnings.append(
            f"AWS: {len(unmapped_geo)} geographic rows have no source-to-destination mapping on "
            "the model card and are recorded with an unknown processing boundary."
        )
    return placements
