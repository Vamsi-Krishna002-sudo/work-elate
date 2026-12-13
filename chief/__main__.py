import argparse
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

from .agreement import resolve_agreement
from .approval import resolve_approval
from .decision import plan_next
from .explain import explain
from .followup import resolve_followup
from .ingest import build_database
from .pricing import resolve_price
from .snapshot import denied_result, open_store, snapshot


def answer(db, question_id):
    view = snapshot(db, question_id)
    if view is None:
        return denied_result(question_id)
    return evaluate(view)


def evaluate(view):
    agreement = resolve_agreement(view)
    price = resolve_price(view, agreement)
    approval = resolve_approval(view, agreement, price)
    followup = resolve_followup(view, agreement)
    return {
        "q": view.question["id"],
        "agreement": agreement.result(),
        "price": price,
        "approval": approval,
        "followup": followup,
        "next": plan_next(view, approval, followup),
    }


def run(folder, output):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "renewal.db"
        build_database(folder, path)
        with open_store(path) as db:
            for row in db.execute("SELECT id FROM questions ORDER BY rowid"):
                print(json.dumps(answer(db, row["id"])), file=output)


def main():
    parser = argparse.ArgumentParser(prog="python -m chief")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Build an indexed SQLite snapshot")
    ingest.add_argument("folder", type=Path)
    ingest.add_argument("--db", type=Path, help="Output SQLite path")
    for command, description in [
        ("snapshot", "Count eligible records for a stored question"),
        ("answer", "Evaluate a stored question"),
        ("explain", "Review a recommendation, evidence and simulated actions"),
    ]:
        view = commands.add_parser(command, help=description)
        view.add_argument("--db", type=Path, required=True)
        view.add_argument("--question", required=True)
    batch = commands.add_parser("run", help="Evaluate a fresh folder and write JSON Lines")
    batch.add_argument("folder", type=Path)
    batch.add_argument("--output", type=Path, help="UTF-8 JSONL file (default stdout)")
    args = parser.parse_args()
    try:
        if args.command == "run":
            if args.output is None:
                run(args.folder, sys.stdout)
            else:
                with tempfile.TemporaryDirectory(dir=args.output.parent) as directory:
                    staged = Path(directory) / "results.jsonl"
                    with staged.open("w", encoding="utf8") as output:
                        run(args.folder, output)
                    staged.replace(args.output)
            return
        if args.command in ("snapshot", "answer", "explain"):
            with open_store(args.db) as db:
                if args.command == "answer":
                    print(json.dumps(answer(db, args.question)))
                    return
                result = snapshot(db, args.question)
                if args.command == "explain" and result is not None:
                    print(explain(result, evaluate(result)))
                    return
            print(json.dumps(result.summary() if result else denied_result(args.question)))
            return
        folder = args.folder.resolve()
        target = args.db or Path("storage") / f"{folder.parent.name}-{folder.name}.db"
        counts = build_database(folder, target)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error(str(error))
    for table, count in counts.items():
        print(f"{table:20} {count:6}")
    print(f"Database saved to {target}")


if __name__ == "__main__":
    main()
