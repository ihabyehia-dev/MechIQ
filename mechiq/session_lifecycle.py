"""Bounded process-memory session lifetimes and explicit recovery notices."""
from dataclasses import dataclass


_MAX_RETENTION_SECONDS = 7 * 24 * 60 * 60


@dataclass(frozen=True, slots=True)
class SessionPolicy:
    """Finite local-preview retention; these limits do not provide authentication."""

    idle_timeout: float = 1800
    absolute_timeout: float = 28800
    recovery_timeout: float = 86400
    max_sessions: int = 32
    max_recoveries: int = 128

    def __post_init__(self):
        for name in ("idle_timeout", "absolute_timeout", "recovery_timeout"):
            value = getattr(self, name)
            # The bounded comparison rejects non-finite floats without
            # converting arbitrarily large integers to floats.
            if type(value) not in (int, float) or not 0 < value <= _MAX_RETENTION_SECONDS:
                raise ValueError(f"{name} must be greater than zero and at most seven days.")
        for name, maximum in (("max_sessions", 256), ("max_recoveries", 1024)):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError(f"{name} must be an integer between 1 and {maximum}.")


@dataclass(frozen=True, slots=True)
class SessionTimes:
    created_at: float
    last_active_at: float

    def expired(self, now: float, policy: SessionPolicy) -> bool:
        return (now - self.last_active_at >= policy.idle_timeout or
                now - self.created_at >= policy.absolute_timeout)


@dataclass(frozen=True, slots=True)
class RecoveryNotice:
    status: str
    message: str

    def public(self) -> dict:
        return {"status": self.status, "message": self.message}


RECOVERED = RecoveryNotice(
    "recovered",
    "This conversation expired. Its transcript and earlier interview answers were cleared. "
    "Unresolved urgent reports and reported vehicle details were retained. "
    "Confirm current parking and safety information before continuing; expiry does not resolve a hazard.",
)

HISTORY_UNAVAILABLE = RecoveryNotice(
    "history_unavailable",
    "The earlier conversation is unavailable after a restart or the recovery retention limit. "
    "This is a new case, not a restored record. Previously displayed urgent reports were re-reported "
    "where available; other safety information is unknown. Lost history does not mean a hazard is resolved.",
)
