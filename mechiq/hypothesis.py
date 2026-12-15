"""Unconfirmed diagnostic hypotheses with traceable observation references."""
from dataclasses import dataclass
import unicodedata

from mechiq.evidence import EvidenceValidity
from mechiq.evidence_collection import EvidenceCollection


def _text(value: str, field: str, limit: int) -> None:
    if type(value) is not str:
        raise TypeError(f"{field} must be text")
    if not value.strip() or len(value) > limit:
        raise ValueError(f"Invalid {field} length")
    if any(unicodedata.category(c) in {"Cc", "Cs"} for c in value):
        raise ValueError(f"Invalid characters in {field}")


@dataclass(frozen=True, slots=True)
class Hypothesis:
    """A candidate explanation, never a verified diagnosis or repair instruction."""
    description: str
    limitations: str
    supporting_ids: tuple[str, ...]
    contradictory_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _text(self.description, "description", 500)
        _text(self.limitations, "limitations", 1000)
        for group in (self.supporting_ids, self.contradictory_ids):
            if type(group) is not tuple:
                raise TypeError("Evidence references must be tuples")
            if len(group) > 128:
                raise ValueError("Too many references")
            for identifier in group:
                _text(identifier, "observation identifier", 80)
            if len(set(group)) != len(group):
                raise ValueError("Repeated evidence reference")
        if not self.supporting_ids:
            raise ValueError("A hypothesis needs supporting observations")
        if set(self.supporting_ids) & set(self.contradictory_ids):
            raise ValueError("A reference cannot support and contradict the same hypothesis")

    def validate_against(self, evidence: EvidenceCollection) -> None:
        """Reject absent, invalid or unknown references; do not certify truth."""
        if not isinstance(evidence, EvidenceCollection):
            raise TypeError("Expected an EvidenceCollection")
        references = self.supporting_ids + self.contradictory_ids
        if len(references) > 1 and type(evidence) is EvidenceCollection:
            # Collection IDs are unique. Resolve multiple references in one
            # pass, without building or retaining an index of unrelated records.
            pending = set(references)
            for observation in evidence.observations:
                if observation.observation_id in pending:
                    if observation.validity is not EvidenceValidity.OBSERVED:
                        break
                    pending.remove(observation.observation_id)
                    if not pending:
                        return
            raise ValueError("Reference must identify a usable observation")
        # Keep the inexpensive single lookup and subclass lookup semantics.
        for identifier in references:
            observation = evidence.by_id(identifier)
            if observation is None or observation.validity is not EvidenceValidity.OBSERVED:
                raise ValueError("Reference must identify a usable observation")
