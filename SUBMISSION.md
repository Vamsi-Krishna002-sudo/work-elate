# Team submission · Are the 12 buses booked?

**Team** __________   **Members** __________

## How to reproduce the result

- Language, version, dependencies and setup command
- One command that accepts a directory containing `questions.jsonl` and writes JSON Lines
- Any external model, service or cost, if used
- Included outputs for both sizes and the checker results

## One decision in plain English

What did the person ask? Give your answer, the question ID and time, the supporting record IDs and one record you rejected. Explain why you rejected it. Show what changes when you replay a duplicate or receive an update. Keep private material out of the demo.

## Performance

We ran both approaches on Windows 11 build 26300, AMD Ryzen 5 5600H (12 logical processors), Python 3.12.8 and SQLite 3.45.3. The baseline loads normalised JSONL into Python lists and scans them for each question. The entry builds a fresh indexed SQLite database. Both use the same decision rules, question order and JSONL writer.

Run `python -m chief.benchmark --repeats 5` from the project directory. Each cell reports the median of five serial trials in fresh Python processes, alternating approach order. The timer runs from input loading through closing the output file, including database creation and indexing. Interpreter startup, temporary database removal, the separate update test and checker runs are outside this interval. Windows GetProcessMemoryInfo reports each worker's peak working set in MiB through the batch run. Filesystem caches were left in their normal state.

| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Baseline | 0.046 | 23.45 | 0.337 ms | 20/20 |
| 1,000 | SQLite | 0.352 | 23.53 | 10.895 ms | 20/20 |
| 10,000 | Baseline | 2.509 | 48.37 | 3.583 ms | 20/20 |
| 10,000 | SQLite | 1.321 | 26.34 | 15.518 ms | 20/20 |

For the update test, we first answered the 4:12 pm Pune question, then inserted one synthetic delivery at the 3:30 pm promise time and answered the same question again. Both approaches changed the action from request_hold to closed. Timing covers insertion and re-evaluation on the loaded store. The baseline appends in memory after a duplicate check. SQLite commits the mail and attachment to disk before re-evaluation. Disk commits accounted for most of SQLite's update latency.

The baseline rescanned the mail list for duplicates and searched the input lists again. SQLite scanned question IDs and used indexes for the task, grant, documents, mail, attachments, policy, votes, chat, handoffs, reminders and relevant staff. A separate trace counted 67 rows returned to Python for each updated question. Internal page reads were unmeasured. A human reviews supplier communication and any commercial commitment.
