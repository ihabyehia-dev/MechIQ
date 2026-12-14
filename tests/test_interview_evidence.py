import unittest

from mechiq.evidence import EvidenceSource, EvidenceValidity
from mechiq.evidence_collection import EvidenceCollection
from mechiq.interview_evidence import interview_evidence
from mechiq.interview_session import InterviewSession
from mechiq.safety import Presence, SafetyFlag


def starting_session():
    session = InterviewSession().answer("parked", "yes")
    for flag in SafetyFlag:
        session = session.answer(flag.value, "absent")
    for key, value in (
        ("make", "Example"), ("model", "Synthetic"), ("model_year", "2015"),
        ("market", "unknown"), ("powertrain", "gasoline"), ("engine", "unknown"),
        ("transmission", "automatic"), ("mileage", "140000 km"),
        ("description", "Synthetic starting report"), ("category", "starting"),
        ("cranking", "slow_crank"), ("start_sound", "rapid_clicking"),
    ):
        session = session.answer(key, value)
    return session


class InterviewEvidenceTests(unittest.TestCase):
    def test_unknown_is_distinct_from_explicit_absence(self):
        records = interview_evidence(starting_session(), snapshot_id="case-1")
        market = records.by_id("case-1:market")
        absence = records.by_id("case-1:fire_or_smoke")
        self.assertIs(market.validity, EvidenceValidity.UNKNOWN)
        self.assertIsNone(market.value)
        self.assertIs(absence.validity, EvidenceValidity.OBSERVED)
        self.assertEqual(absence.value, "absent")
        self.assertEqual(absence.key, "interview.safety.fire_or_smoke")
        self.assertIsNone(records.by_id("case-1:parked"))
        for record in records.observations:
            self.assertIs(record.source, EvidenceSource.USER_REPORT)
            self.assertIsNone(record.observed_at)
            self.assertIsNone(record.unit)

    def test_correction_does_not_reuse_stale_observations(self):
        original = starting_session()
        corrected = original.correct("cranking", "normal_crank")
        before = interview_evidence(original, snapshot_id="before")
        after = interview_evidence(corrected, snapshot_id="after")
        self.assertEqual(before.by_id("before:cranking").value, "slow_crank")
        self.assertEqual(after.by_id("after:cranking").value, "normal_crank")
        self.assertIsNotNone(before.by_id("before:start_sound"))
        self.assertIsNone(after.by_id("after:start_sound"))
        self.assertFalse({o.observation_id for o in before.observations}
                         & {o.observation_id for o in after.observations})

    def test_replay_and_resume(self):
        original = starting_session()
        self.assertEqual(interview_evidence(original, snapshot_id="stable"),
                         interview_evidence(InterviewSession(original.events), snapshot_id="stable"))
        resumed = interview_evidence(original.resume(), snapshot_id="resumed")
        self.assertIsNone(resumed.by_id("resumed:fire_or_smoke"))
        self.assertEqual(resumed.by_id("resumed:cranking").value, "slow_crank")
        urgent = original.report_safety(SafetyFlag.FIRE_OR_SMOKE, Presence.PRESENT)
        record = interview_evidence(urgent.resume(), snapshot_id="urgent").by_id("urgent:fire_or_smoke")
        self.assertEqual(record.value, "present")

    def test_empty_and_invalid_inputs(self):
        self.assertEqual(interview_evidence(InterviewSession(), snapshot_id="empty"),
                         EvidenceCollection())
        for identifier in ("", "a" * 33, "bad:id", "../case", "has space"):
            with self.subTest(identifier=identifier), self.assertRaises(ValueError):
                interview_evidence(InterviewSession(), snapshot_id=identifier)
        with self.assertRaises(TypeError):
            interview_evidence({}, snapshot_id="case")
        with self.assertRaises(TypeError):
            interview_evidence(InterviewSession(), snapshot_id=1)
