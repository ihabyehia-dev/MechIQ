"""Essential evidence record invariants."""
from datetime import datetime, timedelta, timezone
import unittest

from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation


class ObservationTests(unittest.TestCase):
    def make_observation(self, **overrides):
        values = dict(observation_id="scan:1", key="engine.rpm",
                      source=EvidenceSource.SCAN_IMPORT,
                      validity=EvidenceValidity.OBSERVED, value=800, unit="rpm")
        values.update(overrides)
        return Observation(**values)

    def test_reported_measurement_preserves_provenance(self):
        time = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2)))
        observation = self.make_observation(observed_at=time)
        self.assertEqual(observation.observation_id, "scan:1")
        self.assertEqual(observation.value, 800)
        self.assertEqual(observation.unit, "rpm")
        self.assertIs(observation.source, EvidenceSource.SCAN_IMPORT)
        self.assertEqual(observation.observed_at.isoformat(), "2026-01-01T10:00:00+00:00")
        self.assertIs(observation.observed_at.tzinfo, timezone.utc)

    def test_unknown_and_invalid_are_not_usable_values(self):
        unknown = self.make_observation(validity=EvidenceValidity.UNKNOWN, value=None)
        self.assertIsNone(unknown.value)
        with self.assertRaises(ValueError):
            self.make_observation(validity=EvidenceValidity.UNKNOWN)
        invalid = self.make_observation(validity=EvidenceValidity.INVALID, value=None,
                                        reason="Scan could not be decoded")
        self.assertIsNone(invalid.value)
        with self.assertRaises(ValueError):
            self.make_observation(validity=EvidenceValidity.INVALID, value=None)

    def test_bad_measurements_rejected(self):
        for value in (float("nan"), float("inf"), -float("inf"), True, "800"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.make_observation(value=value)
        with self.assertRaises(TypeError):
            self.make_observation(value=[800])
        with self.assertRaises(ValueError):
            self.make_observation(observed_at=datetime(2026, 1, 1))

    def test_invalid_identifiers_and_sources_rejected(self):
        with self.assertRaises(ValueError):
            self.make_observation(observation_id=" ")
        with self.assertRaises(ValueError):
            self.make_observation(key="Engine RPM")
        with self.assertRaises(TypeError):
            self.make_observation(source="scan_import")
