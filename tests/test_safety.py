"""Essential behavior for the deterministic safety gate."""
import unittest

from mechiq.safety import Presence, SafetyFlag, TriageStatus, assess_safety


class SafetyTests(unittest.TestCase):
    def test_reported_hazard_takes_priority(self):
        result = assess_safety({SafetyFlag.BRAKING_LOSS: Presence.PRESENT})
        self.assertIs(result.status, TriageStatus.URGENT)
        self.assertEqual(result.reported_flags, (SafetyFlag.BRAKING_LOSS,))
        self.assertEqual(len(result.unknown_flags), 4)

    def test_empty_input_is_incomplete(self):
        result = assess_safety({})
        self.assertIs(result.status, TriageStatus.INCOMPLETE)
        self.assertEqual(set(result.unknown_flags), set(SafetyFlag))

    def test_explicit_absence_is_not_a_safety_clearance(self):
        result = assess_safety({flag: Presence.ABSENT for flag in SafetyFlag})
        self.assertIs(result.status, TriageStatus.NO_REPORTED_FLAGS)
        self.assertFalse(result.reported_flags)
        self.assertFalse(result.unknown_flags)
        self.assertIn("not a roadworthiness assessment", result.message)

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            assess_safety({"braking_loss": Presence.PRESENT})
        with self.assertRaises(ValueError):
            assess_safety({SafetyFlag.BRAKING_LOSS: False})
        with self.assertRaises(TypeError):
            assess_safety(None)


if __name__ == "__main__":
    unittest.main()
