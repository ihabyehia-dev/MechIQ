import unittest
from datetime import datetime, timezone, timedelta
from mechiq.dtc_batch import parse_dtc_batch, MAX_CODES_PER_BATCH
from mechiq.dtc_evidence import scan_codes_as_evidence
from mechiq.evidence import EvidenceSource, EvidenceValidity


class ScanEvidenceTests(unittest.TestCase):
    def test_preserves_duplicates_and_provenance(self):
        timestamp = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2)))
        evidence = scan_codes_as_evidence(parse_dtc_batch(["p0123", "P0123", "U0100"]),
                                          scan_id="scan-1", observed_at=timestamp)
        records = evidence.observations
        self.assertEqual(tuple(o.value for o in records), ("P0123", "P0123", "U0100"))
        self.assertEqual(tuple(o.observation_id for o in records),
                         ("scan-1:0", "scan-1:1", "scan-1:2"))
        for record in records:
            self.assertIs(record.source, EvidenceSource.SCAN_IMPORT)
            self.assertIs(record.validity, EvidenceValidity.OBSERVED)
            self.assertEqual(record.observed_at, datetime(2026, 1, 1, 10, tzinfo=timezone.utc))

    def test_empty_is_not_negative_evidence(self):
        empty = parse_dtc_batch([])
        self.assertEqual(scan_codes_as_evidence(empty, scan_id="empty").observations, ())
        with self.assertRaises(ValueError):
            scan_codes_as_evidence(empty, scan_id="")
        with self.assertRaises(ValueError):
            scan_codes_as_evidence(empty, scan_id="a", observed_at=datetime(2026, 1, 1))

    def test_capacity_and_id_boundaries(self):
        batch = parse_dtc_batch(["P0123"] * MAX_CODES_PER_BATCH)
        records = scan_codes_as_evidence(batch, scan_id="a" * 76).observations
        self.assertEqual(len(records), MAX_CODES_PER_BATCH)
        self.assertEqual(len(records[-1].observation_id), 80)
        with self.assertRaises(ValueError):
            scan_codes_as_evidence(batch, scan_id="a" * 77)

    def test_scan_timestamp_rejects_unrepresentable_utc_even_when_empty(self):
        timestamps = (
            datetime.min.replace(tzinfo=timezone(timedelta(hours=1))),
            datetime.max.replace(tzinfo=timezone(timedelta(hours=-1))),
        )
        for codes in ([], ["P0123"]):
            for timestamp in timestamps:
                with self.subTest(codes=codes, timestamp=timestamp):
                    with self.assertRaisesRegex(ValueError, "representable UTC range") as caught:
                        scan_codes_as_evidence(parse_dtc_batch(codes), scan_id="scan",
                                               observed_at=timestamp)
                    self.assertIsInstance(caught.exception.__cause__, OverflowError)

    def test_scan_timestamp_accepts_exact_utc_boundaries(self):
        cases = (
            (datetime.min.replace(hour=1, tzinfo=timezone(timedelta(hours=1))),
             datetime.min.replace(tzinfo=timezone.utc)),
            (datetime.max.replace(hour=22, tzinfo=timezone(timedelta(hours=-1))),
             datetime.max.replace(tzinfo=timezone.utc)),
        )
        for timestamp, expected in cases:
            with self.subTest(timestamp=timestamp):
                self.assertEqual(scan_codes_as_evidence(parse_dtc_batch([]), scan_id="scan",
                                                       observed_at=timestamp).observations, ())
                records = scan_codes_as_evidence(parse_dtc_batch(["P0123"]), scan_id="scan",
                                                 observed_at=timestamp).observations
                self.assertEqual(records[0].observed_at, expected)
                self.assertIs(records[0].observed_at.tzinfo, timezone.utc)
