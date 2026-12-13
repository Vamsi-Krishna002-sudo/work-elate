"""Build one SQLite snapshot from a renewal directory."""

import json
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

TABLES = ("staff", "documents", "tasks", "questions", "mail", "access",
          "chat", "policy", "signoffs", "handoffs", "reminders")
TIME_FIELDS = {"at", "effective", "access_ends", "due"}
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
APP_ID = 0x43484631


def utc_micros(value: str) -> int:
    instant = datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError("timestamp requires a UTC offset")
    return (instant - EPOCH) // timedelta(microseconds=1)


def record_writer(db, table):
    """Prepare one table's validated insert for both imports and live transactions."""
    if table not in TABLES:
        raise ValueError("unknown input table")
    schema = db.execute(f"PRAGMA table_info({table})").fetchall()
    columns = [field[1] for field in schema]
    keys = [field[1] for field in schema if field[5]]
    placeholders = ", ".join("?" for _ in columns)
    insert = f"INSERT INTO {table} VALUES ({placeholders}) ON CONFLICT DO NOTHING"
    match = " AND ".join(f"{key} = ?" for key in keys)

    timed = TIME_FIELDS.intersection(columns)

    def insert_record(row):
        if not isinstance(row, dict):
            raise ValueError("expected a JSON object")
        row = row.copy()
        files = row.pop("files") if table == "mail" else []
        if not isinstance(files, list) or any(
            not isinstance(item, str) or not item for item in files
        ):
            raise ValueError("expected a list of attachment IDs")
        if any(not isinstance(row.get(k), str) or not row[k] for k in keys):
            raise ValueError(f"missing or invalid key in {keys}")
        for field in timed:
            if row.get(field) is not None:
                row[field] = utc_micros(row[field])
        values = tuple(row.get(col) for col in columns)
        if db.execute(insert, values).rowcount == 0:
            identity = tuple(row[k] for k in keys)
            existing = db.execute(
                f"SELECT * FROM {table} WHERE {match}", identity
            ).fetchone()
            if tuple(existing) != values:
                raise ValueError(f"conflicting duplicate {row['id']}")
            if table == "mail":
                previous = db.execute(
                    "SELECT document_id FROM mail_attachments "
                    "WHERE org=? AND room=? AND mail_id=? ORDER BY position",
                    (row["org"], row["room"], row["id"]),
                )
                if files != [item[0] for item in previous]:
                    raise ValueError("conflicting duplicate attachments")
            return False
        if files:
            db.executemany(
                "INSERT INTO mail_attachments VALUES (?, ?, ?, ?, ?)",
                [(row["org"], row["room"], row["id"], i, doc)
                 for i, doc in enumerate(files)],
            )
        return True

    return insert_record


def records(folder, table):
    path = folder / f"{table}.jsonl"
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("expected a JSON object")
            except ValueError as error:
                raise ValueError(f"{path.name}:{number} {error}") from error
            yield number, row


def load_table(db, folder, table):
    write = record_writer(db, table)
    for number, row in records(folder, table):
        try:
            write(row)
        except (ValueError, TypeError, KeyError, OverflowError, sqlite3.Error) as error:
            raise ValueError(f"{table}.jsonl:{number} {error}") from error


def build_database(folder: Path, target: Path, *, wal=False) -> dict[str, int]:
    """Publish only complete imports. Rebuild only a Chief DB from the same source."""
    folder = folder.resolve(strict=True)
    if target.exists():
        if wal:
            raise ValueError("a WAL batch database requires a fresh destination")
        with closing(sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True)) as old:
            if old.execute("PRAGMA application_id").fetchone()[0] != APP_ID:
                raise ValueError("destination is not a Chief database")
            if old.execute("SELECT folder FROM source").fetchone() != (str(folder),):
                raise ValueError("choose a separate database for this input directory")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        staged = Path(temp) / "snapshot.db"
        with closing(sqlite3.connect(staged)) as db:
            if wal:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("PRAGMA synchronous=FULL")
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))
            db.execute(f"PRAGMA application_id = {APP_ID}")
            db.execute("CREATE TABLE source (folder TEXT NOT NULL)")
            with db:
                db.execute("INSERT INTO source VALUES (?)", (str(folder),))
                for table in TABLES:
                    load_table(db, folder, table)
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("SQLite integrity check failed")
            counts = {
                table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in (*TABLES, "mail_attachments")
            }
            counts["unresolved_files"] = db.execute("""
                SELECT COUNT(*) FROM mail_attachments a
                LEFT JOIN documents d ON d.org=a.org AND d.room=a.room AND d.id=a.document_id
                WHERE d.id IS NULL
            """).fetchone()[0]
        staged.replace(target)
    return counts
