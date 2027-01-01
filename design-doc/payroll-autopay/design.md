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

- **Rate.** 1,000,000 ÷ 18,000 s = 56/s (NFR1, assumed). At 100/s a run takes 2.8 h of NFR2's 33; at 20/s, 13.9. Payments can wait out a 30 h outage.
- **Calls.** 100/s × 2 s (assumed) = 200 at once, so workers hold 200.
- **Database.** 100/s × 2 commits = 200/s; a 4-core machine without a standby did 3,200 pairs/s: one primary is enough.
- **Storage.** 30 million × 7 years × 1 KB (assumed) = 210 GB: one database.

## Proposed Solution

### Overview

This RFC defines a service that pays each owed wage at most once while the bank keeps LLD3's promises, and late when an answer stays unclear. PostgreSQL holds everything; servers run in three zones.

*Diagram: admins, API servers, the pass, workers, the watcher, PostgreSQL with copies in two more zones, the tax service, the bank details system, the bank and its daily list.*

Two deep dives: Paying Once, where wages double, and Runs That Skip Nobody, where they get lost.

### API

Acting on one's own schedule or payment gets `403` (NFR5); starting a run doesn't.

- `PUT /schedules/{id}`, an ID the client picks: person, gross, currency, rhythm, pay day (FR1). Repeats change nothing. Changes need the `version` seen, else `409`. A one-time date that can't be met gets `422` and the earliest one. `DELETE` deactivates, naming a locked payment that will still go out unless closed (EC5).
- `POST /runs/{country}/{pay_date}`: `409` before its planned start. Creates what's missing and corrects each `next_day`.
- `GET /people/{id}/payments?after=`; `GET /payments?pay_date=&state=&after=`, unpaid ones. 100 a page (FR4).
- `POST /payments/{schedule}/{period}/resend`, `/settle`, `/close` (FR5), with the `version` seen, else `409`. Held payments need the bank's reference.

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
work       (schedule, period); sent, cutoff, run_at
           index (sent, cutoff, run_at)
```

`period` is the period's first day, whatever the pay day becomes (FR2).

LLD1 fixes PostgreSQL. A commit waits for either one of two standbys in two other zones, so losing one stops nothing; the most up-to-date one is promoted, and the old primary can't commit alone. Promotion takes 2 minutes (assumed, NFR4), after the other leaves the old primary. Lists read a copy, or the primary if it lags 5 minutes (FR4).

### Paying Once

A worker's steps (FR2, FR3):

```text
claim    lock due rows, repeats first, then earliest cutoff,
         skipping locked ones; run_at = now + 60 s
prepare  read schedule and version; get tax and bank details;
         tax refused, no bank details, or net is zero or less:
         REFUSED with that reason (EC4)
mark     lock schedule, then payment; active, same version, WAITING?
         store amounts, attempt n, bank details; SENT; commit
send     key = schedule/period/n
record   changes the payment only if attempt n is still its latest
         and the payment is SENT; an unclear answer is
         retried within 10 minutes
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

**A change races the mark (EC5).** Both lock the schedule. A changed version sends the worker back to prepare; a deactivation closes the payment.

**A new key needs a refusal (NFR3).** Attempt n+1 needs n refused or confirmed dead; a timeout is neither. It keeps locked amounts and skips the version check; `resend` reads new bank details (FR5).

```mermaid
stateDiagram-v2
    [*] --> WAITING: created
    WAITING --> SENT: mark
    SENT --> PAID: accepted,<br/>or on the bank's list
    SENT --> WAITING: refused, no money
    SENT --> REFUSED: refused
    WAITING --> REFUSED: tax refused,<br/>no bank details,<br/>or net is zero or less
    SENT --> HELD: 6 days<br/>after the mark
    HELD --> PAID: settled, or on the bank's list
    WAITING --> PAID: on the bank's list,<br/>after a refusal
    HELD --> WAITING: bank says it is dead
    REFUSED --> WAITING: resend
    REFUSED --> CLOSED: close
    WAITING --> CLOSED: deactivated<br/>before the mark,<br/>or closed after a refusal
    REFUSED --> PAID: on the bank's list
    CLOSED --> PAID: on the bank's list
```

**Pros:** an exhaustive search of one payment found no double (Appendix). **Cons:** unclear payments can be days late.

### Runs That Skip Nobody

One rule finds who is owed; another checks it (EC1):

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
    H->>D: insert what the check lists, the 500,<br/>and correct their next_day
```

**Pay days.** A new one counts from the first period it can still meet whose payment isn't locked, and moves that payment; an earlier unpaid period gets its payment now, on its old day (FR2). A schedule added to a started run gets its payment within a minute (FR1's "at once").

**Pros:** nothing to resume. **Cons:** a wrong `next_day` hides for 45 minutes.

### Gates

Each new payment makes one call to each service, so one rate covers both: at most 100/s, halved on timeouts or "too many requests". Workers take permits in small groups from a `gates` row.

Repeated failures, or one refusal for lack of money, shut a gate, and each minute one payment tests it (EC3, Appendix). For money it is the same payment, under a new key each time, unless it's closed or refused for another reason. Up to 200 already sent stay locked.

### Watcher

Each minute it alerts if a cutoff won't be met at the measured rate, or 100/s while a gate is shut (EC3). It reports refusals, holds and payments unclear for an hour (NFR3). Daily, unpaid payments on the bank's list become `PAID`, unless a newer attempt is out, and every difference is reported (EC2).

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

- **Kafka split by schedule (LLD2).** Pro: far more throughput. Con: one slow call holds up its partition (EC4).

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
4. **Who supplies holidays and countries?** Current design: assumed a bought calendar and the bank details system. A mover's old schedule must be deactivated, or both pay.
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
gates      name; open, rate, test payment, next_test
           payments and attempts are split by period; old years are dropped
```

**Gates:**

| Gate | Shut by | Blocks | Tested with | Opened by |
| --- | --- | --- | --- | --- |
| Tax service | 10 timeouts or errors in a row | new payments | a waiting payment, no mark | an answer |
| Bank | the same | every request | a `SENT` payment under its old key, or one new mark if there is none | an answer |
| Money | one refusal for lack of money | new marks | the payment last refused for it | an acceptance |

**Smaller choices turned down:**

- **Testing an empty account with a different payment each minute.** Pro: one large payment can't keep the gate shut. Con: each refusal locks another payment's amounts against later changes (EC5).
- **A hand-started run that leaves out the caller's own payment.** Pro: nobody sets off their own pay. Con: if the caller's own `next_day` is wrong, the next pass doesn't create that payment either, and creating one isn't sending it (NFR5).

**What one payment's search covered:** two workers that die at any step, late requests, lost answers, a schedule change, resend, close, hold and the bank's list, up to three attempts. Five broken variants each failed it: a new key per try, a timeout read as a refusal, a resend without the bank's word, a late answer recorded after a newer attempt, and a mark without the version check.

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
| The mark, repeat and resend rules never pay twice, never show an unpaid payment as paid, and give every change recorded before the mark its effect, while the bank keeps LLD3 | Exhaustive search in scratch, 284,865 states: one payment, 2 workers that die at any step, delayed requests, lost answers, a change, resend, close, hold, bank's list, 3 attempts; no violation. `record` is modelled with its condition, attempt n still the latest and the payment `SENT` (rerun 01/01/27). Limits: the 7 days are modelled as the hold, not as a clock, and a lost mark after a failover isn't in it | observed |
| Five broken variants fail the same search | Same script: a new key per try, a timeout read as a refusal and a resend without the bank's word and a late answer recorded without the attempt check each paid twice; a mark without the version check ignored a recorded change | observed |
| A mark that waits on a schedule change sees the new version | PostgreSQL 16 docs, Concurrency Control, `mvcc.sgml` lines 335 to 356 at commit 2caa85f, read 01/01/27; and a run on PostgreSQL 16.15: the waiting `SELECT ... WHERE version=1 FOR SHARE` returned no row | observed |
| A synchronous commit is acknowledged only once a standby has it, though others may see it earlier | PostgreSQL 16 docs, High Availability, `high-availability.sgml`, Basic Configuration and Planning for High Availability, at commit 2caa85f, read 01/01/27 | observed |
| Even a mark lost that way comes back under the same key, since the key is schedule, period and attempt number | follows from the row above, the key's form and LLD3 | inferred |
| Passes that overlap, stop or are killed create each payment once | PostgreSQL 16.15 run: one pass stopped after 300 batches, two more at once with one killed, then a last pass: 1,000,000 payments for 1,000,000 schedules, 5.3 s + 12.5 s | observed |
| A hand-started run that doesn't correct `next_day` leaves the same people out again | PostgreSQL 16.15 run, 200,000 schedules, 500 with a wrong `next_day`: the pass missed 500; a run by hand without the correction filled them, and the next period missed the same 500; with the correction the period after missed 0, and no period was paid twice | observed |
| Starting a run that includes one's own payment doesn't break NFR5 | NFR5 names changing one's own schedule, and sending, settling and closing one's own payment; `loop.md` D1, F | inferred |
| Net of zero or less is a refusal with its own reason | EC4 doesn't name it; the staff engineer accepted it for the user, `loop.md` D1, G | assumed |
| The check reads 1 million schedules in seconds | same database: the anti-join took 2.6 s | observed |
| 3,200 mark-and-record pairs/s | `pgbench`, 20 clients, 4 cores, 15 s: 3,237 a second, 6.2 ms each; no standby, so each commit will take longer in production | observed |
| A commit that waits for either of two standbys goes on when one is lost | PostgreSQL 16 docs, High Availability, `high-availability.sgml` lines 1224 to 1229 and 1313 to 1318 at commit 2caa85f, read 01/01/27: a quorum commit waits for at least the requested number, and the other standbys keep the role if one fails | observed |
| The most up-to-date standby has every acknowledged commit, and the old primary can't commit alone; it could still commit with the second standby, so that one leaves it before the promotion | follows from the row above: each acknowledged commit is on one of the two, and after the move neither answers the old primary. Losing a zone and the other standby together is outside NFR4 | inferred |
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
| Gate limits: ten failures, one test a minute, halved rate, permits in small groups | none yet; tune against the bank's test system | assumed |
| One rate is enough for both services | FR3 and the steps of Paying Once: a new payment calls each once, a repeat only the bank, so neither gets more calls than permits | inferred |
| Up to 200 payments are locked when the account is found empty, and the test locks no more | 200 calls at once, from the row above on the 2 s answer; the test repeats a locked payment | assumed |

## Revision log

- R0: first draft. Deep dives: Paying Once, Runs That Skip Nobody. Kafka dropped under LLD2. 1,499 words.
- C1: revised to D1. Overview; API (403, `DELETE` names a locked payment, a hand-started run keeps the caller's own payment and corrects `next_day`); Data model and storage (two standbys, either one; `work.sent`, so that claims take repeats first); Paying Once (claim order, refusal reasons, `record`'s condition, two state arrows; the hold on day 6 now only in the state diagram, to fit the budget); Runs That Skip Nobody (within a minute, the diagram's last step); Gates (one rate in permits, the same payment tests an empty account); Alternatives Considered and Appendix (gates table, the two replaced options, the fifth variant); Estimates, Watcher, Open Questions, Evidence. The search had already modelled `record`'s condition, so its text was missing; the variant without the attempt check, added now, pays twice. No requirement broken. 1,499 words.

## Objection responses
