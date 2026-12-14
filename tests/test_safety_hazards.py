"""Compound-report and history-limit regressions using synthetic inputs."""
import unittest

from mechiq.interview import InterviewStatus
from mechiq.interview_session import (
    EventKind, InterviewEvent, InterviewSession, MAX_ORDINARY_EVENTS,
)
from mechiq.mech_safety_text import reported_hazard, reported_hazards
from mechiq.safety import Presence, SafetyFlag


class CompoundHazardScreenTests(unittest.TestCase):
    def test_all_distinct_hazards_in_one_message_are_preserved(self):
        text = ("My brakes don't work and my car is smoking. I cannot steer. "
                "My car is overheating. The critical oil pressure warning is on.")
        flags = reported_hazards(text)
        self.assertEqual(set(flags), set(SafetyFlag))
        self.assertEqual(len(flags), len(SafetyFlag))
        self.assertEqual(reported_hazard(text), flags[0])
        self.assertEqual(flags[0], SafetyFlag.BRAKING_LOSS)

    def test_repeated_mentions_do_not_duplicate_flags(self):
        text = ("My brakes don't work. My brakes failed. My car is smoking. "
                "Smoke is coming from my engine now.")
        self.assertEqual(reported_hazards(text),
                         (SafetyFlag.BRAKING_LOSS, SafetyFlag.FIRE_OR_SMOKE))

    def test_denial_history_and_examples_do_not_hide_other_current_reports(self):
        text = ('Explain "my brakes failed". My car overheated last year. '
                'It is not true that my car is smoking. '
                'But I cannot steer now. My oil pressure light is on.')
        self.assertEqual(reported_hazards(text),
                         (SafetyFlag.STEERING_LOSS, SafetyFlag.CRITICAL_OIL_PRESSURE))

    def test_denied_or_historical_match_does_not_mask_later_same_flag(self):
        for text in ("My brakes failed last year. My brakes don't work now.",
                     "It is not true that my car is smoking. My car is smoking now."):
            with self.subTest(text=text):
                flags = reported_hazards(text)
                self.assertEqual(len(flags), 1)
                self.assertIs(reported_hazard(text), flags[0])

    def test_arabic_reports_are_collected_without_adding_quoted_example(self):
        text = 'شو يعني عبارة "الفرامل ما بتشتغل"؟ دخان طالع من المحرك. سيارتي عم تغلي هلق.'
        self.assertEqual(reported_hazards(text),
                         (SafetyFlag.FIRE_OR_SMOKE, SafetyFlag.OVERHEATING_WARNING))

    def test_unrecognized_input_is_unknown_not_an_absence_report(self):
        for text in (None, False, 3, [], "", "What is a turbocharger?",
                     'What does "my brakes failed" mean?'):
            with self.subTest(text=text):
                self.assertEqual(reported_hazards(text), ())
                self.assertIsNone(reported_hazard(text))


class InterviewSafetyReserveTests(unittest.TestCase):
    def full_ordinary_history(self):
        event = InterviewEvent(EventKind.RESUME, "session", "recheck")
        return InterviewSession((event,) * MAX_ORDINARY_EVENTS)

    def test_all_five_distinct_hazards_fit_after_ordinary_history_is_full(self):
        session = self.full_ordinary_history()
        with self.assertRaises(ValueError):
            session.resume()
        for flag in SafetyFlag:
            session = session.report_safety(flag, Presence.PRESENT)
            self.assertIs(session.step().status, InterviewStatus.STOP)
        self.assertEqual(len(session.events), MAX_ORDINARY_EVENTS + len(SafetyFlag))
        self.assertEqual({key for key, value in session.answers.items() if value == "present"},
                         {flag.value for flag in SafetyFlag})
        self.assertEqual(InterviewSession(session.events).answers, session.answers)

    def test_duplicate_urgent_reports_are_idempotent_even_at_capacity(self):
        session = self.full_ordinary_history()
        for flag in SafetyFlag:
            session = session.report_safety(flag, Presence.PRESENT)
        for flag in SafetyFlag:
            self.assertIs(session.report_safety(flag, Presence.PRESENT), session)
        self.assertEqual(len(session.events), MAX_ORDINARY_EVENTS + len(SafetyFlag))

    def test_unknown_or_absent_reports_cannot_use_urgent_reserve(self):
        session = self.full_ordinary_history()
        for presence in (Presence.UNKNOWN, Presence.ABSENT):
            with self.subTest(presence=presence), self.assertRaises(ValueError):
                session.report_safety(SafetyFlag.BRAKING_LOSS, presence)
        self.assertEqual(session.answers, {})

    def test_correction_or_negative_report_cannot_clear_accumulated_hazards(self):
        session = InterviewSession().answer("parked", "yes")
        for flag in SafetyFlag:
            session = session.report_safety(flag, Presence.PRESENT)
        for flag in SafetyFlag:
            for presence in (Presence.UNKNOWN, Presence.ABSENT):
                with self.subTest(flag=flag, presence=presence), self.assertRaises(ValueError):
                    session.report_safety(flag, presence)
        with self.assertRaises(ValueError):
            session.correct("parked", "no")
        self.assertEqual(session.resume().answers, session.answers)

    def test_duplicate_history_does_not_expand_the_urgent_reserve(self):
        event = InterviewEvent(EventKind.SAFETY, "fire_or_smoke", "present")
        with self.assertRaises(ValueError):
            InterviewSession((event,) * (MAX_ORDINARY_EVENTS + 2))


if __name__ == "__main__":
    unittest.main()
