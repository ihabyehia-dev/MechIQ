"""Independent boundary and state-space checks for reported vehicle context."""
from dataclasses import FrozenInstanceError
from itertools import product
import unittest

from mechiq.vehicle import Powertrain, VehicleContext


class VehicleBoundaryTests(unittest.TestCase):
    def test_all_partial_contexts_preserve_unknowns(self):
        known = {
            "make": "Toyota", "model": "Corolla", "model_year": 2018,
            "market": "Lebanon", "powertrain": Powertrain.GASOLINE,
        }
        fields = tuple(known)
        for included in product((False, True), repeat=len(fields)):
            with self.subTest(included=included):
                supplied = {
                    field: known[field]
                    for field, present in zip(fields, included) if present
                }
                result = VehicleContext(**supplied)
                self.assertEqual(result.missing_fields, tuple(
                    field for field, present in zip(fields, included) if not present
                ))
                for field in fields:
                    self.assertEqual(getattr(result, field), supplied.get(field))

    def test_unicode_and_max_length_are_preserved(self):
        for field in ("make", "model", "market"):
            with self.subTest(field=field):
                self.assertEqual(
                    getattr(VehicleContext(**{field: "  日本  "}), field), "日本"
                )
                self.assertEqual(
                    getattr(VehicleContext(**{field: "x" * 100}), field), "x" * 100
                )
                for invalid in ("x" * 101, "\x00", "\tToyota", "\ud800"):
                    with self.subTest(invalid=repr(invalid)), self.assertRaises(ValueError):
                        VehicleContext(**{field: invalid})

    def test_four_digit_boundaries_are_not_production_year_verification(self):
        for year in (1000, 9999):
            with self.subTest(year=year):
                self.assertEqual(VehicleContext(model_year=year).model_year, year)

    def test_all_powertrain_values_and_unknown_are_distinct(self):
        for powertrain in Powertrain:
            with self.subTest(powertrain=powertrain):
                context = VehicleContext(powertrain=powertrain)
                self.assertIs(context.powertrain, powertrain)
                self.assertNotIn("powertrain", context.missing_fields)
        self.assertIn("powertrain", VehicleContext().missing_fields)

    def test_context_cannot_be_mutated_after_validation(self):
        context = VehicleContext(make="Toyota")
        with self.assertRaises(FrozenInstanceError):
            context.make = "Honda"
        self.assertEqual(context.make, "Toyota")
