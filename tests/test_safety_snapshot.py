"""Assess the same reported values that passed safety validation."""
from collections.abc import Mapping
import unittest

from mechiq.safety import Presence, SafetyFlag, TriageStatus, assess_safety


class ChangingMapping(Mapping):
    """Simulate a live mapping whose values change between reads."""

    def __init__(self, initial, later):
        self.initial = initial
        self.later = later
        self.reads = dict.fromkeys(initial, 0)

    def __iter__(self):
        return iter(self.initial)

    def __len__(self):
        return len(self.initial)

    def __getitem__(self, key):
        self.reads[key] += 1
        if self.reads[key] == 1:
            return self.initial[key]
        return self.later[key]


class SafetySnapshotTests(unittest.TestCase):
    def test_validated_hazard_is_not_lost_on_a_later_read(self):
        for flag in SafetyFlag:
            with self.subTest(flag=flag):
                later = dict.fromkeys(SafetyFlag, Presence.ABSENT)
                initial = {**later, flag: Presence.PRESENT}
                observations = ChangingMapping(initial, later)
                result = assess_safety(observations)
                self.assertIs(result.status, TriageStatus.URGENT)
                self.assertEqual(result.reported_flags, (flag,))
                self.assertEqual(result.unknown_flags, ())
                self.assertEqual(set(observations.reads.values()), {1})

    def test_validated_unknown_is_not_treated_as_absent(self):
        flag = SafetyFlag.BRAKING_LOSS
        initial = dict.fromkeys(SafetyFlag, Presence.ABSENT)
        initial[flag] = Presence.UNKNOWN
        for later_value in (Presence.ABSENT, "invalid"):
            with self.subTest(later_value=later_value):
                observations = ChangingMapping(initial, {**initial, flag: later_value})
                result = assess_safety(observations)
                self.assertIs(result.status, TriageStatus.INCOMPLETE)
                self.assertEqual(result.unknown_flags, (flag,))
                self.assertEqual(set(observations.reads.values()), {1})

    def test_rejects_duplicate_items_from_inconsistent_mapping(self):
        class DuplicateItems(dict):
            def items(self):
                flag = SafetyFlag.BRAKING_LOSS
                return ((flag, Presence.PRESENT), (flag, Presence.ABSENT))

        with self.assertRaises(ValueError):
            assess_safety(DuplicateItems())
