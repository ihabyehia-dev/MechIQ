"""Synthetic JSON contract tests, not live model evaluation."""
import unittest

from mechiq.model_json import decode_model_object


class ModelJSONTests(unittest.TestCase):
    def test_valid_object_preserves_nested_values(self):
        self.assertEqual(decode_model_object('{"values":[0,1.5,-2e3,true,null,"NaN"]}'),
                         {"values": [0, 1.5, -2000.0, True, None, "NaN"]})
        self.assertEqual(decode_model_object('{}'), {})

    def test_rejects_nonfinite_numbers_even_in_nested_fields(self):
        for number in ('NaN', 'Infinity', '-Infinity', '1e999', '-1e999'):
            with self.subTest(number=number), self.assertRaises(ValueError):
                decode_model_object('{"metadata":{"values":[' + number + ']}}')

    def test_rejects_duplicate_keys_at_every_depth(self):
        for payload in ('{"a":1,"a":2}', '{"a":{"b":1,"b":2}}'):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                decode_model_object(payload)

    def test_requires_one_object_and_text_input(self):
        for payload in ('[]', 'null', 'true', '42', '"text"', '{} {}', '{'):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                decode_model_object(payload)
        for payload in (b'{}', {}, None):
            with self.subTest(payload=payload), self.assertRaises(TypeError):
                decode_model_object(payload)
