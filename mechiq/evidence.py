"""Typed, immutable evidence records. Observations are not diagnoses."""
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import math
import re
import unicodedata


class EvidenceSource(Enum):
    USER_REPORT = "user_report"
    SCAN_IMPORT = "scan_import"
    MANUAL_MEASUREMENT = "manual_measurement"
    TECHNICIAN_DOCUMENT = "technician_document"


class EvidenceValidity(Enum):
    OBSERVED = "observed"
    UNKNOWN = "unknown"
    INVALID = "invalid"


EvidenceValue = str | int | float | bool | None
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", re.ASCII)
_KEY = re.compile(r"[a-z][a-z0-9_.-]{0,79}", re.ASCII)


def _text(value: str, field: str, limit: int) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field} must be text")
    if not value.strip() or len(value) > limit:
        raise ValueError(f"{field} must contain nonblank text of at most {limit} characters")
    if any(unicodedata.category(char) in {"Cc", "Cs"} for char in value):
        raise ValueError(f"{field} contains control or surrogate characters")


@dataclass(frozen=True, slots=True)
class Observation:
    """One attributed observation with explicit validity.

    Keys name the measured or reported property, not the inferred fault.
    Units are never inferred or converted. OBSERVED means a usable report,
    not verified truth. UNKNOWN and INVALID cannot supply usable values.
    Observation times are optional; supplied times must be timezone-aware.
    """

    observation_id: str
    key: str
    source: EvidenceSource
    validity: EvidenceValidity
    value: EvidenceValue = None
    unit: str | None = None
    observed_at: datetime | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        for field, pattern in (("observation_id", _ID), ("key", _KEY)):
            value = getattr(self, field)
            if not isinstance(value, str):
                raise TypeError(f"{field} must be text")
            if pattern.fullmatch(value) is None:
                raise ValueError(f"Invalid {field}")
        if not isinstance(self.source, EvidenceSource):
            raise TypeError("source must be an EvidenceSource")
        if not isinstance(self.validity, EvidenceValidity):
            raise TypeError("validity must be an EvidenceValidity")
        if self.reason is not None:
            _text(self.reason, "reason", 500)
        if self.unit is not None:
            _text(self.unit, "unit", 40)
        if self.validity is EvidenceValidity.OBSERVED:
            if type(self.value) not in (str, int, float, bool):
                raise TypeError("Observed values must be non-null scalar values")
            if isinstance(self.value, str):
                _text(self.value, "value", 1000)
            if isinstance(self.value, float) and not math.isfinite(self.value):
                raise ValueError("Numeric evidence must be finite")
            if self.unit is not None and type(self.value) not in (int, float):
                raise ValueError("Only numeric observed values may have units")
        else:
            if self.value is not None:
                raise ValueError("Unknown or invalid evidence cannot carry a usable value")
            if self.validity is EvidenceValidity.INVALID and self.reason is None:
                raise ValueError("Invalid evidence requires an explanatory reason")
        if self.observed_at is not None:
            if not isinstance(self.observed_at, datetime):
                raise TypeError("observed_at must be a datetime or None")
            if self.observed_at.utcoffset() is None:
                raise ValueError("observed_at must be timezone-aware")
            try:
                normalized = self.observed_at.astimezone(timezone.utc)
            except OverflowError as error:
                raise ValueError("observed_at is outside the representable UTC range") from error
            object.__setattr__(self, "observed_at", normalized)
