"""Synthetic boundary cases for hazard receipt provenance."""
from datetime import datetime, timedelta, timezone
import unittest

from mechiq.case_safety import HazardReport, SafetyLedger, SafetyReportChannel
from mechiq.safety import SafetyFlag


class HazardReceiptBoundsTests(unittest.TestCase):
    def test_direct_report_rejects_unrepresentable_utc(self):
        for stamp in (
            datetime.min.replace(tzinfo=timezone(timedelta(hours=1))),
            datetime.max.replace(tzinfo=timezone(timedelta(hours=-1))),
        ):
            with self.subTest(stamp=stamp), self.assertRaisesRegex(ValueError, "UTC"):
                HazardReport("synthetic", SafetyFlag.BRAKING_LOSS, stamp,
                             SafetyReportChannel.EXPLICIT)

    def test_invalid_receipt_never_changes_ledger_even_on_retry(self):
        channel = SafetyReportChannel.EXPLICIT
        ledger = SafetyLedger("synthetic").record(
            (SafetyFlag.BRAKING_LOSS,), received_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            channel=channel)
        before = ledger.public()
        for stamp in (
            datetime.min.replace(tzinfo=timezone(timedelta(hours=1))),
            datetime.max.replace(tzinfo=timezone(timedelta(hours=-1))),
        ):
            for flags in ((), ledger.flags, (SafetyFlag.FIRE_OR_SMOKE,)):
                with self.subTest(stamp=stamp, flags=flags), self.assertRaisesRegex(ValueError, "UTC"):
                    ledger.record(flags, received_at=stamp, channel=channel)
                self.assertEqual(ledger.public(), before)

    def test_exact_utc_boundaries_preserve_receipt_not_observation_time(self):
        for stamp, expected in (
            (datetime.min.replace(hour=1, tzinfo=timezone(timedelta(hours=1))),
             datetime.min.replace(tzinfo=timezone.utc)),
            (datetime.max.replace(hour=22, tzinfo=timezone(timedelta(hours=-1))),
             datetime.max.replace(tzinfo=timezone.utc)),
        ):
            with self.subTest(stamp=stamp):
                ledger = SafetyLedger("synthetic").record(
                    (SafetyFlag.BRAKING_LOSS,), received_at=stamp,
                    channel=SafetyReportChannel.RECOVERY)
                report = ledger.reports[0]
                self.assertEqual(report.received_at, expected)
                self.assertEqual(report.public()["received_at"], expected.isoformat())
                self.assertIsNone(report.public()["observed_at"])
                self.assertTrue(ledger.urgent)
