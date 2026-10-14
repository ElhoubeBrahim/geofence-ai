import difflib
import os
import tempfile
from datetime import datetime
from pathlib import Path

from .models import (
    CatalogSource,
    Decision,
    Evaluation,
    ModelIndex,
    Placement,
    Policy,
    Snapshot,
)
from .policy import evaluate

MODELS_FILE = "models.json"


class Catalog:
    def __init__(
        self,
        placements: tuple[Placement, ...] = (),
        *,
        provenance: CatalogSource | None = None,
        models: ModelIndex | None = None,
    ) -> None:
        self.snapshot = Snapshot(placements=placements, provenance=provenance)
        self.models = models or ModelIndex()
        self._families = {
            (provider, model_id): name
            for name, family in self.models.models.items()
            for provider, ids in family.ids.items()
            for model_id in ids
        }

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
        models_path = directory / MODELS_FILE
        models = (
            ModelIndex.model_validate_json(models_path.read_text(encoding="utf-8"))
            if models_path.is_file()
            else None
        )
        if (directory / "catalog.json").is_file():
            catalog = cls.load(directory / "catalog.json")
            return cls(
                catalog.snapshot.placements, provenance=catalog.snapshot.provenance, models=models
            )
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
        return cls(tuple(placements), models=models)

    def to_json(self) -> str:
        return self.snapshot.model_dump_json(indent=2)

    def save(self, path: str | Path) -> None:
        self.write_atomic(Path(path), self.to_json())

    @staticmethod
    def write_atomic(target: Path, text: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(text + "\n")
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
        try:
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    def search(self, query: str = "", *, provider: str | None = None) -> tuple[Placement, ...]:
        """Placements whose model ID or shared model name contains the query."""
        query = query.lower()
        return tuple(
            item
            for item in self.snapshot.placements
            if (query in item.model_id.lower() or query in (self.family(item) or ""))
            and (provider is None or item.provider == provider)
        )

    def family(self, placement: Placement) -> str | None:
        """The shared model name for a placement, if models.json lists its model ID."""
        return self._families.get((placement.provider, placement.model_id))

    def resolve(self, name: str) -> dict[str, tuple[str, ...]]:
        """Model IDs per cloud for a shared model name, or else an exact cloud model ID.

        Shared names are matched exactly (they are lowercase), so a cloud-specific ID such as
        ``Llama-3.3-70B-Instruct`` still selects only that cloud's model. Only IDs present in
        the catalog are returned, so an empty result means no match.
        """
        present = {(item.provider, item.model_id) for item in self.snapshot.placements}
        family = self.models.models.get(name.strip())
        candidates = (
            family.ids.items()
            if family
            else ((provider, (name,)) for provider in ("azure", "aws", "gcp"))
        )
        resolved = {
            provider: tuple(model_id for model_id in ids if (provider, model_id) in present)
            for provider, ids in candidates
        }
        return {provider: ids for provider, ids in resolved.items() if ids}

    def suggest(self, name: str, limit: int = 3) -> list[str]:
        """Close shared names or model IDs for a selector that resolved to nothing."""
        options = {key.lower(): key for key in self.models.models}
        options.update({item.model_id.lower(): item.model_id for item in self.snapshot.placements})
        matches = difflib.get_close_matches(name.lower(), options, n=limit, cutoff=0.6)
        return [options[match] for match in matches]

    def expand(self, policy: Policy) -> Policy:
        """Replace shared model names in a policy with the cloud model IDs they stand for."""
        if not policy.models:
            return policy
        ids = [
            model_id
            for selector in policy.models
            for model_ids in (self.resolve(selector).values() or [(selector,)])
            for model_id in model_ids
        ]
        return policy.model_copy(update={"models": tuple(dict.fromkeys(ids))})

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
        policy = self.expand(policy)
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
        selected = {
            (provider, item) for provider, ids in self.resolve(model_id).items() for item in ids
        }
        policy = self.expand(policy)
        return tuple(
            evaluate(item, policy, now=now)
            for item in self.snapshot.placements
            if (item.provider, item.model_id) in selected
        )

    def merge(self, placements: tuple[Placement, ...]) -> "Catalog":
        Snapshot(placements=placements)
        indexed = {item.id: item for item in self.snapshot.placements}
        indexed.update({item.id: item for item in placements})
        return Catalog(
            tuple(sorted(indexed.values(), key=lambda item: item.id)), models=self.models
        )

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
