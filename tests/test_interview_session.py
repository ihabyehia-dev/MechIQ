import unittest

from mechiq.interview import InterviewStatus
from mechiq.interview_session import EventKind, InterviewEvent, InterviewSession
from mechiq.safety import Presence, SafetyFlag


def ready():
    s = InterviewSession().answer("parked", "yes")
    for flag in SafetyFlag:
        s = s.answer(flag.value, "absent")
    for key, value in (
        ("make", "Example"), ("model", "Synthetic"), ("model_year", "2015"),
        ("market", "unknown"), ("powertrain", "gasoline"), ("engine", "unknown"),
        ("transmission", "automatic"), ("mileage", "140000 km"),
        ("description", "Synthetic starting concern"), ("category", "starting"),
    ):
        s = s.answer(key, value)
    return s


class InterviewSessionTests(unittest.TestCase):
    def test_replay_and_copy_isolation(self):
        s = ready().answer("cranking", "slow_crank")
        restored = InterviewSession(s.events)
        self.assertEqual(s.step(), restored.step())
        self.assertEqual(s.answers, restored.answers)
        copy = s.answers
        copy["cranking"] = "normal_crank"
        self.assertEqual(s.answers["cranking"], "slow_crank")

    def test_correction_removes_stale_branch_answers(self):
        first = ready().answer("cranking", "slow_crank").answer("start_sound", "rapid_clicking")
        first = first.answer("warning", "no")
        revised = first.correct("cranking", "normal_crank")
        self.assertNotIn("start_sound", revised.answers)
        self.assertNotIn("warning", revised.answers)
        self.assertEqual(revised.step().question.id, "start_outcome")
        self.assertIn("start_sound", first.answers)
        self.assertEqual(InterviewSession(revised.events).answers, revised.answers)

    def test_safety_events_remain_latched(self):
        s = ready().answer("cranking", "slow_crank")
        urgent = s.report_safety(SafetyFlag.FIRE_OR_SMOKE, Presence.PRESENT)
        self.assertIs(urgent.step().status, InterviewStatus.STOP)
        with self.assertRaises(ValueError):
            urgent.correct("make", "Changed")
        with self.assertRaises(ValueError):
            urgent.report_safety(SafetyFlag.FIRE_OR_SMOKE, Presence.ABSENT)
        self.assertIs(urgent.resume().step().status, InterviewStatus.STOP)

    def test_unknown_safety_can_be_explicitly_clarified(self):
        s = InterviewSession().answer("parked", "yes")
        for flag in SafetyFlag:
            s = s.answer(flag.value, "unknown" if flag is SafetyFlag.STEERING_LOSS else "absent")
        self.assertIs(s.step().status, InterviewStatus.INCOMPLETE)
        s = s.report_safety(SafetyFlag.STEERING_LOSS, Presence.ABSENT)
        self.assertEqual(s.step().question.id, "make")

    def test_resume_requires_fresh_parking_confirmation(self):
        s = ready().answer("cranking", "slow_crank")
        paused = s.resume()
        self.assertEqual(paused.step().question.id, "parked")
        self.assertEqual(paused.answers["cranking"], "slow_crank")
        resumed = paused.answer("parked", "yes")
        for flag in SafetyFlag:
            self.assertEqual(resumed.step().question.id, flag.value)
            resumed = resumed.answer(flag.value, "absent")
        self.assertEqual(resumed.step().question.id, "start_sound")
        revised = resumed.correct("cranking", "normal_crank")
        self.assertEqual(revised.step().question.id, "start_outcome")
        self.assertEqual(InterviewSession(revised.events).answers, revised.answers)

    def test_invalid_event_history_is_rejected(self):
        with self.assertRaises(ValueError):
            InterviewSession((InterviewEvent(EventKind.ANSWER, "make", "Example"),))
        with self.assertRaises(TypeError):
            InterviewSession([])
        with self.assertRaises(ValueError):
            InterviewSession().correct("category", "starting")
        with self.assertRaises(ValueError):
            InterviewSession((InterviewEvent(EventKind.RESUME, "session", "skip"),))
        event = InterviewEvent(EventKind.SAFETY, "fire_or_smoke", "absent")
        with self.assertRaises(ValueError):
            InterviewSession((event,) * 129)
