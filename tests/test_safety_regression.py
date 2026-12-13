"""Exhaustive synthetic regression of the three-state safety contract.

These tests verify software invariants, not real-world vehicle safety.
"""
from itertools import product
from types import MappingProxyType
import unittest

from mechiq.safety import Presence, SafetyFlag, TriageStatus, assess_safety


class ExhaustiveSafetyRegressionTests(unittest.TestCase):
    def test_every_explicit_and_omitted_flag_combination(self):
        flags = tuple(SafetyFlag)
        states = (None, Presence.UNKNOWN, Presence.ABSENT, Presence.PRESENT)
        for combination in product(states, repeat=len(flags)):
            with self.subTest(combination=combination):
                observations = {
                    flag: state
                    for flag, state in zip(flags, combination)
                    if state is not None
                }
                expected_reported = tuple(
                    flag for flag, state in zip(flags, combination)
                    if state is Presence.PRESENT
                )
                expected_unknown = tuple(
                    flag for flag, state in zip(flags, combination)
                    if state in (None, Presence.UNKNOWN)
                )
                expected_status = (
                    TriageStatus.URGENT if expected_reported
                    else TriageStatus.INCOMPLETE if expected_unknown
                    else TriageStatus.NO_REPORTED_FLAGS
                )
                result = assess_safety(observations)
                self.assertIs(result.status, expected_status)
                self.assertEqual(result.reported_flags, expected_reported)
                self.assertEqual(result.unknown_flags, expected_unknown)
                if expected_status is TriageStatus.URGENT:
                    self.assertIn("Do not continue the journey", result.message)
                    self.assertIn("do not use this application while driving", result.message)
                elif expected_status is TriageStatus.INCOMPLETE:
                    self.assertIn("Do not infer that the vehicle is safe", result.message)
                else:
                    self.assertIn("not a roadworthiness assessment", result.message)

    def test_read_only_mapping_and_insertion_order_do_not_change_result(self):
        observations = {
            flag: Presence.PRESENT if index % 2 else Presence.UNKNOWN
            for index, flag in enumerate(SafetyFlag)
        }
        before = observations.copy()
        forward = assess_safety(MappingProxyType(observations))
        backward = assess_safety(dict(reversed(list(observations.items()))))
        self.assertEqual(forward, backward)
        self.assertEqual(observations, before)

    def test_invalid_value_cannot_hide_behind_a_reported_hazard(self):
        with self.assertRaises(ValueError):
            assess_safety({
                SafetyFlag.FIRE_OR_SMOKE: Presence.PRESENT,
                SafetyFlag.BRAKING_LOSS: "absent",
            })
