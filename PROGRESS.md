# Chief development checkpoints

## Reproduce on Windows

Use Python 3.12 with SQLite 3.37 or newer for STRICT tables. The CLI and tests use the standard library.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m chief ingest data/1000/renewal
.venv\Scripts\python.exe -m chief ingest data/10000/renewal
.venv\Scripts\python.exe -m unittest -v
```

Use `--db storage/custom.db` to select a new path for a fresh input directory.
Re-importing the same directory rebuilds the snapshot from the source files.
The importer validates a temporary database before replacing the previous one.

## Completed

- CP 0. Local Git history, virtual environment, CLI package and unittest discovery.
- CP 1. SQLite ingestion, scoped indexes, attachment references, UTC microseconds and duplicate handling.

| Database | Source rows including questions | Questions | Attachment links | Unresolved links |
| --- | ---: | ---: | ---: | ---: |
| storage/1000-renewal.db | 2,252 | 121 | 309 | 20 |
| storage/10000-renewal.db | 22,494 | 1,201 | 3,084 | 200 |

All unresolved links belong to ZZ mail. Require an organisation, room and document ID match when resolving them.
Five tests passed covering source counts, repeated builds, database isolation, Pune relationships, timestamps, replay and failed import recovery.
Checker fingerprints stay outside SQLite. Official scoring begins at CP 3.

## Upcoming

- CP 2. Viewer access, tenant isolation and historical queries.
- CP 3 through CP 7. Agreement, pricing, approvals, follow-up, next action and evidence.
- CP 8. Live event handling, reminder simulation, baseline comparison and benchmarks.
- CP 9. Conversational CLI and agent evaluations.
- CP 10. Optional frontend and submission.
