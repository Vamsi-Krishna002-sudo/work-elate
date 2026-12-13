import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from chief.__main__ import answer
from chief.agreement import resolve_agreement
from chief.approval import resolve_approval
from chief.ingest import build_database
from chief.pricing import resolve_price
from chief.snapshot import open_store, snapshot


class ApprovalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = Path(folder.name) / "pilot.db"
        build_database(Path(__file__).resolve().parents[1] / "data/1000/renewal", cls.path)
        with open_store(cls.path) as db:
            cls.view = snapshot(db, "x6f6af0e1c895")
        cls.agreement = resolve_agreement(cls.view)
        cls.price = resolve_price(cls.view, cls.agreement)

    def test_pune_revision_requires_fresh_votes(self):
        with open_store(self.path) as db:
            opening = answer(db, "x29e267e6f08b")["approval"]
            revised = answer(db, "x95059ed16e61")["approval"]
            final = answer(db, "x6f6af0e1c895")["approval"]
        self.assertEqual(opening, {
            "policy": "xd08f8b22adbc", "vp": "x89062471f7b3", "finance": "x31a1fa36f089",
            "over_limit": True, "cleared": False, "instruction": "xec21a9c1ba3a", "paused": False,
        })
        self.assertIsNone(revised["vp"])
        self.assertIsNone(revised["finance"])
        self.assertFalse(revised["cleared"])
        self.assertTrue(final["cleared"])
        self.assertEqual(final["vp"], "xeec63472343e")
        self.assertEqual(final["finance"], "xdbe476a463e2")

    def test_exact_limits_and_exception(self):
        # 6% of the current INR 5,280,000 is 316,800. One extra rupee still rounds to 600 bps.
        limit = dict(self.price, increase=316_800, annual=5_596_800, bps=600, year_one=5_800_000)
        self.assertTrue(resolve_approval(self.view, self.agreement, limit)["cleared"])
        for price in (dict(limit, increase=316_801, annual=5_596_801),
                      dict(limit, year_one=5_800_001)):
            result = resolve_approval(self.view, self.agreement, price)
            self.assertTrue(result["over_limit"])
            self.assertFalse(result["cleared"])
            exception = {"id": "exception", "at": self.view.question["at"],
                         "quote": price["quote"], "by": "x39d0d89b2229", "decision": "exception"}
            view = replace(self.view, signoffs=(exception, *self.view.signoffs))
            self.assertTrue(resolve_approval(view, self.agreement, price)["cleared"])

    def test_finance_withdrawal_supersedes_clearance(self):
        withdrawal = {"id": "withdrawal", "at": self.view.question["at"],
                      "quote": self.price["quote"], "by": "xfc80735f88ac", "decision": "withdrawn"}
        view = replace(self.view, signoffs=(withdrawal, *self.view.signoffs))
        result = resolve_approval(view, self.agreement, self.price)
        self.assertEqual(result["finance"], "withdrawal")
        self.assertFalse(result["cleared"])

    def test_contact_pause_is_independent_of_votes(self):
        pause = {"id": "pause", "writer": "x39d0d89b2229", "at": self.view.question["at"] - 1,
                 "text": "Pause supplier contact until review."}
        resume = dict(pause, id="resume", at=pause["at"] + 1, text="Resume supplier contact.")
        other = dict(resume, id="other", writer="xcc1235e0f83d")
        view = replace(self.view, chat=(other, pause))
        result = resolve_approval(view, self.agreement, self.price)
        self.assertTrue(result["paused"])
        self.assertTrue(result["cleared"])
        self.assertEqual(result["instruction"], "pause")
        view = replace(view, chat=(resume, pause), signoffs=())
        result = resolve_approval(view, self.agreement, self.price)
        self.assertFalse(result["paused"])
        self.assertFalse(result["cleared"])
