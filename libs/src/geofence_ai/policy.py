from datetime import UTC, datetime, timedelta

from .constants import APAC_COUNTRIES, EEA_COUNTRIES, EU_COUNTRIES
from .models import Boundary, Decision, Placement, Policy, Status


def jurisdiction(value: str) -> Boundary:
    name = value.upper()
    if name == "GLOBAL":
        return Boundary(scope="global")
    groups = {"EU": EU_COUNTRIES, "EEA": EEA_COUNTRIES, "APAC": APAC_COUNTRIES}
    if name in groups:
        return Boundary(scope="geography", countries=groups[name])
    if name == "UK":
        name = "GB"
    return Boundary(scope="region", countries=(name,))


def evaluate(placement: Placement, policy: Policy, *, now: datetime | None = None) -> Decision:
    checked_at = now or datetime.now(UTC)
    if checked_at.utcoffset() is None:
        raise ValueError("now must include a timezone")
    blocked: list[str] = []
    unknown: list[str] = []
    allowed: list[str] = []
    if placement.provider not in policy.providers:
        blocked.append("Provider is excluded by policy")
    if policy.models and placement.model_id not in policy.models:
        blocked.append("Model is excluded by policy")
    if placement.availability == "unavailable":
        blocked.append("Placement is unavailable")
    elif placement.availability == "unknown":
        unknown.append("Availability has not been established")
    if placement.retirement_at is not None and placement.retirement_at <= checked_at:
        blocked.append("Model or deployment has retired")

    requirements = [
        ("availability", None, None),
        ("processing", placement.processing, policy.processing),
    ]
    if policy.storage is not None:
        requirements.append(("storage", placement.storage, policy.storage))
    for kind, actual, required in requirements:
        sources = [item for item in placement.evidence if item.kind == kind]
        if not sources:
            unknown.append(f"Missing {kind} evidence")
        elif any(
            item.observed_at > checked_at
            or checked_at - item.observed_at > timedelta(days=policy.max_age_days)
            for item in sources
        ):
            unknown.append(f"Stale or future-dated {kind} evidence")
        if actual is None or required is None:
            continue
        if actual.scope == "unknown":
            # Countries on an unknown boundary are a known minimum: never enough to allow, but
            # enough to block when one of them is outside the policy.
            known = set(actual.countries) - set(required.countries)
            if known and required.scope != "global":
                blocked.append(
                    f"{kind.capitalize()} may occur outside policy: {', '.join(sorted(known))}"
                )
            else:
                unknown.append(f"Unknown {kind} boundary")
        elif required.scope == "global":
            allowed.append(f"Policy permits global {kind}")
        elif actual.scope == "global":
            blocked.append(f"Global {kind} exceeds the allowed countries")
        elif not actual.countries:
            unknown.append(f"Incomplete {kind} countries")
        elif outside := sorted(set(actual.countries) - set(required.countries)):
            blocked.append(f"{kind.capitalize()} may occur outside policy: {', '.join(outside)}")
        else:
            allowed.append(f"All documented {kind} countries are allowed")
    status: Status = "BLOCKED" if blocked else "UNKNOWN" if unknown else "ALLOWED"
    return Decision(
        placement_id=placement.id,
        status=status,
        reasons=tuple(blocked + unknown + allowed),
        evidence=placement.evidence,
    )
