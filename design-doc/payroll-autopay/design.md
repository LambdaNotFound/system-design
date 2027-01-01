# RFC: Payroll Autopay

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Today a script takes tax off up to 1 million people's pay and sends each payment to the bank.

## Problem Statement

After a crash, the payroll team reruns it and risks paying twice, or stops and leaves people unpaid. Our database and the bank share no transaction, so a lost answer leaves it unclear whether money moved. The forcing question is how to pay every wage owed without repeating one the bank may have accepted.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A payroll admin can create a schedule that pays one person, who may have several, a gross amount in one currency every month, every two weeks or once, can change its amount and pay day or deactivate it for good, and can start a run by hand from its planned start on, where a pay date can be met until one hour before its cutoff, a one-time schedule whose pay date can't be met is refused, and a schedule added after its run began gets its payment at once (assumed). |
| FR2 | Each schedule owes one payment for each of its periods (a calendar month, two weeks counted from its first pay date, or its one time), whose bounds a changed pay day doesn't move, where a day that a month doesn't have means its last one, and a first or changed pay day that can't be met in the current period counts from the next, and the bank accepts that payment exactly once, in time for the money to be in the person's account on the pay date, or on the last working day before it in their country (assumed). |
| FR3 | Before a payment is sent, the tax that the tax service gives for the person's country is taken off and the person's bank details are read from the system that holds them, and the payment keeps its gross, tax and net amounts. |
| FR4 | The payroll team can page through the payments of the last 7 years to one person by date, and through the payments of one pay date that aren't paid, by their state, in lists that are at most 5 minutes old (assumed). |
| FR5 | The payroll team can send a refused payment again with the same amounts, where EC5 has locked them, and the bank details then on record, as an exception to EC5, or close it for good, also while it waits under EC3, and settle a payment held under NFR3 as paid, with the bank's reference, or send it again once the bank confirms that the old request is dead (assumed). |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** 1 million payments, even if all are in one country's run, are accepted within 5 hours of its start when the tax service and the bank take 100 a second, and 30 million payments a year are kept for 7 years (assumed). |
| NFR2 | **On time.** A run for each country and pay date starts at 08:00 two working days before the money is due, and 99.9% of its payments, not counting those refused under EC4, are accepted before the bank's cutoff at 17:00 one working day before, in that country's time, while the tax service and the bank each take at least 20 payments a second, as an exception to FR2 (assumed). |
| NFR3 | **Late over twice.** While it is unclear whether the bank accepted a payment, the system repeats the same request under the same key, tells the payroll team after an hour, and a day before the bank may forget the key stops and holds the payment for them, and no payment goes out under a new key before the bank has refused the old request or confirmed that it is dead, as an exception to FR2 (assumed). |
| NFR4 | **Surviving a failure.** Losing a machine or a zone loses nothing recorded, and a run goes on by itself within 5 minutes (assumed). |
| NFR5 | **Accountability.** Nobody on the payroll team, who are the payroll admins, can create or change a schedule that pays them, or send, settle or close a payment to them, and every change is recorded with who and when, where no admin can edit it, and listed daily for the payroll owner, who isn't an admin (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | The timer and an admin start the same run, or a run skips schedules or never starts: each payment is created once, and within an hour of the planned start, and hourly until the cutoff, the payroll team and the engineer on call are told of every schedule that is owed a payment and has none (assumed). |
| EC2 | The bank accepts a payment and its answer is lost, or the machine dies before recording it: the payment isn't made twice, and it shows as paid once the bank answers a repeat or has it on its daily list, which also turns a payment wrongly shown as refused or closed into a paid one, and the payroll team is told of every difference between that list and ours (assumed). |
| EC3 | The bank or the tax service is down or slow, or the company's account is short of money: payments wait and go out once that is over, under a new key if they were refused for lack of money, and the payroll team is told as soon as a run won't make its cutoff, as an exception to FR2, NFR1 and NFR2 (assumed). |
| EC4 | The bank refuses a payment for a reason other than EC3's, or the tax service refuses it, or the person has no bank details: it shows as refused with the reason, the payroll team is told, and nobody else's payment waits for it, as an exception to FR2 (assumed). |
| EC5 | An admin changes or deactivates a schedule after its payment was created: the change, also one of its pay day, reaches that payment if it is recorded before the payment is marked for its first request to the bank, which locks its amounts and bank details, and otherwise only later ones, as an exception to FR2 (assumed). |

### Out of Scope

- Tax rules, paying and filing tax, pay from hours worked, currency conversion, approvals, viewing rights, collecting and checking bank details.
- Countries where the bank can't promise LLD3.
- Payments sent back after acceptance: repaid outside.

## Estimates

- **Rate.** 1,000,000 ÷ 18,000 s = 56/s (NFR1, assumed). At 100/s a run takes 2.8 h of NFR2's 33; at 20/s, 13.9. So payments can wait out a 30 h outage.
- **Calls.** 100/s × 2 s (assumed) = 200 at once, so workers hold 200.
- **Database.** 100/s × 2 commits = 200/s; a 4-core machine without a standby did 3,200 pairs/s: one primary is enough.
- **Storage.** 30 million × 7 years × 1 KB (assumed) = 210 GB: one database.

## Proposed Solution

### Overview

This RFC defines a service that pays each owed wage at most once while the bank keeps LLD3's promises, and late when an answer stays unclear. PostgreSQL holds schedules, payments and work; servers run in three zones.

*Diagram: admins, API servers, the pass, workers, the watcher, PostgreSQL with copies in two more zones, the tax service, the bank details system, the bank and its daily list.*

Two deep dives: Paying Once, where wages double, and Runs That Skip Nobody, where they get lost.

### API

Touching one's own pay gets `403` (NFR5).

- `PUT /schedules/{id}`, an ID the client picks: person, gross, currency, rhythm, pay day (FR1). Repeats change nothing. Changes need the `version` seen, else `409`. A one-time date that can't be met gets `422` and the earliest one. `DELETE` deactivates.
- `POST /runs/{country}/{pay_date}`: `409` before its planned start. Creates what's missing, except the caller's own.
- `GET /people/{id}/payments?after=`; `GET /payments?pay_date=&state=&after=`, unpaid ones. 100 a page (FR4).
- `POST /payments/{schedule}/{period}/resend`, `/settle`, `/close` (FR5), with the `version` seen, so a second click gets `409`. Held payments need the bank's reference.

Gross is a positive whole number of the smallest unit (LLD1), else `400`. Each change commits with an insert-only `changes` row, mailed daily to the payroll owner (NFR5).

### Data model and storage

Access patterns: due schedules, work by cutoff, a person's payments, a date's unpaid ones.

```text
schedules  id; person, country, gross, currency, rhythm, pay_day,
           first_period, next_day, active, version
           index (country, next_day)
payments   (schedule, period); person, pay_date, state, reason,
           gross, tax, net, version
           index (person, pay_date), (pay_date, state) where unpaid
attempts   (schedule, period, n); bank details, sent_at, result, bank_ref
work       (schedule, period); cutoff, run_at; index (cutoff, run_at)
```

`period` is the period's first day: one payment each, whatever the pay day becomes (FR2). Old years drop as partitions.

LLD1 fixes PostgreSQL. Commits wait for a standby in another zone, promoted within 2 minutes (assumed, NFR4). Lists read a copy, or the primary if it lags 5 minutes (FR4).

### Paying Once

A worker's steps (FR2, FR3):

```text
claim    lock due rows, earliest cutoff first, skipping locked ones;
         run_at = now + 60 s
prepare  read schedule and version; get tax and bank details;
         tax refused, details missing or net below 1: REFUSED (EC4)
mark     lock schedule, then payment; active, same version, WAITING?
         store amounts, attempt n, bank details; SENT; commit
send     key = schedule/period/n
record   accepted           PAID
         refused, no money  WAITING
         other refusal      REFUSED
         anything else      stay SENT, retry within 10 minutes
```

**The mark precedes the call.** Whoever finds a payment `SENT` repeats attempt n exactly, and the bank returns its first result (LLD3), so two workers on one payment are safe.

```mermaid
sequenceDiagram
    participant A as Worker A
    participant D as PostgreSQL
    participant K as Bank
    participant B as Worker B
    A->>D: claim payment s7/2027-01
    Note over A: gets tax and bank details
    A->>D: mark: schedule still version 3?<br/>amounts, attempt 1, SENT
    D-->>A: committed in two zones
    A->>K: pay, key s7/2027-01/1
    K->>K: accepts
    Note over A: dies before the answer
    Note over D: 60 s pass, the row is due again
    B->>D: claim
    D-->>B: SENT, attempt 1 and its content
    B->>K: the same request, key s7/2027-01/1
    K-->>B: accepted, the first result
    B->>D: record: PAID, work row deleted
```

**A change races the mark (EC5).** Both lock the schedule. After a change the version differs, so the worker prepares again; a deactivation closes the payment. Later changes reach only later payments.

**A new key needs a refusal (NFR3).** Attempt n+1 needs n refused or confirmed dead; a timeout is neither. It keeps locked amounts and skips the version check. After a money shortage it follows by itself (EC3); `resend` reads new bank details (FR5).

**Hold.** Six days after the mark the payment is `HELD`; the seventh is slack for a frozen worker's request.

```mermaid
stateDiagram-v2
    [*] --> WAITING: created
    WAITING --> SENT: mark
    SENT --> PAID: accepted
    SENT --> WAITING: refused, no money
    SENT --> REFUSED: refused
    WAITING --> REFUSED: tax refused,<br/>no bank details,<br/>or net of 0 or less
    SENT --> HELD: 6 days
    HELD --> PAID: settled, or on the bank's list
    HELD --> WAITING: bank says it is dead
    REFUSED --> WAITING: resend
    REFUSED --> CLOSED: close
    WAITING --> CLOSED: deactivated before the mark,<br/>or closed after a refusal
    REFUSED --> PAID: on the bank's list
    CLOSED --> PAID: on the bank's list
```

**Pros:** a search of every step order for one payment found no double (Appendix). **Cons:** unclear payments can be days late.

### Runs That Skip Nobody

A run is one country's payments for one pay date. Two rules find who is owed, one checking the other (EC1):

```text
pass   every minute, any server, 1,000 schedules a transaction:
       lock those whose next_day's run has started, skipping locked ones;
       insert payments and work rows (LLD1); advance next_day
check  45 minutes after a run's start, then hourly to its cutoff:
       from rhythm and pay_day, never next_day,
       list schedules owed a payment without one
```

```mermaid
sequenceDiagram
    participant T as Server 1
    participant H as Server 2
    participant D as PostgreSQL
    participant W as Watcher
    participant P as Payroll team, on-call
    T->>D: pass: lock 1,000 due schedules
    H->>D: pass: lock the next 1,000
    H->>D: payments, work rows, next_day, commit
    Note over T: dies, its transaction rolls back
    Note over D: its 1,000 are still due
    H->>D: pass: takes them too
    W->>D: 08:45, check: who is owed and has none?
    D-->>W: 500 schedules with a wrong next_day
    W->>P: alert with the list
    P->>H: start the run by hand
    H->>D: insert what the check lists, the 500
```

A batch commits whole or stays due, and the unique key refuses doubles. In a test with one pass killed, 1 million schedules got one payment each within 20 s.

**Pay days.** A new one counts from the first period it can still meet whose payment isn't locked, and moves that payment; an earlier unpaid period gets its payment now, on its old day (FR2). A schedule added to a started run is paid at once (FR1).

**Pros:** nothing to resume. **Cons:** a wrong `next_day` hides for 45 minutes.

### Gates

All claims share one rate, at most 100/s, halved on timeouts and climbing back. Ten failures in a row, or one refusal for lack of money, shut a dependency's gate; each minute a different payment tests it, until one succeeds (EC3). `SENT` payments need only the bank's.

### Watcher

Each minute it alerts if the payments left won't fit before a cutoff at the measured rate, or at 100/s while a gate is shut (EC3). It reports refusals, holds and payments unclear for an hour (NFR3). Daily, unpaid payments on the bank's list become `PAID`, unless a newer attempt is out, and every difference is reported (EC2).

## Alternatives Considered

### Paying Once

**Chosen:** Commit the attempt before the call, then repeat its key.

- **Ask the bank for the payment's state.** Pro: a question moves no money. Con: "not found" may mean "not yet", so a new request can pay twice (NFR3).
- **A workflow engine such as Temporal.** Pro: built-in retries and 6-day timer. Con: its history is a second store, and EC5 needs check and mark in one commit.

### Runs That Skip Nobody

**Chosen:** A stored next date drives runs; a check works from the rhythm.

- **One query for both.** Pro: no stored date to go stale. Con: its mistakes skip people and hide them from the check (EC1).

### Work queue

**Chosen:** A `work` table in the same database.

- **Kafka split by schedule, with an outbox (LLD2).** Pro: far more throughput. Con: one slow call holds up its partition (EC4), and earliest cutoff first needs a table anyway.

## Failure Modes and Observability

Five failure modes matter:

- **The bank or tax service is down or slow.** Payments wait; forecasts name lost cutoffs.
- **The primary's zone dies, or it slows.** Unmarked payments wait; claims go on after promotion and 60 s (NFR4).
- **A run or the check stops.** The check finds missing payments; its silence raises an alarm.
- **The bank breaks a promise.** A wage may be paid twice; the list shows it later.
- **A stolen admin login.** A one-time schedule can be paid before the owner's mail: accepted in scoping.

Metrics that track:

- Acceptance rate, forecast, shut gates, payments by state and age.

## Open Questions

1. **Will the bank sign LLD3?** Current design: assumed. If not, people settle every unclear payment.
2. **Is the cutoff 17:00 one working day before?** Current design: assumed. Near 2.8 h, the bank must be faster.
3. **Who repays what the bank sends back?** Current design: assumed the payroll team.
4. **Who supplies holidays and countries?** Current design: assumed a bought calendar and the bank details system. Movers need a new schedule.
5. **Can payments be taxed alone?** Current design: assumed. If not, one person's go together.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Paying Once | Claim to hold (FR2, FR3, NFR3, EC4, EC5). | **Bank** (external, LLD3) |
| 2 | Runs | Pass, check, pay days (FR1, NFR2, EC1). | Task 1 |
| 3 | Gates, watcher | Forecast, bank's list (NFR1, EC2, EC3). | Task 1 |
| 4 | API | Lists, team actions, changes (FR1, FR4, FR5, NFR5). | Task 2 |
| 5 | Launch | Kill a zone (NFR4); start where the script stops. | Task 3 |

## Appendix

**Other tables:**

```text
calendar   (country, day); pay_date (the last working day), start, cutoff
changes    who, when, before, after
gates      dependency; open, rate, next_test
```

**What one payment's search covered:** two workers that die at any step, late requests, lost answers, a schedule change, resend, close, hold and the bank's list, up to three attempts. Four broken variants each failed it: a new key per try, a timeout read as a refusal, a resend without the bank's word, and a mark without the version check.

## References

- [PostgreSQL 16: Concurrency Control](https://github.com/postgres/postgres/blob/2caa85f4aae689e6f6721d7363b4c66a2a6417d6/doc/src/sgml/mvcc.sgml), how a mark that waits for a change sees the new row.
- [PostgreSQL 16: High Availability](https://github.com/postgres/postgres/blob/2caa85f4aae689e6f6721d7363b4c66a2a6417d6/doc/src/sgml/high-availability.sgml), what a synchronous commit promises.
- [Idempotency](../../concepts/idempotency.md), keys for work outside the database.
- [Message queues](../../concepts/message-queues.md) and [Kafka](../../concepts/kafka.md), the rival queue.
- [Temporal](../../concepts/temporal.md), the rival engine.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The mark, repeat and resend rules never pay twice, never show an unpaid payment as paid, and give every change recorded before the mark its effect, while the bank keeps LLD3 | Exhaustive search in scratch, 284,865 states: one payment, 2 workers that die at any step, delayed requests, lost answers, a change, resend, close, hold, bank's list, 3 attempts; no violation. Limits: the 7 days are modelled as the hold, not as a clock, and a lost mark after a failover isn't in it | observed |
| Four broken variants fail the same search | Same script: a new key per try, a timeout read as a refusal and a resend without the bank's word each paid twice; a mark without the version check ignored a recorded change | observed |
| A mark that waits on a schedule change sees the new version | PostgreSQL 16 docs, Concurrency Control, `mvcc.sgml` lines 335 to 356 at commit 2caa85f, read 01/01/27; and a run on PostgreSQL 16.15: the waiting `SELECT ... WHERE version=1 FOR SHARE` returned no row | observed |
| A synchronous commit is acknowledged only once a standby has it, though others may see it earlier | PostgreSQL 16 docs, High Availability, `high-availability.sgml`, Basic Configuration and Planning for High Availability, at commit 2caa85f, read 01/01/27 | observed |
| Even a mark lost that way comes back under the same key, since the key is schedule, period and attempt number | follows from the row above, the key's form and LLD3 | inferred |
| Passes that overlap, stop or are killed create each payment once | PostgreSQL 16.15 run: one pass stopped after 300 batches, two more at once with one killed, then a last pass: 1,000,000 payments for 1,000,000 schedules, 5.3 s + 12.5 s | observed |
| The check reads 1 million schedules in seconds | same database: the anti-join took 2.6 s | observed |
| 3,200 mark-and-record pairs/s | `pgbench`, 20 clients, 4 cores, 15 s: 3,237 a second, 6.2 ms each; no standby, so each commit will take longer in production | observed |
| A commit across zones costs milliseconds | `concepts/capacity-numbers.md`: 1 to 2 ms between zones, 5 to 15 ms a commit | assumed |
| 56/s needed; 2.8 h at 100/s; 13.9 h at 20/s; 30 h outage | 1,000,000 ÷ (5 × 3,600) = 55.6; ÷ 100 = 10,000 s; ÷ 20 = 50,000 s; 33 - 2.8 = 30.2; from NFR1 and NFR2, both assumed | assumed |
| 33 hours from start to cutoff | NFR2: 08:00 to 17:00 the next working day = 24 + 9, more over a weekend | inferred |
| 200 calls at once | 100/s (NFR1) × 2 s; the bank's and tax service's answer times are none yet, measure in their test systems | assumed |
| 210 GB | 30 million × 7 (NFR1) × 1 KB for payment, attempt and indexes; the test's `payments` table took 172 bytes a row with its indexes, before attempts and amounts | assumed |
| A standby is promoted within 2 minutes | none yet; Task 5's zone drill measures it. 2 min + 60 s leaves 2 of NFR4's 5 minutes | assumed |
| A unique key on a partitioned table must include the partition key, so `period` is in both | PostgreSQL 16 docs, `ddl.sgml` lines 4222 to 4226 at commit 2caa85f, read 01/01/27 | observed |
| One slow call holds up a Kafka partition | `concepts/kafka.md`, Trade-offs and variants | observed |
| A lookup that finds nothing may mean not yet | `scoping-interview.md`, 3.8; LLD3 names no lookup | inferred |
| Temporal keeps its own history store | `concepts/temporal.md` | observed |
| People settle every unclear payment without the key | `scoping-interview.md`, 3.8 and SO1 | observed |
| Gate limits: ten failures, one test a minute, halved rate | none yet; tune against the bank's test system | assumed |

## Revision log

- R0: first draft. Deep dives: Paying Once, Runs That Skip Nobody. Kafka dropped under LLD2. 1,499 words.

## Objection responses
