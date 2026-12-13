import argparse
import json
import sqlite3
from pathlib import Path

from .ingest import build_database
from .snapshot import denied_result, open_store, snapshot


def main():
    parser = argparse.ArgumentParser(prog="python -m chief")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Build an indexed SQLite snapshot")
    ingest.add_argument("folder", type=Path)
    ingest.add_argument("--db", type=Path, help="Output SQLite path")
    view = commands.add_parser("snapshot", help="Count eligible records for a stored question")
    view.add_argument("--db", type=Path, required=True)
    view.add_argument("--question", required=True)
    args = parser.parse_args()
    try:
        if args.command == "snapshot":
            with open_store(args.db) as db:
                result = snapshot(db, args.question)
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
