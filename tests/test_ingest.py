import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from shutil import copyfile

from chief.ingest import TABLES, build_database, utc_micros


DATA = Path(__file__).resolve().parents[1] / "data"


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.target = self.root / "snapshot.db"
        self.pilot = DATA / "1000" / "renewal"

    def test_source_counts_and_rebuilds(self):
        for size, missing in [(1000, 20), (10000, 200)]:
            with self.subTest(size=size):
                folder = DATA / str(size) / "renewal"
                target = self.root / f"{size}.db"
                counts = build_database(folder, target)
                self.assertEqual(build_database(folder, target), counts)
                for table in TABLES:
                    with (folder / f"{table}.jsonl").open(encoding="utf8") as stream:
                        self.assertEqual(counts[table], sum(1 for line in stream if line.strip()))
                self.assertEqual(counts["unresolved_files"], missing)
                with closing(sqlite3.connect(target)) as db:
                    self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
                    self.assertIsNone(db.execute(
                        "SELECT name FROM sqlite_master WHERE name='checks'"
                    ).fetchone())

    def test_pune_relationships(self):
        build_database(self.pilot, self.target)
        with closing(sqlite3.connect(self.target)) as db:
            result = db.execute("""
                SELECT t.id, d.id, offer.id, t.due
                FROM questions q
                JOIN tasks t ON t.org=q.org AND t.id=q.task
                JOIN documents d ON d.org=t.org AND d.room=t.room AND d.id=t.source
                JOIN documents offer ON offer.org=d.org AND offer.room=d.room AND offer.parent=d.id
                JOIN mail_attachments a ON a.org=offer.org AND a.room=offer.room
                    AND a.document_id=offer.id
                WHERE q.id='x29e267e6f08b' AND a.mail_id='x644f190f879f'
            """).fetchall()
            self.assertEqual(result, [("x79d7179279ab", "xe0bab9171b00", "xd45d4a1e193d",
                                       utc_micros("2026-12-14T15:30+05:30"))])

    def test_replayed_mail_and_conflicting_import(self):
        for name in TABLES:
            filename = f"{name}.jsonl"
            copyfile(self.pilot / filename, self.root / filename)
        original = build_database(self.root, self.target)
        mail = self.root / "mail.jsonl"
        with mail.open(encoding="utf8") as stream:
            row = next(r for r in map(json.loads, stream) if r["files"])
        with mail.open("a", encoding="utf8") as stream:
            print(json.dumps(row), file=stream)
        self.assertEqual(build_database(self.root, self.target), original)
        before = self.target.read_bytes()
        row["files"] = []
        with mail.open("a", encoding="utf8") as stream:
            print(json.dumps(row), file=stream)
        with self.assertRaisesRegex(ValueError, "conflicting duplicate attachments"):
            build_database(self.root, self.target)
        self.assertEqual(self.target.read_bytes(), before)

    def test_dataset_isolation(self):
        build_database(self.pilot, self.target)
        with self.assertRaisesRegex(ValueError, "separate database"):
            build_database(DATA / "10000" / "renewal", self.target)

    def test_time_precision_and_offsets(self):
        self.assertEqual(utc_micros("2026-12-14T10:00Z"), utc_micros("2026-12-14T15:30+05:30"))
        self.assertEqual(utc_micros("1970-01-01T00:00:00.000001Z"), 1)
        with self.assertRaises(ValueError):
            utc_micros("2026-12-14T10:00")
