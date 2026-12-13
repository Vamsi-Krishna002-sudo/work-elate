"""Compare live replays with checked batch outputs. Run via python -m tests.verify_replay."""

import json
from pathlib import Path

from chief.ingest import records, utc_micros
from chief.replay import replay


def verify(folder, output):
    with output.open(encoding="utf8") as stream:
        expected = {row["q"]: row for row in map(json.loads, stream)}
    seen = set()
    sessions = duplicates = 0
    questions = sorted((row for _, row in records(folder, "questions")),
                       key=lambda row: utc_micros(row["at"]))
    for question in questions:
        if question["id"] in seen:
            continue
        sessions += 1
        timeline = replay(folder, question["id"], repeat=True)
        for first in timeline:
            retry = next(timeline)
            original = first.pop("simulation", None)
            repeated = retry.pop("simulation", None)
            key = first["q"]
            if first != expected[key] or retry != first:
                raise AssertionError(f"decision mismatch for {key}")
            seen.add(key)
            if first["next"] is None:
                if original is not None or repeated is not None:
                    raise AssertionError(f"simulation exposed on denied question {key}")
                continue
            if repeated["inserted"] or repeated["reminder_changes"]:
                raise AssertionError(f"duplicate changed state for {key}")
            if repeated["duplicates"] != original["inserted"]:
                raise AssertionError(f"unexpected duplicate count for {key}")
            for field in ("visible_reminders", "reminder_owner", "due_now"):
                if repeated[field] != original[field]:
                    raise AssertionError(f"retry changed {field} for {key}")
            if original["visible_reminders"] != int(first["next"]["ring"] is not None):
                raise AssertionError(f"incorrect reminder count for {key}")
            duplicates += repeated["duplicates"]
    if seen != set(expected) or len(seen) != len(questions):
        raise AssertionError("incomplete question coverage")
    print(f"{output.name} | {len(seen)} matched | {sessions} sessions | "
          f"{duplicates} duplicate records | zero extra reminder changes", flush=True)


if __name__ == "__main__":
    verify(Path("data/1000/renewal"), Path("pilot.jsonl"))
    verify(Path("data/10000/renewal"), Path("rollout.jsonl"))
