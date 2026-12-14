"""Bounded local-only web adapter for the existing interview engine."""
from dataclasses import dataclass
import secrets
from threading import Lock

from mechiq.interview_evidence import interview_evidence
from mechiq.interview_session import InterviewSession
from mechiq.safety import Presence, SafetyFlag
from mechiq.mech_safety_text import reported_hazard


class RequestError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True, slots=True)
class Case:
    session: InterviewSession = InterviewSession()
    revision: int = 0
    generation: int = 0

    @property
    def urgent(self) -> bool:
        return any(self.session.answers.get(flag.value) == "present" for flag in SafetyFlag)


def snapshot(token: str, case: Case) -> dict:
    step = case.session.step()
    question = step.question
    evidence = interview_evidence(case.session, snapshot_id=f"{token[:12]}-{case.revision}")
    return {
        "session": token, "revision": case.revision, "generation": case.generation,
        "mode": "rule_based", "urgent": case.urgent,
        "status": step.status.value, "message": step.message,
        "question": None if question is None else {
            "id": question.id, "prompt": question.prompt,
            "options": question.options, "limit": question.limit,
        },
        "answers": case.session.answers,
        "possible_areas": step.possible_areas,
        "observations": step.observations,
        "evidence": [{"id": item.observation_id, "key": item.key,
                      "source": item.source.value, "validity": item.validity.value,
                      "value": item.value} for item in evidence.observations],
    }


class CaseStore:
    """Process-memory cases. No uploads, external calls, or persistence."""
    def __init__(self):
        self._cases: dict[str, Case] = {}
        self._lock = Lock()

    def create(self, payload: dict) -> dict:
        if type(payload) is not dict or set(payload) not in (set(), {"previous_session"}):
            raise RequestError("Expected an empty object or previous_session.")
        previous = payload.get("previous_session")
        if previous is not None and (type(previous) is not str or len(previous) != 48):
            raise RequestError("Invalid previous session.")
        if "previous_session" in payload and previous is None:
            raise RequestError("Invalid previous session.")
        with self._lock:
            old = self._cases.get(previous) if previous else None
            if previous and old is None:
                raise RequestError("The previous conversation is unavailable.", 404)
            if old is None and len(self._cases) >= 32:
                raise RequestError("Local case capacity reached. Restart the local server to clear all cases.", 503)
            token = secrets.token_hex(24)
            session = InterviewSession()
            if old and old.urgent:
                # A new transcript cannot silently declare a known hazard absent.
                # Other vehicle/diagnostic context starts unknown again.
                for flag in SafetyFlag:
                    if old.session.answers.get(flag.value) == "present":
                        session = session.report_safety(flag, Presence.PRESENT)
            case = Case(session=session, generation=old.generation + 1 if old else 0)
            result = snapshot(token, case)
            self._cases[token] = case
            if previous:
                del self._cases[previous]
            return result

    def action(self, payload: dict) -> dict:
        keys = {"session", "revision", "kind", "question_id", "value"}
        if type(payload) is not dict or set(payload) != keys:
            raise RequestError("Invalid action fields.")
        token, revision, kind, key, value = (payload[k] for k in
            ("session", "revision", "kind", "question_id", "value"))
        if (type(token) is not str or len(token) != 48 or
                type(revision) is not int or revision < 0 or
                any(type(item) is not str for item in (kind, key, value)) or
                len(key) > 80 or len(value) > 1000):
            raise RequestError("Invalid action values.")
        if kind not in {"read", "answer", "correct", "hazard", "resume", "reset"}:
            raise RequestError("Unknown action.")
        if kind in {"read", "resume", "reset"} and (key or value):
            raise RequestError("Unexpected action values.")
        # Free-text structured answers cannot bypass the same hazard screen.
        if kind in {"answer", "correct"}:
            detected = reported_hazard(value)
            if detected is not None:
                kind, key, value = "hazard", detected.value, "present"
        with self._lock:
            case = self._cases.get(token)
            if case is None:
                raise RequestError("Case unavailable. Start a new case only if appropriate.", 404)
            if kind == "read":
                return snapshot(token, case)
            # A reported urgent hazard takes priority over an outdated revision.
            # Nonurgent actions reserve the final event slot for hazard reporting.
            if kind == "hazard":
                if value != "present":
                    raise RequestError("Hazard reports must be present.")
                try:
                    flag = SafetyFlag(key)
                except ValueError:
                    raise RequestError("Unknown safety indicator.") from None
                if case.urgent:
                    return snapshot(token, case)
                session = case.session.report_safety(flag, Presence.PRESENT)
            else:
                if case.urgent:
                    raise RequestError("Urgent report is latched. Seek qualified assistance.", 409)
                if revision != case.revision:
                    raise RequestError("Case changed. Refresh the case before continuing.", 409)
                if kind == "reset":
                    session = InterviewSession()
                elif len(case.session.events) >= 127:
                    raise RequestError("Case event limit reached. Save your observations and seek assistance.", 409)
                elif kind == "resume":
                    session = case.session.resume()
                elif kind == "answer":
                    session = case.session.answer(key, value)
                else:
                    session = case.session.correct(key, value)
            updated = Case(session, case.revision + 1, case.generation + (kind == "reset"))
            result = snapshot(token, updated)
            self._cases[token] = updated
            return result
