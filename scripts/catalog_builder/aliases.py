"""Suggest shared model names for catalogs/models.json. Suggestions are never applied
automatically: two IDs that normalize alike can still be different models (snapshots,
quantized builds, variants), so a person confirms each entry."""

import re
from collections import defaultdict

GEO_PREFIX = re.compile(r"^(us-gov|us|eu|apac|jp|au|in|ca|global)\.")
PUBLISHER_PREFIX = re.compile(r"^[a-z0-9-]+\.(?=[a-z])")
VERSION_SUFFIX = re.compile(r"(-\d{8})?(-v\d+(:\d+)?)?$")


def normalize(model_id: str) -> str:
    """Comparable key: drop publisher/profile prefixes, dated or versioned suffixes and -maas."""
    key = GEO_PREFIX.sub("", model_id.lower())
    key = PUBLISHER_PREFIX.sub("", key)
    key = VERSION_SUFFIX.sub("", key)
    key = re.sub(r"@\d+$|-maas$", "", key)
    key = re.sub(r"(?<=[a-z])(?=\d)", "-", key)
    return re.sub(r"[._]", "-", key)


def review(models: dict, catalog_ids: dict[str, set[str]]) -> tuple[list[str], list[str]]:
    """Return (stale mappings, suggested new mappings) as Markdown-ready lines."""
    mapped = {
        (provider, model_id): name
        for name, family in models.items()
        for provider, ids in family["ids"].items()
        for model_id in ids
    }
    stale = [
        f"`{name}` → {provider} `{model_id}` is no longer in the catalog"
        for (provider, model_id), name in sorted(mapped.items(), key=lambda item: item[1])
        if model_id not in catalog_ids.get(provider, set())
    ]
    groups: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for provider, ids in catalog_ids.items():
        for model_id in ids:
            groups[normalize(model_id)][provider].append(model_id)
    suggestions = []
    for key, clouds in sorted(groups.items()):
        unmapped = {
            provider: sorted(i for i in ids if (provider, i) not in mapped)
            for provider, ids in clouds.items()
        }
        unmapped = {provider: ids for provider, ids in unmapped.items() if ids}
        names = {mapped.get((provider, i)) for provider, ids in clouds.items() for i in ids}
        names.discard(None)
        if not unmapped or (len(clouds) < 2 and not names):
            continue
        listed = ", ".join(f"{p} `{i}`" for p, ids in unmapped.items() for i in ids)
        target = f"add to `{sorted(names)[0]}`" if names else f"new name like `{key}`"
        suggestions.append(f"{target}: {listed}")
    return stale, suggestions
