"""Detect exact-value disagreements without adjudicating observation truth."""
from dataclasses import dataclass
from datetime import datetime

from mechiq.evidence import EvidenceValidity
from mechiq.evidence_collection import EvidenceCollection


@dataclass(frozen=True, slots=True)
class EvidenceDisagreement:
    key: str
    unit: str | None
    observed_at: datetime
    observation_ids: tuple[str, ...]


def find_disagreements(evidence: EvidenceCollection, *,
                       scalar_keys: frozenset[str]) -> tuple[EvidenceDisagreement, ...]:
    """Flag exact-value disagreements for comparable, simultaneous reports.

    Only keys the caller explicitly identifies as single-valued are compared.
    Multi-valued observations such as DTC lists must not be treated as conflicts.
    Different times, units, and scalar categories are not compared. Missing
    timestamps are excluded rather than assumed simultaneous. No tolerance,
    unit conversion, source weighting, or correctness determination is applied.
    """
    if not isinstance(evidence, EvidenceCollection):
        raise TypeError("Expected EvidenceCollection")
    if type(scalar_keys) is not frozenset or any(type(k) is not str for k in scalar_keys):
        raise TypeError("scalar_keys must be a frozenset of strings")
    groups: dict[tuple, list] = {}
    for observation in evidence.observations:
        if (observation.key not in scalar_keys
                or observation.validity is not EvidenceValidity.OBSERVED
                or observation.observed_at is None):
            continue
        kind = "number" if type(observation.value) in (int, float) else type(observation.value).__name__
        group = (observation.key, observation.unit, observation.observed_at, kind)
        groups.setdefault(group, []).append(observation)
    result = []
    for (key, unit, when, _), observations in groups.items():
        if len({o.value for o in observations}) > 1:
            result.append(EvidenceDisagreement(key, unit, when,
                                               tuple(o.observation_id for o in observations)))
    return tuple(result)
