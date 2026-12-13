"""Run each size and approach serially in fresh Python workers, then check the files."""

import argparse
import ctypes
import hashlib
import json
import math
import os
import platform
import sqlite3
import statistics
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from time import perf_counter_ns

from .batch import prepare, write_answers
from .engine import answer
from .ingest import record_writer, records


CASES = {
    1000: ("x29e267e6f08b", "x1a9f7e83fac9"),
    10000: ("x3f117b2f2c07", "xd2556b675205"),
}


def peak_mib():
    if os.name != "nt":
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak / (1024 ** 2 if sys.platform == "darwin" else 1024)

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("pool_and_pagefile", ctypes.c_size_t * 6),
        ]

    current_process = ctypes.windll.kernel32.GetCurrentProcess
    current_process.restype = ctypes.c_void_p
    counters = ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if not ctypes.windll.psapi.GetProcessMemoryInfo(
        ctypes.c_void_p(current_process()), ctypes.byref(counters), counters.cb
    ):
        raise ctypes.WinError()
    return counters.PeakWorkingSetSize / 1024 ** 2


def measure_update(store, approach, question, mail):
    if approach == "baseline":
        before = store.answer(question)
        start = perf_counter_ns()
        inserted = store.add_mail(mail)
        written = perf_counter_ns()
        after = store.answer(question)
        end = perf_counter_ns()
    else:
        with closing(sqlite3.connect(store)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA synchronous=FULL")
            insert = record_writer(db, "mail")
            before = answer(db, question)
            start = perf_counter_ns()
            with db:
                inserted = insert(mail)
            written = perf_counter_ns()
            after = answer(db, question)
            end = perf_counter_ns()
    if (not inserted or before["next"]["action"] != "request_hold"
            or after["next"]["action"] != "closed" or after["followup"]["receipt"] != mail["id"]):
        raise ValueError("update did not close the Pune reservation")
    return {
        "update_ms": (end - start) / 1e6,
        "insert_ms": (written - start) / 1e6,
        "reanswer_ms": (end - written) / 1e6,
        "changed_answer": after,
    }


def worker(size, approach, output):
    folder = Path("data") / str(size) / "renewal"
    timings = []
    start = perf_counter_ns()
    with prepare(folder, approach) as (store, resolve, questions):
        loaded = perf_counter_ns()
        with output.open("w", encoding="utf8") as stream:
            write_answers(stream, resolve, questions, timings)
        end = perf_counter_ns()
        peak = peak_mib()
        stats = {
            "questions": len(timings),
            "load_s": (loaded - start) / 1e9,
            "total_s": (end - start) / 1e9,
            "peak_mib": peak,
            "mean_ms": statistics.mean(timings) / 1e6,
            "p95_ms": sorted(timings)[math.ceil(len(timings) * 0.95) - 1] / 1e6,
            "database_bytes": store.stat().st_size if approach == "sqlite" else None,
        }
        question, draft = CASES[size]
        source = next(r for _, r in records(folder, "mail") if r["id"] == draft)
        mail = dict(source, id="benchmark-receipt", delivery="delivered", at="2026-12-14T15:30+05:30")
        stats.update(measure_update(store, approach, question, mail))
        return stats


def benchmark(repeats, directory):
    directory.mkdir(parents=True, exist_ok=True)
    runs = {}
    hashes = {}
    updates = {}
    for attempt in range(repeats):
        order = ("baseline", "sqlite") if attempt % 2 == 0 else ("sqlite", "baseline")
        for size in CASES:
            for approach in order:
                key = f"{size}-{approach}"
                output = directory / f"{key}.jsonl"
                raw = subprocess.check_output([
                    sys.executable, "-m", "chief.benchmark", "--worker", str(size), approach,
                    "--directory", str(directory),
                ])
                stats = json.loads(raw)
                updated = stats.pop("changed_answer")
                digest = hashlib.sha256(output.read_bytes()).hexdigest()
                if hashes.setdefault(size, digest) != digest or updates.setdefault(size, updated) != updated:
                    raise ValueError(f"output mismatch for {key}")
                runs.setdefault(key, []).append(stats)
                print(f"Trial {attempt+1} {key} {stats['total_s']:.4f}s", flush=True)

    summary = {}
    for key, trials in runs.items():
        size, approach = key.split("-")
        completed = subprocess.run([
            sys.executable, "check.py", "renewal", size, str(directory / f"{key}.jsonl"),
        ], capture_output=True, text=True)
        print(key, completed.stdout, completed.stderr, flush=True)
        completed.check_returncode()
        summary[key] = {
            "median": {metric: statistics.median(row[metric] for row in trials)
                       for metric in trials[0] if trials[0][metric] is not None},
            "checker": completed.stdout.splitlines(),
            "trials": trials,
        }
    report = {
        "system": platform.platform(), "cpu": platform.processor(),
        "logical_processors": os.cpu_count(), "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version, "output_sha256": hashes, "results": summary,
    }
    (directory / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--directory", type=Path, default=Path("benchmarks/cp8c"))
    parser.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        size, approach = args.worker
        print(json.dumps(worker(int(size), approach, args.directory / f"{size}-{approach}.jsonl")))
    elif args.repeats > 0:
        benchmark(args.repeats, args.directory)
    else:
        parser.error("repeats must be positive")
