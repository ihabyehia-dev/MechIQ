"""Validated, user-reported vehicle context, not authoritative vehicle identity."""
from dataclasses import dataclass
from enum import Enum
import unicodedata


class Powertrain(Enum):
    GASOLINE = "gasoline"
    DIESEL = "diesel"
    HYBRID = "hybrid"
    PLUG_IN_HYBRID = "plug_in_hybrid"
    BATTERY_ELECTRIC = "battery_electric"
    FUEL_CELL = "fuel_cell"
    OTHER = "other"


def _clean_optional_text(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string or None")
    if any(unicodedata.category(char) in {"Cc", "Cs"} for char in value):
        raise ValueError(f"{field} contains invalid characters")
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 100:
        raise ValueError(f"{field} must contain 1 to 100 characters")
    return cleaned


@dataclass(frozen=True, slots=True)
class VehicleContext:
    """Structured vehicle description.

    None means unknown, never an inferred default. A complete description is
    still only user-reported; it cannot establish vehicle configuration,
    recall eligibility, diagnostic coverage or roadworthiness.
    """

    make: str | None = None
    model: str | None = None
    model_year: int | None = None
    market: str | None = None
    powertrain: Powertrain | None = None

    def __post_init__(self) -> None:
        for field in ("make", "model", "market"):
            object.__setattr__(
                self, field, _clean_optional_text(getattr(self, field), field)
            )
        year = self.model_year
        if year is not None:
            # Reject bool (an int subclass) and ambiguous string/float years.
            if type(year) is not int:
                raise TypeError("model_year must be an integer or None")
            # A four-digit year is a format constraint, not a verification
            # of production history or the existence of a particular model.
            if not 1000 <= year <= 9999:
                raise ValueError("model_year must be a four-digit year")
        if self.powertrain is not None and not isinstance(self.powertrain, Powertrain):
            raise TypeError("powertrain must be a Powertrain or None")

    @property
    def missing_fields(self) -> tuple[str, ...]:
        """Return unknown fields in stable intake order."""
        return tuple(
            field for field in ("make", "model", "model_year", "market", "powertrain")
            if getattr(self, field) is None
        )
