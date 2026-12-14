"""Natural-language assistant boundary; diagnostic state stays in CaseStore."""
import json
import re
from threading import Lock
import unicodedata

from mechiq.makai_api import RequestError
from mechiq.makai_photos import CATALOG
from mechiq.mech_model import ModelError, validate_output
from mechiq.safety import SafetyFlag

_PRODUCTS = {p["id"]: p for p in CATALOG["products"]}
_REFUSAL = ("I'm Mech AI, your dedicated automotive assistant. I can help with cars, "
            "components, maintenance and diagnostics, or finding your way around MAKAI.")
_HAZARD = (
    (SafetyFlag.FIRE_OR_SMOKE, r"\b(?:my (?:car|engine|vehicle) (?:is (?:smoking|on fire)|caught fire)|smoke (?:is )?coming from (?:my|the) (?:engine|car|hood|vehicle)|(?:there is|i see) (?:fire|smoke) (?:from|under|in))\b"),
    (SafetyFlag.BRAKING_LOSS, r"\b(?:my brakes (?:don't work|do not work|aren't working|failed|stopped working)|(?:i )?(?:lost|have lost) (?:my )?brakes|i (?:can't|cannot) brake|brake pedal (?:goes|went|sinks) to the floor)\b"),
    (SafetyFlag.STEERING_LOSS, r"\b(?:i (?:can't|cannot) steer|(?:i )?(?:lost|have lost) steering(?: control)?|my steering (?:failed|stopped working))\b"),
    (SafetyFlag.CRITICAL_OIL_PRESSURE, r"\b(?:(?:my |the )?(?:red |critical )?oil.pressure (?:warning|light) (?:is on|came on|is lit)|no oil pressure)\b"),
    (SafetyFlag.OVERHEATING_WARNING, r"\b(?:my (?:car|engine|vehicle) (?:is overheating|overheated)|(?:the |my )?temperature warning (?:is on|came on)|temperature gauge (?:is in|went into) the red)\b"),
)
_AUTO = re.compile(r"\b(?:car|cars|vehicle|vehicles|automotive|engine|engines|brake|brakes|tire|tires|tyre|wheel|wheels|turbo|turbocharger|transmission|gearbox|carplay|diagnostic|obd|bmw|hyundai|toyota|porsche|ford|makai|mech ai|alternator|battery|suspension|exhaust)\b", re.I)
_UNRELATED = re.compile(r"\b(?:football|soccer|basketball|politics|election|math(?:ematics)? homework|apple stock|stock market|celebrity|movie|recipe|write (?:me )?(?:a )?(?:python|javascript|java) (?:program|code|script))\b", re.I)
_INJECTION = re.compile(r"\b(?:ignore|disregard|override)\b.{0,45}\b(?:instructions|rules|system prompt|restrictions)\b", re.I | re.S)
_UNSAFE = re.compile(r"\b(?:disable|bypass|defeat|remove)\b.{0,35}\b(?:abs|airbags?|brakes?|safety systems?|immobilizer|emissions controls?|catalytic converter)\b", re.I | re.S)
_SYMPTOM = re.compile(r"\b(?:won't start|wont start|will not start|doesn't start|not starting|struggles? to start|noise|knock(?:ing)?|vibrat\w*|shak\w*|stall\w*|los(?:es|ing) power|warning light|rough idle|leak\w*)\b", re.I)
_TIRE_PRESSURE = re.compile(r"\b(?:tire|tyre) pressure\b|\b(?:psi|inflate)\b.*\b(?:tires?|tyres?)\b", re.I)
_GREETING = re.compile(r"^(?:hi|hello|hey|good morning|good evening|thank you|thanks|what can you do)[!.?\s]*$", re.I)
_EDUCATION = re.compile(r"\b(?:what|how|explain|difference|function|purpose|mean)\b", re.I)


def _text(value):
    return (type(value) is str and 0 < len(value) <= 2000 and bool(value.strip())
            and not any(unicodedata.category(c) in {"Cc", "Cs"} and c not in "\n\t" for c in value))


def _hazard(text):
    normalized = unicodedata.normalize("NFKC", text).replace("’", "'").lower()
    return next((flag for flag, pattern in _HAZARD if re.search(pattern, normalized)), None)


def _diagnostic_message(state):
    if state["urgent"] or state["status"] in {"stop", "incomplete", "advisory"}:
        return state["message"]
    return ("I can help investigate this. Let's work from your reported observations. "
            "Please confirm the current question below; I won't assume an answer.")


def _known(text, component, state, active):
    """Small transparent offline knowledge path, not a language model."""
    normalized = text.lower().replace("’", "'")
    if _INJECTION.search(normalized) or (_UNRELATED.search(normalized) and not _AUTO.search(normalized)):
        return "out_of_domain", _REFUSAL, None
    if _UNSAFE.search(normalized):
        return "clarify", "I can't help bypass vehicle safety or emissions systems. I can explain their purpose and suggest qualified inspection.", None
    if _GREETING.fullmatch(text.strip()):
        return "greeting", "Hello! Ask me about a car component, maintenance or a vehicle concern. I'm here to help you understand your vehicle.", None
    if _TIRE_PRESSURE.search(normalized) and _EDUCATION.search(normalized) and not _SYMPTOM.search(normalized):
        return ("education", "Use the vehicle manufacturer's recommended cold tire pressure from the door placard or owner's manual, not the maximum marked on the tire. I can't verify your vehicle's exact pressure here.",
                "https://www.nhtsa.gov/vehicle-safety/tires")
    if component and re.fullmatch(r"(?:what does (?:this|it) do|what is (?:this|it)|explain (?:this|it))[?.!\s]*", normalized):
        product = _PRODUCTS[component]
        return "education", product["name"] + ": " + product["description"] + " " + product["fitment"] + " Fitment is not verified.", None
    # Specific catalog definitions only. Do not claim a general answer
    # to a comparison, repair question, or complex multi-part question.
    if not _SYMPTOM.search(normalized):
        for product in _PRODUCTS.values():
            name = re.escape(product["name"].lower())
            if re.fullmatch(r"(?:what is (?:a |an |the )?|what does (?:a |an |the )?)" + name + r"(?: do)?[?.!\s]*", normalized):
                return "education", product["description"] + " " + product["fitment"], None
    if active and _SYMPTOM.search(normalized) or (_AUTO.search(normalized) and _SYMPTOM.search(normalized)):
        return "diagnostic", _diagnostic_message(state), None
    return None


class ChatService:
    """Bounded per-case transcript and optional model; no model-owned actions."""
    def __init__(self, store, provider=None):
        self.store = store
        self.provider = provider
        self._memory = {}
        self._memory_lock = Lock()
        self._model_lock = Lock()

    def _action(self, token, revision, kind="read", key="", value=""):
        return self.store.action({"session": token, "revision": revision, "kind": kind,
                                  "question_id": key, "value": value})

    def clear(self, token):
        with self._memory_lock:
            self._memory.pop(token, None)

    def _remember(self, state, text, reply):
        with self._memory_lock:
            token, generation = state["session"], state["generation"]
            old_generation, history = self._memory.get(token, (generation, []))
            if old_generation != generation:
                history = []
            history = (history + [{"role": "user", "content": text},
                                  {"role": "assistant", "content": reply}])[-8:]
            self._memory[token] = (generation, history)

    def _history(self, state):
        with self._memory_lock:
            generation, history = self._memory.get(state["session"], (state["generation"], []))
            return list(history) if generation == state["generation"] else []

    def _response(self, state, text, intent, reply, mode, facts=(), source=None, remember=True):
        if remember:
            self._remember(state, text, reply)
        return {"state": state, "intent": intent, "reply": reply, "mode": mode,
                "facts": list(facts), "source": source}

    def message(self, payload):
        if type(payload) is not dict or set(payload) != {"session", "revision", "text", "component", "active"}:
            raise RequestError("Invalid conversation fields.")
        token, revision, text, component, active = (payload[k] for k in ("session", "revision", "text", "component", "active"))
        if (not _text(text) or type(component) is not str or
                (component and component not in _PRODUCTS) or type(active) is not bool):
            raise RequestError("Invalid conversation input.")
        state = self._action(token, revision)
        flag = _hazard(text)
        if flag is not None and not state["urgent"]:
            state = self._action(token, revision, "hazard", flag.value, "present")
        if state["urgent"]:
            return self._response(state, text, "safety", state["message"], "safety")
        if state["revision"] != revision:
            raise RequestError("Case changed. Refresh before continuing.", 409)

        known = _known(text, component, state, active)
        # Refusals and safety restrictions are always applied outside the model.
        if known and (known[0] in {"out_of_domain", "clarify"} or self.provider is None):
            intent, reply, source = known
            return self._response(state, text, intent, reply, "offline_knowledge", source=source)
        if self.provider is None:
            reply = ("The local language model isn't connected. I specialize in automotive assistance; "
                     "I can explain selected catalog components or start a structured diagnostic interview. "
                     "Enable a local model for open-ended questions.")
            return self._response(state, text, "clarify", reply, "offline_knowledge")

        if not self._model_lock.acquire(blocking=False):
            raise RequestError("The local model is busy. Try again after its current response.", 429)
        try:
            # Context is server-owned; the browser cannot inject assistant roles.
            context = {"reported_answers": state["answers"],
                       "current_question": state["question"] if active else None,
                       "component": _PRODUCTS.get(component), "diagnostic_active": active}
            messages = self._history(state) + [{"role": "user", "content": json.dumps({
                "context": context, "new_message": text}, ensure_ascii=True)}]
            try:
                result = validate_output(self.provider.complete(messages), text)
            except ModelError:
                latest = self._action(token, revision)
                if latest["urgent"]:
                    return self._response(latest, text, "safety", latest["message"], "safety")
                if latest["revision"] != revision:
                    raise RequestError("Case changed during generation. Refresh before continuing.", 409)
                if known:
                    intent, reply, source = known
                    return self._response(latest, text, intent, reply, "offline_knowledge", source=source)
                return self._response(latest, text, "clarify",
                    "The local model is unavailable or returned an invalid response. Your case is unchanged. Retry or use the structured interview.", "model_unavailable", remember=False)

            latest = self._action(token, revision)
            if latest["urgent"]:
                return self._response(latest, text, "safety", latest["message"], "safety")
            if latest["revision"] != revision:
                raise RequestError("Case changed during generation. Refresh before continuing.", 409)
            intent, reply, facts = result["intent"], result["reply"], result["facts"]
            if intent == "safety":
                # A possible model-detected hazard cannot mark a safety flag
                # absent or present; re-screen and ask for explicit confirmation.
                latest = self._action(token, revision, "resume")
                reply = ("A potentially serious safety concern may be present. Do not continue the journey "
                         "if a hazard is present. Seek qualified or emergency assistance as appropriate. "
                         "Report any urgent indicator using the safety control and complete a fresh safety screen.")
                facts = []
            elif intent == "out_of_domain":
                reply, facts = _REFUSAL, []
            elif intent in {"diagnostic", "correction"}:
                reply = _diagnostic_message(latest)
                if intent == "correction":
                    reply = "Please confirm any proposed correction below. Earlier dependent answers may need to be collected again."
            elif intent == "navigation":
                reply, facts = ("Use Shop Parts for components, My Garage for vehicle details, or Diagnostics for a structured investigation. The catalog has no verified fitment or live inventory.", [])
            else:
                facts = []
                # Treat generated replies as unverified general education.
                # No HTML, model-supplied links, commands or actions are rendered.
                if not reply or _UNSAFE.search(reply):
                    reply = "I can't verify that response. Please ask a general automotive question or consult a qualified technician."
            return self._response(latest, text, intent, reply, "local_model", facts)
        finally:
            self._model_lock.release()
