# Review ledger: Google Docs

## Round 1

01/01/27 · design-doc/google-docs/design.md

Summary: Merging and ordering hold: the re-run simulation split no runs, and a replaced home can't save an edit. Deletion breaks: a new home isn't told which reports the old one applied, so a confirmed delete can be missed and the document served again. Access has no sizing, and speed no budget.

Derivation:
- One fenced writer per document commits to three zones, then confirms.
- Stable character identities keep deleted text's place for 30 days.
- An edit's identity commits with it and outlives FR4's window.
- Snapshots plus bounded tails serve opens and history.
- Access and deletion gate every save and send, through failovers.
- Readers get a separate path.

Objections:
- R1-1 | blocking | A delete confirmed while a home is being replaced can be lost: no stored relay position says where the new home resumes. The access service doesn't know deletions, so the document reopens (NFR4). | Say how a new home catches up on reports before serving, and how long the relay keeps them.
- R1-2 | should-fix | The relay is unsized: one Raft group ships every report to 351 machines, so output grows sixteenfold at NFR1's fourfold load, and losing it stops everyone. | Estimate its load, and say how it grows.
- R1-3 | should-fix | Failure Modes omits the access service: every open asks it, so opens fail at once, not after NFR5's 5 minutes. Zone recovery needs 150,000 checks/s, three times NFR1's opens. | Its slow and down behavior, and that rate as an open question.
- R1-4 | should-fix | NFR2 has no latency budget. First edits, about 1.1% at 90 an open, wait for graves from object storage; the worst document's past version may replay 0.87 GB. | A budget for edits, opens and versions.
- R1-5 | should-fix | `FULL` refuses every edit lengthening a document past 1 million characters, so undoing a deletion or restoring a longer version fails, which LLD4 forbids. | Exempt undos and restores, and say how the home recognises them.
- R1-6 | should-fix | Applying a resend once rests on `devices.last_n`, whose lifetime is unstated; dropped early, a resend applies twice (NFR3). | State it against FR4's 30 days.

Spot-checks:
- Zero split runs; restore, undo | `sim.py`, `restore.py`, re-run | held
- Offline merge 0.15 s | `merge.cc`, re-run | held
- OT 280 s | `ot.cc`, re-run: 219 s | held
- 0.45 MB a document | `mem.cc`, re-run | held
- Estimates | recomputed | held
- 86,617 and 13,300 rows/s | RocksDB, job-scheduler | held
- 4.8 GB worst document | not re-run | unchecked

Verdict: revise
