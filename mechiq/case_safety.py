"""Immutable, case-scoped records of unresolved user-reported hazards.

The application supplies receipt times and intake channels after validating the
request. Neither model output nor a client-supplied history is an authority to
create, replace or clear this ledger. Receipt time records when the application
accepted a report; the time a vehicle condition occurred remains unknown.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from hashlib import sha256
import re
import unicodedata

from mechiq.safety import SafetyFlag


_CASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", re.ASCII)
_VEHICLE_FIELDS = (
    "make", "model", "model_year", "market", "powertrain", "engine", "transmission",
)


class SafetyReportChannel(Enum):
    EXPLICIT = "explicit_report"
    STRUCTURED = "structured_answer"
    CHAT = "chat_message"
    RECOVERY = "recovery_report"


def _case_id(value: str) -> None:
    if type(value) is not str or _CASE_ID.fullmatch(value) is None:
        raise ValueError("Expected a bounded case identifier")


def _received_at(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("received_at must be a datetime")
    if value.utcoffset() is None:
        raise ValueError("received_at must be timezone-aware")
    try:
        return value.astimezone(timezone.utc)
    except OverflowError as error:
        raise ValueError("received_at is outside the representable UTC range") from error


def _vehicle_context(value: tuple[tuple[str, str], ...]) -> None:
    if type(value) is not tuple:
        raise TypeError("Vehicle context must be an immutable tuple")
    if len(value) > len(_VEHICLE_FIELDS):
        raise ValueError("Too many vehicle context fields")
    seen = set()
    for pair in value:
        if type(pair) is not tuple or len(pair) != 2:
            raise TypeError("Vehicle context entries must be key/value tuples")
        key, text = pair
        if type(key) is not str or key not in _VEHICLE_FIELDS or key in seen:
            raise ValueError("Invalid or duplicate vehicle context field")
        if type(text) is not str:
            raise TypeError("Reported vehicle values must be text")
        if (not text.strip() or len(text) > 100 or text.strip().lower() == "unknown"
                or any(unicodedata.category(char) in {"Cc", "Cs"} for char in text)):
            raise ValueError("Invalid reported vehicle context value")
        seen.add(key)


def reported_vehicle_context(answers: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    """Capture known user reports without inventing or verifying vehicle identity.

    Unknown fields and non-vehicle answers are omitted. This is a snapshot of
    attributed context, not a VIN lookup, a garage record, or model extraction.
    """
    if not isinstance(answers, Mapping):
        raise TypeError("Reported vehicle context must be a mapping")
    result = []
    for key in _VEHICLE_FIELDS:
        if key not in answers:
            continue
        value = answers[key]
        if type(value) is not str:
            raise TypeError("Reported vehicle values must be text")
        if not value.strip() or value.strip().lower() == "unknown":
            continue
        result.append((key, value))
    context = tuple(result)
    _vehicle_context(context)
    return context


@dataclass(frozen=True, slots=True)
class HazardReport:
    case_id: str
    flag: SafetyFlag
    received_at: datetime
    channel: SafetyReportChannel
    vehicle_context: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        _case_id(self.case_id)
        if not isinstance(self.flag, SafetyFlag):
            raise TypeError("Expected a SafetyFlag")
        if not isinstance(self.channel, SafetyReportChannel):
            raise TypeError("Expected a server-selected SafetyReportChannel")
        object.__setattr__(self, "received_at", _received_at(self.received_at))
        _vehicle_context(self.vehicle_context)

    @property
    def report_id(self) -> str:
        """Stable across retries, transcript rotations and checkpoint recovery."""
        digest = sha256(f"{self.case_id}:{self.flag.value}".encode("ascii")).hexdigest()
        return "hazard_" + digest[:40]

    def public(self) -> dict:
        """Return an independent display record, never an authoritative input."""
        return {
            "id": self.report_id,
            "case_id": self.case_id,
            "flag": self.flag.value,
            "source": "user_report",
            "validity": "observed",
            "status": "unresolved",
            "channel": self.channel.value,
            "received_at": self.received_at.isoformat(),
            "observed_at": None,
            "vehicle_context": dict(self.vehicle_context),
        }


@dataclass(frozen=True, slots=True)
class SafetyLedger:
    """Retain one first report per hazard for this case without a clear action."""

    case_id: str
    reports: tuple[HazardReport, ...] = ()

    def __post_init__(self) -> None:
        _case_id(self.case_id)
        if type(self.reports) is not tuple:
            raise TypeError("Safety reports must be an immutable tuple")
        if len(self.reports) > len(SafetyFlag):
            raise ValueError("Too many distinct safety reports")
        seen = set()
        for report in self.reports:
            if not isinstance(report, HazardReport):
                raise TypeError("Expected HazardReport records")
            if report.case_id != self.case_id:
                raise ValueError("A safety report belongs to a different case")
            if report.flag in seen:
                raise ValueError("Duplicate hazard in the safety ledger")
            seen.add(report.flag)

    @property
    def urgent(self) -> bool:
        return bool(self.reports)

    @property
    def flags(self) -> tuple[SafetyFlag, ...]:
        return tuple(report.flag for report in self.reports)

    def record(self, flags: tuple[SafetyFlag, ...], *, received_at: datetime,
               channel: SafetyReportChannel,
               vehicle_context: tuple[tuple[str, str], ...] = ()) -> "SafetyLedger":
        """Append distinct reports atomically; retries never rewrite provenance.

        Callers serialize updates with the case store's lock. The ledger itself
        is immutable, so an unsuccessful or concurrent proposal cannot alter
        an earlier version. It is intentionally bounded by the known flags.
        """
        if type(flags) is not tuple:
            raise TypeError("Safety flags must be an immutable tuple")
        if len(flags) > len(SafetyFlag):
            raise ValueError("Too many safety flags")
        if any(not isinstance(flag, SafetyFlag) for flag in flags):
            raise TypeError("Expected SafetyFlag values")
        received_at = _received_at(received_at)
        if not isinstance(channel, SafetyReportChannel):
            raise TypeError("Expected a server-selected SafetyReportChannel")
        _vehicle_context(vehicle_context)
        reports = list(self.reports)
        seen = set(self.flags)
        for flag in flags:
            if flag in seen:
                continue
            reports.append(HazardReport(self.case_id, flag, received_at, channel, vehicle_context))
            seen.add(flag)
        if len(reports) == len(self.reports):
            return self
        return SafetyLedger(self.case_id, tuple(reports))

    def public(self) -> list[dict]:
        return [report.public() for report in self.reports]
