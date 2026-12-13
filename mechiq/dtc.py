"""Parse five-character diagnostic trouble code display strings.

This module checks supported syntax only, not code assignment or fault meaning.
Reference: SAE J2012 (2025), Diagnostic Trouble Code Definitions,
https://saemobilus.sae.org/standards/j2012_202509-diagnostic-trouble-code-definitions
The five-character family prefix is also described in NHTSA DOT HS 812 575.
Extended DTCs, raw ECU frames, and manufacturer-specific lookup are out of scope.
"""
from dataclasses import dataclass
from enum import Enum
import re


class DTCSystem(Enum):
    POWERTRAIN = "P"
    BODY = "B"
    CHASSIS = "C"
    NETWORK = "U"


_FORMAT = re.compile(r"[PBCU][0-3][0-9A-F]{3}", re.ASCII)


@dataclass(frozen=True, slots=True)
class DiagnosticCode:
    """A syntactically valid canonical display code, not a confirmed fault."""

    code: str

    def __post_init__(self) -> None:
        if not isinstance(self.code, str):
            raise TypeError("DTC must be text")
        if not self.code.isascii():
            raise ValueError("DTC must contain ASCII characters only")
        # Accept ordinary surrounding spaces and lowercase ASCII from scanners.
        canonical = self.code.strip(" ").upper()
        if _FORMAT.fullmatch(canonical) is None:
            raise ValueError("Expected five-character DTC: P/B/C/U, 0-3, three hex digits")
        object.__setattr__(self, "code", canonical)

    @property
    def system(self) -> DTCSystem:
        return DTCSystem(self.code[0])

    def __str__(self) -> str:
        return self.code


def parse_dtc(text: str) -> DiagnosticCode:
    """Validate and normalize one code; never infer an assigned fault."""
    return DiagnosticCode(text)
