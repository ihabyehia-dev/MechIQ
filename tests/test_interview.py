import unittest
from mechiq.interview import InterviewStatus, answer_question, next_step, update_safety
from mechiq.safety import Presence, SafetyFlag


def ready(category="starting", powertrain="gasoline"):
    return {
        "parked": "yes", **{flag.value: "absent" for flag in SafetyFlag},
        "make": "Example", "model": "Synthetic", "model_year": "2015",
        "market": "unknown", "powertrain": powertrain, "engine": "unknown",
        "transmission": "automatic", "mileage": "140000 km",
        "description": "Synthetic report", "category": category,
    }


class InterviewTests(unittest.TestCase):
    def test_start_and_immutable_answer(self):
        a = {}
        self.assertEqual(next_step(a).question.id, "parked")
        b = answer_question(a, "parked", "yes")
        self.assertEqual(a, {})
        self.assertEqual(next_step(b).question.id, "fire_or_smoke")
        with self.assertRaises(ValueError):
            answer_question(b, "make", "Example")

    def test_urgent_overrides_any_stage(self):
        for flag in SafetyFlag:
            a = update_safety(ready(), flag, Presence.PRESENT)
            self.assertIs(next_step(a).status, InterviewStatus.STOP)
            self.assertEqual(next_step(a).possible_areas, ())
            with self.assertRaises(ValueError):
                update_safety(a, flag, Presence.ABSENT)
        self.assertIs(next_step({"fire_or_smoke": "present"}).status, InterviewStatus.STOP)

    def test_unknown_and_not_parked_never_continue(self):
        a = ready() | {"steering_loss": "unknown"}
        self.assertIs(next_step(a).status, InterviewStatus.INCOMPLETE)
        self.assertIs(next_step({"parked": "no"}).status, InterviewStatus.STOP)
        self.assertIs(next_step({"parked": "unknown"}).status, InterviewStatus.STOP)

    def test_starting_paths_depend_on_answers(self):
        a = ready()
        self.assertEqual(next_step(a).question.id, "cranking")
        slow = answer_question(a, "cranking", "slow_crank")
        normal = answer_question(a, "cranking", "normal_crank")
        self.assertEqual(next_step(slow).question.id, "start_sound")
        self.assertEqual(next_step(normal).question.id, "start_outcome")
        slow = slow | {"start_sound": "rapid_clicking", "warning": "unknown"}
        result = next_step(slow)
        self.assertIs(result.status, InterviewStatus.ADVISORY)
        self.assertIn("starting circuit", result.possible_areas)
        self.assertIn(("start_sound", "rapid_clicking"), result.observations)
        self.assertIn("not confirmed", result.message)

    def test_electric_vehicles_are_not_asked_about_cranking(self):
        a = ready(powertrain="battery_electric")
        self.assertEqual(next_step(a).question.id, "ready_state")
        result = next_step(a | {"ready_state": "no", "warning": "yes"})
        self.assertIs(result.status, InterviewStatus.INCOMPLETE)
        self.assertEqual(result.possible_areas, ())

    def test_noise_and_drivability_choose_different_questions(self):
        self.assertEqual(next_step(ready("noise")).question.id, "noise_context")
        self.assertEqual(next_step(ready("drivability")).question.id, "drive_symptom")
        noise = ready("noise") | {"noise_context": "turning", "noise_type": "clicking",
                                  "noise_location": "wheel_area", "warning": "no"}
        result = next_step(noise)
        self.assertIs(result.status, InterviewStatus.ADVISORY)
        self.assertIn("wheel, steering and suspension components", result.possible_areas)
        self.assertIs(next_step(noise | {"noise_type": "unknown"}).status,
                      InterviewStatus.INCOMPLETE)

    def test_invalid_or_unknown_inputs(self):
        for a in ({"unknown_key": "x"}, {"parked": "maybe"}, {"model_year": "0001"},
                  {"model_year": "٢٠١٥"}, {"make": " "}, {"make": "x" * 101},
                  {"description": "bad\x00"}):
            with self.subTest(a=a), self.assertRaises(ValueError):
                next_step(a)
        with self.assertRaises(TypeError):
            next_step({"parked": True})
        self.assertIs(next_step(ready("other")).status, InterviewStatus.INCOMPLETE)

class InterviewCLITests(unittest.TestCase):
    def test_new_hazard_interrupts_cli_without_further_input(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from mechiq.interview_cli import main
        output = StringIO()
        with patch("builtins.input", side_effect=["yes", "hazard overheating_warning"]) as read:
            with redirect_stdout(output):
                self.assertEqual(main(), 0)
        self.assertEqual(read.call_count, 2)
        self.assertNotIn("What is the vehicle make?", output.getvalue())

    def test_cli_correction_changes_starting_branch(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from mechiq.interview_cli import main
        inputs = ["yes"] + ["absent"] * len(SafetyFlag) + [
            "Example", "Synthetic", "2015", "unknown", "gasoline", "unknown",
            "automatic", "140000 km", "Starting concern", "starting",
            "slow_crank", "answers", "correct cranking normal_crank",
            "never_started", "no",
        ]
        output = StringIO()
        with patch("builtins.input", side_effect=inputs):
            with redirect_stdout(output):
                self.assertEqual(main(), 0)
        self.assertIn("cranking: slow_crank", output.getvalue())
        self.assertIn("engine starting and management systems", output.getvalue())
        self.assertNotIn("- starting circuit", output.getvalue())

    def test_hazard_stops_even_with_full_history(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from mechiq.interview_cli import main
        from mechiq.interview_session import InterviewSession
        output = StringIO()
        with patch.object(InterviewSession, "report_safety", side_effect=ValueError("capacity")):
            with patch("builtins.input", side_effect=["yes", "hazard fire_or_smoke"]) as read:
                with redirect_stdout(output):
                    self.assertEqual(main(), 0)
        self.assertEqual(read.call_count, 2)
        self.assertNotIn("capacity", output.getvalue())
