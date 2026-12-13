"""Batch entry points shared by the CLI and performance measurements."""

import json
import tempfile
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from time import perf_counter_ns

from .baseline import Baseline
from .engine import answer
from .ingest import build_database
from .snapshot import open_store


@contextmanager
def prepare(folder, approach):
    if approach == "baseline":
        store = Baseline(folder)
        yield store, store.answer, (q["id"] for q in store.tables["questions"])
        return
    if approach != "sqlite":
        raise ValueError("unknown approach")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "renewal.db"
        build_database(folder, path, wal=True)
        with open_store(path) as db:
            questions = db.execute("SELECT id FROM questions ORDER BY rowid")
            yield path, partial(answer, db), (row["id"] for row in questions)


def write_answers(output, resolve, questions, timings=None):
    for question_id in questions:
        if timings is not None:
            start = perf_counter_ns()
        result = resolve(question_id)
        if timings is not None:
            timings.append(perf_counter_ns() - start)
        print(json.dumps(result), file=output)


def run(folder, output, approach="sqlite"):
    with prepare(folder, approach) as (_, resolve, questions):
        write_answers(output, resolve, questions)
