import argparse
import sqlite3
from pathlib import Path

from .ingest import build_database


def main():
    parser = argparse.ArgumentParser(prog="python -m chief")
    commands = parser.add_subparsers(required=True)
    ingest = commands.add_parser("ingest", help="Build an indexed SQLite snapshot")
    ingest.add_argument("folder", type=Path)
    ingest.add_argument("--db", type=Path, help="Output SQLite path")
    args = parser.parse_args()
    folder = args.folder.resolve()
    target = args.db or Path("storage") / f"{folder.parent.name}-{folder.name}.db"
    try:
        counts = build_database(folder, target)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error(str(error))
    for table, count in counts.items():
        print(f"{table:20} {count:6}")
    print(f"Database saved to {target}")


if __name__ == "__main__":
    main()
