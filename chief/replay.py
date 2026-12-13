"""Single-task simulation. Each session owns a private SQLite database."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .decision import REMINDER_LEAD
from .engine import evaluate
from .ingest import TABLES, record_writer, records, utc_micros
from .snapshot import denied_result, ist_minute, snapshot


class Replay:
    def __init__(self, db, folder, question_id):
        self.db = db
        db.row_factory = sqlite3.Row
        db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))
        db.execute("""
            CREATE TABLE simulated_reminders (
                org TEXT, task TEXT, owner TEXT NOT NULL, due INTEGER NOT NULL,
                PRIMARY KEY (org, task)
            ) STRICT
        """)
        questions = [row for _, row in records(folder, "questions")]
        matches = [row for row in questions if row["id"] == question_id]
        if len(matches) != 1:
            raise ValueError("unknown or ambiguous question ID")
        start = matches[0]
        self.org, self.task = start["org"], start["task"]
        self.viewer = start["viewer"]
        self.clock = utc_micros(start["at"])
        task = next((row for _, row in records(folder, "tasks")
                     if row["org"] == self.org and row["id"] == self.task), None)
        if task is None:
            raise ValueError("missing task")
        self.room = task["room"]
        self.writers = {table: record_writer(db, table) for table in TABLES}
        self.pending = []
        with db:
            for table in TABLES:
                if table in ("questions", "tasks"):
                    continue
                for _, row in records(folder, table):
                    if not self.in_scope(table, row):
                        continue
                    at = utc_micros(row["at"]) if table != "staff" else self.clock
                    if at > self.clock:
                        self.pending.append((at, table, row))
                    else:
                        self.writers[table](row)
            self.writers["tasks"](task)
            for row in questions:
                if (row["org"], row["task"], row["viewer"]) == (self.org, self.task, self.viewer):
                    self.writers["questions"](row)
            db.execute("""
                INSERT INTO simulated_reminders
                SELECT org, task, owner, due FROM (
                    SELECT * FROM reminders ORDER BY at DESC, id DESC LIMIT 1
                ) WHERE status='open'
            """)
        self.pending.sort(key=lambda event: event[0])

    def in_scope(self, table, row):
        if row.get("org") != self.org:
            return False
        if table == "staff":
            return True
        if row.get("room") != self.room:
            return False
        if table == "access":
            return row.get("viewer") == self.viewer
        if table in ("handoffs", "reminders"):
            return row.get("task") == self.task
        if table == "chat":
            return row.get("link") == self.task
        return True

    def step(self, question_id, events=()):
        """Insert a batch and reconcile one reminder in the same transaction."""
        question = self.db.execute("SELECT * FROM questions WHERE id=?", (question_id,)).fetchone()
        if question is None or question["at"] < self.clock:
            raise ValueError("replay requires a current or later question in this session")
        inserted = duplicates = 0
        with self.db:
            self.db.execute("BEGIN")
            for table, row in events:
                if (table not in self.writers or table in ("questions", "tasks")
                        or not isinstance(row, dict) or not self.in_scope(table, row)):
                    raise ValueError("event outside this replay")
                if self.writers[table](row):
                    inserted += 1
                else:
                    duplicates += 1
            view = snapshot(self.db, question_id)
            if view is None:
                result = denied_result(question_id)
            else:
                result = evaluate(view)
                result["simulation"] = self.reconcile(view, result)
                result["simulation"].update(at=ist_minute(question["at"]), inserted=inserted,
                                            duplicates=duplicates)
        self.clock = question["at"]
        return result

    def reconcile(self, view, result):
        key = (self.org, self.task)
        owner = result["followup"]["owner"]
        before = self.db.total_changes
        if result["next"]["ring"] is None:
            self.db.execute("DELETE FROM simulated_reminders WHERE org=? AND task=?", key)
        else:
            self.db.execute("""
                INSERT INTO simulated_reminders VALUES (?, ?, ?, ?)
                ON CONFLICT(org, task) DO UPDATE SET owner=excluded.owner, due=excluded.due
                WHERE owner<>excluded.owner OR due<>excluded.due
            """, (*key, owner, view.task["due"] - REMINDER_LEAD))
        live = self.db.execute(
            "SELECT owner, due FROM simulated_reminders WHERE org=? AND task=?", key
        ).fetchone()
        names = {row["id"]: row["name"] for row in view.staff}
        return {
            "owner": names.get(owner, owner),
            "reminder_changes": self.db.total_changes - before,
            "visible_reminders": int(live is not None),
            "reminder_owner": live["owner"] if live else None,
            "due_now": live is not None and live["due"] <= view.question["at"],
        }

    def timeline(self, repeat=False):
        questions = self.db.execute(
            "SELECT id, at FROM questions WHERE at>=? ORDER BY at, id", (self.clock,)
        ).fetchall()
        index = 0
        for question in questions:
            batch = []
            while index < len(self.pending) and self.pending[index][0] <= question["at"]:
                _, table, row = self.pending[index]
                batch.append((table, row))
                index += 1
            result = self.step(question["id"], batch)
            yield result
            if repeat:
                yield self.step(question["id"], batch)
            if result["next"] is None:
                break


def replay(folder, question_id, repeat=False, events=None):
    with closing(sqlite3.connect(":memory:")) as db:
        session = Replay(db, folder, question_id)
        if events is None:
            yield from session.timeline(repeat)
            return
        # An external stream tests re-answering the same question after late arrivals.
        yield session.step(question_id)
        for line in events:
            if line.strip():
                event = json.loads(line)
                if not isinstance(event, dict) or not isinstance(event.get("table"), str):
                    raise ValueError("expected an event with table and record fields")
                batch = [(event["table"], event.get("record"))]
                yield session.step(question_id, batch)
                if repeat:
                    yield session.step(question_id, batch)
