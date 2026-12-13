import tempfile
import unittest
from pathlib import Path

from chief.web import ChatServer, ROOT, build_database


class BrowserChatTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "pilot.db"
        build_database(ROOT / "data/1000/renewal", path)
        self.server = ChatServer(path, 0)
        self.addCleanup(self.server.server_close)

    def test_tabs_have_independent_timelines(self):
        _, first = self.server.ask("", "Are the buses booked?")
        self.assertIn("Arjun", first["answer"])
        _, later = self.server.ask(first["session"], "/next")
        self.assertIn("Nisha", later["answer"])
        _, other = self.server.ask("", "Who owns it?")
        self.assertEqual(first["at"], other["at"])
        self.assertNotEqual(first["session"], other["session"])
        _, followup = self.server.ask(first["session"], "Who owns it?")
        self.assertIn("Nisha", followup["answer"])

    def test_expired_chat_does_not_silently_restart(self):
        status, _ = self.server.ask("expired", "/next")
        self.assertEqual(status, 409)
