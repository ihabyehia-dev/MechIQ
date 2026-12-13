"""Core DTC display syntax tests."""
import unittest

from mechiq.dtc import DTCSystem, DiagnosticCode, parse_dtc


class DiagnosticCodeTests(unittest.TestCase):
    def test_normalization_and_system(self):
        for raw, expected, system in (
            (" p0300 ", "P0300", DTCSystem.POWERTRAIN),
            ("B1abc", "B1ABC", DTCSystem.BODY),
            ("C2F01", "C2F01", DTCSystem.CHASSIS),
            ("U3000", "U3000", DTCSystem.NETWORK),
        ):
            with self.subTest(raw=raw):
                result = parse_dtc(raw)
                self.assertEqual(result.code, expected)
                self.assertEqual(str(result), expected)
                self.assertIs(result.system, system)

    def test_malformed_codes_are_not_guessed(self):
        for raw in ("", "X0300", "P4300", "P030", "P03000", "P03G0",
                    "P 0300", "P0300-01", "P0300\n", "Ｐ0300"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_dtc(raw)

    def test_direct_construction_also_validates(self):
        with self.assertRaises(ValueError):
            DiagnosticCode("invalid")
        with self.assertRaises(TypeError):
            DiagnosticCode(300)

    def test_normalized_codes_compare_equal(self):
        self.assertEqual(parse_dtc("p0300"), DiagnosticCode("P0300"))
