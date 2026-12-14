"""Project active interview answers into attributed, snapshot-local evidence."""
import re

from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation
from mechiq.evidence_collection import EvidenceCollection
from mechiq.interview_session import InterviewSession
from mechiq.safety import SafetyFlag

_SNAPSHOT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,31}", re.ASCII)
_SAFETY_IDS = frozenset(flag.value for flag in SafetyFlag)


def interview_evidence(session: InterviewSession, *, snapshot_id: str) -> EvidenceCollection:
    """Return the current report, not superseded historical answers.

    Supply a distinct snapshot identifier for each revision that will be
    retained or compared. Identifiers are stable within that snapshot only.
    The interview has no observation timestamps, so none are invented.
    A safety answer is still a user report, not a substitute for the safety
    gate. Parking confirmation is application context, not vehicle evidence.
    """
    if not isinstance(session, InterviewSession):
        raise TypeError("Expected InterviewSession")
    if type(snapshot_id) is not str:
        raise TypeError("snapshot_id must be text")
    if _SNAPSHOT_ID.fullmatch(snapshot_id) is None:
        raise ValueError("Invalid snapshot identifier")
    records = []
    for question_id, value in sorted(session.answers.items()):
        if question_id == "parked":
            continue
        prefix = "interview.safety." if question_id in _SAFETY_IDS else "interview."
        unknown = value == "unknown"
        records.append(Observation(
            observation_id=f"{snapshot_id}:{question_id}",
            key=prefix + question_id,
            source=EvidenceSource.USER_REPORT,
            validity=EvidenceValidity.UNKNOWN if unknown else EvidenceValidity.OBSERVED,
            value=None if unknown else value,
        ))
    return EvidenceCollection(tuple(records))
