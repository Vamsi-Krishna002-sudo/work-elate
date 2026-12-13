"""Reference retrieval by linear scans of normalised JSONL lists."""

from operator import itemgetter

from .engine import evaluate
from .ingest import TABLES, TIME_FIELDS, records, utc_micros
from .snapshot import Snapshot, denied_result, staff_ids


def normalise(row):
    row = row.copy()
    for field in TIME_FIELDS.intersection(row):
        if row[field] is not None:
            row[field] = utc_micros(row[field])
    return row


class Baseline:
    def __init__(self, folder):
        self.tables = {
            name: [normalise(row) for _, row in records(folder, name)]
            for name in TABLES
        }

    def add_mail(self, record):
        mail = normalise(record)
        identity = itemgetter("org", "room", "id")
        for other in self.tables["mail"]:
            if identity(other) == identity(mail):
                if other != mail:
                    raise ValueError("conflicting duplicate mail")
                return False
        self.tables["mail"].append(mail)
        return True

    def answer(self, question_id):
        rows = [q for q in self.tables["questions"] if q["id"] == question_id]
        if len(rows) != 1:
            raise ValueError("unknown or ambiguous question ID")
        question = rows[0]
        org, at = question["org"], question["at"]
        task = next((row for row in self.tables["tasks"]
                     if row["org"] == org and row["id"] == question["task"] and row["at"] <= at), None)
        if task is None:
            return denied_result(question_id)
        room = task["room"]

        def history(name):
            eligible = (r for r in self.tables[name]
                        if r["org"] == org and r["room"] == room and r["at"] <= at)
            return sorted(eligible, key=itemgetter("at", "id"))

        grants = (r for r in history("access") if r["viewer"] == question["viewer"])
        latest = max(grants, key=lambda r: (r["at"], r["state"] != "grant"), default=None)
        if latest is None or latest["state"] != "grant":
            return denied_result(question_id)

        source = task["source"]
        documents = tuple(d for d in history("documents")
                          if (d["id"] == source or d.get("parent") == source)
                          and d["effective"] <= at
                          and (d.get("access_ends") is None or at < d["access_ends"]))
        quotes = {d["id"] for d in documents if d["kind"] == "quotation"}
        messages = history("mail")
        attachments = tuple({"mail_id": m["id"], "document_id": doc}
                            for m in messages for doc in m["files"] if doc in quotes)
        mail = tuple({
            "id": m["id"], "at": m["at"], "sender": m["sender"], "to": m["to"],
            "delivery": m["delivery"], "body": None if m["delivery"] == "received" else m["body"],
        } for m in messages)
        policies = tuple(history("policy"))
        signoffs = tuple(r for r in history("signoffs") if r["quote"] in quotes)
        chat = tuple(r for r in history("chat") if r["link"] == task["id"])
        handoffs = tuple(r for r in history("handoffs") if r["task"] == task["id"])
        reminders = tuple(r for r in history("reminders") if r["task"] == task["id"])
        people = staff_ids(question, task, handoffs, reminders, chat, signoffs, policies)
        staff = tuple(r for r in self.tables["staff"] if r["org"] == org and r["id"] in people)
        return evaluate(Snapshot(question, task, documents, mail, attachments, policies,
                                 signoffs, chat, handoffs, reminders, staff))
