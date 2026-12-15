"""Local, deterministic prototype of an adaptive diagnostic interview.

This is an advisory question planner, not an LLM or a validated fault classifier.
All questions refer to prior observations; never ask someone to drive, restart
a vehicle, open components or reproduce a fault for the interview.
"""
from dataclasses import dataclass
from enum import Enum
import unicodedata

from mechiq.safety import Presence, SafetyFlag, TriageStatus, assess_safety
from mechiq.vehicle import Powertrain, VehicleContext


class InterviewStatus(Enum):
    QUESTION = "question"
    STOP = "stop"
    INCOMPLETE = "incomplete"
    ADVISORY = "advisory"


@dataclass(frozen=True, slots=True)
class Question:
    id: str
    prompt: str
    options: tuple[str, ...] = ()
    limit: int = 100


@dataclass(frozen=True, slots=True)
class InterviewStep:
    status: InterviewStatus
    message: str = ""
    question: Question | None = None
    possible_areas: tuple[str, ...] = ()
    observations: tuple[tuple[str, str], ...] = ()


_UNKNOWN = "unknown"
_PRESENCE = ("present", "absent", _UNKNOWN)
_SAFETY_TEXT = {
    SafetyFlag.FIRE_OR_SMOKE: "Have you noticed fire or smoke?",
    SafetyFlag.BRAKING_LOSS: "Have you experienced loss of braking ability?",
    SafetyFlag.STEERING_LOSS: "Have you experienced loss of steering control?",
    SafetyFlag.CRITICAL_OIL_PRESSURE: "Have you seen a critical oil-pressure warning?",
    SafetyFlag.OVERHEATING_WARNING: "Have you seen an overheating warning?",
}
_SAFETY = tuple(Question(flag.value, _SAFETY_TEXT[flag], _PRESENCE)
                for flag in SafetyFlag)
_PARKED = Question("parked", "Are you safely parked and not driving?",
                   ("yes", "no", _UNKNOWN))
_VEHICLE = (
    Question("make", "What is the vehicle make?"),
    Question("model", "What is the vehicle model?"),
    Question("model_year", "What is the model year (four digits)?"),
    Question("market", "In which country or market was the vehicle sold?"),
    Question("powertrain", "What type of powertrain does it have?",
             tuple(p.value for p in Powertrain) + (_UNKNOWN,)),
    Question("engine", "What engine or motor configuration do you know?"),
    Question("transmission", "What transmission does it have, if known?",
             ("automatic", "manual", "other", _UNKNOWN)),
    Question("mileage", "What is its approximate mileage, including km or miles?"),
)
_COMPLAINT = (
    Question("description", "Describe the problem in your own words.", limit=1000),
    Question("category", "Which best describes your main concern?",
             ("starting", "noise", "drivability", "other", _UNKNOWN)),
)
_START = Question("cranking", "On previous attempts, how did the engine turn over?",
                  ("no_crank", "slow_crank", "normal_crank", _UNKNOWN))
_CLICK = Question("start_sound", "What sound did you previously hear when attempting to start?",
                  ("rapid_clicking", "single_click", "no_sound", "other", _UNKNOWN))
_RUN = Question("start_outcome", "What happened after it turned over normally?",
                ("never_started", "started_then_stalled", "eventually_started", _UNKNOWN))
_READY = Question("ready_state", "From your previous experience, did the vehicle show a ready-to-drive indication?",
                  ("yes", "no", _UNKNOWN))
_WARNING = Question("warning", "Did you notice a dashboard warning other than the urgent warnings already checked?",
                    ("yes", "no", _UNKNOWN))
_NOISE_CONTEXT = Question("noise_context", "When did you previously notice the sound?",
                          ("startup", "idle", "acceleration", "braking", "turning", "steady_speed", _UNKNOWN))
_NOISE_TYPE = Question("noise_type", "How would you describe the sound?",
                       ("clicking", "grinding", "squealing", "knocking", "humming", "other", _UNKNOWN))
_NOISE_LOCATION = Question("noise_location", "Where did the sound seem to come from?",
                           ("wheel_area", "engine_area", "under_vehicle", "cabin", _UNKNOWN))
_DRIVE = Question("drive_symptom", "Which behavior did you previously notice?",
                   ("hesitation", "loss_of_power", "rough_running", "vibration", "other", _UNKNOWN))
_DRIVE_CONTEXT = Question("drive_context", "When did that behavior happen?",
                           ("idle", "acceleration", "steady_speed", "braking", "turning", _UNKNOWN))
_QUESTIONS = {q.id: q for q in (_PARKED, *_SAFETY, *_VEHICLE, *_COMPLAINT,
              _START, _CLICK, _RUN, _READY, _WARNING, _NOISE_CONTEXT, _NOISE_TYPE,
              _NOISE_LOCATION, _DRIVE, _DRIVE_CONTEXT)}


def _validate(answers: dict[str, str]) -> dict[str, str]:
    if type(answers) is not dict:
        raise TypeError("Answers must be a dictionary")
    if len(answers) > len(_QUESTIONS):
        raise ValueError("Too many answers")
    result = {}
    for key, value in answers.items():
        if type(key) is not str or key not in _QUESTIONS:
            raise ValueError("Unknown question identifier")
        if type(value) is not str:
            raise TypeError("Answers must be text")
        question = _QUESTIONS[key]
        if len(value) > question.limit or not value.strip():
            raise ValueError("Answer is blank or exceeds its length limit")
        if any(unicodedata.category(c) in {"Cc", "Cs"} for c in value):
            raise ValueError("Answer contains a control or surrogate character")
        value = value.strip()
        if question.options and value not in question.options:
            raise ValueError("Choose a documented option, including unknown when needed")
        if key == "model_year" and value != _UNKNOWN:
            if len(value) != 4 or not value.isascii() or not value.isdigit():
                raise ValueError("Use a four-digit model year or unknown")
            VehicleContext(model_year=int(value))
        result[key] = value
    return result


def _first_missing(answers: dict[str, str], questions: tuple[Question, ...]) -> InterviewStep | None:
    for question in questions:
        if question.id not in answers:
            return InterviewStep(InterviewStatus.QUESTION, question=question)
    return None


def _finish(answers: dict[str, str], keys: tuple[str, ...],
            areas: tuple[str, ...], explanation: str) -> InterviewStep:
    observations = tuple((key, answers[key]) for key in keys
                         if answers.get(key, _UNKNOWN) != _UNKNOWN)
    if not areas:
        return InterviewStep(
            InterviewStatus.INCOMPLETE,
            "The reported details do not distinguish possible causes. Seek qualified inspection. "
            "This is not a roadworthiness assessment.",
            observations=observations,
        )
    return InterviewStep(
        InterviewStatus.ADVISORY,
        explanation + " These are possible inspection areas, not confirmed faults or a parts-replacement "
        "recommendation. A qualified technician must verify the cause. This is not a roadworthiness assessment.",
        possible_areas=areas, observations=observations,
    )


def next_step(answers: dict[str, str]) -> InterviewStep:
    """Return the next unanswered, relevant question or a bounded advisory.

    Clients may prefill known answers and must call this again when new safety
    information appears. Missing and unknown are distinct from absent.
    """
    a = _validate(answers)
    safety = assess_safety({flag: Presence(a[flag.value]) for flag in SafetyFlag
                            if flag.value in a})
    if safety.status is TriageStatus.URGENT:
        return InterviewStep(InterviewStatus.STOP, safety.message)
    if "parked" not in a:
        return InterviewStep(InterviewStatus.QUESTION, question=_PARKED)
    if a["parked"] != "yes":
        return InterviewStep(InterviewStatus.STOP, "Do not use this application while driving. "
                             "Continue only when safely parked; seek assistance if needed.")
    pending = _first_missing(a, _SAFETY)
    if pending:
        return pending
    if safety.status is TriageStatus.INCOMPLETE:
        return InterviewStep(InterviewStatus.INCOMPLETE, safety.message)
    pending = _first_missing(a, _VEHICLE + _COMPLAINT)
    if pending:
        return pending

    category = a["category"]
    if category == "starting":
        if a["powertrain"] not in ("gasoline", "diesel"):
            pending = _first_missing(a, (_READY, _WARNING))
            if pending:
                return pending
            return _finish(a, ("ready_state", "warning"), (),
                           "Powertrain-specific starting behavior requires verification.")
        pending = _first_missing(a, (_START,))
        if pending:
            return pending
        crank = a["cranking"]
        if crank in ("no_crank", "slow_crank"):
            pending = _first_missing(a, (_CLICK, _WARNING))
            if pending:
                return pending
            areas = ("low-voltage electrical supply and connections",
                     "starting circuit")
            return _finish(a, ("cranking", "start_sound", "warning"), areas,
                           "The reported lack of normal cranking suggests examining starting-system conditions.")
        if crank == "normal_crank":
            pending = _first_missing(a, (_RUN, _WARNING))
            if pending:
                return pending
            areas = (("engine starting and management systems",)
                     if a["start_outcome"] != _UNKNOWN else ())
            return _finish(a, ("cranking", "start_outcome", "warning"), areas,
                           "The engine reportedly turns over; the starting outcome needs investigation.")
        return _finish(a, ("cranking",), (), "")

    if category == "noise":
        pending = _first_missing(a, (_NOISE_CONTEXT, _NOISE_TYPE, _NOISE_LOCATION, _WARNING))
        if pending:
            return pending
        context, location = a["noise_context"], a["noise_location"]
        areas = ()
        if context == "braking":
            areas = ("braking system and nearby wheel components",)
        elif context == "turning" and location == "wheel_area":
            areas = ("wheel, steering and suspension components", "driveline where applicable")
        elif (a["powertrain"] in ("gasoline", "diesel")
              and location == "engine_area" and context in ("startup", "idle")):
            areas = ("engine-area rotating or accessory components",)
        elif location == "wheel_area" and context == "steady_speed":
            areas = ("wheel and tire assemblies",)
        if a["noise_type"] == _UNKNOWN:
            areas = ()
        return _finish(a, ("noise_context", "noise_type", "noise_location", "warning"), areas,
                       "The reported sound location and operating context narrow the inspection area.")

    if category == "drivability":
        pending = _first_missing(a, (_DRIVE, _DRIVE_CONTEXT, _WARNING))
        if pending:
            return pending
        areas = ()
        if a["drive_symptom"] == "vibration" and a["drive_context"] in ("steady_speed", "turning"):
            areas = ("wheel, tire and chassis systems",)
        elif (a["powertrain"] in ("gasoline", "diesel")
              and a["drive_symptom"] in ("hesitation", "rough_running", "loss_of_power")
              and a["drive_context"] in ("idle", "acceleration")):
            areas = ("engine operation and management systems",)
        return _finish(a, ("drive_symptom", "drive_context", "warning"), areas,
                       "The operating context helps prioritize an inspection, not establish a failed part.")
    return _finish(a, (), (), "")


def answer_question(answers: dict[str, str], question_id: str, value: str) -> dict[str, str]:
    """Return a new validated answer mapping; do not mutate the caller's state."""
    step = next_step(answers)
    if step.question is None or question_id != step.question.id:
        raise ValueError("Answer the current question")
    return _validate(answers | {question_id: value})


def update_safety(answers: dict[str, str], flag: SafetyFlag, presence: Presence) -> dict[str, str]:
    """Record a new safety report even after the interview has advanced."""
    if not isinstance(flag, SafetyFlag) or not isinstance(presence, Presence):
        raise TypeError("Expected SafetyFlag and Presence")
    a = _validate(answers)
    if a.get(flag.value) == Presence.PRESENT.value and presence is not Presence.PRESENT:
        raise ValueError("A reported urgent hazard requires a new professionally reviewed case")
    return _validate(a | {flag.value: presence.value})
