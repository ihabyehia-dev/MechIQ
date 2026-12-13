"""Core vehicle context contract tests."""
import unittest

from mechiq.vehicle import Powertrain, VehicleContext


class VehicleContextTests(unittest.TestCase):
    def test_complete_context_preserves_reported_information(self):
        context = VehicleContext(
            make=" Toyota ", model="Corolla", model_year=2018,
            market="Lebanon", powertrain=Powertrain.GASOLINE,
        )
        self.assertEqual(context.make, "Toyota")
        self.assertEqual(context.model, "Corolla")
        self.assertEqual(context.model_year, 2018)
        self.assertEqual(context.market, "Lebanon")
        self.assertIs(context.powertrain, Powertrain.GASOLINE)
        self.assertEqual(context.missing_fields, ())

    def test_partial_context_does_not_guess_vehicle_configuration(self):
        context = VehicleContext(make="Toyota")
        self.assertEqual(
            context.missing_fields, ("model", "model_year", "market", "powertrain")
        )
        self.assertIsNone(context.powertrain)

    def test_invalid_years_rejected(self):
        for year in (True, "2018", 2018.0):
            with self.subTest(year=year), self.assertRaises(TypeError):
                VehicleContext(model_year=year)
        for year in (999, 10000):
            with self.subTest(year=year), self.assertRaises(ValueError):
                VehicleContext(model_year=year)

    def test_invalid_text_and_powertrain_rejected(self):
        with self.assertRaises(ValueError):
            VehicleContext(make="   ")
        with self.assertRaises(ValueError):
            VehicleContext(model="Corolla\n")
        with self.assertRaises(TypeError):
            VehicleContext(market=123)
        with self.assertRaises(TypeError):
            VehicleContext(powertrain="gasoline")
