# Review ledger: payroll-autopay

## Round 1

01/01/27 · design: `design-doc/payroll-autopay/design.md`

Summary: pending

Derivation, from the requirement doc alone:

- One payment row per schedule and period, under a unique key, so any trigger may create it twice and get one row (FR2, EC1).
- A committed mark, holding the key, amounts and bank details, comes before the first bank request and reads the schedule under a lock, so a change lands before it or misses it (EC2, EC5).
- A new key needs a recorded refusal or death of the old one; anything unclear repeats the old key, then is held on day 6, counted from the first request (NFR3).
- 1 million at 100 a second takes 2.8 hours, and at 20 a second 13.9 of the 33 hours to the cutoff, so the bank sets the pace and one database is enough (NFR1, NFR2).
- A separate check compares schedules owed with payments made, and the daily list with ours (EC1, EC2).
- Minimum parts: PostgreSQL with a synchronous standby in another zone, a timer, a worker pool that claims rows, an audit store outside the admins' reach.
