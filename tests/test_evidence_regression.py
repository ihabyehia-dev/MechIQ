"""Boundary tests for evidence records and their explicit validity semantics."""
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import unittest

from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation


class EvidenceBoundaryTests(unittest.TestCase):
    def observation(self, **overrides):
        fields = dict(
            observation_id="report:1", key="symptom.present",
            source=EvidenceSource.USER_REPORT, validity=EvidenceValidity.OBSERVED,
            value=False,
        )
        fields.update(overrides)
        return Observation(**fields)

    def test_scalar_values_preserve_type_and_false_is_not_unknown(self):
        for raw in (False, True, 0, -1, 0.0, -12.5, "reported"):
            with self.subTest(raw=raw):
                observed = self.observation(value=raw)
                self.assertIs(observed.validity, EvidenceValidity.OBSERVED)
                self.assertIs(type(observed.value), type(raw))
                self.assertEqual(observed.value, raw)
        unknown = self.observation(validity=EvidenceValidity.UNKNOWN, value=None)
        self.assertIsNone(unknown.value)
        self.assertIsNot(unknown.validity, self.observation().validity)

    def test_every_source_is_preserved_without_implied_verification(self):
        for source in EvidenceSource:
            with self.subTest(source=source):
                self.assertIs(self.observation(source=source).source, source)

    def test_identifier_and_key_boundaries(self):
        self.assertEqual(self.observation(observation_id="A" * 80).observation_id, "A" * 80)
        self.assertEqual(self.observation(key="a" * 80).key, "a" * 80)
        for field, inputs in (
            ("observation_id", ("A" * 81, "évidence", ".start", "x\n")),
            ("key", ("a" * 81, "Engine.rpm", "a/b", "a b", "a\u200b")),
        ):
            for invalid in inputs:
                with self.subTest(field=field, invalid=repr(invalid)), self.assertRaises(ValueError):
                    self.observation(**{field: invalid})

    def test_text_and_unit_boundaries(self):
        self.assertEqual(self.observation(value="x" * 1000).value, "x" * 1000)
        self.assertEqual(self.observation(value=1, unit="x" * 40).unit, "x" * 40)
        for kwargs in (
            {"value": "x" * 1001}, {"value": "   "}, {"value": "x\x00"},
            {"value": "\ud800"}, {"value": 1, "unit": "x" * 41},
            {"value": 1, "unit": "  "}, {"reason": "x" * 501},
        ):
            with self.subTest(kwargs=repr(kwargs)), self.assertRaises(ValueError):
                self.observation(**kwargs)

    def test_equivalent_aware_times_normalize_to_same_instant(self):
        utc = datetime(2026, 1, 1, 10, tzinfo=timezone.utc)
        local = utc.astimezone(timezone(timedelta(hours=-5, minutes=-30)))
        self.assertEqual(self.observation(observed_at=utc).observed_at,
                         self.observation(observed_at=local).observed_at)
        self.assertIsNone(self.observation().observed_at)

    def test_unknown_and_invalid_never_admit_scalar_values(self):
        for validity in (EvidenceValidity.UNKNOWN, EvidenceValidity.INVALID):
            for value in (False, 0, 0.0, "unknown"):
                with self.subTest(validity=validity, value=value), self.assertRaises(ValueError):
                    self.observation(validity=validity, value=value, reason="Unavailable")
        invalid = self.observation(validity=EvidenceValidity.INVALID, value=None,
                                   reason="Unreadable", unit="rpm")
        self.assertIsNone(invalid.value)
        self.assertEqual(invalid.reason, "Unreadable")
        self.assertEqual(invalid.unit, "rpm")

    def test_immutable_validated_record(self):
        record = self.observation()
        with self.assertRaises(FrozenInstanceError):
            record.value = True
        self.assertIs(record.value, False)

    def test_unrepresentable_utc_timestamp_is_validation_error(self):
        for timestamp in (
            datetime.min.replace(tzinfo=timezone(timedelta(hours=1))),
            datetime.max.replace(tzinfo=timezone(timedelta(hours=-1))),
        ):
            with self.subTest(timestamp=timestamp), self.assertRaisesRegex(ValueError, "UTC"):
                self.observation(observed_at=timestamp)
