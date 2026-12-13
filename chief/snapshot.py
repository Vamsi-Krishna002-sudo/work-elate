"""Read a consistent, authorised view using a stored question's identity and clock."""

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import timedelta, timezone
from pathlib import Path

from .ingest import EPOCH

IST = timezone(timedelta(hours=5, minutes=30))
GROUPS = ("agreement", "price", "approval", "followup", "next")


def ist_minute(micros: int) -> str:
    instant = EPOCH + timedelta(microseconds=micros)
    return instant.astimezone(IST).isoformat(timespec="minutes")


@contextmanager
def open_store(path: Path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        yield db


@dataclass(frozen=True)
class Snapshot:
    question: sqlite3.Row
    task: sqlite3.Row
    documents: tuple[sqlite3.Row, ...]
    mail: tuple[sqlite3.Row, ...]
    attachments: tuple[sqlite3.Row, ...]
    policies: tuple[sqlite3.Row, ...]
    signoffs: tuple[sqlite3.Row, ...]
    chat: tuple[sqlite3.Row, ...]
    handoffs: tuple[sqlite3.Row, ...]
    reminders: tuple[sqlite3.Row, ...]
    staff: tuple[sqlite3.Row, ...]

    def summary(self):
        return {
            "q": self.question["id"],
            "at": ist_minute(self.question["at"]),
            "task": self.task["id"],
            "records": {
                name: len(getattr(self, name))
                for name in ("documents", "mail", "attachments", "policies", "signoffs",
                             "chat", "handoffs", "reminders", "staff")
            },
        }


def denied_result(question_id):
    return {"q": question_id, **dict.fromkeys(GROUPS)}


def snapshot(db: sqlite3.Connection, question_id: str) -> Snapshot | None:
    # Pin all reads, including the permission check, to the same SQLite version.
    db.execute("SAVEPOINT read_snapshot")
    try:
        questions = db.execute("SELECT * FROM questions WHERE id=?", (question_id,)).fetchmany(2)
        if len(questions) != 1:
            raise ValueError("unknown or ambiguous question ID")
        question = questions[0]
        task = db.execute("""
            SELECT t.* FROM tasks t
            WHERE t.org=:org AND t.id=:task AND t.at<=:at
              AND 'grant' = (
                  SELECT state FROM access
                  WHERE org=t.org AND room=t.room AND viewer=:viewer AND at<=:at
                  ORDER BY at DESC, (state='grant') ASC LIMIT 1
              )
        """, dict(question)).fetchone()
        if task is None:
            return None
        return _collect(db, question, task)
    finally:
        db.execute("RELEASE read_snapshot")


def _collect(db, question, task):
    params = dict(question, room=task["room"], source=task["source"])

    def history(table, condition="1", columns="*"):
        # All SQL fragments are internal constants. Record values are bound parameters.
        return tuple(db.execute(f"""
            SELECT {columns} FROM {table}
            WHERE org=:org AND room=:room AND at<=:at AND ({condition})
            ORDER BY at, id
        """, params))

    documents = history("documents", """
        (id=:source OR parent=:source) AND effective<=:at
        AND (access_ends IS NULL OR access_ends>:at)
    """, "org, room, id, at, effective, kind, title, author, docket, parent, "
         "status, text, series, revision, lot")
    quotes = {doc["id"] for doc in documents if doc["kind"] == "quotation"}
    # Received letters establish provenance through sender and attachments.
    # Only outgoing messages need body text for the HOLD prefix check.
    mail = history("mail", columns="""
        org, room, id, at, sender, "to", delivery,
        CASE WHEN delivery!='received' THEN body END AS body
    """)
    attachments = tuple(row for row in db.execute("""
        SELECT a.mail_id, a.document_id FROM mail m
        JOIN mail_attachments a ON a.org=m.org AND a.room=m.room AND a.mail_id=m.id
        WHERE m.org=:org AND m.room=:room AND m.at<=:at
        ORDER BY m.at, m.id, a.position
    """, params) if row["document_id"] in quotes)
    signoffs = tuple(row for row in history("signoffs") if row["quote"] in quotes)
    policies = history("policy")
    handoffs = history("handoffs", "task=:task")
    reminders = history("reminders", "task=:task")
    chat = history("chat", "link=:task")

    people = staff_ids(question, task, handoffs, reminders, chat, signoffs, policies)
    placeholders = ",".join("?" for _ in people)
    staff = tuple(db.execute(
        f"SELECT * FROM staff WHERE org=? AND id IN ({placeholders}) ORDER BY id",
        (task["org"], *people),
    ))
    return Snapshot(question, task, documents, mail, attachments, policies,
                    signoffs, chat, handoffs, reminders, staff)


def staff_ids(question, task, handoffs, reminders, chat, signoffs, policies):
    people = {question["viewer"], task["owner"]}
    people.update(row["to"] for row in handoffs)
    people.update(row["owner"] for row in reminders)
    people.update(row["writer"] for row in chat)
    people.update(row["by"] for row in signoffs)
    for policy in policies:
        people.update((policy["finance"], policy["vp"]))
    return people
