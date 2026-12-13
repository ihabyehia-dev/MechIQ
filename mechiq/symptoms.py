"""User-reported symptoms and context, not verified diagnoses."""
from dataclasses import dataclass
from enum import Enum
import unicodedata


class Onset(Enum):
    SUDDEN = "sudden"
    GRADUAL = "gradual"
    INTERMITTENT = "intermittent"
    UNKNOWN = "unknown"


class OperatingCondition(Enum):
    STARTUP = "startup"
    IDLE = "idle"
    ACCELERATION = "acceleration"
    BRAKING = "braking"
    TURNING = "turning"
    STEADY_SPEED = "steady_speed"
    PARKED = "parked"


@dataclass(frozen=True, slots=True)
class SymptomReport:
    """Record a report without interpreting its mechanical cause.

    An empty condition tuple means no conditions were supplied. Conditions
    describe prior observations, not instructions to reproduce a fault.
    """
    description: str
    onset: Onset = Onset.UNKNOWN
    conditions: tuple[OperatingCondition, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.description, str):
            raise TypeError("description must be text")
        if len(self.description) > 1000 or not self.description.strip():
            raise ValueError("description must contain 1 to 1000 characters")
        if any(unicodedata.category(c) in {"Cc", "Cs"} for c in self.description):
            raise ValueError("description contains control or surrogate characters")
        if not isinstance(self.onset, Onset):
            raise TypeError("onset must be an Onset")
        if type(self.conditions) is not tuple:
            raise TypeError("conditions must be a tuple")
        if len(self.conditions) > len(OperatingCondition):
            raise ValueError("Too many operating conditions")
        if any(not isinstance(c, OperatingCondition) for c in self.conditions):
            raise TypeError("conditions must contain OperatingCondition values")
        if len(set(self.conditions)) != len(self.conditions):
            raise ValueError("Duplicate operating conditions")
        object.__setattr__(self, "description", self.description.strip())
