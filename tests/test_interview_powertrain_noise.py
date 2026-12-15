"""Regression coverage for powertrain-aware retrospective noise advice."""
import unittest

from mechiq.interview import InterviewStatus, next_step
from mechiq.safety import SafetyFlag
from mechiq.vehicle import Powertrain


def noise_report(powertrain, context="startup", location="engine_area"):
    return {
        "parked": "yes", **{flag.value: "absent" for flag in SafetyFlag},
        "make": "Example", "model": "Synthetic", "model_year": "2020",
        "market": "unknown", "powertrain": powertrain, "engine": "unknown",
        "transmission": "unknown", "mileage": "unknown",
        "description": "Previously noticed a sound", "category": "noise",
        "noise_context": context, "noise_location": location,
        "noise_type": "humming", "warning": "no",
    }


class PowertrainNoiseTests(unittest.TestCase):
    def test_engine_advice_requires_supported_powertrain(self):
        for powertrain in (*Powertrain, None):
            value = powertrain.value if powertrain is not None else "unknown"
            for context in ("startup", "idle"):
                with self.subTest(powertrain=value, context=context):
                    report = noise_report(value, context)
                    result = next_step(report)
                    if value in ("gasoline", "diesel"):
                        self.assertIs(result.status, InterviewStatus.ADVISORY)
                        self.assertEqual(result.possible_areas,
                                         ("engine-area rotating or accessory components",))
                    else:
                        self.assertIs(result.status, InterviewStatus.INCOMPLETE)
                        self.assertEqual(result.possible_areas, ())
                    self.assertIn(("noise_location", "engine_area"), result.observations)
                    self.assertIn(("noise_context", context), result.observations)
                    self.assertIn("not a roadworthiness assessment", result.message)

    def test_powertrain_independent_noise_areas_remain_available(self):
        for powertrain in (*Powertrain, None):
            value = powertrain.value if powertrain is not None else "unknown"
            for context, expected in (
                ("braking", "braking system and nearby wheel components"),
                ("turning", "wheel, steering and suspension components"),
                ("steady_speed", "wheel and tire assemblies"),
            ):
                with self.subTest(powertrain=value, context=context):
                    result = next_step(noise_report(value, context, "wheel_area"))
                    self.assertIs(result.status, InterviewStatus.ADVISORY)
                    self.assertIn(expected, result.possible_areas)

    def test_safety_and_unknown_noise_still_override_advice(self):
        report = noise_report("gasoline")
        for flag in SafetyFlag:
            with self.subTest(flag=flag):
                result = next_step(report | {flag.value: "present"})
                self.assertIs(result.status, InterviewStatus.STOP)
                self.assertEqual(result.possible_areas, ())
        for extra in ({"noise_type": "unknown"}, {"braking_loss": "unknown"}):
            with self.subTest(extra=extra):
                result = next_step(report | extra)
                self.assertIs(result.status, InterviewStatus.INCOMPLETE)
                self.assertEqual(result.possible_areas, ())
