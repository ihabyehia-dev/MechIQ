"""Preserve exact integer evidence across JSON consumers."""
import json
import unittest

from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation
from mechiq.evidence_codec import decode_observation, encode_observation


class IntegerCodecTests(unittest.TestCase):
    def record(self, value):
        return Observation("scan:1", "sensor.value", EvidenceSource.SCAN_IMPORT,
                           EvidenceValidity.OBSERVED, value)

    def test_integer_boundaries_round_trip_exactly(self):
        limit = 2**53 - 1
        for value in (-limit, -1, 0, 1, limit):
            with self.subTest(value=value):
                record = self.record(value)
                decoded = decode_observation(json.loads(json.dumps(encode_observation(record))))
                self.assertEqual(decoded, record)
                self.assertIs(type(decoded.value), int)

    def test_encode_rejects_integers_outside_interoperable_range(self):
        for value in (2**53, -(2**53), 2**53 + 1, -(2**53 + 1), 10**5000):
            with self.assertRaisesRegex(ValueError, "integer"):
                encode_observation(self.record(value))

    def test_decode_rejects_integers_outside_interoperable_range(self):
        base = encode_observation(self.record(0))
        for value in (2**53, -(2**53), 2**53 + 1, -(2**53 + 1), 10**5000):
            with self.assertRaisesRegex(ValueError, "integer"):
                decode_observation(base | {"value": value})

    def test_boolean_and_float_semantics_unchanged(self):
        for value in (False, True, -0.0, 0.5, 1e100):
            with self.subTest(value=value):
                record = self.record(value)
                decoded = decode_observation(json.loads(json.dumps(encode_observation(record))))
                self.assertEqual(decoded, record)
                self.assertIs(type(decoded.value), type(value))
