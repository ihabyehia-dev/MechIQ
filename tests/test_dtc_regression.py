"""Independent DTC syntax regression, not an assigned-code database."""
from dataclasses import FrozenInstanceError
import unittest

from mechiq.dtc import DTCSystem, DiagnosticCode, parse_dtc


class DTCRegressionTests(unittest.TestCase):
    def test_entire_supported_display_space_round_trips(self):
        families = {
            "P": DTCSystem.POWERTRAIN, "B": DTCSystem.BODY,
            "C": DTCSystem.CHASSIS, "U": DTCSystem.NETWORK,
        }
        for prefix, family in families.items():
            for digit in range(4):
                for suffix in range(0x1000):
                    canonical = f"{prefix}{digit}{suffix:03X}"
                    parsed = parse_dtc(canonical.lower())
                    self.assertEqual(parsed.code, canonical, canonical)
                    self.assertIs(parsed.system, family, canonical)
        # These are syntactic strings, not a claim that all are assigned DTCs.

    def test_invisible_and_confusable_characters_are_rejected(self):
        for raw in (
            "\tP0300", "P0300\r", "\u00a0P0300", "P0300\u200b",
            "P03\x000", "P０300", "Р0300", "P03Ａ0", "\ud800P0300",
            "P0300, P0301", "P0300-00", "P0300\n", "P0300  P0301",
        ):
            with self.subTest(raw=repr(raw)), self.assertRaises(ValueError):
                parse_dtc(raw)

    def test_non_text_is_not_coerced(self):
        for raw in (None, 300, 3.0, True, b"P0300", ["P0300"]):
            with self.subTest(raw=repr(raw)), self.assertRaises(TypeError):
                parse_dtc(raw)

    def test_canonical_codes_are_hashable_and_immutable(self):
        code = parse_dtc(" p03af ")
        self.assertEqual({code, DiagnosticCode("P03AF")}, {code})
        with self.assertRaises(FrozenInstanceError):
            code.code = "P0000"
