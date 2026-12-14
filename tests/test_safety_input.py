import unittest
from mechiq.safety import Presence, SafetyFlag, TriageStatus, assess_safety
from mechiq.safety_input import assess_safety_input


class SafetyInputTests(unittest.TestCase):
    def test_adapter_matches_direct_gate_for_every_flag_and_presence(self):
        for flag in SafetyFlag:
            for presence in Presence:
                with self.subTest(flag=flag, presence=presence):
                    self.assertEqual(assess_safety_input({flag.value: presence.value}),
                                     assess_safety({flag: presence}))

    def test_missing_and_explicit_negative_are_distinct(self):
        self.assertIs(assess_safety_input({}).status, TriageStatus.INCOMPLETE)
        self.assertIs(assess_safety_input({f.value: "absent" for f in SafetyFlag}).status,
                      TriageStatus.NO_REPORTED_FLAGS)

    def test_rejects_ambiguous_inputs(self):
        for payload in ([], {"fire_or_smoke": True}, {"fire_or_smoke": None}, {1: "present"}):
            with self.subTest(payload=payload), self.assertRaises(TypeError):
                assess_safety_input(payload)
        for payload in ({"unlisted": "absent"}, {"fire_or_smoke": "yes"},
                        {"fire_or_smoke": "ABSENT"}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                assess_safety_input(payload)
