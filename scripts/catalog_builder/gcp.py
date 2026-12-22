"""Google Cloud: endpoint location matrices joined with the model-specific data-residency matrix."""

import re

from . import markdown
from .common import EU, Context, boundary, placement, supported
from .html import parse_tables, row_text

LOCATIONS = "https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/locations"
RESIDENCY = (
    "https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/data-residency"
)
# Google publishes each page as Markdown at "<page>.md.txt"; evidence still cites the page.
# Only the residency matrix uses it: the locations Markdown drops the "Supported" marks, which the
# HTML page draws as icons, so locations are still read from HTML.
RESIDENCY_MARKDOWN = RESIDENCY + ".md.txt"

# Endpoint location -> ISO country. "us" and "eu" are multi-regions handled separately.
COUNTRIES = {
    "us-west1": "US",
    "us-west4": "US",
    "us-central1": "US",
    "us-east1": "US",
    "us-east4": "US",
    "us-east5": "US",
    "us-south1": "US",
    "northamerica-northeast1": "CA",
    "southamerica-east1": "BR",
    "europe-west2": "GB",
    "europe-west1": "BE",
    "europe-west4": "NL",
    "europe-west6": "CH",
    "europe-west3": "DE",
    "europe-north1": "FI",
    "europe-central2": "PL",
    "europe-west8": "IT",
    "europe-southwest1": "ES",
    "europe-west9": "FR",
    "asia-south1": "IN",
    "asia-southeast1": "SG",
    "asia-east2": "HK",
    "asia-east1": "TW",
    "asia-northeast1": "JP",
    "australia-southeast1": "AU",
    "asia-northeast3": "KR",
    "me-west1": "IL",
    "me-central1": "QA",
    "me-central2": "SA",
}

# Display names whose invocation IDs are only published on the model cards. When a new partner
# model shows up in the build warnings, look up its ID on its model card and add it here.
ALIASES = {
    "Codestral (24.05)": ("codestral-2405",),
    "Mistral Large (24.07)": ("mistral-large-2407",),
    "Mistral OCR (25.05)": ("mistral-ocr-2505",),
    "Mistral Small 3.1 (25.03)": ("mistral-small-2503",),
    "Grok 4.1 Fast (Non-reasoning)": ("grok-4.1-fast-non-reasoning",),
    "Grok 4.1 Fast (Reasoning)": ("grok-4.1-fast-reasoning",),
    "Grok 4.20 (Non-reasoning)": ("grok-4.20-non-reasoning",),
    "Grok 4.20 (Reasoning)": ("grok-4.20-reasoning",),
    "Grok 4.6": ("grok-4.6",),
    "Llama 3.3 70B": ("llama-3.3-70b-instruct-maas",),
    "Llama 4 Maverick 17B-128E": ("llama-4-maverick-17b-128e-instruct-maas",),
    "Llama 4 Scout 17B-16E": ("llama-4-scout-17b-16e-instruct-maas",),
    "Embeddings for Text": (
        "text-embedding-004",
        "text-embedding-005",
        "text-multilingual-embedding-002",
    ),
    "Embeddings for Multimodal": ("multimodalembedding@001",),
}
NOT_IDS = {"deprecated", "preview", "experimental", "reasoning", "non-reasoning"}
PARTNER_SECTION = "Google Cloud partner model endpoint locations"


def model_ids(name: str, *, allow_display_name: bool = True, derived: dict | None = None):
    """Resolve a matrix row label to model IDs: quoted ID, parenthesized ID, alias, or slug."""
    quoted = re.findall(r"'([a-z0-9][a-z0-9._:-]+)'", name)
    if quoted:
        return quoted
    parenthesized = [
        value
        for value in re.findall(r"\(\s*([a-z0-9][a-z0-9._:-]+)\s*\)", name)
        if ("-" in value or "_" in value) and value not in NOT_IDS
    ]
    if parenthesized:
        return [parenthesized[-1]]
    if name in ALIASES:
        return list(ALIASES[name])
    if not allow_display_name:
        return []
    # The residency matrix has repeated the prefix ("Anthropic's Anthropic's Claude …").
    clean = re.sub(r"^(?:Anthropic's\s+)+", "", name, flags=re.I)
    clean = re.sub(r"\s+on Google Cloud(?:\s+\(deprecated\))?$", "", clean, flags=re.I)
    slug = re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-")
    if derived is not None:
        derived[slug] = name
    return [slug]


def _location(header: str) -> str | None:
    match = re.search(r"\(([a-z0-9-]+)\)", header)
    return match.group(1) if match else None


def _residency(ctx: Context) -> set[tuple[str, str]]:
    supported_pairs = set()
    for table in markdown.parse_tables(ctx.fetch(RESIDENCY_MARKDOWN)):
        if not table["rows"]:
            continue
        header = row_text(table["rows"][0])
        for row in map(row_text, table["rows"][1:]):
            for model in model_ids(row[0]):
                for column, cell in zip(header[1:], row[1:], strict=False):
                    if not supported(cell):
                        continue
                    if column == "US multi-region":
                        location = "us"
                    elif column == "EU multi-region":
                        location = "eu"
                    else:
                        location = _location(column)
                    if location:
                        supported_pairs.add((model, location))
    return supported_pairs


def _processing(model: str, location: str, residency: set) -> tuple[dict, str]:
    if location == "global":
        return boundary("global"), (
            "Google documents that global endpoint processing location cannot be controlled "
            "or known."
        )
    if (model, location) in residency:
        if location == "us":
            return boundary("geography", ("US",)), _RESIDENCY_DESCRIPTION
        if location == "eu":
            return boundary("geography", EU), _RESIDENCY_DESCRIPTION
        if location in COUNTRIES:
            return boundary("region", (COUNTRIES[location],)), _RESIDENCY_DESCRIPTION
        return boundary(), (
            "The data-residency matrix lists this location, but it has no country mapping in "
            "the catalog builder."
        )
    country = COUNTRIES.get(location)
    # A multi-region checkmark also covers the single-region endpoints inside it.
    if country == "US" and (model, "us") in residency:
        return boundary("geography", ("US",)), _MULTI_REGION_DESCRIPTION
    if country in EU and (model, "eu") in residency:
        return boundary("geography", EU), _MULTI_REGION_DESCRIPTION
    # Offered but not ticked: without a commitment, processing could happen anywhere.
    return boundary("global"), (
        "Google offers this model at this location, but its data-residency matrix does not commit "
        "to processing there, so no country is guaranteed."
    )


_RESIDENCY_DESCRIPTION = (
    "The data-residency matrix documents ML processing for this model and endpoint location."
)
_MULTI_REGION_DESCRIPTION = (
    "The data-residency matrix marks the multi-region for this model, which also covers supported "
    "single-region endpoints inside it."
)


def build(ctx: Context) -> list[dict]:
    residency = _residency(ctx)
    derived: dict[str, str] = {}
    unmapped: set[str] = set()
    placements = []
    for table in parse_tables(ctx.fetch(LOCATIONS)):
        section = table["headings"].get("h2", "")
        if "model endpoint locations" not in section or not table["rows"]:
            continue
        header = row_text(table["rows"][0])
        for row in map(row_text, table["rows"][1:]):
            if len(row) < 2 or not any(supported(cell) for cell in row[1:]):
                continue
            ids = model_ids(row[0], allow_display_name=section == PARTNER_SECTION, derived=derived)
            for model in ids:
                for column, cell in zip(header[1:], row[1:], strict=False):
                    location = _location(column) if supported(cell) else None
                    if not location:
                        continue
                    if location == "global":
                        mode = "global-endpoint"
                    elif location in ("us", "eu"):
                        mode = "multi-region-endpoint"
                    else:
                        mode = "regional-endpoint"
                        if location not in COUNTRIES:
                            unmapped.add(location)
                    processing, description = _processing(model, location, residency)
                    evidence = [
                        ctx.evidence(
                            "availability",
                            LOCATIONS,
                            f"Official endpoint matrix lists {row[0]} at {location}.",
                        ),
                        ctx.evidence("processing", RESIDENCY, description),
                    ]
                    placements.append(
                        placement("gcp", model, None, location, mode, processing, evidence)
                    )
    if unmapped:
        ctx.warnings.append(
            f"GCP locations without a country mapping in gcp.py: {', '.join(sorted(unmapped))}"
        )
    new_slugs = sorted(set(derived) - ctx.known_models)
    if new_slugs:
        ctx.warnings.append(
            "GCP: new partner model IDs derived from display names (verify on the model card and "
            "add to ALIASES in gcp.py if wrong): "
            + "; ".join(f"{derived[slug]} -> {slug}" for slug in new_slugs)
        )
    return placements
