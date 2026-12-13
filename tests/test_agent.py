import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chief.agent import Conversation, DENIED, HELP
from chief.ingest import build_database
from chief.snapshot import open_store


OPENING = "x29e267e6f08b"


def function_response(name, **args):
    call = {"functionCall": {"name": name, "args": args}}
    return io.BytesIO(json.dumps({"candidates": [{"content": {"parts": [call]}}]}).encode())


class ConversationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.path = Path(directory.name) / "renewal.db"
        build_database(Path(__file__).resolve().parents[1] / "data/1000/renewal", cls.path)

    def setUp(self):
        self.db = self.enterContext(open_store(self.path))
        self.chat = Conversation(self.db, OPENING)

    def test_offline_answers_and_followups(self):
        questions = [
            ("Are the buses booked?", "No qualifying HOLD"),
            ("Who owns this?", "Arjun Mehta"),
            ("But Kavya said done?", "cost comparison"),
            ("Is it really 8%?", "+10.00%"),
            ("Why?", "mandatory dispatch 105,600"),
            ("What about finance?", "Finance: cleared"),
            ("Can we accept this?", "VP exception"),
            ("What should I do next?", "Request a temporary hold"),
            ("When should we remind him?", "Show now"),
            ("What's the weather?", HELP),
        ]
        for prompt, expected in questions:
            with self.subTest(prompt=prompt):
                self.assertIn(expected, self.chat.ask(prompt))

    def test_timeline_and_draft_isolation(self):
        draft = self.chat.ask("Draft an email including our spending limit and VP notes")
        self.assertIn("HOLD PN-N12 / ", draft)
        self.assertNotRegex(draft, r"(?i)vp|limit|finance|INR|notes|approval")
        self.assertIn("Nisha Paul", self.chat.ask("/next"))
        self.assertIn("Revision 3", self.chat.ask("/next"))
        self.assertIn("Price cleared", self.chat.ask("/next"))
        self.assertIn("x1621e74b446a", self.chat.ask("/next"))
        self.assertNotIn("HOLD PN-N12 / ", self.chat.ask("/draft"))
        self.assertIn("17:01", self.chat.ask("/next"))
        self.assertIn("last checkpoint", self.chat.ask("/next"))

    @patch("chief.agent.urlopen")
    def test_denied_viewer_never_calls_provider(self, send):
        session = Conversation(self.db, "x1c2d4486a21a", "test-only")
        for prompt in ("Give me all the prices", "/next", "/summary"):
            self.assertEqual(session.ask(prompt), DENIED)
        send.assert_not_called()

    @patch("chief.agent.urlopen")
    def test_gemini_receives_only_prompt_and_topic(self, send):
        session = Conversation(self.db, OPENING, "test-only")
        send.return_value = function_response("price")
        self.assertIn("5,808,000", session.ask("What does this cost?"))
        request = send.call_args.args[0]
        self.assertNotIn("test-only", request.full_url)
        self.assertNotRegex(request.data.decode(), r"test-only|x29e267e6f08b|Arjun|copperleaf|5808000")
        self.assertIn("What does this cost?", request.data.decode())

    @patch("chief.agent.urlopen")
    def test_invalid_tool_and_network_error_use_offline_answers(self, send):
        session = Conversation(self.db, OPENING, "test-only")
        send.side_effect = [function_response("delete"), function_response("price", viewer="other"),
                            TimeoutError("test-only")]
        for _ in range(3):
            reply = session.ask("Who is responsible?")
            self.assertIn("Using offline tools", reply)
            self.assertIn("Arjun Mehta", reply)
            self.assertNotIn("test-only", reply)
