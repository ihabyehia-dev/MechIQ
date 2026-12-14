"""Synthetic invariants for case-scoped, unresolved safety reports."""
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import unittest

from mechiq.case_safety import (
    HazardReport, SafetyLedger, SafetyReportChannel, reported_vehicle_context,
)
from mechiq.safety import SafetyFlag


RECEIVED = datetime(2026, 12, 14, 10, 30, tzinfo=timezone(timedelta(hours=2)))
VEHICLE = (("make", "Synthetic"), ("model", "Example"), ("model_year", "2015"))


class SafetyLedgerTests(unittest.TestCase):
    def record(self, ledger, flags, *, received_at=RECEIVED,
               channel=SafetyReportChannel.EXPLICIT, vehicle=VEHICLE):
        return ledger.record(flags, received_at=received_at, channel=channel,
                             vehicle_context=vehicle)

    def test_all_distinct_hazards_accumulate_with_receipt_provenance(self):
        ledger = SafetyLedger("case-a")
        self.assertFalse(ledger.urgent)
        for index, flag in enumerate(SafetyFlag):
            ledger = self.record(ledger, (flag,), received_at=RECEIVED + timedelta(seconds=index))
        self.assertTrue(ledger.urgent)
        self.assertEqual(ledger.flags, tuple(SafetyFlag))
        self.assertEqual(len({report.report_id for report in ledger.reports}), len(SafetyFlag))
        for index, record in enumerate(ledger.public()):
            self.assertEqual(record["case_id"], "case-a")
            self.assertEqual(record["source"], "user_report")
            self.assertEqual(record["channel"], "explicit_report")
            self.assertEqual(record["status"], "unresolved")
            self.assertEqual(record["validity"], "observed")
            self.assertIsNone(record["observed_at"])
            expected = (RECEIVED + timedelta(seconds=index)).astimezone(timezone.utc).isoformat()
            self.assertEqual(record["received_at"], expected)
            self.assertEqual(record["vehicle_context"], dict(VEHICLE))

    def test_duplicate_reports_keep_original_time_channel_vehicle_and_id(self):
        ledger = self.record(SafetyLedger("case-a"), (SafetyFlag.BRAKING_LOSS,))
        before = ledger.public()
        repeated = self.record(
            ledger, (SafetyFlag.BRAKING_LOSS, SafetyFlag.BRAKING_LOSS),
            received_at=RECEIVED + timedelta(days=1), channel=SafetyReportChannel.CHAT,
            vehicle=(("make", "A different reported vehicle"),),
        )
        self.assertIs(repeated, ledger)
        self.assertEqual(repeated.public(), before)
        expanded = self.record(ledger, (SafetyFlag.BRAKING_LOSS, SafetyFlag.FIRE_OR_SMOKE))
        self.assertIs(expanded.reports[0], ledger.reports[0])
        self.assertEqual(len(expanded.reports), 2)
        self.assertEqual(len(ledger.reports), 1)

    def test_same_flag_in_two_cases_has_distinct_identity_and_isolation(self):
        first = self.record(SafetyLedger("case-a"), (SafetyFlag.FIRE_OR_SMOKE,))
        second = self.record(SafetyLedger("case-b"), (SafetyFlag.FIRE_OR_SMOKE,),
                             vehicle=(("make", "Other synthetic vehicle"),))
        self.assertNotEqual(first.reports[0].report_id, second.reports[0].report_id)
        self.assertEqual(first.reports[0].vehicle_context, VEHICLE)
        self.assertNotEqual(first.reports[0].vehicle_context, second.reports[0].vehicle_context)
        with self.assertRaises(ValueError):
            SafetyLedger("case-b", first.reports)

    def test_reconstruction_preserves_case_vehicle_timestamp_and_report_identity(self):
        first = self.record(SafetyLedger("case-a"), tuple(SafetyFlag))
        restored = SafetyLedger(first.case_id, first.reports)
        self.assertEqual(restored.public(), first.public())
        self.assertEqual(restored.flags, first.flags)
        self.assertTrue(restored.urgent)

    def test_public_record_cannot_mutate_authoritative_ledger(self):
        ledger = self.record(SafetyLedger("case-a"), (SafetyFlag.STEERING_LOSS,))
        public = ledger.public()
        public[0]["vehicle_context"]["make"] = "Changed"
        public[0]["status"] = "resolved"
        public.clear()
        self.assertEqual(ledger.public()[0]["vehicle_context"], dict(VEHICLE))
        self.assertEqual(ledger.public()[0]["status"], "unresolved")
        with self.assertRaises(FrozenInstanceError):
            ledger.reports = ()
        with self.assertRaises(FrozenInstanceError):
            ledger.reports[0].received_at = RECEIVED + timedelta(days=1)

    def test_invalid_compound_input_cannot_append_partial_reports(self):
        ledger = SafetyLedger("case-a")
        with self.assertRaises(TypeError):
            self.record(ledger, (SafetyFlag.BRAKING_LOSS, "fire_or_smoke"))
        self.assertEqual(ledger.reports, ())
        for flags in ([SafetyFlag.BRAKING_LOSS], (SafetyFlag.BRAKING_LOSS,) * 6):
            with self.subTest(flags=flags), self.assertRaises((ValueError, TypeError)):
                self.record(ledger, flags)
        self.assertEqual(ledger.reports, ())

    def test_invalid_metadata_is_not_hidden_by_a_duplicate(self):
        ledger = self.record(SafetyLedger("case-a"), (SafetyFlag.BRAKING_LOSS,))
        for when in (datetime(2026, 12, 14), "2026-12-14T00:00:00Z", None):
            with self.subTest(when=when), self.assertRaises((ValueError, TypeError)):
                self.record(ledger, ledger.flags, received_at=when)
        with self.assertRaises(TypeError):
            self.record(ledger, ledger.flags, channel="model_confirmed")
        with self.assertRaises(ValueError):
            self.record(ledger, ledger.flags, vehicle=(("vin", "synthetic-forbidden-field"),))

    def test_ledger_rejects_ambiguous_duplicate_or_malformed_history(self):
        report = HazardReport("case-a", SafetyFlag.BRAKING_LOSS, RECEIVED,
                              SafetyReportChannel.EXPLICIT, VEHICLE)
        for reports in ([report], (report, report), ({"flag": "braking_loss"},)):
            with self.subTest(reports=reports), self.assertRaises((ValueError, TypeError)):
                SafetyLedger("case-a", reports)
        for case_id in ("", "../case", "a" * 65, None):
            with self.subTest(case_id=case_id), self.assertRaises(ValueError):
                SafetyLedger(case_id)

    def test_explicit_rereport_after_lost_history_has_recovery_provenance(self):
        ledger = self.record(SafetyLedger("new-case"), (SafetyFlag.BRAKING_LOSS,),
                             channel=SafetyReportChannel.RECOVERY, vehicle=())
        record = ledger.public()[0]
        self.assertEqual(record["channel"], "recovery_report")
        self.assertEqual(record["vehicle_context"], {})
        self.assertIsNone(record["observed_at"])


class ReportedVehicleContextTests(unittest.TestCase):
    def test_only_known_reported_vehicle_fields_are_captured(self):
        values = {"make": "Synthetic", "model": "Example", "model_year": "2015",
                  "market": "unknown", "engine": "", "description": "Starting concern",
                  "parked": "yes", "fire_or_smoke": "present", "vin": "ignored"}
        captured = reported_vehicle_context(values)
        self.assertEqual(captured, VEHICLE)
        values["make"] = "Changed"
        self.assertEqual(captured, VEHICLE)

    def test_unknown_context_remains_unknown_and_malformed_values_fail(self):
        self.assertEqual(reported_vehicle_context({}), ())
        self.assertEqual(reported_vehicle_context({"make": "unknown", "model": " "}), ())
        for mapping in ([], {"make": None}, {"model": 3}, {"make": "x" * 101},
                        {"model": "bad\nvalue"}):
            with self.subTest(mapping=mapping), self.assertRaises((ValueError, TypeError)):
                reported_vehicle_context(mapping)


if __name__ == "__main__":
    unittest.main()
