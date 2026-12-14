"""Conservative English text screening; never establishes absence of a hazard."""
import re
import unicodedata
from mechiq.safety import SafetyFlag

_HAZARD = (
    (SafetyFlag.FIRE_OR_SMOKE, r"\b(?:my (?:car|engine|vehicle) (?:is (?:smoking|on fire)|caught fire)|smoke (?:is )?coming from (?:my|the) (?:engine|car|hood|vehicle)|(?:there is|i see) (?:fire|smoke) (?:from|under|in))\b"),
    (SafetyFlag.BRAKING_LOSS, r"\b(?:my brakes (?:don't work|do not work|aren't working|failed|stopped working)|(?:i )?(?:lost|have lost) (?:my )?brakes|i (?:can't|cannot) brake|brake pedal (?:goes|went|sinks) to the floor)\b"),
    (SafetyFlag.STEERING_LOSS, r"\b(?:i (?:can't|cannot) steer|(?:i )?(?:lost|have lost) steering(?: control)?|my steering (?:failed|stopped working))\b"),
    (SafetyFlag.CRITICAL_OIL_PRESSURE, r"\b(?:(?:my |the )?(?:red |critical )?oil.pressure (?:warning|light) (?:is on|came on|is lit)|no oil pressure)\b"),
    (SafetyFlag.OVERHEATING_WARNING, r"\b(?:my (?:car|engine|vehicle) (?:is overheating|overheated)|(?:the |my )?temperature warning (?:is on|came on)|temperature gauge (?:is in|went into) the red)\b"),
)

def reported_hazard(text):
    normalized = unicodedata.normalize("NFKC", text).replace("’", "'").lower()
    return next((flag for flag, pattern in _HAZARD if re.search(pattern, normalized)), None)


