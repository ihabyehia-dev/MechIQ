import unittest
from dataclasses import FrozenInstanceError
from mechiq.symptoms import Onset, OperatingCondition, SymptomReport


class SymptomTests(unittest.TestCase):
    def test_unknown_defaults_and_normalization(self):
        report = SymptomReport("  Unusual sound  ")
        self.assertEqual(report.description, "Unusual sound")
        self.assertIs(report.onset, Onset.UNKNOWN)
        self.assertEqual(report.conditions, ())

    def test_conditions_and_immutability(self):
        conditions = (OperatingCondition.IDLE, OperatingCondition.STARTUP)
        report = SymptomReport("Noise", Onset.INTERMITTENT, conditions)
        self.assertEqual(report.conditions, conditions)
        with self.assertRaises(FrozenInstanceError):
            report.description = "changed"

    def test_rejects_bad_input(self):
        for description in ("", " ", "x" * 1001, "bad\x00", "\ud800"):
            with self.subTest(description=repr(description)), self.assertRaises(ValueError):
                SymptomReport(description)
        for kwargs in ({"onset": "sudden"}, {"conditions": []}, {"conditions": ("idle",)}):
            with self.subTest(kwargs=kwargs), self.assertRaises(TypeError):
                SymptomReport("Noise", **kwargs)
        with self.assertRaises(ValueError):
            SymptomReport("Noise", conditions=(OperatingCondition.IDLE,) * 2)
