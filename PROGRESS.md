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
- CP 8A. Incremental SQLite event replay, transactional duplicate handling and simulated reminder updates.
- CP 8B. List-scan baseline and five fresh-process measurements per approach and size. Both approaches scored 40/40 and produced byte-identical outputs.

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

Both official checks passed. All prior fields matched CP 6. The CLI computes proposals against the recorded ledger on each read.

## CP 8A live replay

Run these from the project directory. The first two commands replay the supplied Pune timelines and retry every batch. The last command checks every question against the regenerated, officially scored JSONL files above.

```powershell
.venv\Scripts\python.exe -m chief replay data/1000/renewal --question x29e267e6f08b --repeat
.venv\Scripts\python.exe -m chief replay data/10000/renewal --question x3f117b2f2c07 --repeat
.venv\Scripts\python.exe -m tests.verify_replay
```

Each replay uses private SQLite memory for one organisation, task and viewer. The initial scan loads the opening state and queues subsequent events. Each step inserts newly available records, checks access, evaluates the selected task and reconciles a single reminder in one transaction. A conflicting duplicate aborts the batch. Closing the session discards simulated changes.

The replay command adds a simulation object to authorised results. The next group always refers to the supplied ledger. For example, at 4:24 pm the proposal is replace. The first pass updates the owner to Nisha. A retry returns the same proposal with zero reminder_changes and one visible reminder. The 4:47 pm receipt removes that reminder at the 4:48 pm evaluation.

For live input at a fixed question time, pass `--events updates.jsonl` or `--events -` for standard input. Each line contains a table and a complete source-format record. Use trusted simulation inputs. For example, this pilot event revokes the viewer's access at 4:12 pm.

```json
{"table":"access","record":{"id":"demo-revoked","org":"TW","room":"room0d8cfacf8903","viewer":"xaa10b75e30fd","at":"2026-12-14T16:12+05:30","state":"revoke"}}
```

| Dataset | Replayed questions matched | Duplicate records on authorised retries | Extra reminder changes | Official points |
| --- | ---: | ---: | ---: | ---: |
| Pilot | 121/121 | 526 | 0 | 20/20 |
| Rollout | 1,201/1,201 | 5,438 | 0 | 20/20 |

Both batch outputs matched CP 7. All 34 unit and integration tests passed, including a late delivery compared with a fresh rebuild, rollback on conflicting attachments, and revocation at the question time.

## CP 8B benchmark

Run from the project directory with the virtual environment active.

```powershell
python -m chief.benchmark --repeats 5
```

The original trials and output hashes are preserved in [CP 8B results](benchmarks/results.json). Current runs write to `benchmarks/cp8c/` and use the supplied checker. The submission outputs remain at the project root.

To run either retrieval approach against a new folder, pass `--approach baseline` or `--approach sqlite` to `python -m chief run`. SQLite is the default.

| People | Approach | Load (s) | Total (s) | Peak MiB | Mean query (ms) | P95 query (ms) | Insert + re-answer (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | List scan | 0.019 | 0.046 | 23.45 | 0.204 | 0.274 | 0.337 |
| 1,000 | SQLite | 0.316 | 0.352 | 23.53 | 0.275 | 0.385 | 10.895 |
| 10,000 | List scan | 0.111 | 2.509 | 48.37 | 1.976 | 4.102 | 3.583 |
| 10,000 | SQLite | 0.758 | 1.321 | 26.34 | 0.453 | 0.659 | 15.518 |

Each column is the median of five trials. Query times cover retrieval and evaluation. P95 uses the nearest rank across all questions per trial. Load includes parsing and, for SQLite, schema creation, indexing and integrity checks. The 10,000-person SQLite database occupied 6,672,384 bytes on disk.

For the rollout, the median write cost was 14.521 ms for SQLite and 0.953 ms for lists. Median re-answer time was 0.997 ms for SQLite and 2.620 ms for lists. SQLite's total update cost ranged from 12.261 to 51.657 ms. The Python list has no durable commit. These measurements cover the batch stores, while CP 8A replay uses private in-memory SQLite.

## CP 8C optimisation

The schema and data now load in one transaction. Question lookups use a dedicated ID index. History indexes match the time and ID sort order. The query plans for both opening cases show indexed lookups throughout, with a temporary sort remaining on attachments. Temporary batch databases use write-ahead logging with full synchronisation. The persistent CLI database can be reused between chat sessions.

Five trials per combination produced these medians. [Raw trials and checker results](benchmarks/cp8c/results.json)

| People | Approach | Load (s) | Total (s) | Peak MiB | Mean query (ms) | P95 query (ms) | Insert + re-answer (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | List scan | 0.014 | 0.045 | 23.47 | 0.199 | 0.263 | 0.379 |
| 1,000 | SQLite | 0.121 | 0.160 | 23.54 | 0.228 | 0.325 | 8.307 |
| 10,000 | List scan | 0.110 | 2.648 | 48.48 | 2.066 | 3.660 | 3.660 |
| 10,000 | SQLite | 0.411 | 0.897 | 26.43 | 0.359 | 0.539 | 39.312 |

Rollout runtime fell 32% from CP 8B. The 5 ms update goal remains open. SQLite rollout write time rose to 38.757 ms and re-answer time fell to 0.691 ms. Both approaches scored 40/40. All 1,322 replay decisions matched with zero additional reminder changes across 5,964 duplicate records.

## CP 9 conversational CLI

```bat
python -m chief ingest data/1000/renewal
python -m chief chat --db storage/1000-renewal.db --question x29e267e6f08b
```

Ask about the price or reservation. Use `/summary`, `/reservation`, `/price`, `/approval`, `/action`, `/reminder`, `/draft`, `/next`, `/changes`, and `/quit`. For one answer, append `--ask "Who owns this?"`.

The default offline router recognises common renewal topics. To enable optional Gemini routing, append `--provider gemini` and use the hidden prompt or set GEMINI_API_KEY in the process environment. GEMINI_MODEL overrides the default gemini-3.1-flash-lite. Each natural language turn sends the user's typed text, previous topic and fixed tool descriptions to Google. Commands stay local. The provider can select only a named topic. The viewer, clock, evidence, calculations and supplier draft are controlled locally. API errors fall back to offline routing.

All 41 automated tests passed, including offline follow-ups, provider response validation, privacy and access denial. One live Gemini routing check selected pricing for a generic annual increase question. Broader live provider accuracy, latency and cost were unmeasured.

## Upcoming

- CP 10. Optional frontend and final submission review.
