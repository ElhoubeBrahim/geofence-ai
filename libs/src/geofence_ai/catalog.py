import os
import tempfile
from datetime import datetime
from pathlib import Path

from .models import CatalogSource, Decision, Evaluation, Placement, Policy, Snapshot
from .policy import evaluate


class Catalog:
    def __init__(
        self,
        placements: tuple[Placement, ...] = (),
        *,
        provenance: CatalogSource | None = None,
    ) -> None:
        self.snapshot = Snapshot(placements=placements, provenance=provenance)

    @classmethod
    def from_json(cls, data: str) -> "Catalog":
        snapshot = Snapshot.model_validate_json(data)
        return cls(snapshot.placements, provenance=snapshot.provenance)

    @classmethod
    def load(cls, path: str | Path) -> "Catalog":
        return cls.from_json(Path(path).read_text(encoding="utf-8"))

    @classmethod
    def load_directory(cls, path: str | Path) -> "Catalog":
        directory = Path(path)
        if (directory / "catalog.json").is_file():
            return cls.load(directory / "catalog.json")
        placements = []
        for provider in ("azure", "aws", "gcp"):
            source = directory / f"{provider}.json"
            if not source.is_file():
                raise FileNotFoundError(
                    f"No complete catalog at {directory}. Run geofence init "
                    "or use --catalog-dir ./catalogs from a repository checkout."
                )
            catalog = cls.load(source)
            if not catalog.snapshot.placements or any(
                item.provider != provider for item in catalog.snapshot.placements
            ):
                raise ValueError(f"{source} must contain nonempty {provider}-only placements")
            placements.extend(catalog.snapshot.placements)
        return cls(tuple(placements))

    def to_json(self) -> str:
        return self.snapshot.model_dump_json(indent=2)

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(self.to_json() + "\n")
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
        try:
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    def search(self, query: str = "", *, provider: str | None = None) -> tuple[Placement, ...]:
        return tuple(
            item
            for item in self.snapshot.placements
            if query.lower() in item.model_id.lower()
            and (provider is None or item.provider == provider)
        )

    def get(self, placement_id: str) -> Placement:
        for item in self.snapshot.placements:
            if item.id == placement_id:
                return item
        raise KeyError(placement_id)

    def discover(
        self,
        policy: Policy,
        query: str = "",
        *,
        now: datetime | None = None,
    ) -> tuple[Evaluation, ...]:
        return tuple(
            Evaluation(placement=item, decision=evaluate(item, policy, now=now))
            for item in self.search(query)
            if item.provider in policy.providers
            and (not policy.models or item.model_id in policy.models)
        )

    def check(
        self,
        model_id: str,
        policy: Policy,
        *,
        now: datetime | None = None,
    ) -> tuple[Decision, ...]:
        return tuple(
            evaluate(item, policy, now=now)
            for item in self.snapshot.placements
            if item.model_id == model_id
        )

    def merge(self, placements: tuple[Placement, ...]) -> "Catalog":
        Snapshot(placements=placements)
        indexed = {item.id: item for item in self.snapshot.placements}
        indexed.update({item.id: item for item in placements})
        return Catalog(tuple(sorted(indexed.values(), key=lambda item: item.id)))

    def diff(self, previous: "Catalog") -> dict[str, list[str]]:
        old = {item.id: item for item in previous.snapshot.placements}
        new = {item.id: item for item in self.snapshot.placements}
        return {
            "added": sorted(new.keys() - old.keys()),
            "removed": sorted(old.keys() - new.keys()),
            "changed": sorted(
                key
                for key in new.keys() & old.keys()
                if new[key].model_dump(exclude={"evidence"})
                != old[key].model_dump(exclude={"evidence"})
                or tuple((e.kind, e.source, e.description) for e in new[key].evidence)
                != tuple((e.kind, e.source, e.description) for e in old[key].evidence)
            ),
        }
