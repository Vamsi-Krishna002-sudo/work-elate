import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from chief.__main__ import answer, evaluate
from chief.decision import next_action
from chief.explain import explain
from chief.ingest import build_database
from chief.snapshot import open_store, snapshot


class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = Path(folder.name) / "pilot.db"
        build_database(Path(__file__).resolve().parents[1] / "data/1000/renewal", cls.path)

    def test_action_priority(self):
        approval = {"paused": True, "cleared": True}
        self.assertEqual(next_action(approval, {"receipt": "ok", "state": "late"}), "closed")
        self.assertEqual(next_action(approval, {"receipt": None, "state": "expired"}), "escalate")
        waiting = {"receipt": None, "state": "overdue"}
        self.assertEqual(next_action(approval, waiting), "pause_contact")
        approval["paused"] = False
        self.assertEqual(next_action(approval, waiting), "review_price")
        approval["cleared"] = False
        self.assertEqual(next_action(approval, waiting), "request_hold")

    def test_pune_timeline_and_repeat(self):
        steps = [
            ("x29e267e6f08b", "request_hold", "keep"),
            ("x954aca84c401", "request_hold", "replace"),
            ("x95059ed16e61", "request_hold", "replace"),
            ("x6f6af0e1c895", "review_price", "replace"),
            ("x708fb3f590a1", "closed", "cancel"),
            ("xf9f40e08dd4f", "closed", "cancel"),
        ]
        with open_store(self.path) as db:
            for question, action, reminder in steps:
                result = answer(db, question)
                self.assertEqual(result, answer(db, question))
                self.assertEqual(result["next"], {
                    "action": action, "reminder": reminder, "ledger": "x414554e45b39",
                    "ring": None if action == "closed" else "2026-12-14T15:15+05:30",
                })

    def test_ledger_changes(self):
        with open_store(self.path) as db:
            view = snapshot(db, "x29e267e6f08b")
            finished = snapshot(db, "xf9f40e08dd4f")
        live = view.reminders[-1]
        changed = dict(live, due=live["due"] + 60_000_000)
        closed = dict(live, id="closed-row", status="closed", at=live["at"] + 1)
        self.assertEqual(evaluate(replace(view, reminders=(changed,)))["next"]["reminder"], "replace")
        self.assertEqual(evaluate(replace(view, reminders=()))["next"]["reminder"], "create")
        for original, expected in [(view, "create"), (finished, "none")]:
            plan = evaluate(replace(original, reminders=(live, closed)))["next"]
            self.assertEqual(plan["ledger"], "closed-row")
            self.assertEqual(plan["reminder"], expected)

    def test_review_and_supplier_privacy(self):
        with open_store(self.path) as db:
            for row in db.execute("SELECT id FROM questions"):
                view = snapshot(db, row["id"])
                if view is None:
                    continue
                result = evaluate(view)
                text = explain(view, result)
                self.assertIn(result["price"]["letter"], text)
                self.assertIn(view.task["id"], text)
                _, marker, draft = text.partition("Supplier draft for review only")
                self.assertEqual(bool(marker), result["next"]["action"] == "request_hold")
                if marker:
                    self.assertIn(f"HOLD {result['agreement']['lot']} / ", draft)
                    self.assertIn(result["agreement"]["desk"], draft)
                    self.assertNotRegex(draft, r"(?i)finance|approval|limit|INR|policy|\bVP\b")
                if row["id"] == "x29e267e6f08b":
                    self.assertIn("Show now", text)
                    self.assertIn("x1a9f7e83fac9", text)
                    self.assertNotIn("x1621e74b446a", text)
