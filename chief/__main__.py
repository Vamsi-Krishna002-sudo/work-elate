import argparse
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

from .batch import run
from .engine import answer, evaluate
from .explain import explain
from .ingest import build_database
from .replay import replay
from .snapshot import denied_result, open_store, snapshot


def main():
    parser = argparse.ArgumentParser(prog="python -m chief")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Build an indexed SQLite snapshot")
    ingest.add_argument("folder", type=Path)
    ingest.add_argument("--db", type=Path, help="Output SQLite path")
    chat = commands.add_parser("chat", help="Ask about a renewal and move through its timeline")
    chat.add_argument("--db", type=Path, required=True)
    chat.add_argument("--question", required=True)
    chat.add_argument("--provider", choices=("offline", "gemini"), default="offline",
                      help="Gemini sends your typed prompt and last topic to Google")
    chat.add_argument("--ask", help="Answer one question and exit")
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
    batch.add_argument("--approach", choices=("baseline", "sqlite"), default="sqlite")
    batch.add_argument("--output", type=Path, help="UTF-8 JSONL file (default stdout)")
    timeline = commands.add_parser("replay", help="Simulate a task timeline in private SQLite memory")
    timeline.add_argument("folder", type=Path)
    timeline.add_argument("--question", required=True, help="Starting question ID")
    timeline.add_argument("--repeat", action="store_true", help="Apply each batch twice")
    timeline.add_argument("--events", type=argparse.FileType("r", encoding="utf8"),
                          help="JSONL updates at the starting clock, or - for stdin")
    args = parser.parse_args()
    try:
        if args.command == "chat":
            from .agent import chat
            with open_store(args.db) as db:
                chat(db, args.question, args.provider, args.ask)
            return
        if args.command == "replay":
            for result in replay(args.folder, args.question, args.repeat, args.events):
                print(json.dumps(result), flush=True)
            return
        if args.command == "run":
            if args.output is None:
                run(args.folder, sys.stdout, args.approach)
            else:
                with tempfile.TemporaryDirectory(dir=args.output.parent) as directory:
                    staged = Path(directory) / "results.jsonl"
                    with staged.open("w", encoding="utf8") as output:
                        run(args.folder, output, args.approach)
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
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, OverflowError) as error:
        parser.error(str(error))
    for table, count in counts.items():
        print(f"{table:20} {count:6}")
    print(f"Database saved to {target}")


if __name__ == "__main__":
    main()
