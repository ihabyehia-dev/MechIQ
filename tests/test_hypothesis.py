import unittest
from mechiq.evidence import EvidenceSource, EvidenceValidity, Observation
from mechiq.evidence_collection import EvidenceCollection
from mechiq.hypothesis import Hypothesis


class HypothesisTests(unittest.TestCase):
    def setUp(self):
        self.evidence = EvidenceCollection((
            Observation("a", "symptom.present", EvidenceSource.USER_REPORT,
                        EvidenceValidity.OBSERVED, True),
            Observation("b", "symptom.present", EvidenceSource.USER_REPORT,
                        EvidenceValidity.OBSERVED, False),
            Observation("c", "symptom.present", EvidenceSource.USER_REPORT,
                        EvidenceValidity.UNKNOWN),
        ))

    def test_support_and_contradiction_can_coexist(self):
        hypothesis = Hypothesis("Candidate explanation", "Inspection needed", ("a",), ("b",))
        self.assertIsNone(hypothesis.validate_against(self.evidence))

    def test_rejects_missing_or_unknown_references(self):
        for identifier in ("missing", "c"):
            with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                Hypothesis("Candidate", "Unknown", (identifier,)).validate_against(self.evidence)

    def test_rejects_inconsistent_or_unbounded_contracts(self):
        for kwargs in (
            {"supporting_ids": ()},
            {"supporting_ids": ("a", "a")},
            {"contradictory_ids": ("a",)},
            {"limitations": ""},
            {"description": "x" * 501},
        ):
            fields = dict(description="Candidate", limitations="Unknown", supporting_ids=("a",))
            fields.update(kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Hypothesis(**fields)

    def test_maximum_reference_groups_preserve_validation(self):
        evidence = EvidenceCollection(tuple(
            Observation(f"o{i}", "sensor.value", EvidenceSource.SCAN_IMPORT,
                        EvidenceValidity.OBSERVED, i)
            for i in range(1024)
        ))
        support = tuple(f"o{i}" for i in range(896, 1024))
        contradict = tuple(f"o{i}" for i in range(768, 896))
        hypothesis = Hypothesis("Candidate", "Unconfirmed", support, contradict)
        self.assertIsNone(hypothesis.validate_against(evidence))
        self.assertEqual(evidence.observations[0].observation_id, "o0")

    def test_bulk_validation_rejects_unusable_references_in_either_group(self):
        invalid = Observation("invalid", "sensor.value", EvidenceSource.SCAN_IMPORT,
                              EvidenceValidity.INVALID, reason="Unreadable")
        evidence = self.evidence.append(invalid)
        for identifier in ("missing", "c", "invalid"):
            for support, contradict in ((("a", identifier), ("b",)),
                                        (("a",), ("b", identifier))):
                with self.subTest(support=support, contradict=contradict):
                    with self.assertRaisesRegex(ValueError, "usable observation"):
                        Hypothesis("Candidate", "Unconfirmed", support,
                                   contradict).validate_against(evidence)

    def test_collection_subclass_lookup_contract_is_preserved(self):
        class RestrictedCollection(EvidenceCollection):
            def by_id(self, observation_id):
                if observation_id == "b":
                    return None
                return super().by_id(observation_id)

        evidence = RestrictedCollection(self.evidence.observations)
        with self.assertRaisesRegex(ValueError, "usable observation"):
            Hypothesis("Candidate", "Unconfirmed", ("a",), ("b",)).validate_against(evidence)
