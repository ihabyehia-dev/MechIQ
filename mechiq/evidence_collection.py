"""Bounded, immutable collections of attributed observations."""
from dataclasses import dataclass

from mechiq.evidence import Observation, EvidenceValidity

MAX_OBSERVATIONS = 1024


@dataclass(frozen=True, slots=True)
class EvidenceCollection:
    """Preserve source order; never silently overwrite observation identifiers."""

    observations: tuple[Observation, ...] = ()

    def __post_init__(self) -> None:
        if type(self.observations) is not tuple:
            raise TypeError("observations must be a tuple")
        if len(self.observations) > MAX_OBSERVATIONS:
            raise ValueError("Evidence collection exceeds capacity")
        identifiers = set()
        for observation in self.observations:
            if not isinstance(observation, Observation):
                raise TypeError("Expected Observation instances")
            if observation.observation_id in identifiers:
                raise ValueError("Duplicate observation identifier")
            identifiers.add(observation.observation_id)

    def append(self, observation: Observation) -> "EvidenceCollection":
        """Return a new validated collection without mutating the original."""
        return EvidenceCollection(self.observations + (observation,))

    def by_id(self, observation_id: str) -> Observation | None:
        if not isinstance(observation_id, str):
            raise TypeError("observation_id must be text")
        return next((o for o in self.observations
                     if o.observation_id == observation_id), None)

    def by_key(self, key: str, *, observed_only: bool = False) -> tuple[Observation, ...]:
        """Retain potentially contradictory observations rather than resolving them."""
        if not isinstance(key, str):
            raise TypeError("key must be text")
        if type(observed_only) is not bool:
            raise TypeError("observed_only must be boolean")
        return tuple(o for o in self.observations if o.key == key and
                     (not observed_only or o.validity is EvidenceValidity.OBSERVED))
