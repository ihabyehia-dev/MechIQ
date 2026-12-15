"""Decode untrusted local model JSON without ambiguous or non-finite values."""
import json
import math


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate model response key.")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("Non-finite model response number.")


def _finite_float(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite model response number.")
    return result


def decode_model_object(text):
    """Require a JSON object, rejecting invalid numbers even in ignored fields."""
    if type(text) is not str:
        raise TypeError("Model response must be JSON text.")
    result = json.loads(text, object_pairs_hook=unique_object,
                        parse_constant=_reject_constant, parse_float=_finite_float)
    if type(result) is not dict:
        raise ValueError("Model response must be a JSON object.")
    return result
