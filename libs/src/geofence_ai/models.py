from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Provider = Literal["azure", "aws", "gcp"]
Status = Literal["ALLOWED", "BLOCKED", "UNKNOWN"]
Scope = Literal["global", "geography", "region", "unknown"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Boundary(Model):
    scope: Scope = "unknown"
    countries: tuple[str, ...] = ()

    @field_validator("countries")
    @classmethod
    def validate_countries(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if any(
            len(value) != 2 or not value.isascii() or not value.isalpha() or not value.isupper()
            for value in values
        ):
            raise ValueError("Countries must be uppercase ISO 3166-1 alpha-2 codes")
        return tuple(sorted(set(values)))


class Evidence(Model):
    kind: Literal["availability", "processing", "storage"]
    source: str = Field(pattern=r"^https://\S+$")
    observed_at: datetime
    description: str = Field(min_length=1)

    @field_validator("observed_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("Evidence timestamps must include a timezone")
        return value


class Placement(Model):
    id: str = Field(min_length=1)
    provider: Provider
    model_id: str = Field(min_length=1)
    model_version: str | None = None
    source_region: str = Field(min_length=1)
    deployment_type: str = Field(min_length=1)
    availability: Literal["listed", "unavailable", "unknown"] = "unknown"
    processing: Boundary = Boundary()
    storage: Boundary = Boundary()
    evidence: tuple[Evidence, ...] = ()
    retirement_at: datetime | None = None

    @field_validator("retirement_at")
    @classmethod
    def retirement_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("Retirement timestamps must include a timezone")
        return value


class Policy(Model):
    models: tuple[str, ...] = ()
    processing: Boundary
    storage: Boundary | None = None
    providers: tuple[Provider, ...] = ("azure", "aws", "gcp")
    max_age_days: int = Field(default=7, ge=0)

    @field_validator("models", "providers")
    @classmethod
    def unique_selectors(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if any(not value.strip() for value in values):
            raise ValueError("Selectors cannot be empty strings")
        return tuple(dict.fromkeys(value.strip() for value in values))

    @field_validator("processing", "storage")
    @classmethod
    def require_known_policy(cls, value: Boundary | None) -> Boundary | None:
        if value is not None and (
            value.scope == "unknown" or (value.scope != "global" and not value.countries)
        ):
            raise ValueError("Policy requires explicit countries or global scope")
        return value


class Decision(Model):
    placement_id: str
    status: Status
    reasons: tuple[str, ...]
    evidence: tuple[Evidence, ...]


class Evaluation(Model):
    placement: Placement
    decision: Decision


class CatalogSource(Model):
    repository: str = Field(pattern=r"^https://\S+$")
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    downloaded_at: datetime

    @field_validator("downloaded_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.utcoffset() is None:
            raise ValueError("Download timestamps must include a timezone")
        return value


class Snapshot(Model):
    schema_version: Literal[1] = 1
    provenance: CatalogSource | None = None
    placements: tuple[Placement, ...] = ()

    @field_validator("placements")
    @classmethod
    def unique_ids(cls, values: tuple[Placement, ...]) -> tuple[Placement, ...]:
        ids = [placement.id for placement in values]
        if len(ids) != len(set(ids)):
            raise ValueError("Placement IDs must be unique")
        return values
