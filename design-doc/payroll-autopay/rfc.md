# RFC: Payroll Autopay

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Today a script taxes up to 1 million people's pay and sends it to the bank.

## Problem Statement

After a crash, the payroll team reruns the script and risks paying twice, or stops and leaves people unpaid. Our database and the bank share no transaction, so a lost answer hides whether money moved. The forcing question is how to pay every wage owed without repeating one the bank may have accepted.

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
| EC3 | The bank, the tax service or the bank details system is down or slow, or the company's account is short of money: payments wait and go out once that is over, under a new key if they were refused for lack of money, and the payroll team is told as soon as a run won't make its cutoff, as an exception to FR2, NFR1 and NFR2 (assumed). |
| EC4 | The bank refuses a payment for a reason other than EC3's, or the tax service refuses it, or the person has no bank details: it shows as refused with the reason, the payroll team is told, and nobody else's payment waits for it, as an exception to FR2 (assumed). |
| EC5 | An admin changes or deactivates a schedule after its payment was created: the change, also one of its pay day, reaches that payment if it is recorded before the payment is marked for its first request to the bank, which locks its amounts and bank details, and otherwise only later ones, as an exception to FR2 (assumed). |

### Out of Scope

- Tax rules, paying and filing tax, pay from hours worked, currency conversion, approvals, viewing rights, collecting and checking bank details.
- Countries where the bank can't promise LLD3.
- Payments sent back after acceptance: repaid outside.

## Estimates

- **Rate.** 1,000,000 ÷ 18,000 s = 56/s (NFR1, assumed). At 100/s a run takes 2.8 h of NFR2's 33; at 20/s, 13.9.
- **Calls.** 100/s × 2 s (assumed) = 200 workers.
- **Database.** 100 mark-and-record pairs/s; 4 cores without a standby did 3,200: one primary.
- **Storage.** 30 million × 7 years × 1 KB (assumed) = 210 GB: one database.

## Proposed Solution

### Overview

This RFC defines a service that pays each owed wage at most once while the bank keeps LLD3's promises, and late when an answer stays unclear, from three zones.

Every payment passes through one database:

```mermaid
flowchart TB
  admins(["Payroll admins<br/>and payroll team"]):::external
  api("API servers")
  pass("Pass<br/>each minute")
  db[("PostgreSQL primary<br/>schedules, payments,<br/>attempts, work")]:::store
  voters("Three voters<br/>one a zone")
  standby[("Two standbys<br/>in other zones")]:::store
  workers("Workers")
  lookup["Tax service,<br/>bank details system"]:::external
  bank["Bank"]:::external
  watcher("Watcher")

  admins -->|schedules,<br/>resend, close| api
  api --> db
  pass ==>|1: payments due,<br/>with work rows| db
  voters -.->|two agree:<br/>promote| standby
  db -->|either one confirms<br/>each commit| standby
  db <==>|2: claim,<br/>4: mark, 6: record| workers
  db -.->|owed, unpaid,<br/>unclear| watcher
  workers -->|3: tax,<br/>account| lookup
  workers ==>|5: pay, one key<br/>an attempt| bank
  bank -.->|daily list| watcher
  watcher -.->|alerts| admins

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
```

- **Blue:** servers. **Green:** stores. **Gray:** outside.
- **Thick:** a payment's path, numbered. **Dashed:** checking and recovery.

Deep dives: Paying Once, where wages double, and Runs That Skip Nobody, where they vanish.

### API

Acting on one's own schedule or payment gets `403`, except starting a run (NFR5).

- `PUT /schedules/{id}`, client-picked ID: person, gross, currency, rhythm, pay day. Repeats change nothing. Only gross and pay day can change later (FR1), else `422`. Changes and team actions need the `version` seen, else `409`. An unmeetable one-time date gets `422` with the earliest one. `DELETE` deactivates, naming a locked payment that still goes out unless closed (EC5).
- `POST /runs/{country}/{pay_date}`: `409` before its planned start. Fills gaps, corrects `next_day`.
- `GET /people/{id}/payments?after=`; `GET /payments?pay_date=&state=&after=`, unpaid ones. 100 a page (FR4).
- `POST /payments/{schedule}/{period}/resend`, `/settle`, `/close` (FR5). Held payments need the bank's reference.

Gross is a positive whole number of smallest units (LLD1), else `400`. Each change commits an insert-only `changes` row, mailed daily to the owner (NFR5).

### Data model and storage

Reads: due schedules, work by cutoff, a person's payments, a date's unpaid ones.

```text
schedules  id; person, country, gross, currency, rhythm, pay_day,
           first_period, next_day, active, version
           index (country, next_day)
payments   (schedule, period); person, day, pay_date, state,
           reason, gross, tax, net, version
           index (person, pay_date), (pay_date, state) where unpaid
attempts   (schedule, period, n); bank details, sent_at, result, bank_ref
work       (schedule, period); sent, cutoff, run_at
           index (sent, cutoff, run_at)
```

`period`, fixed, is the period's first day, or a one-time schedule's first pay date (FR2). `day`, before weekend and holiday moves, comes from `pay_day`, never `next_day`.

LLD1 requires PostgreSQL; its `work` table replaces LLD2's queues. A commit waits for either of two standbys in other zones. Once two of three voters, one per zone, agree the primary is gone, both standbys stop following it, so it can't commit; the most up-to-date takes over within 2 minutes (assumed, NFR4). With one standby reachable, a person decides. Lists read a copy or, if it lags 5 minutes, the primary (FR4).

### Paying Once

A worker's steps (FR2, FR3):

```text
claim    lock due, unlocked rows, repeats first, then earliest
         cutoff; run_at = now + 60 s
prepare  read schedule, payment, versions; guard the day (Appendix);
         get tax, bank details; refuse (EC4) on a "no" or "none",
         never a timeout; only from WAITING, same versions
mark     lock schedule, then payment; WAITING, active, same versions?
         store amounts, attempt n, bank details; SENT; commit
send     key = schedule/period/n
record   accepted, any attempt: PAID, from any state; alert if it
                  isn't the latest or was recorded refused
         refused, latest: only from SENT; WAITING if no money,
                  else REFUSED
         unclear: stay SENT
```

**Every state change** locks the payment, checks the state it leaves, raises its version and changes the work row, in one commit.

**The mark precedes the call.** Whoever finds `SENT` repeats attempt n exactly and gets the bank's first result (LLD3).

```mermaid
sequenceDiagram
    participant A as Worker A
    participant D as PostgreSQL
    participant K as Bank
    participant B as Worker B
    A->>D: claim payment s7/2027-01
    Note over A: gets tax and bank details
    A->>D: mark: same versions?<br/>amounts, attempt 1, SENT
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

**A change that wins the schedule's lock (EC5)** makes the worker prepare again.

**Attempt n+1 needs every earlier one refused or confirmed dead (NFR3),** which the mark, `resend` and `close` check. It keeps locked amounts, skips the schedule's checks, and after `resend` takes new bank details (FR5).

**Hold.** Repeats stop on day 6, leaving a frozen worker's request a day before the key expires.

```mermaid
stateDiagram-v2
    any: any state
    [*] --> WAITING: created
    WAITING --> SENT: mark
    SENT --> WAITING: refused, no money,<br/>retried within 10 minutes
    SENT --> REFUSED: refused
    WAITING --> REFUSED: tax refused,<br/>no bank details,<br/>or net is zero or less
    SENT --> HELD: unclear for 6 days,<br/>repeated within 10 minutes
    HELD --> WAITING: bank says it is dead
    REFUSED --> WAITING: resend
    REFUSED --> CLOSED: close
    WAITING --> CLOSED: deactivated<br/>before the mark,<br/>or closed after a refusal
    any --> PAID: accepted,<br/>or settled from HELD
```

**Pros:** an exhaustive one-payment search found no double while LLD3 holds (Appendix). **Cons:** unclear payments can be days late.

### Runs That Skip Nobody

One rule pays; another checks (EC1):

```text
pass   every minute (FR1), any server, 1,000 schedules a transaction:
       lock unlocked ones whose next_day's run has started;
       insert payments and work rows (LLD1); advance next_day
check  45 minutes after a run's start, then hourly to its cutoff:
       in code of its own, never next_day,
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

**Pay days.** A new one counts from the first period it can still meet whose payment isn't locked, and moves that payment and its `run_at`. That period can precede `first_period`, moving it back, only until a payment is locked. The change creates the payment of an earlier period still owed, for its old day and run (FR2).

**Pros:** nothing to resume. **Cons:** a wrong `next_day` hides for 45 minutes; a wrong holiday fools pass and check, paying late unseen.

### Gates

One rate covers all outside calls: at most 100/s, halved when 10% time out or get `429`. Ten failures in a row shut a gate; each minute another payment tests it (EC3, Appendix). Only first tries count, so no stuck payment shuts or slows it. One country's failures can shut a gate for all.

### Watcher

Each minute it alerts if a cutoff won't be met at the measured rate, or 100/s until a shut gate's rate has climbed back (EC3). It reports refusals, holds, payments unclear for an hour (NFR3), gross waiting per currency, and countries in use missing a calendar row in the next 60 days (EC1). Daily, the bank's list goes through `record`; every difference is reported (EC2).

## Alternatives Considered

### Paying Once

**Chosen:** Commit the attempt before the call, then repeat its key.

- **Ask the bank for its state.** Pro: a question moves no money. Con: "not found" may mean "not yet", so a new request can pay twice (NFR3).

### Runs That Skip Nobody

**Chosen:** A stored next date for runs; the rhythm for the check.

- **One query for both.** Pro: no stored date to go stale. Con: its mistakes skip people and blind the check (EC1).

### Work queue

**Chosen:** A PostgreSQL `work` table.

- **Kafka split by schedule, failing payments in a second queue (LLD2).** Pro: more throughput. Con: LLD1 still needs the `work` rows, plus a relay, and a wage added an hour before its cutoff can wait 2.8 h behind another country's run (FR1, FR2).

## Failure Modes and Observability

Five modes matter:

- **An outside service is down or slow.** Payments wait (EC3).
- **The primary's zone dies.** Claims go on after promotion and 60 s (NFR4). If it only slows, the forecast alerts and on-call promotes a standby.
- **A run or the check stops.** The check finds missing payments; its silence raises an alarm.
- **The bank breaks LLD3.** A newer attempt already sent may also pay; only the daily list shows it.
- **A stolen admin login.** Accepted: one-time pay goes out before the owner's mail.

Metrics that track:

- Acceptance rate, forecast, shut gates, payments by state and age.

## Open Questions

1. **Will the bank sign LLD3?** Current design: assumed. If not, people settle every unclear payment.
2. **Is the cutoff 17:00 one working day before?** Current design: assumed. If runs get only 2.8 h, the bank must be faster.
3. **Who supplies holidays and countries?** Current design: assumed a bought calendar and the bank details system. A mover's old schedule must be deactivated, or both pay.
4. **Can payments be taxed alone?** Current design: assumed. If not, one person's go together.
5. **Does the bank's list match the script's payments?** Current design: assumed. Settle it before launch: one not loaded can pay twice.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Paying Once | Claim to hold (FR2, FR3, NFR3, EC4, EC5). | **Bank** (external, LLD3) |
| 2 | Runs | Pass, check, pay days (FR1, NFR2, EC1). | Task 1 |
| 3 | Gates, watcher | Forecast, bank's list (NFR1, EC2, EC3). | Task 1 |
| 4 | API | Lists, team actions, changes (FR1, FR4, FR5, NFR5). | Task 2 |
| 5 | Launch | Kill a zone (NFR4). Launch by country (Appendix). | Task 3, Task 4 |

## Appendix

**Other tables:**

```text
calendar   (country, day); pay_date (day, moved to the last working day),
           start, cutoff
changes    who, when, before, after
gates      name; open, rate (workers take permits in small groups),
           failures in a row, next_test
           payments and attempts are split by period; old years are dropped
```

**Guard** against our own date bugs, before money moves (FR2); alerts on-call once:

```text
before the moved day's run start:       run_at = that start
day outside its period (one-time: no bounds),
or period before first_period:          no run_at until someone corrects it
```

**Gates:**

| Gate | Shut by | Blocks | Tested with | Opened by |
| --- | --- | --- | --- | --- |
| Tax, bank details | timeouts, errors | new payments | waiting payments, no mark | both answers |
| Bank | the same | every request | `SENT` payments under their old keys | an answer |
| Money | refusals for lack of money; up to 200 already sent stay locked | new marks | payments refused for it, largest first | an acceptance |

Once a gate opens, the rate restarts low and climbs. Tests take turns; after each round, or with none to take, one new payment joins.

**Launch,** one country at a time, smallest first:

```text
once the script's last run there settles:
  it loses bank access; its payments are loaded as locked,
  and checked against the bank's list;
  first_period = the first it never touched
go back only between periods
```

**One payment's search:** two workers that die anywhere, late requests, lost answers, three attempts, every change, refusal and team action.

- These paid twice: a new key per try; a timeout read as a refusal; a resend without the bank's word; state changes without their checks.

## References

- [PostgreSQL 16: Concurrency Control](https://github.com/postgres/postgres/blob/2caa85f4aae689e6f6721d7363b4c66a2a6417d6/doc/src/sgml/mvcc.sgml), how a mark that waits for a change sees the new row.
- [PostgreSQL 16: High Availability](https://github.com/postgres/postgres/blob/2caa85f4aae689e6f6721d7363b4c66a2a6417d6/doc/src/sgml/high-availability.sgml), what a synchronous commit promises.
- [Idempotency](../../concepts/idempotency.md), keys for work outside the database.
- [Message queues](../../concepts/message-queues.md) and [Kafka](../../concepts/kafka.md), the rival queue.

