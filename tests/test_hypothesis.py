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
