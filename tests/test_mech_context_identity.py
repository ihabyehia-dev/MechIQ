"""A changed vehicle model must not inherit an unconfirmed old model year."""
import unittest

from mechiq.mech_context import ConversationContext


def turn(position, text, facts, vehicle=None):
    return {
        "request_id": f"request-{position}", "position": position,
        "text": text, "vehicle": vehicle,
        "facts": [{"key": key, "value": value, "quote": value}
                  for key, value in facts.items()],
    }


class ContextIdentityTests(unittest.TestCase):
    def setUp(self):
        self.context = ConversationContext()
        self.garage = {"make": "Toyota", "model": "Corolla", "model_year": "2015"}
        self.context.apply(turn(1, "My car is a 2015 Toyota Corolla", {}, self.garage))

    def values(self):
        return {item["key"]: item["value"] for item in self.context.public_profile()}

    def test_model_correction_drops_stale_year_even_with_repeated_garage(self):
        self.context.apply(turn(2, "Actually it is a Civic", {"model": "Civic"}, self.garage))
        self.context.apply(turn(3, "What engine options are there?", {}, self.garage))
        self.assertEqual(self.values(), {"model": "Civic"})
        self.assertEqual(self.context.history_start, 2)
        self.assertNotIn("My car is a 2015 Toyota Corolla", self.context.public_notes())

    def test_model_correction_preserves_explicitly_reported_year(self):
        self.context.apply(turn(2, "Actually it is a 2020 Honda Civic",
                                {"make": "Honda", "model": "Civic", "model_year": "2020"}))
        self.assertEqual(self.values(), {"make": "Honda", "model": "Civic", "model_year": "2020"})

    def test_year_only_correction_preserves_make_and_model(self):
        self.context.apply(turn(2, "Actually it is 2018", {"model_year": "2018"}))
        self.assertEqual(self.values(), {"make": "Toyota", "model": "Corolla", "model_year": "2018"})

    def test_cancelled_model_correction_does_not_restore_discarded_year(self):
        self.context.apply(turn(2, "Actually it is a Civic", {"model": "Civic"}))
        self.assertTrue(self.context.forget("request-2"))
        self.assertNotIn("model_year", self.values())
