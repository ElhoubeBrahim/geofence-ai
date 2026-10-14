from datetime import UTC, datetime
from typing import Any

from .catalog import Catalog
from .models import Policy
from .policy import evaluate


def report(catalog: Catalog, policy: Policy, *, now: datetime | None = None) -> dict[str, Any]:
    if not policy.models or not policy.providers:
        raise ValueError("Report policies require at least one model and provider")
    now = now or datetime.now(UTC)
    if now.utcoffset() is None:
        raise ValueError("now must include a timezone")
    # Each requested model may be a shared name standing for different IDs on each cloud.
    resolution = {
        model: {
            provider: ids
            for provider, ids in catalog.resolve(model).items()
            if provider in policy.providers
        }
        for model in policy.models
    }
    selected = {
        (provider, model_id)
        for clouds in resolution.values()
        for provider, ids in clouds.items()
        for model_id in ids
    }
    effective = catalog.expand(policy)
    results = []
    for placement in catalog.snapshot.placements:
        if (placement.provider, placement.model_id) in selected:
            decision = evaluate(placement, effective, now=now)
            results.append(
                {
                    "model": catalog.family(placement) or placement.model_id,
                    "placement": placement.model_dump(mode="json"),
                    "decision": decision.model_dump(mode="json"),
                }
            )
    counts = {status: 0 for status in ("ALLOWED", "BLOCKED", "UNKNOWN")}
    for result in results:
        counts[result["decision"]["status"]] += 1

    def requested(item: dict[str, Any], model: str) -> bool:
        placement = item["placement"]
        return placement["model_id"] in resolution[model].get(placement["provider"], ())

    missing = [model for model in policy.models if not resolution[model]]
    model_statuses = {}
    for model in policy.models:
        decisions = [item["decision"]["status"] for item in results if requested(item, model)]
        if "ALLOWED" in decisions:
            model_statuses[model] = "ALLOWED"
        elif not decisions or "UNKNOWN" in decisions:
            model_statuses[model] = "UNKNOWN"
        else:
            model_statuses[model] = "BLOCKED"
    if "BLOCKED" in model_statuses.values():
        status = "BLOCKED"
    elif "UNKNOWN" in model_statuses.values():
        status = "UNKNOWN"
    else:
        status = "ALLOWED"
    return {
        "schema_version": 1,
        "geography_basis": "processing",
        "catalog_provenance": (
            catalog.snapshot.provenance.model_dump(mode="json")
            if catalog.snapshot.provenance
            else None
        ),
        "evaluated_at": now.isoformat(),
        "policy": policy.model_dump(mode="json"),
        "status": status,
        "summary": counts,
        "missing_models": missing,
        "suggestions": {model: catalog.suggest(model) for model in missing},
        "model_resolution": {
            model: {provider: list(ids) for provider, ids in clouds.items()}
            for model, clouds in resolution.items()
        },
        "model_statuses": model_statuses,
        "coverage": "Provider catalog snapshot with per-placement evidence.",
        "results": results,
    }


def text_report(value: dict[str, Any]) -> str:
    policy = value["policy"]
    lines = [
        f"{value['status']} — {len(value['results'])} candidate placements",
        f"Clouds: {', '.join(policy['providers'])}",
        f"Models: {', '.join(policy['models'])}",
        f"Processing policy: {policy['processing']['scope']} "
        f"{','.join(policy['processing']['countries'])}",
        f"Storage policy: {policy['storage'] or 'not checked'}",
        f"Maximum evidence age: {policy['max_age_days']} days",
        ", ".join(f"{count} {status.lower()}" for status, count in value["summary"].items()),
        value["coverage"],
    ]
    if value.get("catalog_provenance"):
        lines.append(f"Catalog commit: {value['catalog_provenance']['commit']}")
    for model, clouds in value.get("model_resolution", {}).items():
        if clouds and clouds != {provider: [model] for provider in clouds}:
            found = " · ".join(f"{provider}: {', '.join(ids)}" for provider, ids in clouds.items())
            absent = [provider for provider in policy["providers"] if provider not in clouds]
            lines.append(
                f"{model} → {found}" + (f" · not offered on {', '.join(absent)}" if absent else "")
            )
    for model in value["missing_models"]:
        hint = value.get("suggestions", {}).get(model)
        lines.append(
            f"UNKNOWN {model}: no entry in the selected clouds"
            + (f" (did you mean {', '.join(hint)}?)" if hint else "")
        )
    for result in value["results"]:
        placement, decision = result["placement"], result["decision"]
        lines.append(
            f"\n{decision['status']} {placement['provider']} {placement['model_id']} "
            f"{placement['model_version'] or ''} entry={placement['source_region']} "
            f"{placement['deployment_type']}"
        )
        for boundary in ("processing", "storage"):
            actual = placement[boundary]
            countries = ",".join(actual["countries"])
            lines.append(f"  {boundary}: {actual['scope']} {countries}".rstrip())
        lines.extend(f"  {reason}" for reason in decision["reasons"])
        lines.extend(
            f"  {e['kind']}: {e['source']} (checked {e['observed_at']})"
            for e in decision["evidence"]
        )
    return "\n".join(lines)


def discovery_report(
    catalog: Catalog,
    policy: Policy,
    query: str = "",
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    if not policy.providers:
        raise ValueError("Discovery policies require at least one provider")
    now = now or datetime.now(UTC)
    if now.utcoffset() is None:
        raise ValueError("now must include a timezone")
    groups: dict[str, dict[tuple[str, str], dict[str, Any]]] = {
        status: {} for status in ("ALLOWED", "UNKNOWN", "BLOCKED")
    }
    counts = {status: 0 for status in groups}
    for evaluation in catalog.discover(policy, query, now=now):
        placement, decision = evaluation.placement, evaluation.decision
        counts[decision.status] += 1
        key = (placement.provider, placement.model_id)
        group = groups[decision.status].setdefault(
            key,
            {
                "provider": placement.provider,
                "model_id": placement.model_id,
                "model": catalog.family(placement) or placement.model_id,
                "placements": [],
            },
        )
        group["placements"].append(evaluation.model_dump(mode="json"))
    status = "ALLOWED" if counts["ALLOWED"] else "UNKNOWN" if counts["UNKNOWN"] else "BLOCKED"
    if not sum(counts.values()):
        status = "UNKNOWN"
    return {
        "schema_version": 1,
        "geography_basis": "processing",
        "catalog_provenance": (
            catalog.snapshot.provenance.model_dump(mode="json")
            if catalog.snapshot.provenance
            else None
        ),
        "evaluated_at": now.isoformat(),
        "query": query,
        "policy": policy.model_dump(mode="json"),
        "status": status,
        "summary": counts,
        "coverage": "Provider catalog snapshot with per-placement evidence.",
        "matches": list(groups["ALLOWED"].values()),
        "unknown": list(groups["UNKNOWN"].values()),
        "excluded": list(groups["BLOCKED"].values()),
    }


def text_discovery_report(value: dict[str, Any]) -> str:
    policy = value["policy"]
    boundary = policy["processing"]
    lines = [
        f"{value['status']} — Processing discovery: "
        f"{boundary['scope']} {','.join(boundary['countries'])}",
        f"Clouds: {', '.join(policy['providers'])}",
        "Entry region is the request/resource location, not a processing guarantee.",
        f"Storage: {policy['storage'] or 'not checked'}",
        f"Maximum evidence age: {policy['max_age_days']} days",
        value["coverage"],
        f"\nMatches: {len(value['matches'])} cloud/model combinations",
    ]
    if value.get("catalog_provenance"):
        lines.insert(6, f"Catalog commit: {value['catalog_provenance']['commit']}")
    for group in value["matches"]:
        shared = group.get("model", group["model_id"])
        suffix = f"  [{shared}]" if shared != group["model_id"] else ""
        lines.append(f"\n{group['provider']} {group['model_id']}{suffix}")
        for item in group["placements"]:
            placement = item["placement"]
            actual = placement["processing"]
            lines.append(
                f"  entry={placement['source_region']} mode={placement['deployment_type']} "
                f"version={placement['model_version'] or 'unspecified'}"
            )
            lines.append(f"  processing={actual['scope']} {','.join(actual['countries'])}")
            for evidence in item["decision"]["evidence"]:
                lines.append(
                    f"  {evidence['kind']}: {evidence['source']} "
                    f"(checked {evidence['observed_at']})"
                )
    lines.append(f"\nUnresolved (not confirmed matches): {value['summary']['UNKNOWN']} placements")
    for group in value["unknown"]:
        reasons = sorted(
            {reason for item in group["placements"] for reason in item["decision"]["reasons"]}
        )
        lines.append(
            f"  {group['provider']} {group['model_id']}: {len(group['placements'])} placements; "
            + "; ".join(reasons)
        )
    lines.append(f"Excluded by policy: {value['summary']['BLOCKED']} placements")
    lines.append("JSON/YAML include full unresolved and excluded placement details.")
    return "\n".join(lines)
