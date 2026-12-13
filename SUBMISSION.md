# Are the 12 buses booked?

Vamsi Krishna

## How to reproduce the result

Use Python 3.12 and SQLite 3.37 or later. The application uses the Python standard library. Run these commands from the project root in Windows Command Prompt.

```bat
python -m venv .venv
.venv\Scripts\activate
python -m chief run data/1000/renewal --output pilot.jsonl
python -m chief run data/10000/renewal --output rollout.jsonl
python check.py renewal 1000 pilot.jsonl
python check.py renewal 10000 rollout.jsonl
```

For a new case, use `python -m chief run PATH_TO_FOLDER --output answers.jsonl`. Supply the folder containing questions.jsonl and the ten source tables. Each run creates a fresh database. The pilot passed 605/605 groups and the rollout passed 6,005/6,005. Both files are included.

Scoring, replay and the default conversational demo run offline at zero API cost. An optional Gemini tool selector was tested separately with one generic question. Billing for that call was unmeasured. Google receives the typed question, previous topic and tool definitions when the provider is explicitly enabled. The application resolves records and renders the response locally.

## One decision in plain English

At 4:12 pm IST on 14 December 2026, Leena asked whether the Pune buses were secured and what to do before five (question `x29e267e6f08b`). Arjun still owns the overdue request [x79d7179279ab]. His 3:27 pm draft [x1a9f7e83fac9] never reached the booking desk. He or Leena should review a capacity-only request for PN-N12 before 5 pm [xe0bab9171b00].

The effective standby amendment [xf193cf1f065f] brings annual cost to INR 5,280,000. The supplier's revision 2 [xd45d4a1e193d, x644f190f879f] includes mandatory dispatch. The annual increase is INR 528,000 (10%). Finance cleared it [x31a1fa36f089] and the authorised VP placed it on hold [x89062471f7b3]. Keep price acceptance separate.

Nisha accepted responsibility at 4:20 pm [x130512d1091d]. Repeating the transfer leaves one reminder for Nisha. Her valid 4:47 pm delivery [x1621e74b446a] closes the reservation follow-up and cancels the reminder. Repeating the delivery leaves zero reminders. All actions are simulated.

```bat
python -m chief ingest data/1000/renewal
python -m chief chat --db storage/1000-renewal.db --question x29e267e6f08b
python -m chief replay data/1000/renewal --question x29e267e6f08b --repeat
```

In chat, try “Are the buses booked?”, “But Kavya said done?” or “Is the increase really 8%?”. Use `/draft` to review the wording, `/next` to move forward, `/summary` for the full evidence and `/quit` to exit.

## Performance

I ran both approaches on Windows 11 build 26300, AMD Ryzen 5 5600H (12 logical processors), Python 3.12.8 and SQLite 3.45.3. The baseline loads normalised JSONL into Python lists and scans them for each question. The entry builds a fresh indexed SQLite database. Both use the same decision rules, question order and JSONL writer.

Run `python -m chief.benchmark --repeats 5` from the project directory. Each cell reports the median of five serial trials in fresh Python processes, alternating approach order. The timer runs from input loading through closing the output file, including database creation and indexing. Interpreter startup, temporary database removal, the separate update test and checker runs are outside this interval. Windows GetProcessMemoryInfo reports each worker's peak working set in MiB through the batch run. Filesystem caches were left in their normal state.

| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Baseline | 0.045 | 23.47 | 0.379 ms | 20/20 |
| 1,000 | SQLite | 0.160 | 23.54 | 8.307 ms | 20/20 |
| 10,000 | Baseline | 2.648 | 48.48 | 3.660 ms | 20/20 |
| 10,000 | SQLite | 0.897 | 26.43 | 39.312 ms | 20/20 |

For the update test, I first answered the 4:12 pm Pune question, then inserted one synthetic delivery at the 3:30 pm promise time and answered the same question again. Both approaches changed the action from request_hold to closed. Timing covers insertion and re-evaluation on the loaded store. The baseline appends in memory after a duplicate check. SQLite commits the mail and attachment with write-ahead logging and full synchronisation. Rollout update times varied from 9.25 to 46.51 ms. The median insert took 38.76 ms and the median re-answer took 0.69 ms.

The baseline rescanned the mail list for duplicates and searched the input lists again. SQLite used indexes for the question, task, grant, documents, mail, attachments, policy, votes, chat, handoffs, reminders and relevant staff. Internal page reads were unmeasured. The parser expects the supplied contract clauses and charge formats. A human reviews supplier communication and any commercial commitment.
