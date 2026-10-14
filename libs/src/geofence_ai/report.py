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
    results = []
    for placement in catalog.snapshot.placements:
        if placement.model_id in policy.models and placement.provider in policy.providers:
            decision = evaluate(placement, policy, now=now)
            results.append(
                {
                    "placement": placement.model_dump(mode="json"),
                    "decision": decision.model_dump(mode="json"),
                }
            )
    counts = {status: 0 for status in ("ALLOWED", "BLOCKED", "UNKNOWN")}
    for result in results:
        counts[result["decision"]["status"]] += 1
    missing = [
        model
        for model in policy.models
        if not any(item["placement"]["model_id"] == model for item in results)
    ]
    model_statuses = {}
    for model in policy.models:
        decisions = [
            item["decision"]["status"] for item in results if item["placement"]["model_id"] == model
        ]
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
        "model_statuses": model_statuses,
        "coverage": "Curated catalog; missing entries do not establish unavailability.",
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
    for model in value["missing_models"]:
        lines.append(f"UNKNOWN {model}: no entry in the selected clouds")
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
        "coverage": "Curated catalog; no match does not establish worldwide unavailability.",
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
        lines.append(f"\n{group['provider']} {group['model_id']}")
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
