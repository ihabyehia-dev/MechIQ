"""Bounded local-only cases, immutable hazard records and explicit recovery."""
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
import logging
import re
import secrets
from threading import Event, RLock, local
from time import monotonic
import unicodedata

from mechiq.case_safety import SafetyLedger, SafetyReportChannel, reported_vehicle_context
from mechiq.interview_evidence import interview_evidence
from mechiq.interview_session import InterviewSession
from mechiq.mech_safety_text import reported_hazards
from mechiq.safety import Presence, SafetyFlag
from mechiq.session_lifecycle import HISTORY_UNAVAILABLE, RECOVERED, RecoveryNotice, SessionPolicy, SessionTimes


_TOKEN = re.compile(r"[a-f0-9]{48}", re.ASCII)
_TRANSITION_ID = re.compile(r"[A-Za-z0-9_-]{8,80}", re.ASCII)
_VEHICLE_FIELDS = frozenset({"make", "model", "model_year", "market", "powertrain", "engine", "transmission"})
_CONTEXT_CHANGED = (
    "The reported vehicle changed. Earlier interview answers were cleared and need fresh confirmation. "
    "Urgent reports remain unresolved for the vehicle context recorded with each report; "
    "they do not verify the condition of a different vehicle."
)
_CONTEXT_CLEARED = (
    "The reported vehicle was cleared. Earlier interview answers were cleared and need fresh confirmation."
)


class RequestError(ValueError):
    def __init__(self, message: str, status: int = 400, *, code: str | None = None,
                 recoverable: bool | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.recoverable = recoverable

    def public(self) -> dict:
        result = {"error": str(self)}
        if self.code is not None:
            result["code"] = self.code
        if self.recoverable is not None:
            result["recoverable"] = self.recoverable
        return result


def _new_ledger() -> SafetyLedger:
    return SafetyLedger(secrets.token_hex(16))


@dataclass(frozen=True, slots=True)
class Case:
    session: InterviewSession = InterviewSession()
    revision: int = 0
    generation: int = 0
    safety: SafetyLedger = field(default_factory=_new_ledger)
    reported_vehicle: tuple[tuple[str, str], ...] = ()
    vehicle_selection: tuple[tuple[str, str], ...] | None = None
    recovery: RecoveryNotice | None = None
    context_notice: str = ""

    @property
    def case_id(self) -> str:
        return self.safety.case_id

    @property
    def urgent(self) -> bool:
        return self.safety.urgent


@dataclass(frozen=True, slots=True)
class _RetiredSession:
    reason: str
    until: float
    checkpoint: Case | None = None
    request_id: str = ""
    fingerprint: str = ""
    successor: tuple[str, int, str] | None = None


def snapshot(token: str, case: Case) -> dict:
    step = case.session.step()
    question = step.question
    evidence = interview_evidence(case.session, snapshot_id=f"{token[:12]}-{case.revision}")
    return {
        "session": token, "case_id": case.case_id,
        "revision": case.revision, "generation": case.generation,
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
        "hazards": case.safety.public(),
        "reported_vehicle": dict(case.reported_vehicle),
        "recovery": case.recovery.public() if case.recovery else None,
        "context_notice": case.context_notice,
    }


def _validate_token(token):
    if type(token) is not str or _TOKEN.fullmatch(token) is None:
        raise RequestError("Invalid session identifier.")


def _validate_generation(generation):
    if type(generation) is not int or generation < 0:
        raise RequestError("Invalid conversation generation.")


def _validate_vehicle(vehicle):
    if (type(vehicle) is not dict or set(vehicle) - _VEHICLE_FIELDS or
            any(type(value) is not str or len(value) > 100 or
                any(unicodedata.category(char) in {"Cc", "Cs"} for char in value)
                for value in vehicle.values()) or
            (vehicle.get("model_year", "") and vehicle["model_year"] != "unknown" and
             re.fullmatch(r"[0-9]{4}", vehicle["model_year"]) is None)):
        raise RequestError("Invalid reported vehicle context.")
    return reported_vehicle_context(vehicle)


def _vehicle_selection(vehicle):
    """Distinguish a changed garage draft from its repeated transport copies."""
    return tuple(sorted((key, value.strip().casefold()) for key, value in vehicle.items()))


def _safety_session(safety):
    session = InterviewSession()
    for flag in safety.flags:
        session = session.report_safety(flag, Presence.PRESENT)
    return session


class CaseStore:
    """Finite process-memory cases; no authentication or private disk records.

    Lock order is ChatService's guard, then this store's RLock. Retirement
    callbacks run only after the outermost store lock has been released, even
    for nested guards. Cancellation Events are set immediately under the lock.
    No model or network call may run while a store guard is held.
    """

    def __init__(self, *, policy=None, clock=monotonic, utcnow=None):
        self.policy = policy if policy is not None else SessionPolicy()
        if not isinstance(self.policy, SessionPolicy):
            raise TypeError("Expected SessionPolicy")
        self._clock = clock
        self._utcnow = utcnow or (lambda: datetime.now(timezone.utc))
        self._cases: dict[str, Case] = {}
        self._times: dict[str, SessionTimes] = {}
        self._retired: OrderedDict[str, _RetiredSession] = OrderedDict()
        self._operations: dict[str, set[Event]] = {}
        self._lock = RLock()
        self._local = local()
        self._listeners = []
        self._closed = False

    @contextmanager
    def _locked(self):
        notifications = []
        self._lock.acquire()
        depth = getattr(self._local, "depth", 0)
        if depth == 0:
            self._local.notifications = []
        self._local.depth = depth + 1
        try:
            yield
        finally:
            self._local.depth = depth
            if depth == 0:
                notifications = self._local.notifications
                del self._local.notifications
            self._lock.release()
            if depth == 0:
                self._notify(notifications)

    def _notify(self, notifications):
        if not notifications:
            return
        with self._lock:
            listeners = tuple(self._listeners)
        for notification in notifications:
            for callback in listeners:
                try:
                    callback(*notification)
                except Exception:
                    # Tokens, conversation content and provider details are private.
                    logging.getLogger(__name__).error("A session retirement listener failed.")

    def add_retirement_listener(self, callback):
        if not callable(callback):
            raise TypeError("Expected a retirement callback")
        with self._lock:
            self._listeners.append(callback)

    def _require_open(self):
        if self._closed:
            raise RequestError("The local server is shutting down. Reconnect after it restarts.",
                               503, code="server_shutting_down", recoverable=False)

    def _unavailable(self, token):
        retired = self._retired.get(token)
        if retired and retired.checkpoint is not None:
            return RequestError(
                "This conversation expired. Recover its retained safety information before continuing.",
                410, code="session_expired", recoverable=True)
        if retired:
            return RequestError(
                "This conversation was replaced or already recovered. Use the current conversation.",
                410, code="session_retired", recoverable=False)
        return RequestError(
            "The earlier conversation is unavailable after a restart or the recovery retention limit. "
            "Starting fresh requires acknowledgement; lost history does not resolve urgent reports.",
            410, code="session_unavailable", recoverable=False)

    def _require_case(self, token, generation=None):
        self._require_open()
        case = self._cases.get(token)
        if case is None:
            raise self._unavailable(token)
        if generation is not None and (type(generation) is not int or generation != case.generation):
            raise RequestError("This request belongs to an earlier conversation. Refresh before continuing.",
                               409, code="stale_generation")
        return case

    def _touch(self, token, now):
        self._times[token] = replace(self._times[token], last_active_at=now)

    def _checkpoint(self, case):
        # Only positive hazards and attributed vehicle fields survive expiry.
        # No transcript, symptom answers or negative safety assessment is retained.
        vehicle = {**dict(case.reported_vehicle), **dict(reported_vehicle_context(case.session.answers))}
        return replace(case, session=_safety_session(case.safety), revision=0,
                       reported_vehicle=reported_vehicle_context(vehicle))

    def _retire(self, token, reason, now, *, recoverable=False):
        case = self._cases.pop(token)
        self._times.pop(token)
        for operation in self._operations.pop(token, ()):
            operation.set()
        checkpoint = self._checkpoint(case) if recoverable else None
        self._retired[token] = _RetiredSession(reason, now + self.policy.recovery_timeout, checkpoint)
        self._retired.move_to_end(token)
        while len(self._retired) > self.policy.max_recoveries:
            self._retired.popitem(last=False)
        self._local.notifications.append((token, case.generation, reason))

    def _cleanup(self, now):
        for token, retired in list(self._retired.items()):
            if now >= retired.until:
                del self._retired[token]
        expired = [token for token, times in self._times.items() if times.expired(now, self.policy)]
        for token in expired:
            self._retire(token, "expired", now, recoverable=True)
        return len(expired)

    def cleanup(self):
        """Retire abandoned cases and bound recovery memory without network work."""
        with self._locked():
            return 0 if self._closed else self._cleanup(self._clock())

    @contextmanager
    def guard(self, token, generation=None, *, touch=False):
        """Atomically validate a live generation and guard a short memory commit."""
        _validate_token(token)
        with self._locked():
            self._require_open()
            now = self._clock()
            self._cleanup(now)
            case = self._require_case(token, generation)
            if touch:
                self._touch(token, now)
            yield snapshot(token, case)

    def register_operation(self, token, generation, event):
        """Called inside guard before publishing a run; never dispatch callbacks."""
        _validate_token(token)
        _validate_generation(generation)
        if not isinstance(event, Event):
            raise TypeError("Expected a cancellation Event")
        with self._lock:
            self._require_case(token, generation)
            if self._times[token].expired(self._clock(), self.policy):
                event.set()
                raise RequestError("This conversation expired before the request started.",
                                   410, code="session_expired", recoverable=True)
            self._operations.setdefault(token, set()).add(event)

    def unregister_operation(self, token, event):
        """Release a run binding without extending the session's lifetime."""
        with self._lock:
            operations = self._operations.get(token)
            if operations is not None:
                operations.discard(event)
                if not operations:
                    del self._operations[token]

    def close(self):
        """Reject new work and retire all active operations before server close."""
        with self._locked():
            if self._closed:
                return
            self._closed = True
            for token, case in self._cases.items():
                for operation in self._operations.get(token, ()):
                    operation.set()
                self._local.notifications.append((token, case.generation, "shutdown"))
            self._operations.clear()
            self._cases.clear()
            self._times.clear()
            self._retired.clear()

    def _capacity(self):
        if len(self._cases) >= self.policy.max_sessions:
            raise RequestError(
                "The local active-session limit was reached. Wait for abandoned sessions to expire "
                "or continue an existing conversation.", 503, code="session_capacity")

    def _install(self, case, now):
        token = secrets.token_hex(24)
        while token in self._cases or token in self._retired:
            token = secrets.token_hex(24)
        self._cases[token] = case
        self._times[token] = SessionTimes(now, now)
        return snapshot(token, case)

    def _transition_result(self, previous, request_id, fingerprint, result):
        if request_id:
            self._retired[previous] = replace(
                self._retired[previous], request_id=request_id, fingerprint=fingerprint,
                successor=(result["session"], result["generation"], result["case_id"]))
        return result

    def create(self, payload: dict) -> dict:
        if type(payload) is not dict:
            raise RequestError("Expected a conversation request object.")
        request_id = payload.get("request_id", "")
        if "request_id" in payload and (type(request_id) is not str or
                                       _TRANSITION_ID.fullmatch(request_id) is None):
            raise RequestError("Invalid conversation transition request ID.")
        fields = set(payload) - {"request_id"}
        if not fields:
            if request_id:
                raise RequestError("A transition request ID requires a previous conversation.")
            mode = "new"
        elif fields == {"previous_session"}:
            mode = "replace"
        elif fields == {"previous_session", "recover"} and payload["recover"] is True:
            mode = "recover"
        elif ({"previous_session", "acknowledge_history_loss", "reported_hazards"} <= fields <=
              {"previous_session", "acknowledge_history_loss", "reported_hazards", "vehicle"} and
              payload["acknowledge_history_loss"] is True):
            mode = "acknowledge"
        else:
            raise RequestError("Invalid conversation recovery fields.")
        previous = payload.get("previous_session")
        if mode != "new":
            _validate_token(previous)
        flags, vehicle = (), ()
        if mode == "acknowledge":
            values = payload["reported_hazards"]
            if (type(values) is not list or len(values) > len(SafetyFlag) or
                    any(type(value) is not str for value in values) or len(values) != len(set(values))):
                raise RequestError("Expected distinct positive safety indicator names.")
            try:
                flags = tuple(SafetyFlag(value) for value in values)
            except ValueError:
                raise RequestError("Unknown safety indicator.") from None
            vehicle = _validate_vehicle(payload.get("vehicle", {}))
        fingerprint = sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        with self._locked():
            self._require_open()
            now = self._clock()
            self._cleanup(now)
            if mode == "new":
                self._capacity()
                return self._install(Case(), now)
            retired = self._retired.get(previous)
            if request_id and retired and retired.request_id == request_id:
                if retired.fingerprint != fingerprint:
                    raise RequestError("A request ID cannot be reused for a different conversation transition.",
                                       409, code="request_conflict")
                if retired.successor:
                    token, generation, case_id = retired.successor
                    current = self._cases.get(token)
                    if current and current.generation == generation and current.case_id == case_id:
                        self._touch(token, now)
                        return snapshot(token, current)
                    successor = self._retired.get(token)
                    if current is None and successor is None:
                        return {"transition": {
                            "status": "session_unavailable", "previous_session": token,
                            "recoverable": False,
                            "message": "The conversation change succeeded, but its recovery record is no longer available. "
                                       "Starting fresh requires acknowledgement; lost history does not resolve urgent reports.",
                        }}
                    if (current is None and successor and successor.checkpoint is not None and
                            successor.checkpoint.generation == generation and
                            successor.checkpoint.case_id == case_id):
                        return {"transition": {
                            "status": "session_expired", "previous_session": token,
                            "recoverable": True,
                            "message": "The conversation change succeeded, but that conversation has since expired. "
                                       "Recover its retained safety context before continuing.",
                        }}
                raise self._unavailable(previous)
            if mode == "replace":
                old = self._require_case(previous)
                case = replace(self._checkpoint(old), generation=old.generation + 1)
                self._retire(previous, "replaced", now)
                return self._transition_result(previous, request_id, fingerprint, self._install(case, now))
            if previous in self._cases:
                raise RequestError("This conversation is still active. Continue it or start a new transcript.",
                                   409, code="session_active")
            if mode == "recover":
                if retired is None or retired.checkpoint is None:
                    raise self._unavailable(previous)
                self._capacity()
                old = retired.checkpoint
                notice = old.recovery if old.recovery == HISTORY_UNAVAILABLE else RECOVERED
                case = replace(old, generation=old.generation + 1, recovery=notice)
                self._retired[previous] = replace(retired, reason="recovered", checkpoint=None)
                return self._transition_result(previous, request_id, fingerprint, self._install(case, now))
            if retired is not None:
                raise self._unavailable(previous)
            self._capacity()
            safety = _new_ledger().record(flags, received_at=self._utcnow(),
                                         channel=SafetyReportChannel.RECOVERY, vehicle_context=vehicle)
            case = Case(session=_safety_session(safety), safety=safety,
                        reported_vehicle=vehicle, recovery=HISTORY_UNAVAILABLE,
                        vehicle_selection=_vehicle_selection(payload.get("vehicle", {})))
            self._retired[previous] = _RetiredSession("history_unavailable", now + self.policy.recovery_timeout)
            while len(self._retired) > self.policy.max_recoveries:
                self._retired.popitem(last=False)
            return self._transition_result(previous, request_id, fingerprint, self._install(case, now))

    def _repeated_vehicle_selection(self, case, vehicle):
        if _vehicle_selection(vehicle) != case.vehicle_selection:
            return False
        # A deliberate clear also clears vehicle details collected since the
        # previous clear. Repeated empty drafts otherwise remain a no-op.
        return bool(vehicle) or not (case.reported_vehicle or reported_vehicle_context(case.session.answers))

    def _compatible_urgent_vehicle(self, case, vehicle):
        if not case.urgent or self._repeated_vehicle_selection(case, vehicle):
            return
        if self._conflicting_vehicle(case, vehicle):
            raise RequestError(
                "This case has unresolved urgent reports for its recorded vehicle. Its known vehicle details "
                "cannot be replaced or cleared. Keep those reports with this vehicle; use a separate tab "
                "for an independent vehicle case. Unknown details may be added without changing earlier reports.",
                409, code="vehicle_context_locked")

    def _conflicting_vehicle(self, case, vehicle):
        prior = {**dict(case.reported_vehicle), **dict(reported_vehicle_context(case.session.answers))}
        conflicting = not vehicle and bool(prior)
        for key, value in vehicle.items():
            if key in prior and value.strip().casefold() != prior[key].strip().casefold():
                conflicting = True
        return conflicting

    def _vehicle_update(self, case, vehicle):
        supplied = _validate_vehicle(vehicle)
        selection = _vehicle_selection(vehicle)
        if self._repeated_vehicle_selection(case, vehicle):
            return case
        self._compatible_urgent_vehicle(case, vehicle)
        supplied_map = dict(supplied)
        prior = {**dict(case.reported_vehicle), **dict(reported_vehicle_context(case.session.answers))}
        changed = any(key in prior and value.strip().casefold() != prior[key].strip().casefold()
                      for key, value in vehicle.items())
        clear = not vehicle
        if changed or clear:
            # An explicit replacement/clear cannot inherit an earlier vehicle's
            # configuration or diagnostic answers through the projected context.
            return replace(case, session=_safety_session(case.safety), reported_vehicle=supplied,
                           vehicle_selection=selection, revision=case.revision + 1,
                           context_notice=_CONTEXT_CLEARED if not supplied else _CONTEXT_CHANGED)
        merged = reported_vehicle_context({**prior, **supplied_map})
        return replace(case, reported_vehicle=merged, vehicle_selection=selection,
                       revision=case.revision + (merged != case.reported_vehicle))

    def update_vehicle(self, token, generation, vehicle, *, expected_revision=None):
        _validate_token(token)
        _validate_generation(generation)
        _validate_vehicle(vehicle)
        if expected_revision is not None and (type(expected_revision) is not int or expected_revision < 0):
            raise RequestError("Invalid conversation revision.")
        with self._locked():
            self._require_open()
            now = self._clock()
            self._cleanup(now)
            case = self._require_case(token, generation)
            if expected_revision is not None and expected_revision != case.revision:
                raise RequestError("The case changed before the vehicle update. Refresh before continuing.",
                                   409, code="stale_revision")
            updated = self._vehicle_update(case, vehicle)
            self._cases[token] = updated
            return snapshot(token, updated)

    def _record_hazards(self, case, flags, source, vehicle=None, *, update_vehicle=True):
        repeated = vehicle is not None and self._repeated_vehicle_selection(case, vehicle)
        if vehicle is not None and update_vehicle:
            case = self._vehicle_update(case, vehicle)
        elif vehicle is not None:
            self._compatible_urgent_vehicle(case, vehicle)
            if not repeated and self._conflicting_vehicle(case, vehicle):
                raise RequestError(
                    "The vehicle context changed before this urgent report arrived. Keep the report with "
                    "the affected vehicle; use a separate tab for that independent case. "
                    "A stale report cannot be attached to a different vehicle.",
                    409, code="vehicle_context_locked")
        context = {**dict(case.reported_vehicle), **dict(reported_vehicle_context(case.session.answers))}
        if vehicle is not None and not update_vehicle and not repeated:
            supplied = _validate_vehicle(vehicle)
            if supplied:
                context.update(supplied)
        ledger = case.safety.record(flags, received_at=self._utcnow(), channel=source,
                                    vehicle_context=reported_vehicle_context(context))
        if ledger is case.safety:
            return case
        session = case.session
        for flag in flags:
            session = session.report_safety(flag, Presence.PRESENT)
        return replace(case, session=session, safety=ledger, revision=case.revision + 1)

    def report_hazards(self, token, generation, flags, *, source="chat_message", vehicle=None,
                       revision=None):
        """Accept a compound positive report atomically for a live generation."""
        _validate_token(token)
        _validate_generation(generation)
        if type(flags) is not tuple or not flags or len(flags) > len(SafetyFlag) or any(
                not isinstance(flag, SafetyFlag) for flag in flags):
            raise RequestError("Expected known positive safety indicators.")
        try:
            channel = source if isinstance(source, SafetyReportChannel) else SafetyReportChannel(source)
        except ValueError:
            raise RequestError("Unknown safety report channel.") from None
        if vehicle is not None:
            _validate_vehicle(vehicle)
        if revision is not None and (type(revision) is not int or revision < 0):
            raise RequestError("Invalid conversation revision.")
        with self._locked():
            self._require_open()
            now = self._clock()
            self._cleanup(now)
            case = self._require_case(token, generation)
            updated = self._record_hazards(case, flags, channel, vehicle,
                                          update_vehicle=revision is None or revision == case.revision)
            self._cases[token] = updated
            self._touch(token, now)
            return snapshot(token, updated)

    def action(self, payload: dict, *, expected_generation=None, source=None, vehicle=None) -> dict:
        keys = {"session", "revision", "kind", "question_id", "value"}
        if type(payload) is not dict or not keys <= set(payload) or set(payload) - keys - {"generation", "vehicle"}:
            raise RequestError("Invalid action fields.")
        token, revision, kind, key, value = (payload[k] for k in
            ("session", "revision", "kind", "question_id", "value"))
        _validate_token(token)
        if (type(revision) is not int or revision < 0 or
                any(type(item) is not str for item in (kind, key, value)) or
                len(key) > 80 or len(value) > 1000):
            raise RequestError("Invalid action values.")
        if kind not in {"read", "answer", "correct", "hazard", "resume", "reset"}:
            raise RequestError("Unknown action.")
        if kind in {"read", "resume", "reset"} and (key or value):
            raise RequestError("Unexpected action values.")
        if "vehicle" in payload:
            if kind != "hazard" or vehicle is not None:
                raise RequestError("Reported vehicle context is accepted only with an explicit hazard action.")
            _validate_vehicle(payload["vehicle"])
            vehicle = payload["vehicle"]
        generation = payload.get("generation", expected_generation)
        if "generation" in payload and (type(generation) is not int or generation < 0):
            raise RequestError("Invalid conversation generation.")
        if expected_generation is not None and generation != expected_generation:
            raise RequestError("This request belongs to an earlier conversation.", 409, code="stale_generation")
        flags = reported_hazards(value) if kind in {"answer", "correct"} else ()
        channel = SafetyReportChannel.STRUCTURED if kind in {"answer", "correct"} else SafetyReportChannel.EXPLICIT
        if source is not None:
            try:
                channel = source if isinstance(source, SafetyReportChannel) else SafetyReportChannel(source)
            except ValueError:
                raise RequestError("Unknown safety report channel.") from None
        if kind == "hazard":
            if value != "present":
                raise RequestError("Hazard reports must be present.")
            try:
                flags = (SafetyFlag(key),)
            except ValueError:
                raise RequestError("Unknown safety indicator.") from None
        elif kind in {"answer", "correct"} and value == "present" and key in {flag.value for flag in SafetyFlag}:
            flags = (SafetyFlag(key),)
        if vehicle is not None:
            _validate_vehicle(vehicle)
        with self._locked():
            self._require_open()
            now = self._clock()
            self._cleanup(now)
            case = self._require_case(token, generation)
            if kind == "read":
                self._touch(token, now)
                return snapshot(token, case)
            if generation is None and case.generation > 0:
                raise RequestError("Refresh the conversation generation before changing this case.",
                                   409, code="stale_generation")
            if flags:
                updated = self._record_hazards(case, flags, channel, vehicle,
                                              update_vehicle=revision == case.revision)
            else:
                if case.urgent:
                    raise RequestError("Urgent reports remain unresolved for their recorded vehicle context. Seek qualified assistance.", 409)
                if revision != case.revision:
                    raise RequestError("Case changed. Refresh before continuing.", 409, code="stale_revision")
                if kind == "reset":
                    updated = replace(case, session=InterviewSession(), revision=case.revision + 1,
                                      generation=case.generation + 1)
                    for operation in self._operations.pop(token, ()):
                        operation.set()
                    self._local.notifications.append((token, case.generation, "reset"))
                else:
                    if len(case.session.events) >= 127:
                        raise RequestError("Case event limit reached. Save your observations and seek assistance.", 409)
                    if kind == "resume":
                        session = case.session.resume()
                    elif kind == "answer":
                        session = case.session.answer(key, value)
                    else:
                        session = case.session.correct(key, value)
                    answered_vehicle = dict(reported_vehicle_context(session.answers))
                    previous_vehicle = dict(case.reported_vehicle)
                    replaced_vehicle = (key in _VEHICLE_FIELDS and key in previous_vehicle and
                                        previous_vehicle[key].strip().casefold() != value.strip().casefold())
                    reported = (answered_vehicle if kind == "correct" or replaced_vehicle else
                                {**previous_vehicle, **answered_vehicle})
                    updated = replace(case, session=session, revision=case.revision + 1,
                                      reported_vehicle=reported_vehicle_context(reported),
                                      context_notice=_CONTEXT_CHANGED if replaced_vehicle else case.context_notice)
            self._cases[token] = updated
            self._touch(token, now)
            return snapshot(token, updated)
