import unittest
from datetime import datetime, timezone, timedelta
from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation
from mechiq.evidence_collection import EvidenceCollection
from mechiq.evidence_conflicts import find_disagreements

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def item(identifier, value, *, unit=None, when=NOW, validity=EvidenceValidity.OBSERVED):
    return Observation(identifier, "sensor.value", EvidenceSource.SCAN_IMPORT,
                       validity, value, unit, when)


class DisagreementTests(unittest.TestCase):
    def test_exact_disagreement_preserves_all_identifiers(self):
        evidence = EvidenceCollection((item("a", 10, unit="rpm"),
                                       item("b", 10.0, unit="rpm"),
                                       item("c", 11, unit="rpm")))
        result = find_disagreements(evidence, scalar_keys=frozenset({"sensor.value"}))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].observation_ids, ("a", "b", "c"))

    def test_excludes_noncomparable_reports(self):
        evidence = EvidenceCollection((
            item("a", 0, unit="rpm"), item("b", 0.0, unit="rpm"),
            item("c", 1, unit="V"), item("d", 2, unit="rpm", when=None),
            item("e", 3, unit="rpm", when=NOW + timedelta(seconds=1)),
            item("f", None, unit="rpm", validity=EvidenceValidity.UNKNOWN),
            item("g", False), item("h", 1),
        ))
        self.assertEqual(find_disagreements(evidence, scalar_keys=frozenset({"sensor.value"})), ())

    def test_boolean_and_text_are_distinct_categories(self):
        result = find_disagreements(EvidenceCollection((
            item("a", True), item("b", False),
            item("c", "yes"), item("d", "no"),
        )), scalar_keys=frozenset({"sensor.value"}))
        self.assertEqual(tuple(group.observation_ids for group in result),
                         (("a", "b"), ("c", "d")))

    def test_multivalued_keys_are_not_implicitly_compared(self):
        records = EvidenceCollection((item("a", "P0123"), item("b", "U0100")))
        self.assertEqual(find_disagreements(records, scalar_keys=frozenset()), ())
        with self.assertRaises(TypeError):
            find_disagreements(records, scalar_keys={"sensor.value"})
