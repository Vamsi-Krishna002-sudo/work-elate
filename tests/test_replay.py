import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from shutil import copyfile

from chief.engine import answer
from chief.ingest import TABLES, build_database, records
from chief.replay import Replay, replay
from chief.snapshot import denied_result, open_store


DATA = Path(__file__).resolve().parents[1] / "data"
PILOT = DATA / "1000" / "renewal"
OPENING = "x29e267e6f08b"


def decision(result):
    return {key: value for key, value in result.items() if key != "simulation"}


def late_mail():
    draft = next(row for _, row in records(PILOT, "mail") if row["id"] == "x1a9f7e83fac9")
    return dict(draft, id="late-arriving-receipt", delivery="delivered",
                at="2026-12-14T15:30+05:30")


class ReplayTests(unittest.TestCase):
    def test_both_timelines_match_rebuild_and_retries_do_no_work(self):
        for size, opening in [(1000, OPENING), (10000, "x3f117b2f2c07")]:
            folder = DATA / str(size) / "renewal"
            with self.subTest(size=size), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "full.db"
                build_database(folder, path)
                results = list(replay(folder, opening, repeat=True))
                self.assertEqual(len(results), 12)
                with open_store(path) as db:
                    for original, retry in zip(results[::2], results[1::2]):
                        self.assertEqual(decision(original), answer(db, original["q"]))
                        self.assertEqual(decision(retry), decision(original))
                        first, second = original["simulation"], retry["simulation"]
                        self.assertEqual(second["inserted"], 0)
                        self.assertEqual(second["duplicates"], first["inserted"])
                        self.assertEqual(second["reminder_changes"], 0)
                        self.assertEqual(second["reminder_owner"], first["reminder_owner"])
                        self.assertEqual(second["visible_reminders"], first["visible_reminders"])
                states = [row["simulation"] for row in results[::2]]
                self.assertEqual([s["inserted"] for s in states], [0, 1, 2, 2, 1, 0])
                self.assertEqual([s["reminder_changes"] for s in states], [0, 1, 0, 0, 1, 0])
                self.assertEqual([s["visible_reminders"] for s in states], [1, 1, 1, 1, 0, 0])
                self.assertEqual(states[1]["reminder_owner"], results[2]["followup"]["owner"])

    def test_late_delivery_matches_changed_source_and_cancels_once(self):
        mail = late_mail()
        stream = [json.dumps({"table": "mail", "record": mail})]
        initial, changed, retry = replay(PILOT, OPENING, repeat=True, events=stream)
        self.assertEqual(initial["next"]["action"], "request_hold")
        self.assertEqual(changed["followup"]["state"], "kept")
        self.assertEqual(changed["next"]["action"], "closed")
        self.assertEqual(changed["simulation"]["reminder_changes"], 1)
        self.assertEqual(retry["simulation"]["reminder_changes"], 0)
        self.assertEqual(retry["simulation"]["visible_reminders"], 0)
        self.assertEqual(decision(changed), decision(retry))
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for table in TABLES:
                name = f"{table}.jsonl"
                copyfile(PILOT / name, folder / name)
            with (folder / "mail.jsonl").open("a", encoding="utf8") as output:
                print(json.dumps(mail), file=output)
            path = folder / "changed.db"
            build_database(folder, path)
            with open_store(path) as db:
                self.assertEqual(decision(changed), answer(db, OPENING))

    def test_conflict_rolls_back_entire_batch_and_can_retry(self):
        with closing(sqlite3.connect(":memory:")) as db:
            session = Replay(db, PILOT, OPENING)
            original = session.step(OPENING)
            mail = late_mail()
            with self.assertRaisesRegex(ValueError, "conflicting duplicate attachments"):
                session.step(OPENING, [("mail", mail), ("mail", dict(mail, files=[]))])
            self.assertEqual(original, session.step(OPENING))
            self.assertEqual(session.step(OPENING, [("mail", mail)])["simulation"]["inserted"], 1)

    def test_revocation_hides_state_and_foreign_mail_is_rejected(self):
        with closing(sqlite3.connect(":memory:")) as db:
            session = Replay(db, PILOT, OPENING)
            with self.assertRaisesRegex(ValueError, "outside this replay"):
                session.step(OPENING, [("mail", dict(late_mail(), org="ZZ"))])
            revoke = {"org": session.org, "room": session.room, "viewer": session.viewer,
                      "at": "2026-12-14T16:12+05:30", "state": "revoke", "id": "revoke-now"}
            for _ in range(2):
                self.assertEqual(session.step(OPENING, [("access", revoke)]), denied_result(OPENING))

    def test_duplicate_creation_does_not_add_a_second_reminder(self):
        with closing(sqlite3.connect(":memory:")) as db:
            question = "x10677a772c2e"
            session = Replay(db, PILOT, question)
            self.assertEqual(db.execute("SELECT count(*) FROM simulated_reminders").fetchone()[0], 0)
            first = session.step(question)
            self.assertEqual(first["next"]["reminder"], "create")
            self.assertEqual(first["simulation"]["reminder_changes"], 1)
            retry = session.step(question)
            self.assertEqual(retry["simulation"]["reminder_changes"], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM simulated_reminders").fetchone()[0], 1)
