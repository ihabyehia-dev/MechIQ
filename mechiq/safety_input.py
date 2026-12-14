"""Strict adapter for structured safety reports from external callers."""
from mechiq.safety import Presence, SafetyAssessment, SafetyFlag, assess_safety


def assess_safety_input(payload: dict[str, str]) -> SafetyAssessment:
    """Translate documented enum values, then apply the existing safety gate.

    No coercion, guessed values, or aliases are accepted. Missing flags
    remain unknown; callers must treat validation errors as incomplete input.
    """
    if type(payload) is not dict:
        raise TypeError("Safety input must be an object")
    if len(payload) > len(SafetyFlag):
        raise ValueError("Too many safety indicators")
    observations: dict[SafetyFlag, Presence] = {}
    for key, value in payload.items():
        if type(key) is not str or type(value) is not str:
            raise TypeError("Safety keys and values must be strings")
        try:
            flag = SafetyFlag(key)
            presence = Presence(value)
        except ValueError as error:
            raise ValueError("Unrecognized safety indicator or presence value") from error
        observations[flag] = presence
    return assess_safety(observations)
