"""Replayable in-memory diagnostic interview state.

The event stream is untrusted input and is validated on every construction.
Corrections conservatively invalidate downstream answers; urgent safety reports
are latched and cannot be removed by editing earlier answers.
"""
from dataclasses import dataclass
from enum import Enum

from mechiq.interview import InterviewStep, answer_question, next_step, update_safety
from mechiq.safety import Presence, SafetyFlag

MAX_ORDINARY_EVENTS = 128
# The ordinary history budget cannot consume space needed for any distinct
# urgent report. Repeated reports do not consume this separate safety reserve.
_MAX_EVENTS = MAX_ORDINARY_EVENTS + len(SafetyFlag)
_SAFETY_IDS = frozenset(flag.value for flag in SafetyFlag)


class EventKind(Enum):
    ANSWER = "answer"
    CORRECTION = "correction"
    SAFETY = "safety"
    RESUME = "resume"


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
    if event.kind is EventKind.RESUME:
        if event.question_id != "session" or event.value != "recheck":
            raise ValueError("Invalid resume event")
        if any(state.get(key) == Presence.PRESENT.value for key in _SAFETY_IDS):
            return dict(state)
        return {key: value for key, value in state.items()
                if key != "parked" and key not in _SAFETY_IDS}
    if event.kind is EventKind.ANSWER:
        return answer_question(state, event.question_id, event.value)
    if event.kind is EventKind.SAFETY:
        return update_safety(state, SafetyFlag(event.question_id), Presence(event.value))
    if event.question_id not in state or event.question_id in _SAFETY_IDS:
        raise ValueError("Correct an existing non-safety answer; use a safety event for hazards")
    if any(state.get(key) == Presence.PRESENT.value for key in _SAFETY_IDS):
        raise ValueError("Urgent hazard is latched; a new professionally reviewed case is required")
    # Reconstruct the active question path, not dictionary insertion order.
    # Retain every safety report; a paused session must complete its fresh
    # safety screen before corrections to diagnostic facts can proceed.
    prior = {key: value for key, value in state.items() if key in _SAFETY_IDS}
    for _ in range(len(state) + 1):
        step = next_step(prior)
        if step.question is None:
            break
        key = step.question.id
        if key == event.question_id:
            return answer_question(prior, key, event.value)
        if key not in state:
            break
        prior = answer_question(prior, key, state[key])
    raise ValueError("Complete any pending safety screening before correcting an answer")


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
        ordinary_events = 0
        reported = set()
        for event in self.events:
            if not isinstance(event, InterviewEvent):
                raise TypeError("Expected InterviewEvent")
            # Classify only after validation: ANSWER normalizes surrounding
            # whitespace, while explicit SAFETY events require exact enum values.
            state = _apply(state, event)
            first_hazard = (
                event.kind in {EventKind.SAFETY, EventKind.ANSWER}
                and event.question_id in _SAFETY_IDS
                and state.get(event.question_id) == Presence.PRESENT.value
                and event.question_id not in reported
            )
            if first_hazard:
                reported.add(event.question_id)
            else:
                ordinary_events += 1
                if ordinary_events > MAX_ORDINARY_EVENTS:
                    raise ValueError("Too many ordinary session events")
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
        if presence is Presence.PRESENT and self.answers.get(flag.value) == presence.value:
            return self
        return InterviewSession(self.events + (InterviewEvent(EventKind.SAFETY, flag.value, presence.value),))

    def resume(self) -> "InterviewSession":
        """Require fresh parking and safety confirmation; retain historical facts."""
        return InterviewSession(self.events + (
            InterviewEvent(EventKind.RESUME, "session", "recheck"),
        ))
