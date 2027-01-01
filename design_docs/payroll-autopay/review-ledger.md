# Review ledger: payroll-autopay

## Round 1

01/01/27 · design: `design_docs/payroll-autopay/rfc-draft.md`

Summary: The core holds: commit the attempt, then repeat its key. Three gaps break signed rows. A stale refusal in `prepare` can pay twice, one stuck payment can stop every later run for days, and a country without calendar rows goes unpaid with no alert. Scripts report no errors and the rows are verbatim.

Derivation, from the requirement doc alone:

- One payment per schedule and period, under a unique key (FR2, EC1).
- A committed mark locks the request before it is sent, under the schedule's lock (EC2, EC5).
- A new key needs the old one refused or dead; unclear ones repeat, then are held (NFR3).
- Independent checks cover missing payments and the bank's list (EC1, EC2).

Objections:

- R1-1 | blocking | `prepare` writes `REFUSED` without checking the state, so a frozen worker overwrites `SENT`; a resend then pays under a new key while attempt 1 is unclear (NFR3; also D4). | Every state write checks, under a lock, the state it leaves; rerun the search with this step.
- R1-2 | blocking | One payment that always times out shuts the bank gate overnight (ten in a row); as the only `SENT` one it's every test, so all runs stop until day 6 (NFR2). | A stuck payment can neither shut a gate alone nor be its only test; the tax gate too.
- R1-3 | blocking | Pass and check both start from `calendar`. A country whose rows were never loaded has no run and no check: nobody is paid or told (EC1). | Detect missing calendar days before the run; say what a wrong date still hides.
- R1-4 | should-fix | Pay day moves from 25 to 5 on the 10th: this period "pays now, on its old day", but `mark` holds it, and `pay_day` no longer gives the 25th (FR2). | Say when that payment is created, its `day` and `run_at`.
- R1-5 | should-fix | `PUT` lists rhythm and person as changeable. A new rhythm gives new period keys, so one month can pay twice; FR1 allows only amount and pay day. | Refuse the other changes.
- R1-6 | should-fix | NFR4 rests on a 2-minute promotion, but nothing names who detects the failure, decides, and survives that zone. | Name the decider and its quorum.

Spot-checks:

- Search, 10 variants | reran | held, but omits `prepare`'s refusal; added, it pays twice
- Guard simulations | reran | held
- Hand run corrects `next_day` | reran | held
- Quorum commit, waiting lock | PostgreSQL docs | held
- Estimates | recomputed | held; 3,200 pairs/s unchecked

Verdict: revise

## Round 2

01/01/27 · design: `design_docs/payroll-autopay/rfc-draft.md`

Summary: All six round 1 objections are resolved, and nothing blocking is left. Each state change now checks the state it leaves, one stuck payment can't stop a run, and a missing calendar row is reported weeks ahead. Three should-fix gaps remain. Two rules disagree about a pay day changed before the first run, which leaves that wage blocked. Two slow dependencies have no answer. Kafka is rejected in a weaker form than the user's own answer gave it.

Derivation, unchanged:

- One payment per schedule and period, under a unique key (FR2, EC1).
- A committed mark locks the request before it is sent, under the schedule's lock (EC2, EC5).
- A new key needs the old one refused or dead; unclear ones repeat, then are held (NFR3).
- Independent checks cover missing payments and the bank's list (EC1, EC2).

Closed: R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, all resolved.

Objections:

- R2-1 | should-fix | Created 5 January with pay day 5, a schedule starts in February. Changed to 25, Pay days picks January, but the guard blocks periods before `first_period` (FR2). Moving `first_period` freely would repay months the script paid. | Say which rule wins, and when `first_period` may move.
- R2-2 | should-fix | The bank details system has no answer for down or slow: no gate covers it, and a timeout mustn't read as "no bank details" (EC4). "Or it slows" for the primary names no response either. | Give each one sentence.
- R2-3 | should-fix | Kafka loses because one slow call blocks its partition, but LLD2's own separate queue takes such payments out. | Name a cost that remains with that queue; cite LLD2 in Proposed Solution.
- R2-4 | nit | The guard serves no row, and the RFC never says why it exists. | Add its reason in a few words.

Spot-checks:

- Search: the design, two `prepare` variants, a bank that breaks its word | reran | held
- Stuck payment and gates | reran | held
- Changed pay day, 172,800 changes | reran | held, but leaves out `first_period`; my script with it found R2-1
- Guard, 744 payments | reran | held
- Quorum commit, no failure detection, partition keys | PostgreSQL 16 docs | held
- Two of three voters | `concepts/zookeeper.md` | held
- Slow call blocks a partition | `concepts/kafka.md` | held for the plain form
- Estimates | recomputed | held
- 3,200 pairs/s | not rerun | unchecked; 16 times the need
- Scripts, word counts, rows | run | held

Verdict: revise

## Round 3

01/01/27 · design: `design_docs/payroll-autopay/rfc-draft.md`

Summary: The design is ready. All four round 2 objections are resolved, and no round 1 fix has come undone. A changed pay day now brings back the month it can still meet, without repeating months the script paid. A timeout from the bank details system no longer reads as "no bank details", and the amended EC3 covers its outages. What remains are promises from outside that nobody has tested yet, and one missing dependency in the work table.

Derivation, unchanged:

- One payment per schedule and period, under a unique key (FR2, EC1).
- A committed mark locks the request before it is sent, under the schedule's lock (EC2, EC5).
- A new key needs the old one refused or dead; unclear ones repeat, then are held (NFR3).
- Independent checks cover missing payments and the bank's list (EC1, EC2).

Closed: R2-1, R2-2, R2-3, R2-4, all resolved.

Objections:

- R3-1 | nit | Launch depends only on Task 3, but without Task 4's API nobody can resend, settle or close a payment (FR5). | Add Task 4 to its dependencies.

Spot-checks:

- Changed pay day and `first_period`, 100,000 schedules in each of 16 cases | reran | held; the rules that must fail do
- Search of one payment, 12 variants | reran | held
- Tests of an empty account, the formula | reran | held to within one
- 3,200 pairs/s | reran on a fresh PostgreSQL 16, no standby | held, 3,440
- Kafka still needs a relay | `concepts/message-queues.md`, outbox | held
- 2.8 h behind another country's run | recomputed; `concepts/kafka.md` | held
- Rows, EC3 as amended | compared | held; the script's warning reads the row from before the amendment
- Scripts, word counts, 3 diagrams | run, looked at | held

Residual risks:

- The bank doesn't sign LLD3, or breaks it | people settle every unclear payment; a break can pay twice, seen only on the daily list.
- The 2-minute promotion is unmeasured | Task 5's zone drill takes longer, and NFR4's 5 minutes are missed.
- The bank's list may not match the script's payments to schedules | a payment missing from the import, then a changed pay day, can repeat a wage. Settle it before the first country's launch.
- A wrong holiday in the calendar | wages arrive late, and nothing reports it.

Unaddressed:

- R3-1

Verdict: approve-with-risks

## Editorial check 1

01/01/27 · design: `design_docs/payroll-autopay/rfc-draft.md` against `rfc-draft.pre-editorial.md`

Summary: The corrections keep the approved meaning. Launch now waits for the API as well, which closes the last open objection. The new question 5 states round 3's risk about the bank's list and the script's payments, and says to settle it before launch. The shorter sentences drop words, not rules. No sketch, diagram or requirement row changed.

Closed: R3-1, resolved.

Objections: none.

Spot-checks:

- Approved text is round 3's design | compared with commit 1daae84 | held, identical
- Every changed line is named in the log or is one of the auditor's six edits | word diff of the three files | held
- "One standby reachable" means a standby, not a voter | Evidence, most up-to-date standby | held
- 100 mark-and-record pairs/s against 3,200 | NFR1; Evidence | held, one unit on both sides
- "If runs get only 2.8 h" | 1,000,000 ÷ 100/s = 2.8 h | held, no time to spare
- Launch on Tasks 3 and 4 | Task 4 depends on Task 2, so all earlier work comes first | held
- Rows against the amended brief | script comparison | held; the EC3 warning reads the row from before the amendment
- RFC check, diagram check | run | held, 0 errors
- Word counts | run | held, 1,500 and 299

Verdict: approve
