"""Deterministic next-question ranking for explicitly modeled possibilities.

This is a prioritization heuristic, not a fault classifier or a probability
estimator. A missing prediction means any documented answer remains possible.
An unknown user answer never eliminates candidates. Only validated, safe,
retrospective question definitions should be supplied by the caller.
"""
from dataclasses import dataclass
from fractions import Fraction
import re
import unicodedata

_MAX_CANDIDATES = 128
_MAX_QUESTIONS = 128
_MAX_OPTIONS = 12
_ID = re.compile(r"[a-z][a-z0-9_.-]{0,63}", re.ASCII)
UNKNOWN = "unknown"


def _identifier(value: str) -> None:
    if type(value) is not str or _ID.fullmatch(value) is None:
        raise ValueError("Expected a bounded lowercase identifier")


def _ids(values: tuple[str, ...], limit: int, *, minimum: int = 0) -> None:
    if type(values) is not tuple:
        raise TypeError("Identifiers must be a tuple")
    if not minimum <= len(values) <= limit:
        raise ValueError("Identifier count outside allowed bounds")
    for value in values:
        _identifier(value)
    if len(set(values)) != len(values):
        raise ValueError("Duplicate identifiers")


@dataclass(frozen=True, slots=True)
class Prediction:
    candidate_id: str
    possible_answers: tuple[str, ...]

    def __post_init__(self) -> None:
        _identifier(self.candidate_id)
        _ids(self.possible_answers, _MAX_OPTIONS, minimum=1)
        if UNKNOWN in self.possible_answers:
            raise ValueError("Unknown is an observation state, not a prediction")


@dataclass(frozen=True, slots=True)
class DiscriminatingQuestion:
    question_id: str
    prompt: str
    answers: tuple[str, ...]
    predictions: tuple[Prediction, ...]

    def __post_init__(self) -> None:
        _identifier(self.question_id)
        if type(self.prompt) is not str:
            raise TypeError("Question prompt must be text")
        if not self.prompt.strip() or len(self.prompt) > 500:
            raise ValueError("Invalid question prompt length")
        if any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in self.prompt):
            raise ValueError("Invalid question prompt characters")
        _ids(self.answers, _MAX_OPTIONS, minimum=2)
        if UNKNOWN in self.answers:
            raise ValueError("Unknown is implicit and must not be scored")
        if type(self.predictions) is not tuple:
            raise TypeError("Predictions must be a tuple")
        if len(self.predictions) > _MAX_CANDIDATES:
            raise ValueError("Too many predictions")
        seen = set()
        for prediction in self.predictions:
            if not isinstance(prediction, Prediction):
                raise TypeError("Expected Prediction")
            if prediction.candidate_id in seen:
                raise ValueError("Duplicate candidate prediction")
            seen.add(prediction.candidate_id)
            if not set(prediction.possible_answers) <= set(self.answers):
                raise ValueError("Prediction contains undeclared answer")


@dataclass(frozen=True, slots=True)
class QuestionPlan:
    question: DiscriminatingQuestion
    # Only the modeled, reachable informative outcomes are scored.
    remaining_by_answer: tuple[tuple[str, int], ...]
    worst_case_reduction: int
    mean_reduction: Fraction


def rank_questions(
    candidate_ids: tuple[str, ...],
    questions: tuple[DiscriminatingQuestion, ...],
    *,
    answered_ids: frozenset[str] = frozenset(),
) -> tuple[QuestionPlan, ...]:
    """Rank by minimum modeled reduction, then unweighted mean reduction.

    Unpredicted candidates are compatible with every informative option.
    Answers outside the modeled possibilities must trigger reassessment by
    the caller, not an empty diagnosis. Unknown is always non-discriminating.
    Counts describe hypothetical model partitions, not real-world confidence.
    """
    _ids(candidate_ids, _MAX_CANDIDATES)
    if type(questions) is not tuple:
        raise TypeError("Questions must be a tuple")
    if len(questions) > _MAX_QUESTIONS:
        raise ValueError("Too many questions")
    if type(answered_ids) is not frozenset:
        raise TypeError("answered_ids must be a frozenset")
    if len(answered_ids) > _MAX_QUESTIONS:
        raise ValueError("Too many answered IDs")
    for identifier in answered_ids:
        _identifier(identifier)
    active = frozenset(candidate_ids)
    seen = set()
    plans = []
    for question in questions:
        if not isinstance(question, DiscriminatingQuestion):
            raise TypeError("Expected DiscriminatingQuestion")
        if question.question_id in seen:
            raise ValueError("Duplicate question identifier")
        seen.add(question.question_id)
        if question.question_id in answered_ids or len(candidate_ids) < 2:
            continue
        # Count explicit compatibility once per active prediction. Candidates
        # without a prediction remain compatible with every declared answer.
        counts = dict.fromkeys(question.answers, 0)
        unconstrained = len(active)
        for prediction in question.predictions:
            if prediction.candidate_id in active:
                unconstrained -= 1
                for answer in prediction.possible_answers:
                    counts[answer] += 1
        outcomes = []
        reductions = []
        for answer in question.answers:
            remaining = counts[answer] + unconstrained
            outcomes.append((answer, remaining))
            if remaining:
                reductions.append(len(candidate_ids) - remaining)
        # With fewer than two reachable informative answers, the question
        # cannot discriminate between the currently modeled candidates.
        if len(reductions) < 2 or max(reductions) == 0:
            continue
        plans.append(QuestionPlan(question, tuple(outcomes), min(reductions),
                                  Fraction(sum(reductions), len(reductions))))
    return tuple(sorted(plans, key=lambda plan: (
        -plan.worst_case_reduction, -plan.mean_reduction, plan.question.question_id
    )))
