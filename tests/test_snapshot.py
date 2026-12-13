import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from chief.ingest import build_database
from chief.snapshot import denied_result, open_store, snapshot


DATA = Path(__file__).resolve().parents[1] / "data"
OPENING = "x29e267e6f08b"


def ids(rows):
    return {r["id"] for r in rows}


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.paths = {}
        for size in (1000, 10000):
            path = Path(folder.name) / f"{size}.db"
            build_database(DATA / str(size) / "renewal", path)
            cls.paths[size] = path

    def setUp(self):
        self.db = self.enterContext(open_store(self.paths[1000]))

    def writable_copy(self):
        db = self.enterContext(closing(sqlite3.connect(":memory:")))
        self.db.backup(db)
        db.row_factory = sqlite3.Row
        return db

    def test_scope_and_clock_for_every_question(self):
        for size, expected in [(1000, (95, 26)), (10000, (935, 266))]:
            with open_store(self.paths[size]) as db:
                granted = denied = 0
                questions = db.execute("SELECT * FROM questions").fetchall()
                for q in questions:
                    view = snapshot(db, q["id"])
                    if view is None:
                        denied += 1
                        continue
                    granted += 1
                    self.assertEqual(view.task["id"], q["task"])
                    for rows in (view.documents, view.mail, view.chat, view.policies,
                                 view.signoffs, view.handoffs, view.reminders):
                        for row in rows:
                            self.assertEqual(row["org"], q["org"])
                            self.assertEqual(row["room"], view.task["room"])
                            self.assertLessEqual(row["at"], q["at"])
                    for person in view.staff:
                        self.assertEqual(person["org"], q["org"])
                    for doc in view.documents:
                        self.assertLessEqual(doc["effective"], q["at"])
                    for row in view.handoffs + view.reminders:
                        self.assertEqual(row["task"], q["task"])
                    for row in view.chat:
                        self.assertEqual(row["link"], q["task"])
                self.assertEqual((granted, denied), expected)

    def test_pune_replay_in_reverse(self):
        late = snapshot(self.db, "x708fb3f590a1")
        early = snapshot(self.db, OPENING)
        for field, record in [("mail", "x1621e74b446a"), ("documents", "x35ec18e5b3f6"),
                              ("handoffs", "x130512d1091d"), ("signoffs", "xeec63472343e")]:
            self.assertIn(record, ids(getattr(late, field)))
            self.assertNotIn(record, ids(getattr(early, field)))
        self.assertNotIn("xe6e09bfb391c", ids(early.documents))
        self.assertEqual(early.summary()["at"], "2026-12-14T16:12+05:30")
        self.assertEqual(early, snapshot(self.db, OPENING))

    def test_denial_and_read_only_store(self):
        question = "x1c2d4486a21a"
        self.assertIsNone(snapshot(self.db, question))
        self.assertEqual(denied_result(question), {
            "q": question, "agreement": None, "price": None, "approval": None,
            "followup": None, "next": None,
        })
        with self.assertRaises(ValueError):
            snapshot(self.db, "missing")
        with self.assertRaises(sqlite3.OperationalError):
            self.db.execute("CREATE TABLE forbidden(id)")

    def test_access_boundaries_and_isolation(self):
        db = self.writable_copy()
        view = snapshot(db, OPENING)
        at = view.question["at"]
        viewer = view.question["viewer"]
        room = view.task["room"]
        db.execute("DELETE FROM access")
        db.executemany("INSERT INTO access VALUES (?,?,?,?,?,?)", [
            ("ZZ", room, "foreign", at, viewer, "grant"),
            ("TW", "other", "unrelated", at, viewer, "grant"),
            ("TW", room, "later", at+2, viewer, "grant"),
            ("TW", room, "revoked", at+1, viewer, "revoke"),
        ])
        self.assertIsNone(snapshot(db, OPENING))
        db.execute("INSERT INTO access VALUES ('TW',?,'now',?,?,'grant')", (room, at, viewer))
        self.assertIsNotNone(snapshot(db, OPENING))
        for time, allowed in [(at+1, False), (at+2, True)]:
            db.execute("UPDATE questions SET at=? WHERE id=?", (time, OPENING))
            self.assertEqual(snapshot(db, OPENING) is not None, allowed)

    def test_quote_withdrawal_removes_attachments_and_votes(self):
        db = self.writable_copy()
        quote = "x9a781b8153b1"
        end = db.execute("SELECT access_ends FROM documents WHERE id=?", (quote,)).fetchone()[0]
        question = db.execute("""
            SELECT q.id FROM questions q JOIN tasks t ON t.org=q.org AND t.id=q.task
            JOIN access a ON a.org=t.org AND a.room=t.room AND a.viewer=q.viewer
            WHERE t.source='x10e30dec6595' AND a.state='grant' LIMIT 1
        """).fetchone()[0]
        for time, visible in [(end-1, True), (end, False)]:
            db.execute("UPDATE questions SET at=? WHERE id=?", (time, question))
            view = snapshot(db, question)
            self.assertEqual(quote in ids(view.documents), visible)
            self.assertEqual(any(a["document_id"] == quote for a in view.attachments), visible)
            self.assertEqual(any(s["quote"] == quote for s in view.signoffs), visible)
            letter = next(m for m in view.mail if m["id"] == "xc51ecf90a18c")
            self.assertIsNone(letter["body"])
