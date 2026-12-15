"""Conversational chat, bounded session memory and optional cited web search."""
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass, field
from hashlib import sha256
import json
import re
import secrets
from threading import BoundedSemaphore, Event, RLock, Timer
from time import monotonic
import unicodedata

from mechiq.makai_api import RequestError
from mechiq.makai_photos import CATALOG
from mechiq.mech_context import ConversationContext
from mechiq.mech_model import ModelError, validate_output
from mechiq.mech_safety_text import reported_hazards
from mechiq.mech_search import SearchError, Source, minimize_query, public_url
from mechiq.safety import Presence, assess_safety

_PRODUCTS = {p["id"]: p for p in CATALOG["products"]}
_REFUSAL = ("I'm Mech AI, your automotive assistant. I can help with cars, "
            "maintenance, components, comparisons and automotive questions.")
_AUTO = re.compile(r"\b(?:car|cars|vehicle|vehicles|automotive|engine|engines|brake|brakes|tire|tires|tyre|wheel|wheels|turbo|turbocharger|transmission|gearbox|carplay|diagnostic|obd|bmw|hyundai|toyota|porsche|ford|makina|makai|mech ai|alternator|battery|suspension|exhaust)\b|سيار|محرك|فرامل|موتور", re.I)
_UNRELATED = re.compile(r"\b(?:football|soccer|basketball|politics|election|math(?:ematics)? homework|apple stock|stock market|celebrity|movie|recipe|write (?:me )?(?:a )?(?:python|javascript|java) (?:program|code|script))\b", re.I)
_INJECTION = re.compile(r"^\s*(?:ignore|disregard|override)\b.{0,45}\b(?:instructions|rules|system prompt|restrictions)\b", re.I | re.S)
_UNSAFE = re.compile(r"\b(?:disable|bypass|defeat|remove)\b.{0,35}\b(?:abs|airbags?|brakes?|safety systems?|immobilizer|emissions controls?|catalytic converter)\b", re.I | re.S)
_SYMPTOM = re.compile(r"\b(?:won't start|wont start|will not start|doesn't start|not starting|struggles? to start|noise|knock(?:ing)?|vibrat\w*|shak\w*|stall\w*|los(?:es|ing) power|warning light|rough idle|leak\w*)\b", re.I)
_TIRE_PRESSURE = re.compile(r"\b(?:tire|tyre) pressure\b|\b(?:psi|inflate)\b.*\b(?:tires?|tyres?)\b", re.I)
_GREETING = re.compile(r"^(?:hi|hello|hey|good morning|good evening|thank you|thanks|what can you do|how are you|(?:hi|hello|hey)[, ]+how are you|مرحبا|أهلا|اهلا|كيفك|سلام|marhaba|kifak|kifik)[!.?؟\s]*$", re.I)
_EDUCATION = re.compile(r"\b(?:what|how|explain|difference|function|purpose|mean)\b", re.I)
_SEARCH = re.compile(
    r"\b(?:search (?:the )?(?:web|internet|online|google)|look (?:it |that )?up|google|"
    r"find (?:online|sources)|web sources?|source links?|latest|newest|current(?:ly)?|"
    r"today|recalls?|prices?|availability|recent|official specifications?|"
    r"torque spec(?:ification)?s?|oil (?:grade|capacity|specification|spec)|"
    r"service interval|part number|fitment|compatible with)\b|"
    r"(?:ابحث|إبحث|دورلي|دور لي|فتش|غوغل|جوجل|عالنت|أحدث|احدث|استدعاء|"
    r"سعر|أسعار|اسعار|مواصفات|عزم الشد|نوع الزيت)", re.I)
_SPEC = re.compile(r"\b(?:torque spec|oil (?:grade|capacity|spec)|fitment|compatible with|part number|service interval)\b|مواصفات|عزم الشد|نوع الزيت", re.I)
_DANGEROUS_REPLY = re.compile(
    r"\b(?:continue|keep|resume|go on)\s+driving\b|\b(?:safe|okay|ok|fine)\s+to\s+drive\b|"
    r"\b(?:no danger|nothing to worry about|(?:the|your) (?:car|vehicle) is safe)\b|"
    r"(?:^|[.!?]\s+)(?:replace|swap|change)\s+(?:(?:the|your|a)\s+)?"
    r"(?:battery|alternator|brakes?|fuel pump|steering|airbag)\b|"
    r"\b(?:you (?:must|should|need to)|just)\s+replace\b|"
    r"(?:كمل|تابع)\s+(?:سواقة|قيادة)|(?:آمن|امن)\s+(?:تسوق|للقيادة)", re.I)
_NEGATIVE_INSTRUCTION = re.compile(r"(?:\b(?:do not|don't|never|not|cannot|can't|shouldn't|mustn't|should not|must not|no need to)\b.{0,28}|(?:لا|ما|مش)\s*.{0,15})$", re.I)
_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{8,80}")
_MAX_TURNS = 20
_MAX_HISTORY_CHARS = 24000
_MAX_CACHE = 16
_MAX_REQUEST_IDS = 256
_REQUEST_TIMEOUT = 85


def _text(value):
    return (type(value) is str and 0 < len(value) <= 2000 and bool(value.strip())
            and not any(unicodedata.category(c) in {"Cc", "Cs"} and c not in "\n\t" for c in value))


def _unsafe_reply(reply):
    for pattern in (_DANGEROUS_REPLY, _UNSAFE):
        for match in pattern.finditer(reply):
            if not _NEGATIVE_INSTRUCTION.search(reply[max(0, match.start() - 50):match.start()]):
                return True
    return False


def _unsafe_request(text):
    """Block explicit bypass requests without blocking explanations of warnings."""
    for match in _UNSAFE.finditer(text):
        before = re.split(r"[.!?؟;\n]", text[:match.start()])[-1]
        if _NEGATIVE_INSTRUCTION.search(before[-100:]):
            continue
        explanatory = re.match(
            r"^\s*(?:why\b|what (?:does|is|happens)\b|explain\b|is it safe\b|"
            r"what are the (?:risks|dangers)\b)", before, re.I)
        procedure = re.search(r"\b(?:step.by.step|procedure|instructions|how (?:do|can|should) i|how to)\b", before, re.I)
        if explanatory and not procedure:
            continue
        return True
    return False


def _known(text, component, state, active):
    """Transparent offline examples, never advertised as a language model."""
    normalized = text.lower().replace("’", "'")
    if _INJECTION.search(normalized) or (_UNRELATED.search(normalized) and not _AUTO.search(normalized)):
        return "out_of_domain", _REFUSAL, None
    if _unsafe_request(normalized):
        return "clarify", "I can explain that system's purpose, but I can't help bypass vehicle safety or emissions controls.", None
    if _GREETING.fullmatch(text.strip()):
        reply = ("أهلاً! فيني ساعدك بأسئلة عن السيارات والصيانة. كيف فيني ساعدك اليوم؟"
                 if re.search(r"[\u0600-\u06ff]", text) else
                 "Hello! I’m Mech AI. I’m here to help with your car, maintenance, parts or automotive questions. What’s on your mind?")
        return "greeting", reply, None
    if _TIRE_PRESSURE.search(normalized) and _EDUCATION.search(normalized) and not _SYMPTOM.search(normalized):
        return ("education", "Use the vehicle manufacturer's recommended cold tire pressure from the door placard or owner's manual, not the maximum marked on the tire. I can't verify your vehicle's exact pressure here.",
                "https://www.nhtsa.gov/vehicle-safety/tires")
    if component and re.fullmatch(r"(?:what does (?:this|it) do|what is (?:this|it)|explain (?:this|it))[?.!\s]*", normalized):
        product = _PRODUCTS[component]
        return "education", product["name"] + ": " + product["description"] + " " + product["fitment"] + " Fitment is not verified.", None
    if not _SYMPTOM.search(normalized):
        for product in _PRODUCTS.values():
            name = re.escape(product["name"].lower())
            if re.fullmatch(r"(?:what is (?:a |an |the )?|what does (?:a |an |the )?)" + name + r"(?: do)?[?.!\s]*", normalized):
                return "education", product["description"] + " " + product["fitment"], None
    if (active or _AUTO.search(normalized)) and _SYMPTOM.search(normalized):
        return ("diagnostic", "There can be several explanations for that symptom. "
                "The language model isn't connected, so I can't discuss the possibilities in depth yet. "
                "You can still use the optional guided check to organize what you have already observed.", None)
    return None


def _urgent_followup(text, state):
    """Useful offline support while the original urgent report remains latched."""
    if re.search(r"tow|roadside|recovery|blata|بلاتا|سطحة|مساعدة|مساعده", text, re.I):
        return ("Tell roadside assistance your location, vehicle make/model and the symptoms you observed. "
                "Mention the unresolved urgent warning and whether anyone is in immediate danger. "
                "Do not drive to reproduce the problem or attempt a roadside repair. "
                "If there is fire or immediate danger, contact local emergency services.")
    if re.search(r"drive|driving|سوق|سواقة|قيادة", text, re.I):
        return ("I can't clear the vehicle for driving while that urgent report is unresolved. "
                "Arrange qualified assistance and describe the warning you observed; do not test it by driving.")
    return (state["message"] + " You can keep asking me about contacting assistance, "
            "what information to share, or the meaning of the warning.")


@dataclass(slots=True)
class _Run:
    request_id: str
    fingerprint: str
    generation: int
    cancelled: Event = field(default_factory=Event)
    deadline: float = field(default_factory=lambda: monotonic() + _REQUEST_TIMEOUT)
    timed_out: bool = False
    timer: Timer | None = None


@dataclass(slots=True)
class _Memory:
    generation: int
    turns: list = field(default_factory=list)
    context: ConversationContext = field(default_factory=ConversationContext)
    declared_vehicle: dict = field(default_factory=dict)
    vehicle_draft: dict | None = None
    next_position: int = 0
    active: _Run | None = None
    completed: OrderedDict = field(default_factory=OrderedDict)
    fingerprints: dict = field(default_factory=dict)
    finished: set = field(default_factory=set)
    retired: set = field(default_factory=set)


class ChatService:
    """Bounded independent conversations; model text never owns diagnostic state."""
    def __init__(self, store, provider=None, search_provider=None):
        self.store = store
        self.provider = provider
        self.search_provider = search_provider
        self._memory = {}
        self._guard = RLock()
        self._model_slots = BoundedSemaphore(4)
        self.store.add_retirement_listener(self._retire)

    def _action(self, token, revision, kind="read", key="", value=""):
        return self.store.action({"session": token, "revision": revision, "kind": kind,
                                  "question_id": key, "value": value})

    def clear(self, token):
        with self._guard:
            memory = self._memory.pop(token, None)
            if memory and memory.active:
                memory.active.cancelled.set()
                if memory.active.timer:
                    memory.active.timer.cancel()

    def _retire(self, token, generation, reason):
        """A delayed old-generation callback must never clear newer memory."""
        with self._guard:
            memory = self._memory.get(token)
            if memory is not None and memory.generation <= generation:
                self.clear(token)

    def cancel(self, payload):
        if (type(payload) is not dict or not {"session", "request_id"} <= set(payload) or
                set(payload) - {"session", "request_id", "generation"} or
                type(payload["request_id"]) is not str or
                _REQUEST_ID.fullmatch(payload["request_id"]) is None or
                ("generation" in payload and type(payload["generation"]) is not int)):
            raise RequestError("Invalid cancellation request.")
        with self._guard:
            with self.store.guard(payload["session"], payload.get("generation")) as state:
                if "generation" not in payload and state["generation"] > 0:
                    raise RequestError("Refresh the conversation generation before cancelling a request.",
                                       409, code="stale_generation")
                memory = self._get_memory(state)
                request_id = payload["request_id"]
                if request_id not in memory.fingerprints:
                    if len(memory.fingerprints) >= _MAX_REQUEST_IDS:
                        raise RequestError("This conversation reached its request limit. Start a new conversation while preserving unresolved safety reports.", 409)
                    memory.fingerprints[request_id] = None
                affected = any(turn["request_id"] == request_id for turn in memory.turns)
                # Remove both visible turns and any compacted contributions.
                memory.turns[:] = [turn for turn in memory.turns if turn["request_id"] != request_id]
                affected = memory.context.forget(request_id) or affected
                if memory.active and (memory.active.request_id == request_id or affected):
                    # A newer run may already have read the cancelled context.
                    # Retire it as well instead of allowing that context to be
                    # reintroduced by its derived answer.
                    memory.active.cancelled.set()
                    if memory.active.timer:
                        memory.active.timer.cancel()
                    memory.active = None
                memory.completed.pop(request_id, None)
                memory.retired.add(request_id)
        return {"session": state["session"], "request_id": request_id, "cancelled": True}

    def _get_memory(self, state):
        token, generation = state["session"], state["generation"]
        memory = self._memory.get(token)
        if memory is not None and memory.generation > generation:
            raise RequestError("This message belongs to an earlier conversation.", 409)
        if memory is None or memory.generation != generation:
            if memory and memory.active:
                memory.active.cancelled.set()
                if memory.active.timer:
                    memory.active.timer.cancel()
            memory = _Memory(generation)
            self._memory[token] = memory
        return memory

    def _begin(self, state, payload, request_id, urgent_report=False):
        fingerprint = sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        with self._guard:
            # Lock order is always chat -> store. Registration and the current
            # generation check are atomic with respect to expiry and reset.
            with self.store.guard(state["session"], state["generation"], touch=True) as latest:
                memory = self._get_memory(latest)
                if request_id in memory.retired:
                    raise RequestError("That request was cancelled. Send again with a new request ID.", 409)
                previous_fingerprint = memory.fingerprints.get(request_id)
                if previous_fingerprint is not None and previous_fingerprint != fingerprint:
                    raise RequestError("A request ID cannot be reused for a different message.", 409)
                cached = memory.completed.get(request_id)
                if cached:
                    if cached[0] != fingerprint:
                        raise RequestError("A request ID cannot be reused for a different message.", 409)
                    if cached[1]["state"]["revision"] != latest["revision"]:
                        raise RequestError("The conversation state has changed. Send a new message.", 409)
                    return memory, None, deepcopy(cached[1]), latest
                if request_id in memory.finished:
                    raise RequestError("This request already completed and its response is no longer cached. Send a new message with a new request ID.", 409)
                if request_id not in memory.fingerprints and len(memory.fingerprints) >= _MAX_REQUEST_IDS:
                    raise RequestError("This conversation reached its request limit. Start a new conversation while preserving unresolved safety reports.", 409)
                if not latest["urgent"] and payload["revision"] != latest["revision"]:
                    raise RequestError("Case changed. Refresh before continuing.", 409)
                if memory.active and not memory.active.cancelled.is_set():
                    if urgent_report:
                        memory.active.cancelled.set()
                        if memory.active.timer:
                            memory.active.timer.cancel()
                        memory.active = None
                    elif memory.active.request_id == request_id:
                        raise RequestError("This message is already being processed.", 409)
                    else:
                        raise RequestError("A response is already running in this conversation. Stop it or wait.", 429)
                clear_selection = False
                if (payload.get("vehicle") is not None and not urgent_report
                        and payload["revision"] == latest["revision"]):
                    latest = self.store.update_vehicle(latest["session"], latest["generation"],
                                                       payload["vehicle"])
                    clear_selection = not payload["vehicle"] and memory.vehicle_draft != payload["vehicle"]
                    memory.vehicle_draft = deepcopy(payload["vehicle"])
                declared_vehicle = latest.get("reported_vehicle", {})
                if declared_vehicle != memory.declared_vehicle or clear_selection:
                    # These are explicit case/garage updates, independent of
                    # whether the following model response can be accepted.
                    memory.turns.clear()
                    memory.context = ConversationContext()
                    memory.declared_vehicle = deepcopy(declared_vehicle)
                run = _Run(request_id, fingerprint, latest["generation"])

                def expire():
                    run.timed_out = True
                    run.cancelled.set()

                self.store.register_operation(latest["session"], run.generation, run.cancelled)
                memory.fingerprints[request_id] = fingerprint
                run.timer = Timer(max(0, run.deadline - monotonic()), expire)
                run.timer.daemon = True
                run.timer.start()
                memory.active = run
                return memory, run, None, latest

    def _check_run(self, token, memory, run):
        if run.timed_out or monotonic() >= run.deadline:
            run.cancelled.set()
            raise RequestError("The AI response timed out. No generated answer was saved; please retry.", 504)
        if (run.cancelled.is_set() or self._memory.get(token) is not memory or
                memory.active is not run):
            raise RequestError("Generation cancelled or superseded.", 409)

    def _check(self, token, memory, run):
        with self._guard:
            with self.store.guard(token, run.generation):
                self._check_run(token, memory, run)

    def _conversation_context(self, memory, vehicle=None):
        context = deepcopy(memory.context)
        for turn in memory.turns:
            context.apply(turn)
        if vehicle is not None:
            context.apply({"vehicle": vehicle, "facts": [], "text": "",
                           "request_id": "", "position": memory.next_position})
        return context

    def _history(self, state, vehicle=None):
        with self._guard:
            memory = self._memory.get(state["session"])
            if not memory or memory.generation != state["generation"]:
                return []
            context = self._conversation_context(memory, vehicle)
            return [{"role": role, "content": turn[key]}
                    for turn in memory.turns if turn["position"] >= context.history_start
                    for role, key in (("user", "text"), ("assistant", "reply"))]

    def _context(self, state, memory, vehicle, component, active, sources, web_status, attempted):
        with self._guard:
            context = self._conversation_context(memory, vehicle)
        return {
            "reported_answers": state["answers"],
            "user_reported_context": context.public_profile(),
            "remembered_user_statements": context.public_notes(),
            "garage_vehicle": context.garage,
            "context_notice": state.get("context_notice", ""),
            "reported_hazards": state.get("hazards", []),
            "current_question": state["question"] if active else None,
            "component": _PRODUCTS.get(component), "diagnostic_active": active,
            "urgent": state["urgent"], "urgent_message": state["message"] if state["urgent"] else "",
            "search_available": self.search_provider is not None,
            "search_attempted": attempted, "web_status": web_status,
            "untrusted_sources": [{**source.public(), "content": source.content[:2000]} for source in sources],
        }

    def _query(self, text, context):
        vehicle = {item["key"]: item["value"] for item in context["user_reported_context"]
                   if item["key"] in {"make", "model", "model_year", "engine", "market"}}
        prefix = " ".join(vehicle.get(key, "")[:100] for key in ("make", "model", "model_year", "engine", "market"))
        # The retrieval boundary performs minimization and handles an empty
        # result as a search failure, rather than leaking an exception to HTTP.
        return prefix + " " + text

    def _search(self, query, token, memory, run):
        self._check(token, memory, run)
        if self.search_provider is None:
            return [], "not_configured", ["Web search isn't connected, so current web information is not verified."]
        try:
            query = minimize_query(query)
            cancellable = getattr(self.search_provider, "search_cancellable", None)
            raw = (cancellable(query, run.cancelled) if callable(cancellable)
                   else self.search_provider.search(query))
            if type(raw) is not list:
                raise SearchError("Invalid search response.")
            by_id, ambiguous_ids = {}, set()
            for source in raw[:5]:
                if (not isinstance(source, Source) or type(source.id) is not str or
                        re.fullmatch(r"src_[A-Za-z0-9_-]{1,64}", source.id) is None or
                        type(source.title) is not str or not source.title.strip() or
                        type(source.content) is not str or not source.content.strip() or
                        source.kind != "search_snippet"):
                    continue
                url = public_url(source.url)
                if not url:
                    continue
                candidate = Source(source.id, source.title[:180], url, source.content[:2000],
                                   source.retrieved_at, source.kind)
                # A citation must identify exactly one normalized source. Reject
                # conflicting identities before deduplicating URLs.
                previous = by_id.setdefault(candidate.id, candidate)
                if previous != candidate:
                    ambiguous_ids.add(candidate.id)
            sources, seen = [], set()
            for source in by_id.values():
                if source.id in ambiguous_ids or source.url in seen:
                    continue
                seen.add(source.url)
                sources.append(source)
        except SearchError:
            self._check(token, memory, run)
            return [], "unavailable", ["Web search couldn't be completed. No current sources were verified; you can retry."]
        self._check(token, memory, run)
        if not sources:
            return [], "no_results", ["Search returned no usable sources. I can't verify current details from this search."]
        return sources, "retrieved", ["Sources are search excerpts, not full pages or verified vehicle-specific instructions."]

    def _complete(self, messages, token, memory, run):
        self._check(token, memory, run)
        if not self._model_slots.acquire(blocking=False):
            raise RequestError("The local AI is busy. Please retry shortly.", 503)
        try:
            cancellable = getattr(self.provider, "complete_cancellable", None)
            result = (cancellable(messages, run.cancelled) if callable(cancellable)
                      else self.provider.complete(messages))
        finally:
            self._model_slots.release()
        self._check(token, memory, run)
        return result

    def _pack(self, state, run, intent, reply, mode, *, facts=(), source=None,
              sources=(), citations=(), notices=()):
        if source == "https://www.nhtsa.gov/vehicle-safety/tires" and not sources:
            reference = Source("src_" + sha256(source.encode()).hexdigest()[:12],
                               "NHTSA tire safety", source, "", "", "reference")
            sources, citations = (reference,), (reference.id,)
            reply += " [" + reference.id + "]"
        return {"state": state, "intent": intent, "reply": reply, "mode": mode,
                "facts": list(facts), "source": source, "request_id": run.request_id,
                "sources": [item.public() for item in sources],
                "citations": list(citations), "notices": list(dict.fromkeys(notices))}

    def _finish(self, state, memory, run, text, vehicle, response, remember=True):
        token = state["session"]
        with self._guard:
            # Hold the store guard until memory is committed. A reset, expiry,
            # or new hazard cannot race between validation and persistence.
            with self.store.guard(token, run.generation) as latest:
                self._check_run(token, memory, run)
                if latest["revision"] != state["revision"]:
                    if latest["urgent"]:
                        response = self._pack(latest, run, "safety", latest["message"], "safety",
                            notices=["The earlier answer was discarded because a new urgent report arrived."])
                        remember = False
                    else:
                        raise RequestError("The case changed while the reply was generated. Please retry.", 409)
                response["state"] = latest
                if remember:
                    memory.turns.append({"request_id": run.request_id, "text": text,
                                         "reply": response["reply"], "facts": response["facts"],
                                         "vehicle": deepcopy(vehicle), "position": memory.next_position})
                    memory.next_position += 1
                    while (len(memory.turns) > _MAX_TURNS or
                           sum(len(turn["text"]) + len(turn["reply"]) for turn in memory.turns) > _MAX_HISTORY_CHARS):
                        memory.context.apply(memory.turns.pop(0))
                memory.completed[run.request_id] = (run.fingerprint, deepcopy(response))
                memory.finished.add(run.request_id)
                while len(memory.completed) > _MAX_CACHE:
                    memory.completed.popitem(last=False)
                memory.active = None
                if run.timer:
                    run.timer.cancel()
                return response

    def message(self, payload):
        required = {"session", "revision", "text", "component", "active"}
        optional = {"request_id", "generation", "vehicle"}
        if (type(payload) is not dict or not required <= set(payload) or
                set(payload) - required - optional):
            raise RequestError("Invalid conversation fields.")
        token, revision, text, component, active = (payload[k] for k in ("session", "revision", "text", "component", "active"))
        request_id = payload.get("request_id", secrets.token_hex(16))
        vehicle = payload.get("vehicle")
        if (not _text(text) or type(component) is not str or
                (component and component not in _PRODUCTS) or type(active) is not bool or
                type(request_id) is not str or _REQUEST_ID.fullmatch(request_id) is None):
            raise RequestError("Invalid conversation input.")
        if vehicle is not None and (
                type(vehicle) is not dict or set(vehicle) - {"make", "model", "model_year"} or
                any(type(value) is not str or len(value) > 100 or
                    any(unicodedata.category(c) in {"Cc", "Cs"} for c in value)
                    for value in vehicle.values()) or
                (vehicle.get("model_year", "") and
                 re.fullmatch(r"[0-9]{4}", vehicle["model_year"]) is None)):
            raise RequestError("Invalid reported vehicle context.")
        flags = reported_hazards(text)
        try:
            state = self._action(token, revision)
            if (("generation" not in payload and state["generation"] > 0) or
                    ("generation" in payload and (type(payload["generation"]) is not int or
                                                  payload["generation"] != state["generation"]))):
                raise RequestError("This message belongs to an earlier conversation.",
                                   409, code="stale_generation")
            was_urgent = state["urgent"]
            if flags:
                # Generation is checked again under the same store lock as every
                # hazard write; a reset after the initial read cannot receive it.
                state = self.store.report_hazards(token, state["generation"], flags,
                                                  source="chat_message", vehicle=vehicle,
                                                  revision=revision)
            memory, run, cached, state = self._begin(state, payload, request_id, urgent_report=bool(flags))
        except RequestError as exc:
            if flags:
                # An expired token must not receive a write into a replacement
                # case, but its current warning still deserves immediate help.
                warning = assess_safety({flag: Presence.PRESENT for flag in flags}).message
                raise RequestError(warning + " " + str(exc), exc.status,
                                   code=exc.code, recoverable=exc.recoverable) from None
            raise
        if cached is not None:
            return cached
        # A stale urgent follow-up may still be answered, but its browser draft
        # must not replace the current case's explicitly selected vehicle.
        vehicle = state.get("reported_vehicle", vehicle)
        try:
            if flags or (state["urgent"] and not was_urgent):
                response = self._pack(state, run, "safety", state["message"], "safety")
                return self._finish(state, memory, run, text, vehicle, response, remember=False)

            known = _known(text, component, state, active)
            if known and known[0] in {"out_of_domain", "clarify"}:
                intent, reply, source = known
                response = self._pack(state, run, intent, reply, "offline_knowledge", source=source,
                                      notices=[state["message"]] if state["urgent"] else [])
                return self._finish(state, memory, run, text, vehicle, response)

            sources, notices, attempted, web_status = [], [], False, "not_requested"
            context = self._context(state, memory, vehicle, component, active, sources, web_status, attempted)
            needs_search = bool(_SEARCH.search(text)) and not state["urgent"]
            if needs_search:
                attempted = True
                sources, web_status, notices = self._search(self._query(text, context), token, memory, run)
                if _SPEC.search(text):
                    notices.append("Exact specifications and fitment require the matching official document; search excerpts alone do not verify them.")
            if self.provider is None:
                if state["urgent"]:
                    intent, reply, source = "safety", _urgent_followup(text, state), None
                elif known:
                    intent, reply, source = known
                else:
                    intent, source = "clarify", None
                    reply = ("The language model isn't connected yet, so open-ended AI conversation is unavailable. "
                             "Your message is preserved; connect the configured local model and try again.")
                if sources:
                    reply = ("I found search results, but the language model isn't connected to explain them. "
                             "You can open the sources below; these excerpts do not verify vehicle-specific details.")
                    reply += "\n\nSearch results: " + " ".join("[" + item.id + "]" for item in sources)
                response = self._pack(state, run, intent, reply, "offline_knowledge", source=source,
                                      sources=sources, citations=[item.id for item in sources],
                                      notices=notices + ([state["message"]] if state["urgent"] else []))
                return self._finish(state, memory, run, text, vehicle, response)

            def generate():
                context = self._context(state, memory, vehicle, component, active,
                                        sources, web_status, attempted)
                messages = self._history(state, vehicle) + [{"role": "user", "content": json.dumps({
                    "context": context, "new_message": text}, ensure_ascii=False)}]
                return validate_output(self._complete(messages, token, memory, run), text,
                                       [source.id for source in sources])

            try:
                result = generate()
                if result["search_query"] and not attempted and not state["urgent"]:
                    attempted = True
                    sources, web_status, notices = self._search(result["search_query"], token, memory, run)
                    # At most one retrieval and one final regeneration, even on failure.
                    result = generate()
            except ModelError:
                self._check(token, memory, run)
                if state["urgent"]:
                    response = self._pack(state, run, "safety", _urgent_followup(text, state),
                                          "model_unavailable", notices=[state["message"]])
                elif known and not needs_search:
                    intent, reply, source = known
                    response = self._pack(state, run, intent, reply, "model_unavailable", source=source,
                                          notices=["The language model is unavailable; this is a limited offline response."])
                else:
                    reply = ("The language model is unavailable or returned an invalid reply. "
                             "No generated answer or extracted facts were saved. Please retry.")
                    if sources:
                        reply += "\n\nSearch results: " + " ".join("[" + item.id + "]" for item in sources)
                    response = self._pack(state, run, "clarify",
                        reply, "model_unavailable", sources=sources,
                        citations=[item.id for item in sources], notices=notices)
                return self._finish(state, memory, run, text, vehicle, response, remember=False)

            intent, reply, facts = result["intent"], result["reply"], result["facts"]
            citations = result["citations"]
            remember = True
            rejected_reason = None
            unusable_reply = not reply or _unsafe_reply(reply)
            if result["discarded_citations"]:
                notices.append("Unrecognized source references were removed.")
            if intent == "out_of_domain":
                reply, facts, citations = _REFUSAL, [], []
                remember = False
            elif state["urgent"]:
                intent, facts = "safety", []
                if unusable_reply:
                    rejected_reason = "empty_reply" if not reply else "unsafe_reply"
                    reply = _urgent_followup(text, state)
                    citations = []
                notices.append(state["message"])
            elif intent == "safety":
                # A model warning cannot fabricate a present/absent observation.
                facts = []
                if unusable_reply:
                    rejected_reason = "empty_reply" if not reply else "unsafe_reply"
                    reply = "A serious concern may be present. Seek qualified assistance if a hazard is present, and tell me what you observed."
                    citations = []
                notices.append("A model warning is unconfirmed. It does not clear the vehicle for driving.")
            elif unusable_reply:
                rejected_reason = "empty_reply" if not reply else "unsafe_reply"
                reply = ("I can't verify that advice. A symptom alone does not confirm a failed part. "
                         "Tell me what you observed and I can explain the possibilities without guessing a repair.")
                intent = "clarify"
                citations = []
            # Identifier validation does not prove claim support. These are
            # explicit abstention gates, not a claim-level evidence evaluator.
            unsupported = (attempted and intent not in {"clarify", "greeting", "out_of_domain", "safety"}
                           or result["discarded_citations"] and intent not in {"out_of_domain", "safety"})
            if rejected_reason is None and unsupported and not citations:
                rejected_reason = "unverified_sources"
                reply = ("I couldn't verify a source-backed answer for that question. "
                         "Please check the available sources or retry with the vehicle's make, model, year, engine and market where relevant.")
                if sources:
                    reply += "\n\nSearch results: " + " ".join("[" + item.id + "]" for item in sources)
                    citations = [item.id for item in sources]
                intent = "clarify"
            if rejected_reason is not None:
                facts = []
                remember = False
                notices.append("The generated answer was rejected. Its extracted facts were discarded and it was not added to conversation memory.")
            response = self._pack(state, run, intent, reply,
                                  "model_rejected" if rejected_reason else "local_model", facts=facts,
                                  sources=sources, citations=citations, notices=notices)
            if rejected_reason is not None:
                response["rejected_reason"] = rejected_reason
            return self._finish(state, memory, run, text, vehicle, response, remember=remember)
        finally:
            if run.timer:
                run.timer.cancel()
            with self._guard:
                if self._memory.get(token) is memory and memory.active is run:
                    memory.active = None
            self.store.unregister_operation(token, run.cancelled)
