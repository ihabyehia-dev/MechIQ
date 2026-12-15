"""Regression coverage for validated hazards at the replay capacity boundary."""
import unittest

from mechiq.interview import InterviewStatus
from mechiq.interview_session import (
    EventKind, InterviewEvent, InterviewSession, MAX_ORDINARY_EVENTS,
)
from mechiq.safety import Presence, SafetyFlag


def saturated_screen():
    # Leave the first safety question unanswered while filling ordinary history.
    event = InterviewEvent(EventKind.SAFETY, SafetyFlag.STEERING_LOSS.value, "absent")
    return InterviewSession((event,) * (MAX_ORDINARY_EVENTS - 1)).answer("parked", "yes")


class HazardCapacityTests(unittest.TestCase):
    def test_normalized_answer_uses_reserved_hazard_slot(self):
        session = saturated_screen()
        flag = SafetyFlag.FIRE_OR_SMOKE
        self.assertEqual(session.step().question.id, flag.value)
        for value in ("present", " present ", "\u00a0present\u00a0"):
            with self.subTest(value=value):
                urgent = session.answer(flag.value, value)
                self.assertEqual(len(urgent.events), MAX_ORDINARY_EVENTS + 1)
                self.assertIs(urgent.step().status, InterviewStatus.STOP)
                self.assertEqual(urgent.answers[flag.value], "present")
                self.assertEqual(InterviewSession(urgent.events).answers, urgent.answers)
        self.assertNotIn(flag.value, session.answers)

    def test_all_remaining_distinct_hazards_fit_after_normalized_answer(self):
        session = saturated_screen().answer(SafetyFlag.FIRE_OR_SMOKE.value, " present ")
        for flag in SafetyFlag:
            session = session.report_safety(flag, Presence.PRESENT)
        self.assertEqual(len(session.events), MAX_ORDINARY_EVENTS + len(SafetyFlag))
        self.assertIs(session.step().status, InterviewStatus.STOP)
        self.assertTrue(all(session.answers[flag.value] == "present" for flag in SafetyFlag))
        self.assertEqual(InterviewSession(session.events).answers, session.answers)

    def test_nonhazard_and_invalid_events_cannot_use_safety_reserve(self):
        session = saturated_screen()
        flag = SafetyFlag.FIRE_OR_SMOKE.value
        for value in (" absent ", "unknown", "present\n", "PRESENT"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                session.answer(flag, value)
        with self.assertRaises(ValueError):
            session.answer(SafetyFlag.BRAKING_LOSS.value, " present ")
        with self.assertRaises(ValueError):
            InterviewSession(session.events + (InterviewEvent(EventKind.SAFETY, flag, " present "),))
        self.assertNotIn(flag, session.answers)

    def test_repeated_report_does_not_spend_another_reserved_slot(self):
        session = saturated_screen().answer(SafetyFlag.FIRE_OR_SMOKE.value, " present ")
        self.assertIs(session.report_safety(SafetyFlag.FIRE_OR_SMOKE, Presence.PRESENT), session)
        repeated = InterviewEvent(EventKind.SAFETY, SafetyFlag.FIRE_OR_SMOKE.value, "present")
        with self.assertRaises(ValueError):
            InterviewSession(session.events + (repeated,))
