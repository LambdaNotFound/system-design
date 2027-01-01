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

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The state, version and attempt rules never pay twice, never show a paid payment as refused or closed, never show an unpaid one as paid, never leave an unclear attempt under `WAITING`, `REFUSED` or `CLOSED`, and give every change recorded before the mark its effect, while the bank keeps LLD3 | Exhaustive search in scratch, rewritten and rerun 01/01/27 for D4's rules, 1,834,303 states: one payment, 2 workers that die at any step, delayed requests, lost answers, a change, a deactivation, a refusal in `prepare`, resend, close, hold, settling as paid and as dead, the bank's list through `record`, 3 attempts; no violation. Limits: the 7 days are modelled as the hold, not as a clock; a lost mark after a failover, bank details and the guard on `day` aren't in it | observed |
| Broken variants fail the same search | Same script, 01/01/27. Paid twice: a new key per try, a timeout read as a refusal, a resend without the bank's word. Ignored a recorded change: a mark without the schedule's version check | observed |
| A refusal in `prepare` that doesn't check the state can pay twice, and two separate rules now stop it | Same script: without the state check and without the check on earlier attempts it paid twice, as the reviewer's `model3.py` found; with only the state check out, no double, but a paid wage showed as refused and no resend could free it; with only the attempts check out, no violation. A late answer recorded without the attempt number gave the same two results | observed |
| The payment's version isn't what stops a double | Same script: taking out only that check changed nothing. It stops a worker from using bank details, or a refusal, that it read before a resend, which the search doesn't model | observed for the search, inferred for the rest |
| With a bank that later accepts an attempt it refused or called dead, a wage can be paid twice, but a recorded acceptance always shows as `PAID`, and no new key follows it | Same script with that bank, 9,302,843 states: doubles reached, neither rule broken. Three variants each left a recorded acceptance not shown as paid: an older acceptance ignored, a late refusal recorded from any state, and `prepare`'s refusal without the state check | observed |
| The guard blocks no correct payment, holds every early one and sends it at its run's start, and stops every payment of another period or before `first_period` | Calendar simulations in scratch, 01/01/27, 2027 and 2028 with weekends and random holidays. Every pay day, monthly and every two weeks: none of 10,544 blocked on the unmoved day, and 366 correct ones blocked on the moved day, which must fail. At the start of `prepare`, 744 monthly payments: all let through at their run's start, all early ones sent then, all before `first_period` stopped | observed |
| The guard catches a wrong `next_day` only if `day` comes from `pay_day` | Same kind of simulation: of 366 payments created too early in their own period, 366 were held with `day` from `pay_day` and 0 with `day` copied from `next_day` | observed |
| After a changed pay day, each period gets the day that FR2 gives it, and no period on its old day misses a cutoff it could meet | Calendar simulation in scratch, 01/01/27: 172,800 monthly changes, 40 pairs of old and new day, every hour of every third day, the current payment locked or not; no error. The round 0 rule, which must fail, gave a wrong day in 80,958 | observed |
| A changed pay day may move `first_period` back until one of the schedule's payments is locked, and not after | FR2 counts a changed pay day from the current period if it can be met there, and EC5 lets a change reach only later payments once one is marked. Simulation in scratch, 01/01/27, a pay day changed 1 to 3 times at random hours, 100,000 schedules per case, monthly and two-weekly, made here or paid by the script before. This rule: no wage paid twice, missing or on a wrong day. Never moving it, or round 1's text: 5,300 monthly and 3,542 two-weekly schedules made here lacked a wage. Moving it freely: 6,358 and 41,935 schedules repeated a period that the script paid. It models months and two weeks, one payment locked at random after its run starts, and no missing row in the import | observed |
| Loading the script's payments as locked keeps `first_period` where the launch put it, and the unique key refuses those periods too | follows from the row above and LLD1's key; a payment missing from the import loses both, and the simulation assumed none were missing, so the import is checked against the bank's list, which names every accepted payment (LLD3; `decisions.md` D6, B) | inferred |
| The bank's list also covers the script's payments, and each can be matched to its schedule (Open Question 5) | none yet; LLD3 promises the list with the keys sent, and nothing says what the script sends. Ask the bank and read the script before the first country's launch. If it can't be matched, a payment missing from the import, then a changed pay day, can repeat a wage (`review-ledger.md`, Round 3) | assumed |
| A stuck payment can't shut a gate, nor keep it shut | Minute simulation in scratch, 01/01/27. Old rules, one payment that always fails: the gate shut in the idle night and the next run waited 7,920 minutes, until the hold; the reviewer's `gate.py` agrees. New rules: 1 or 15 such payments never shut it. After an outage of 1 h or 48 h the run waited 1 minute, and the 48 h marked 13 payments only as tests, or 66 when 10 were out as it shut | observed |
| With S stuck payments out when a gate shuts, it opens within S + 1 tests of the service's return | the tests take turns, and a new payment joins after each round | inferred |
| When S refused payments are out as the money gate shuts, about √(S² + 2T) are out after T tests, one a minute | Round k tests S + k payments and then adds one new one, so T tests fill the rounds from S to N when N² − S² ≈ 2T (`decisions.md` D5, B). 30 hours, T = 1,800: S = 1 gives 60, S = 10 gives 61, S = 200 gives 209, so 59, 51 and 9 new. 48 hours, T = 2,880: S = 10 gives 76.6 and S = 200 gives 213.9, so 66 and 13 new, as in the simulation above, which had 10 and about 200 out. Stepped test by test, it gives the same to within one. It fails if the team closes the round's payments | observed |
| The money gate needs ten refusals too, since one wage larger than the account holds would shut it alone and be its largest test | R1-2's case applied to the gates table; up to 200 are in flight when the account runs empty, so ten first refusals still come at once | inferred |
| One country whose tax or bank requests all fail can shut a gate for all | follows from one gate per service; the brief treats each service as one, working or not (NFR2, EC3) | inferred |
| A missing calendar row is reported weeks before its run | 60 days ahead, against a longest lead of 6 days from run to pay date in the simulated calendar; real calendars have longer holidays, so the 60 is a choice | assumed |
| A wrong holiday in the calendar isn't detected | the pass, the check and the cutoff all read the same row | inferred |
| A mark that waits on a schedule change sees the new version | PostgreSQL 16 docs, Concurrency Control, `mvcc.sgml` lines 335 to 356 at commit 2caa85f, read 01/01/27; and a run on PostgreSQL 16.15: the waiting `SELECT ... WHERE version=1 FOR SHARE` returned no row | observed |
| A synchronous commit is acknowledged only once a standby has it, though others may see it earlier | PostgreSQL 16 docs, High Availability, `high-availability.sgml`, Basic Configuration and Planning for High Availability, at commit 2caa85f, read 01/01/27 | observed |
| Even a mark lost that way comes back under the same key, since the key is schedule, period and attempt number | follows from the row above, the key's form and LLD3 | inferred |
| Passes that overlap, stop or are killed create each payment once | PostgreSQL 16.15 run: one pass stopped after 300 batches, two more at once with one killed, then a last pass: 1,000,000 payments for 1,000,000 schedules, 5.3 s + 12.5 s | observed |
| A hand-started run that doesn't correct `next_day` leaves the same people out again | PostgreSQL 16.15 run, 200,000 schedules, 500 with a wrong `next_day`: the pass missed 500; a run by hand without the correction filled them, and the next period missed the same 500; with the correction the period after missed 0, and no period was paid twice | observed |
| Starting a run that includes one's own payment doesn't break NFR5 | NFR5 names changing one's own schedule, and sending, settling and closing one's own payment; `decisions.md` D1, F | inferred |
| Net of zero or less is a refusal with its own reason | EC4 doesn't name it; the staff engineer accepted it for the user, `decisions.md` D1, G | assumed |
| The check reads 1 million schedules in seconds | same database: the anti-join took 2.6 s | observed |
| 3,200 mark-and-record pairs/s | `pgbench`, 20 clients, 4 cores, 15 s: 3,237 a second, 6.2 ms each; no standby, so each commit will take longer in production. NFR1's 100 payments a second need 100 pairs, 200 commits | observed |
| A commit that waits for either of two standbys goes on when one is lost | PostgreSQL 16 docs, High Availability, `high-availability.sgml` lines 1224 to 1229 and 1313 to 1318 at commit 2caa85f, read 01/01/27: a quorum commit waits for at least the requested number, and the other standbys keep the role if one fails | observed |
| The most up-to-date standby has every acknowledged commit, and once both standbys stop following the old primary, it can't acknowledge another | follows from the row above: each acknowledged commit is on one of the two, and neither answers the old primary any more. With one of them unreachable, the other may lack the newest commits, so a person decides; that takes losing a zone and a standby together, outside NFR4 | inferred |
| PostgreSQL doesn't detect a dead primary itself | PostgreSQL 16 docs, `high-availability.sgml`, lines 1449 to 1451 at commit 2caa85f, read 01/01/27 | observed |
| Two of three voters survive any zone, and only one side of a split can have two | one voter per zone; `concepts/zookeeper.md`, Why it matters | inferred |
| A commit across zones costs milliseconds | `concepts/capacity-numbers.md`: 1 to 2 ms between zones, 5 to 15 ms a commit | assumed |
| 56/s needed; 2.8 h at 100/s; 13.9 h at 20/s | 1,000,000 ÷ (5 × 3,600) = 55.6; ÷ 100 = 10,000 s; ÷ 20 = 50,000 s; from NFR1 and NFR2, both assumed | assumed |
| 33 hours from start to cutoff | NFR2: 08:00 to 17:00 the next working day = 24 + 9, more over a weekend | inferred |
| 200 calls at once | 100/s (NFR1) × 2 s; the bank's and tax service's answer times are none yet, measure in their test systems | assumed |
| 210 GB | 30 million × 7 (NFR1) × 1 KB for payment, attempt and indexes; the test's `payments` table took 172 bytes a row with its indexes, before attempts and amounts | assumed |
| A standby is promoted within 2 minutes | none yet; Task 5's zone drill measures it. 2 min + 60 s leaves 2 of NFR4's 5 minutes | assumed |
| A unique key on a partitioned table must include the partition key, so `period` is in both | PostgreSQL 16 docs, `ddl.sgml` lines 4222 to 4226 at commit 2caa85f, read 01/01/27 | observed |
| With Kafka and a second queue, the `work` rows and a relay stay | LLD1 wants the payment and the record of its work in one transaction, and Kafka is another system, so that record is a row which a relay copies: the outbox in `concepts/message-queues.md`, Trade-offs and variants | inferred |
| A wage added late can wait 2.8 h behind another country's run in Kafka | a partition is read in order (`concepts/kafka.md`, What it is); 1,000,000 ÷ 100/s = 10,000 s (NFR1), while FR1 lets a wage be added up to 1 h before its cutoff. Its own country's run started 33 h before that cutoff and needs 2.8 to 13.9 h (NFR2), so it has normally finished. A separate topic for late wages would fix this one, not the row above | inferred |
| A lookup that finds nothing may mean not yet | `scoping-interview.md`, 3.8; LLD3 names no lookup | inferred |
| People settle every unclear payment without the key | `scoping-interview.md`, 3.8 and SO1 | observed |
| Gate limits: ten failures, one test a minute, halved at 10%, a low restart that climbs, permits in small groups | none yet; tune against the bank's test system | assumed |
| One rate is enough for the tax service, the bank details system and the bank | FR3 and the steps of Paying Once: a new payment calls each once, a repeat only the bank, so none gets more calls than permits | inferred |
| The bank details system takes 100 reads a second | no row says so; ask its owners. If it takes fewer, the rate halves until it copes | assumed |
| A long outage of the bank details system may make a run late, and EC3 excuses it | EC3 as amended 01/01/27 names that system, as an exception to FR2, NFR1 and NFR2. At 20/s a run of 1 million has 33 − 13.9 = 19 h to spare | inferred |
| Paying from an older copy of the bank details isn't a way out of that outage | an old copy can send a wage to a closed or wrong account, and late is better (`requirements.md`, Amendment 01/01/27; `decisions.md` D6, D) | inferred |
| A slow primary isn't replaced by itself | the voters agree only on a primary that is gone; workers that time out claim again and repeat the same key, so it costs time, not money. A person promotes by the same steps, so the old one can't commit | inferred |
| No row asks for the guard | kept as a last check on our own date bugs before money leaves, `decisions.md` D2, 2 and D4, 2 | inferred |
| Up to 200 payments are locked when the account is found empty, and the tests lock no more until each refused one has had its turn | 200 calls at once, from the row above on the 2 s answer | assumed |

## Revision log

- R0: first draft. Deep dives: Paying Once, Runs That Skip Nobody. Kafka dropped under LLD2. 1,499 words.
- C1: revised to D1. Overview; API (403, `DELETE` names a locked payment, a hand-started run keeps the caller's own payment and corrects `next_day`); Data model and storage (two standbys, either one; `work.sent`, so that claims take repeats first); Paying Once (claim order, refusal reasons, `record`'s condition, two state arrows; the hold on day 6 now only in the state diagram, to fit the budget); Runs That Skip Nobody (within a minute, the diagram's last step); Gates (one rate in permits, the same payment tests an empty account); Alternatives Considered and Appendix (gates table, the two replaced options, the fifth variant); Estimates, Watcher, Open Questions, Evidence. The search had already modelled `record`'s condition, so its text was missing; the variant without the attempt check, added now, pays twice. No requirement broken. 1,499 words.
- C2: revised to D2. Estimates (shortened); API (the `version` rule said once); Data model and storage (access-patterns line cut; `day`, the unmoved day, which comes from `pay_day` because a copy of `next_day` would pass the guard; standbys leave the old primary before a promotion); Paying Once (the guard in `mark`, `record`'s four cases, settling as dead after an older acceptance, the hold's reason back, state arrows; attempt n+1 skips the active check too, as D1 E asked); Runs That Skip Nobody (the check's own code, the wrong calendar, a moved payment's `run_at`); Gates (low restart; permits and the 200 locked payments moved to the Appendix); Watcher (the bank's list through `record`, gross still waiting, 100/s also just after a gate reopens); Alternatives Considered (Temporal cut); Failure Modes (stolen login shortened); Open Questions (returns cut, renumbered); Work Breakdown (launch); Appendix (Money row, which takes a new payment if no refused one is left; smaller choices cut, so the option this replaces isn't kept there either; search text); References; Evidence. Search rerun: no double with an honest bank, and no new key after a recorded acceptance with one that breaks its word. No requirement broken. 1,499 words.
- R1: answers round 1, D3's wording edits and D4. Overview (diagram brief); API (`PUT` changes only gross and pay day); Data model and storage (D3 H's line of reads; a one-time schedule's period; three voters decide a promotion); Paying Once (D4: every state change checked, `prepare` refuses only from `WAITING`, the guard moved there from `mark`, every earlier attempt checked, one rule for an acceptance, one arrow to `PAID`); Runs That Skip Nobody (missing calendar rows, a changed pay day, a wrong holiday); Gates (only first tries count, tests take turns, the rate halves at 10%); Watcher (D3 D); Failure Modes (D3's shortened bullet, LLD3 broken); Appendix (the guard with D3 F's `first_period`, gates table, search text); Estimates, Problem Statement, Alternatives Considered and Work Breakdown (shortened only); Evidence. It departs from D1 D, D2 1 and D3 C and G in one place: the money gate now shuts after ten refusals instead of one, and its test starts with the largest refused payment but then takes turns. No requirement broken. 1,499 words. changes confirmed: R1-1, R1-2, R1-3, R1-4, R1-5

- R2: answers round 2, with D5 B's formula in Evidence. Runs That Skip Nobody (when a changed pay day moves `first_period`; the change that creates an old payment, shortened); Paying Once (`prepare` refuses only on an answer); Gates and Appendix (the tax gate also covers bank details, one rate for all outside calls); Failure Modes (bank details system, with a known NFR2 miss; a slow primary); Alternatives Considered (Kafka with its second queue); Data model and storage (LLD2 cited); Appendix (the guard's reason; the launch steps, moved from Task 5, now load the script's payments as locked). To pay for the words, moved without change of meaning: the calendar check to Watcher (now without "hourly"), the low restart to the Appendix. Cut: the sentence that a late schedule is paid within a minute (the pass says every minute, FR1), and the Appendix's line on a bank that accepts what it refused (Failure Modes and Evidence keep it). Shortened: Background, Overview, API, search text. No requirement broken; EC3 doesn't name the bank details system (brief correction). 1,499 words. changes confirmed: R2-1, R2-2
- C5: wording edits from D6, and EC3 as amended 01/01/27, verbatim. Requirements (EC3); Failure Modes (the known NFR2 miss cut, since EC3 now names the bank details system); Alternatives Considered (Kafka's wait is behind another country's run, FR2 cited); Appendix (Launch: the loaded payments are checked against the bank's list); Evidence. Launch sits in the Appendix, which was at its own 300-word cap, so the words that D6 frees in the body couldn't pay for it: the sentence that one country's failures can shut a gate for all moved, unchanged, from the Appendix to Gates. D6's A asks for no new words: Pay days already says it. This replaces the known miss in R2-2's response. No requirement broken. 1,498 words, Appendix 297.
- editorial: adopted with corrections. R3-1: Launch depends on Task 4 too (Work Breakdown). Round 3's residual risk on the bank's list and the script's payments: new question 5 (Open Questions). Unclear phrases settled: "one standby reachable" (Data model and storage); 3,200 counts mark-and-record pairs, against 100 a second needed, which replaces "2 commits = 200/s" (Estimates); a wrong holiday fools "pass and check" (Runs That Skip Nobody); "if runs get only 2.8 h" (Open Questions, 2). Shortened to pay for these, without change of meaning: "sends it to the bank" (Background); "from three zones" (Overview); "the owner", the payroll owner of NFR5 (API); "finds `SENT`", a change that wins the schedule's lock, "one-payment search" (Paying Once); `429` for "too many requests" (Gates); the Chosen lines of Runs That Skip Nobody and Work queue (Alternatives Considered); the modes' lead, and "an outside service" for the bank, the tax service and the bank details system, which EC3 names (Failure Modes). Evidence: the rows on the bank's list and on 3,200 pairs. The auditor's own six edits kept the meaning. 1,500 words, Appendix 299.
- diagram: embedded (Mermaid, from diagrams/architecture.md). 1,500 words.

## Objection responses

- R1-1 | accepted | Every state change locks the payment, checks the state it leaves and raises its version, and `prepare` refuses only from `WAITING` at the versions it read (Paying Once). The mark, `resend` and `close` also need every earlier attempt refused or dead. The search now has `prepare`'s refusal: with both rules out it pays twice, and the design doesn't.
- R1-2 | accepted | Only a payment's first try counts toward shutting a gate or slowing the rate, and the tests take turns, with a new payment after each round (Gates, Appendix). It covers all three gates: one wage larger than the account holds did the same to the money gate. Left open and stated: a service that fails for one whole country can still shut its gate for all.
- R1-3 | accepted | Every hour, countries in use that miss a calendar row in the next 60 days are reported (Runs That Skip Nobody). Its Cons now say that a wrong holiday fools both and pays late unseen.
- R1-4 | accepted | The change itself creates the payment of an earlier period still owed, with its old day and `run_at` at that day's run start (Pay days). From 25 to 5 on the 10th: this month is paid for the 25th, and next month for the 5th.
- R1-5 | accepted | `PUT` refuses any later change but gross and pay day with `422` (API). Currency is refused too, since FR1 doesn't name it.
- R1-6 | accepted | Three voters, one per zone; two must agree that the primary is gone, so losing any zone, its own included, leaves enough (Data model and storage).
- R2-1 | accepted | The pay-day rule wins until one of the schedule's payments is locked, and moves `first_period` back; after that `first_period` wins, as EC5 says (Pay days). Created 5 January for the 5th and changed to the 25th, the schedule pays January. The launch loads the script's payments as locked, so a schedule the script paid never moves back (Appendix, Launch). A simulation of 100,000 schedules per case found no double and no missing wage; never moving it lost wages, and moving it freely repeated the script's.
- R2-2 | accepted | The tax gate now also covers the bank details system, and `prepare` refuses only on an answer, never a timeout (Paying Once, Gates table, Failure Modes). Its long outage is stated as a known miss of NFR2, since EC3 names only the bank and the tax service. A primary that only slows sets off the forecast, and on-call promotes a standby.
- R2-3 | accepted | Kafka now stands with its second queue. What remains against it: LLD1 still needs the `work` rows and now a relay, and a log's order makes a late wage wait behind a whole run. LLD2 is cited in Data model and storage.
- R2-4 | accepted | The guard's lead now says why: our own date bugs, caught before money moves (Appendix).
- R3-1 | accepted | Launch now depends on Task 3 and Task 4, since the payroll team needs the API to resend, settle or close a payment (Work Breakdown).
