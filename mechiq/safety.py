"""Conservative, deterministic screening of user-reported safety indicators.

This is an engineering prototype, not a validated vehicle safety assessment.
Absent reports never establish that a vehicle is roadworthy.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum


class SafetyFlag(Enum):
    FIRE_OR_SMOKE = "fire_or_smoke"
    BRAKING_LOSS = "braking_loss"
    STEERING_LOSS = "steering_loss"
    CRITICAL_OIL_PRESSURE = "critical_oil_pressure"
    OVERHEATING_WARNING = "overheating_warning"


class Presence(Enum):
    PRESENT = "present"
    ABSENT = "absent"
    UNKNOWN = "unknown"


class TriageStatus(Enum):
    URGENT = "urgent"
    INCOMPLETE = "incomplete"
    NO_REPORTED_FLAGS = "no_reported_flags"


@dataclass(frozen=True, slots=True)
class SafetyAssessment:
    status: TriageStatus
    reported_flags: tuple[SafetyFlag, ...]
    unknown_flags: tuple[SafetyFlag, ...]
    message: str


def assess_safety(observations: Mapping[SafetyFlag, Presence]) -> SafetyAssessment:
    """Evaluate structured observations; omitted flags are unknown.

    Explicit hazards take priority over missing information. Inputs with unknown
    keys or invalid values are rejected, rather than silently treated as absent.
    """
    if not isinstance(observations, Mapping):
        raise TypeError("Safety observations must be a mapping")
    # Validate and assess the same values, even for a live Mapping.
    snapshot: dict[SafetyFlag, Presence] = {}
    for flag, presence in observations.items():
        if not isinstance(flag, SafetyFlag) or not isinstance(presence, Presence):
            raise ValueError("Expected SafetyFlag keys and Presence values")
        if flag in snapshot:
            raise ValueError("Duplicate safety indicator")
        snapshot[flag] = presence

    reported = tuple(
        flag for flag in SafetyFlag
        if snapshot.get(flag, Presence.UNKNOWN) is Presence.PRESENT
    )
    unknown = tuple(
        flag for flag in SafetyFlag
        if snapshot.get(flag, Presence.UNKNOWN) is Presence.UNKNOWN
    )

    if reported:
        return SafetyAssessment(
            TriageStatus.URGENT, reported, unknown,
            "A potentially serious hazard is reported. Do not continue the "
            "journey. If driving, prioritize stopping in a safe location; do "
            "not use this application while driving. Seek roadside assistance "
            "or emergency services if there is immediate danger.",
        )
    if unknown:
        return SafetyAssessment(
            TriageStatus.INCOMPLETE, reported, unknown,
            "Important safety information is missing. Do not infer that the "
            "vehicle is safe. Clarify the reported indicators from a safe "
            "location before continuing the diagnostic assessment.",
        )
    return SafetyAssessment(
        TriageStatus.NO_REPORTED_FLAGS, reported, unknown,
        "None of the listed urgent indicators were reported. This is not "
        "a roadworthiness assessment or permission to continue driving.",
    )
