import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from chief.agreement import resolve_agreement
from chief.ingest import build_database
from chief.snapshot import open_store, snapshot


class AgreementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as temp:
            db_path = Path(temp) / "pilot.db"
            build_database(Path(__file__).resolve().parents[1] / "data/1000/renewal", db_path)
            with open_store(db_path) as db:
                cls.pune = snapshot(db, "x29e267e6f08b")

    def test_pune_agreement(self):
        agreement = resolve_agreement(self.pune)
        self.assertEqual(agreement.supplier, "kavya.rao@copperleaf.example")
        self.assertEqual(agreement.result(), {
            "source": "xe0bab9171b00",
            "riders": ["xf193cf1f065f"],
            "lot": "PN-N12",
            "desk": "pune.nights@copperleaf.example",
            "cutoff": "2026-12-14T17:00+05:30",
            "original": 4_800_000,
            "current": 5_280_000,
        })

    def test_revised_terms_and_out_of_order_riders(self):
        source = self.pune.task["source"]
        contract = dict(next(doc for doc in self.pune.documents if doc["id"] == source))
        contract["text"] = (
            "Schedule X-2. Only offers from sales@vendor.example count.\n"
            "Write to new@vendor.example before 2026-12-14T11:00Z to hold.\n"
            "Fleet | INR 12,00,000 | year\nRefundable deposit | INR 90,000 | once"
        )
        rider = {
            "id": "replacement", "series": "B", "kind": "amendment", "status": "signed",
            "parent": source, "at": self.pune.question["at"],
            "text": "Standby vehicles | INR 80,000 | year\nOne-time fit-out | INR 10,000 | once",
        }
        credit = dict(rider, id="credit", series="C", text="Service credit | INR 2,000 | month")
        other = dict(rider, id="other", series="D", parent="another-contract")
        older = tuple(doc for doc in reversed(self.pune.documents) if doc["id"] != source)
        view = replace(self.pune, documents=(contract, rider, credit, other, *older))
        result = resolve_agreement(view)
        self.assertEqual(result.riders, ("credit", "replacement"))
        self.assertEqual(result.original, 1_200_000)
        self.assertEqual(result.current, 1_256_000)
        self.assertEqual(result.supplier, "sales@vendor.example")
        self.assertEqual(result.desk, "new@vendor.example")
        self.assertEqual(result.lot, "X-2")
        self.assertEqual(result.result()["cutoff"], "2026-12-14T16:30+05:30")

    def test_missing_signed_source(self):
        docs = tuple(d for d in self.pune.documents if d["id"] != self.pune.task["source"])
        with self.assertRaisesRegex(ValueError, "no eligible signed agreement"):
            resolve_agreement(replace(self.pune, documents=docs))
