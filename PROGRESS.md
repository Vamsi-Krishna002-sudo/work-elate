# Chief development checkpoints

## Reproduce on Windows

Use Python 3.12 with SQLite 3.37 or newer for STRICT tables. The CLI and tests use the standard library.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m chief ingest data/1000/renewal
.venv\Scripts\python.exe -m chief ingest data/10000/renewal
.venv\Scripts\python.exe -m chief snapshot --db storage/1000-renewal.db --question x29e267e6f08b
.venv\Scripts\python.exe -m chief snapshot --db storage/1000-renewal.db --question x1c2d4486a21a
.venv\Scripts\python.exe -m chief answer --db storage/1000-renewal.db --question x29e267e6f08b
.venv\Scripts\python.exe -m chief explain --db storage/1000-renewal.db --question x29e267e6f08b
.venv\Scripts\python.exe -m chief run data/1000/renewal --output pilot.jsonl
.venv\Scripts\python.exe -m chief run data/10000/renewal --output rollout.jsonl
.venv\Scripts\python.exe check.py renewal 1000 pilot.jsonl
.venv\Scripts\python.exe check.py renewal 10000 rollout.jsonl
.venv\Scripts\python.exe -m unittest -v
```

Use `--db storage/custom.db` to select a new path for a fresh input directory.
Re-importing the same directory rebuilds the snapshot from the source files.
The importer validates a temporary database before replacing the previous one.

## Completed

- CP 0. Local Git history, virtual environment, CLI package and unittest discovery.
- CP 1. SQLite ingestion, scoped indexes, attachment references, UTC microseconds and duplicate handling.
- CP 2. Read-only snapshots scoped to the stored question's organisation, viewer, room and timestamp.
- CP 3. Signed source and latest effective signed amendment per series, supplier and booking terms, annual fleet, standby and credit amounts.
- CP 4. Issued supplier quotations, highest eligible revision and latest qualifying letter, annual fleet and dispatch, one-time mobilisation and exact basis-point rounding.
- CP 5. Latest policy, exact limits, revision-specific officer votes and task-specific VP contact instructions.
- CP 6. Ownership at delivery and question time, first valid desk receipt and promise status.
- CP 7. Next action and reminder proposals, evidence and review-only capacity drafts via the explain command.

| Database | Source rows including questions | Questions | Attachment links | Unresolved links |
| --- | ---: | ---: | ---: | ---: |
| storage/1000-renewal.db | 2,252 | 121 | 309 | 20 |
| storage/10000-renewal.db | 22,494 | 1,201 | 3,084 | 200 |

All unresolved links belong to ZZ mail. Require an organisation, room and document ID match when resolving them.
The snapshot command reports counts for an authorised question and returns only the question ID and five null groups for a denied one.
The pilot yielded 95 authorised and 26 denied snapshots. The rollout yielded 935 authorised and 266 denied snapshots.
Document availability requires both recording and effective times at or before the question. Quote withdrawal removes the quote, its attachment links and its votes at the end instant.
Received mail supplies sender and delivery metadata. Outgoing mail retains body text for reservation checks.
The batch command builds a temporary database directly from the selected folder. Only the official checker reads fingerprints.

## CP 3 official evaluation

| Dataset | Agreement | Missing questions | Complete answers | Overall points |
| --- | ---: | ---: | ---: | ---: |
| Pilot | 121/121 | 0 | 26/121 | 7.44/20 |
| Rollout | 1,201/1,201 | 0 | 266/1,201 | 7.54/20 |

## CP 4 official evaluation

| Dataset | Agreement | Price | Missing questions | Complete answers | Overall points |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pilot | 121/121 | 121/121 | 0 | 26/121 | 10.58/20 |
| Rollout | 1,201/1,201 | 1,201/1,201 | 0 | 266/1,201 | 10.66/20 |

## CP 5 official evaluation

| Dataset | Agreement | Price | Approval | Missing questions | Complete answers | Overall points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pilot | 121/121 | 121/121 | 121/121 | 0 | 26/121 | 13.72/20 |
| Rollout | 1,201/1,201 | 1,201/1,201 | 1,201/1,201 | 0 | 266/1,201 | 13.77/20 |

All previous fields matched CP 4 across 1,322 rows. The complete rows are access denials.

## CP 6 official evaluation

| Dataset | Agreement | Price | Approval | Follow-up | Missing questions | Overall points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pilot | 121/121 | 121/121 | 121/121 | 121/121 | 0 | 16.86/20 |
| Rollout | 1,201/1,201 | 1,201/1,201 | 1,201/1,201 | 1,201/1,201 | 0 | 16.89/20 |

All previous fields matched CP 5 across 1,322 rows. The 292 denied questions are complete.
At CP 6 the remaining 1,030 authorised questions still needed the next group.

## CP 7 official evaluation

| Dataset | Complete questions | Correct groups | Missing | Points |
| --- | ---: | ---: | ---: | ---: |
| Pilot | 121/121 | 605/605 | 0 | 20/20 |
| Rollout | 1,201/1,201 | 6,005/6,005 | 0 | 20/20 |

Both official checks passed. All prior fields matched CP 6. The CLI computes proposals against the recorded ledger on each read. CP 8 will exercise simulated state updates and duplicate events.

## Upcoming

- CP 8. Live event handling, reminder simulation, baseline comparison and benchmarks.
- CP 9. Conversational CLI and agent evaluations.
- CP 10. Optional frontend and submission.
