"""Core atomic DTC batch intake tests."""
import unittest

from mechiq.dtc import DiagnosticCode
from mechiq.dtc_batch import DTCBatch, DTCBatchError, MAX_CODES_PER_BATCH, parse_dtc_batch


class DTCBatchTests(unittest.TestCase):
    def test_order_and_repetitions_are_preserved(self):
        raw = ["p0300", " U1001 ", "P0300"]
        batch = parse_dtc_batch(raw)
        self.assertEqual(tuple(str(code) for code in batch.codes), ("P0300", "U1001", "P0300"))
        raw.clear()
        self.assertEqual(len(batch.codes), 3)

    def test_empty_batch_is_an_empty_collection(self):
        self.assertEqual(parse_dtc_batch([]).codes, ())

    def test_bad_item_rejects_entire_batch(self):
        with self.assertRaises(DTCBatchError) as caught:
            parse_dtc_batch(["P0300", "bad", "U1001"])
        self.assertEqual(caught.exception.index, 1)
        with self.assertRaises(DTCBatchError) as caught:
            parse_dtc_batch(["P0300", None])
        self.assertEqual(caught.exception.index, 1)

    def test_size_limit_and_container_contract(self):
        self.assertEqual(len(parse_dtc_batch(["P0300"] * MAX_CODES_PER_BATCH).codes),
                         MAX_CODES_PER_BATCH)
        with self.assertRaises(DTCBatchError):
            parse_dtc_batch(["P0300"] * (MAX_CODES_PER_BATCH + 1))
        with self.assertRaises(TypeError):
            parse_dtc_batch("P0300")
        with self.assertRaises(TypeError):
            DTCBatch(["P0300"])
        with self.assertRaises(TypeError):
            DTCBatch(("P0300",))
        self.assertEqual(DTCBatch((DiagnosticCode("P0300"),)).codes,
                         parse_dtc_batch(["P0300"]).codes)

    def test_rejects_container_subclasses_that_hide_items(self):
        class HiddenList(list):
            def __len__(self):
                return 0

            def __iter__(self):
                return iter(())

        class HiddenTuple(tuple):
            def __len__(self):
                return 0

            def __iter__(self):
                return iter(())

        for raw in (HiddenList(["bad"]), HiddenTuple(("bad",))):
            with self.subTest(container=type(raw).__name__):
                with self.assertRaises(TypeError):
                    parse_dtc_batch(raw)
        with self.assertRaises(TypeError):
            DTCBatch(HiddenTuple(("bad",)))

    def test_rejects_subclass_with_mutable_iteration(self):
        class ChangingTuple(tuple):
            expose_invalid = False

            def __iter__(self):
                if self.expose_invalid:
                    return iter(("bad",))
                return super().__iter__()

        codes = ChangingTuple((DiagnosticCode("P0300"),))
        with self.assertRaises(TypeError):
            DTCBatch(codes)

    def test_parse_uses_stable_bounded_snapshot(self):
        from unittest.mock import patch
        from mechiq.dtc import parse_dtc

        raw = ["P0300", "U1001"]

        def parse_and_mutate(value):
            raw.clear()
            return parse_dtc(value)

        with patch("mechiq.dtc_batch.parse_dtc", side_effect=parse_and_mutate):
            batch = parse_dtc_batch(raw)
        self.assertEqual(tuple(str(code) for code in batch.codes), ("P0300", "U1001"))
