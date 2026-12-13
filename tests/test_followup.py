import unittest
from dataclasses import replace

from chief.agreement import Agreement
from chief.followup import resolve_followup
from chief.snapshot import Snapshot


class FollowupTests(unittest.TestCase):
    def setUp(self):
        self.agreement = Agreement("contract", (), "PN-12", "supplier@example.org",
                                   "desk@example.org", 500, 1000, 1000)
        self.view = Snapshot(
            question={"at": 510, "viewer": "lead"},
            task={"at": 100, "due": 300, "owner": "buyer"},
            staff=tuple({"id": name, "email": f"{name}@example.org"}
                        for name in ("buyer", "backup", "lead", "analyst")),
            handoffs=({"id": "proposal", "status": "proposed", "at": 200, "to": "backup"},
                      {"id": "accepted", "status": "accepted", "at": 400, "to": "backup"}),
            documents=(), mail=(), attachments=(), policies=(), signoffs=(), chat=(), reminders=(),
        )

    def delivery(self, at, sender="buyer", **changes):
        return {
            "at": at, "id": f"mail-{at}", "sender": f"{sender}@example.org",
            "delivery": "delivered", "to": self.agreement.desk,
            "body": "HOLD PN-12 / Night shift", **changes,
        }

    def evaluate(self, *mail):
        return resolve_followup(replace(self.view, mail=mail), self.agreement)

    def test_first_receipt_survives_later_transfer(self):
        result = self.evaluate(self.delivery(250, "backup"), self.delivery(300),
                               self.delivery(301), self.delivery(405, "backup"))
        self.assertEqual(result["receipt"], "mail-300")
        self.assertEqual(result["state"], "kept")
        self.assertEqual(result["owner"], "backup")
        self.assertEqual(result["handoff"], "accepted")

    def test_handoff_applies_at_acceptance(self):
        self.assertIsNone(self.evaluate(self.delivery(400))["receipt"])
        self.assertEqual(self.evaluate(self.delivery(400, "backup"))["state"], "late")
        self.assertEqual(self.evaluate(self.delivery(399))["state"], "late")

    def test_delivery_window_and_lead_authority(self):
        for at, expected in [(99, "expired"), (100, "kept"), (300, "kept"),
                             (301, "late"), (499, "late"), (500, "expired")]:
            with self.subTest(at=at):
                self.assertEqual(self.evaluate(self.delivery(at, "lead"))["state"], expected)

    def test_no_receipt_boundaries(self):
        for at, expected in [(300, "open"), (301, "overdue"), (499, "overdue"), (500, "expired")]:
            view = replace(self.view, question={"at": at, "viewer": "lead"},
                           handoffs=tuple(h for h in self.view.handoffs if h["at"] <= at))
            result = resolve_followup(view, self.agreement)
            self.assertEqual(result["state"], expected)
            self.assertEqual(result["owner"], "buyer" if at < 400 else "backup")

    def test_rejects_misleading_messages(self):
        result = self.evaluate(
            self.delivery(201, delivery="draft"),
            self.delivery(202, delivery="bounced"),
            self.delivery(203, to="other@example.org"),
            self.delivery(204, "analyst"),
            self.delivery(205, body="HOLD PN-12-B / Night shift"),
            self.delivery(206, body="Reply\n> HOLD PN-12 / Night shift"),
            self.delivery(207, body="HOLD PN-12 /missing space"),
        )
        self.assertIsNone(result["receipt"])
        self.assertEqual(result["state"], "expired")
