import unittest

from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation
from mechiq.evidence_collection import EvidenceCollection, MAX_OBSERVATIONS


def observation(identifier, value=True, validity=EvidenceValidity.OBSERVED):
    return Observation(identifier, "symptom.present", EvidenceSource.USER_REPORT,
                       validity, value)


class CollectionTests(unittest.TestCase):
    def test_preserves_order_conflicts_and_unknowns(self):
        a = observation("a", False)
        b = observation("b", True)
        c = observation("c", None, EvidenceValidity.UNKNOWN)
        collection = EvidenceCollection((a, b, c))
        self.assertEqual(collection.by_key("symptom.present"), (a, b, c))
        self.assertEqual(collection.by_key("symptom.present", observed_only=True), (a, b))
        self.assertIs(collection.by_id("b"), b)
        self.assertIsNone(collection.by_id("missing"))
        self.assertEqual(collection.by_key("missing"), ())

    def test_immutable_append_and_duplicate_rejection(self):
        a = observation("a")
        original = EvidenceCollection()
        updated = original.append(a)
        self.assertEqual(original.observations, ())
        self.assertEqual(updated.observations, (a,))
        with self.assertRaises(ValueError):
            updated.append(observation("a", False))
        with self.assertRaises(TypeError):
            updated.append("invalid")

    def test_capacity_and_container_validation(self):
        entries = tuple(observation(str(i)) for i in range(MAX_OBSERVATIONS))
        collection = EvidenceCollection(entries)
        with self.assertRaises(ValueError):
            collection.append(observation("overflow"))
        with self.assertRaises(TypeError):
            EvidenceCollection(list(entries))
        with self.assertRaises(TypeError):
            collection.by_key("symptom.present", observed_only=1)
