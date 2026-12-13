"""Replayable in-memory diagnostic interview state.

The event stream is untrusted input and is validated on every construction.
Corrections conservatively invalidate downstream answers; urgent safety reports
are latched and cannot be removed by editing earlier answers.
"""
from dataclasses import dataclass
from enum import Enum

from mechiq.interview import InterviewStep, answer_question, next_step, update_safety
from mechiq.safety import Presence, SafetyFlag

_MAX_EVENTS = 128
_SAFETY_IDS = frozenset(flag.value for flag in SafetyFlag)


class EventKind(Enum):
    ANSWER = "answer"
    CORRECTION = "correction"
    SAFETY = "safety"


@dataclass(frozen=True, slots=True)
class InterviewEvent:
    kind: EventKind
    question_id: str
    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, EventKind):
            raise TypeError("Expected EventKind")
        if type(self.question_id) is not str or type(self.value) is not str:
            raise TypeError("Event fields must be text")
        if not self.question_id or len(self.question_id) > 80 or len(self.value) > 1000:
            raise ValueError("Invalid event field length")


def _apply(state: dict[str, str], event: InterviewEvent) -> dict[str, str]:
    if event.kind is EventKind.ANSWER:
        return answer_question(state, event.question_id, event.value)
    if event.kind is EventKind.SAFETY:
        return update_safety(state, SafetyFlag(event.question_id), Presence(event.value))
    if event.question_id not in state or event.question_id in _SAFETY_IDS:
        raise ValueError("Correct an existing non-safety answer; use a safety event for hazards")
    if any(state.get(key) == Presence.PRESENT.value for key in _SAFETY_IDS):
        raise ValueError("Urgent hazard is latched; a new professionally reviewed case is required")
    # Retain previous facts only up to the corrected answer. Preserve all safety
    # observations, including reports supplied out of order through safety events.
    # Reconstruct their original order so regular questions remain deterministic.
    prior = {}
    before = True
    for key, value in state.items():
        if key == event.question_id:
            before = False
        elif before or key in _SAFETY_IDS:
            prior[key] = value
    return answer_question(prior, event.question_id, event.value)


@dataclass(frozen=True, slots=True)
class InterviewSession:
    events: tuple[InterviewEvent, ...] = ()

    def __post_init__(self) -> None:
        self._replay()

    def _replay(self) -> dict[str, str]:
        if type(self.events) is not tuple:
            raise TypeError("Events must be a tuple")
        if len(self.events) > _MAX_EVENTS:
            raise ValueError("Too many session events")
        state: dict[str, str] = {}
        for event in self.events:
            if not isinstance(event, InterviewEvent):
                raise TypeError("Expected InterviewEvent")
            state = _apply(state, event)
        return state

    @property
    def answers(self) -> dict[str, str]:
        """Return a fresh mapping, never mutable internal state."""
        return self._replay()

    def step(self) -> InterviewStep:
        return next_step(self.answers)

    def answer(self, question_id: str, value: str) -> "InterviewSession":
        return InterviewSession(self.events + (InterviewEvent(EventKind.ANSWER, question_id, value),))

    def correct(self, question_id: str, value: str) -> "InterviewSession":
        return InterviewSession(self.events + (InterviewEvent(EventKind.CORRECTION, question_id, value),))

    def report_safety(self, flag: SafetyFlag, presence: Presence) -> "InterviewSession":
        if not isinstance(flag, SafetyFlag) or not isinstance(presence, Presence):
            raise TypeError("Expected SafetyFlag and Presence")
        return InterviewSession(self.events + (InterviewEvent(EventKind.SAFETY, flag.value, presence.value),))

    def resume(self) -> "InterviewSession":
        """Reconfirm the user is safely parked before resuming a saved session.

        This intentionally drops downstream non-safety answers through a
        correction. Previously recorded urgent hazards remain latched.
        """
        state = self.answers
        if "parked" not in state or any(state.get(key) == Presence.PRESENT.value for key in _SAFETY_IDS):
            return self
        return self.correct("parked", "unknown")
