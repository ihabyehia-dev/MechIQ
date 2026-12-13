import json
import unittest
from datetime import datetime, timezone, timedelta
from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation
from mechiq.evidence_codec import decode_observation, encode_observation


class CodecTests(unittest.TestCase):
    def test_round_trip_preserves_types_and_validity(self):
        for value, validity, reason in (
            (False, EvidenceValidity.OBSERVED, None),
            (0, EvidenceValidity.OBSERVED, None),
            (0.0, EvidenceValidity.OBSERVED, None),
            ("P0123", EvidenceValidity.OBSERVED, None),
            (None, EvidenceValidity.UNKNOWN, None),
            (None, EvidenceValidity.INVALID, "Unreadable"),
        ):
            with self.subTest(value=value, validity=validity):
                record = Observation("scan:1", "test.value", EvidenceSource.SCAN_IMPORT,
                                     validity, value, reason=reason,
                                     observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
                decoded = decode_observation(json.loads(json.dumps(encode_observation(record))))
                self.assertEqual(decoded, record)
                self.assertIs(type(decoded.value), type(value))

    def test_normalizes_timestamp_and_preserves_units(self):
        obj = dict(observation_id="a", key="engine.speed", source="scan_import",
                   validity="observed", value=1000, unit="rpm",
                   observed_at="2026-01-01T12:00:00.123456+02:00")
        record = decode_observation(obj)
        self.assertEqual(record.observed_at,
                         datetime(2026, 1, 1, 10, 0, 0, 123456, tzinfo=timezone.utc))
        self.assertEqual(record.unit, "rpm")

    def test_strict_fields_and_invalid_time(self):
        base = dict(observation_id="a", key="test.value", source="user_report",
                    validity="unknown")
        for extra in ({"unexpected": 1}, {"value": False}, {"source": "guess"},
                      {"observed_at": "2026-01-01T12:00:00"},
                      {"observed_at": "2026-02-30T12:00:00Z"},
                      {"observed_at": "2026-01-01T12:00:00+00:60"},
                      {"observed_at": "2026-01-01T12:00:00+24:00"}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                decode_observation(base | extra)
        with self.assertRaises(ValueError):
            decode_observation({"key": "test.value"})
        with self.assertRaises(TypeError):
            decode_observation(base | {"observed_at": 123})
