"""JSON-compatible observation dictionaries with strict field validation.

Integer values use the interoperable JSON safe-integer range so consumers
using binary64 numbers cannot silently round an exact integer observation.
The bound applies at this codec boundary, not to the Python evidence model.
"""
from datetime import datetime
import re

from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation

_REQUIRED = frozenset({"observation_id", "key", "source", "validity"})
_FIELDS = _REQUIRED | {"value", "unit", "observed_at", "reason"}
_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", re.ASCII
)


_MAX_JSON_INTEGER = 2**53 - 1


def _validate_json_integer(value):
    if type(value) is int and not -_MAX_JSON_INTEGER <= value <= _MAX_JSON_INTEGER:
        raise ValueError("Evidence integer is outside the interoperable JSON range")


def encode_observation(observation: Observation) -> dict:
    if not isinstance(observation, Observation):
        raise TypeError("Expected Observation")
    _validate_json_integer(observation.value)
    return {
        "observation_id": observation.observation_id,
        "key": observation.key,
        "source": observation.source.value,
        "validity": observation.validity.value,
        "value": observation.value,
        "unit": observation.unit,
        "observed_at": (observation.observed_at.isoformat()
                        if observation.observed_at is not None else None),
        "reason": observation.reason,
    }


def decode_observation(payload: dict) -> Observation:
    """Decode an already-parsed object, not raw untrusted JSON bytes."""
    if type(payload) is not dict:
        raise TypeError("Observation must be an object")
    if not _REQUIRED <= payload.keys() or not payload.keys() <= _FIELDS:
        raise ValueError("Missing or unexpected observation fields")
    if type(payload["source"]) is not str or type(payload["validity"]) is not str:
        raise TypeError("source and validity must be strings")
    timestamp = payload.get("observed_at")
    if timestamp is not None:
        if type(timestamp) is not str:
            raise TypeError("observed_at must be an ISO timestamp or null")
        if len(timestamp) > 32 or _TIMESTAMP.fullmatch(timestamp) is None:
            raise ValueError("observed_at must include date, time and timezone")
        timestamp = datetime.fromisoformat(timestamp)
    record = Observation(
        observation_id=payload["observation_id"], key=payload["key"],
        source=EvidenceSource(payload["source"]),
        validity=EvidenceValidity(payload["validity"]),
        value=payload.get("value"), unit=payload.get("unit"),
        observed_at=timestamp, reason=payload.get("reason"),
    )
    _validate_json_integer(record.value)
    return record
