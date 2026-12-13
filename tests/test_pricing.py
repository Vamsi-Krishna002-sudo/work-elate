import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from chief.agreement import resolve_agreement
from chief.ingest import build_database
from chief.pricing import basis_points, resolve_price
from chief.snapshot import open_store, snapshot


class PricingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "pilot.db"
            build_database(Path(__file__).resolve().parents[1] / "data/1000/renewal", path)
            with open_store(path) as db:
                cls.opening = snapshot(db, "x29e267e6f08b")
                cls.revised = snapshot(db, "x95059ed16e61")
        cls.agreement = resolve_agreement(cls.opening)

    def test_pune_replacement_offer(self):
        self.assertEqual(resolve_price(self.opening, self.agreement), {
            "quote": "xd45d4a1e193d", "letter": "x644f190f879f", "annual": 5_808_000,
            "increase": 528_000, "bps": 1000, "year_one": 5_928_000,
        })
        self.assertEqual(resolve_price(self.revised, self.agreement), {
            "quote": "x35ec18e5b3f6", "letter": "x0ad7447ef945", "annual": 5_496_000,
            "increase": 216_000, "bps": 409, "year_one": 5_616_000,
        })

    def test_latest_qualifying_letter_and_mixed_units(self):
        quote = {
            "id": "replacement", "revision": 9, "lot": self.agreement.lot,
            "kind": "quotation", "parent": self.agreement.source, "status": "issued",
            "text": "Fleet | INR 4,00,000 | month\nDispatch | INR 48,000 | year\n"
                    "Mobilisation | INR 2,000 | once\nOptional GPS | INR 1,000 | month",
        }
        mail = {"sender": self.agreement.supplier, "delivery": "received"}
        letters = (
            dict(mail, id="repeat", at=2),
            dict(mail, id="first", at=1),
            dict(mail, id="internal", at=3, sender="analyst@internal.example"),
            dict(mail, id="draft", at=4, delivery="draft"),
            dict(mail, id="no-file", at=5),
        )
        links = tuple({"mail_id": row["id"], "document_id": quote["id"]}
                      for row in letters if row["id"] != "no-file")
        view = replace(self.opening, documents=(quote,), mail=letters, attachments=links)
        self.assertEqual(resolve_price(view, self.agreement), {
            "quote": "replacement", "letter": "repeat", "annual": 4_848_000,
            "increase": -432_000, "bps": -818, "year_one": 4_850_000,
        })
        with self.assertRaisesRegex(ValueError, "no eligible"):
            resolve_price(replace(view, mail=letters[2:]), self.agreement)

    def test_round_half_away_from_zero(self):
        for change, expected in [(0, 0), (1, 1), (-1, -1), (5, 3), (-5, -3)]:
            self.assertEqual(basis_points(change, 20_000), expected)
        self.assertEqual(basis_points(1, 20_001), 0)
