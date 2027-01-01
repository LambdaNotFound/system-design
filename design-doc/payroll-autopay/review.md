# Review ledger: payroll-autopay

## Round 1

01/01/27 · design: `design-doc/payroll-autopay/design.md`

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
