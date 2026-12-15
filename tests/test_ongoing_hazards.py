"""Ongoing hazard reports must not be discarded as historical examples."""
import unittest

from mechiq.mech_safety_text import reported_hazards
from mechiq.safety import SafetyFlag


class OngoingHazardTests(unittest.TestCase):
    def test_explicit_present_reports_with_start_time(self):
        examples = {
            "My car is smoking since yesterday.": SafetyFlag.FIRE_OR_SMOKE,
            "My brakes don't work since last week.": SafetyFlag.BRAKING_LOSS,
            "I cannot steer since yesterday.": SafetyFlag.STEERING_LOSS,
            "My oil pressure light is on since last night.": SafetyFlag.CRITICAL_OIL_PRESSURE,
            "My engine is overheating since yesterday.": SafetyFlag.OVERHEATING_WARNING,
        }
        for text, flag in examples.items():
            with self.subTest(text=text):
                self.assertEqual(reported_hazards(text), (flag,))

    def test_present_perfect_progressive_reports(self):
        for text, flag in (
            ("My car has been smoking since yesterday.", SafetyFlag.FIRE_OR_SMOKE),
            ("My engine has been overheating since last night.", SafetyFlag.OVERHEATING_WARNING),
            ("My vehicle has been overheating.", SafetyFlag.OVERHEATING_WARNING),
        ):
            with self.subTest(text=text):
                self.assertEqual(reported_hazards(text), (flag,))

    def test_past_and_ambiguous_reports_remain_unknown(self):
        for text in (
            "My car overheated yesterday.",
            "My brakes failed since yesterday.",
            "My oil pressure light came on last night.",
            "I cannot steer yesterday.",
            "Last year my car is smoking since yesterday.",
        ):
            with self.subTest(text=text):
                self.assertEqual(reported_hazards(text), ())

    def test_denials_hypotheticals_and_examples_remain_unknown(self):
        for text in (
            "It is not true that my car has been smoking since yesterday.",
            "If my brakes don't work since yesterday, what should I do?",
            'Explain "my car has been smoking since yesterday".',
        ):
            with self.subTest(text=text):
                self.assertEqual(reported_hazards(text), ())

    def test_ongoing_and_other_current_hazards_are_both_reported(self):
        self.assertEqual(
            reported_hazards("My car has been smoking since yesterday. I cannot steer now."),
            (SafetyFlag.FIRE_OR_SMOKE, SafetyFlag.STEERING_LOSS),
        )


if __name__ == "__main__":
    unittest.main()
