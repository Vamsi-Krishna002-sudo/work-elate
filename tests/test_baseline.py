import io
import json
import unittest
from pathlib import Path

from chief.baseline import Baseline
from chief.batch import run
from chief.ingest import records


PILOT = Path(__file__).resolve().parents[1] / "data" / "1000" / "renewal"


class BaselineTests(unittest.TestCase):
    def test_batch_matches_sqlite(self):
        baseline = io.StringIO()
        entry = io.StringIO()
        run(PILOT, baseline, "baseline")
        run(PILOT, entry)
        self.assertEqual(baseline.getvalue(), entry.getvalue())
        self.assertEqual(len(list(map(json.loads, baseline.getvalue().splitlines()))), 121)

    def test_new_delivery_and_duplicate(self):
        store = Baseline(PILOT)
        draft = next(r for _, r in records(PILOT, "mail") if r["id"] == "x1a9f7e83fac9")
        receipt = dict(draft, id="test-receipt", delivery="delivered", at="2026-12-14T10:00Z")
        self.assertTrue(store.add_mail(receipt))
        self.assertFalse(store.add_mail(receipt))
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            store.add_mail(dict(receipt, files=[]))
        self.assertEqual(store.answer("x29e267e6f08b")["followup"]["receipt"], receipt["id"])
        self.assertIsNone(store.answer("x1c2d4486a21a")["followup"])
