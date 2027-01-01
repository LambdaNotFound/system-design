# Scoping record: Payroll Autopay

Mode: interview
Origin: scope-problem 12/31/26
Frame: 01/01/27
Grounded: 01/01/27
Exit check: 01/01/27, not offered
Covered: 01/01/27
Decomposed: 01/01/27
Reader test: 01/01/27
Swept: 01/01/27
Humanized: 01/01/27
Final check: 01/01/27, capped after two runs

The draft comes from the user's own worked answer to an interview question, written in 2026 and kept outside this repository ("the notes" below). On 12/31/26 the user asked to have it brought here. On 01/01/27 a staff engineer persona answered the frame for the user, who asked for it; the user has not read the answers, in the [interview log](scoping-interview.md). The notes had four functional and three non-functional requirements and no edge cases: EC1 to EC4 are proposals, and EC5 is from the notes.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior | done |
| 2 | Scale, failure and correctness | done |
| 3 | Security and operations | done |
| 4 | Trade-offs and walk-back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | settled | Problem Statement |
| Who it serves | settled | Problem Statement |
| Done means | settled | FR2, NFR1, EC1, EC2, EC3 |
| Scale | settled | NFR1 |
| Failure behavior | settled | NFR4, EC3 |
| Correctness bar | settled | NFR3, NFR5 |
| Imposed constraints | settled | LLD1 |
| Operations | settled | EC1, EC2, EC3, NFR5 |
| The boundary | settled | Out of scope |
| The null option | settled | Problem Statement |
| Existing state | collapsed: greenfield, nothing is live to migrate | |
| Blast radius | collapsed: nothing else depends on it; the bank and the tax service are called, and don't call it | |

## Evidence

- [1] The notes: requirements, data model, API, design decisions and a diagram
- [2] [Kafka](../../concepts/kafka.md), this repository's note and its sources
- [3] [Idempotency](../../concepts/idempotency.md), this repository's note and its sources
- [4] [Message queues](../../concepts/message-queues.md), this repository's note, for the outbox

| Claim | Source | Label |
| --- | --- | --- |
| About 1 million people are paid in a window of 5 hours, taken as 100 payments a second | [1] | assumed |
| 1 million in 5 hours is 56 a second on average, so 100 a second leaves a margin of 1.8 times | arithmetic on [1] | inferred |
| One payment takes about 200 ms, for the tax call and the bank call | [1] | assumed |
| At 200 ms each, 100 payments a second keep 20 in progress at once. The notes' 10 partitions with one payment at a time each do 50 a second, not the 500 the notes give, and a run takes 5.6 hours, which misses NFR1 | arithmetic on [1] | inferred |
| The notes guard against doubles in three places: the outbox, Kafka's producer and the unique key on schedule and pay date | [1] | observed |
| None of the three covers the bank. A worker that dies after the bank says yes and before its own update gets the message again and pays again, which breaks FR2 and EC2 unless the bank is sent a key that it remembers | [1], [2], [3] | inferred |
| The notes say that storing position 50 while message 48 is unfinished makes 48 run again after a crash. It is the reverse: 48 is skipped, and that person isn't paid | [1], [2] | observed |
| The notes' run creates payments and outbox rows, and doesn't say when `next_pay_date` moves on. If that isn't in the same transaction, the schedule either stops or comes up again on every run until the unique key refuses it | [1] | inferred |
| The notes split Kafka by schedule "for per-payee ordering", and a person with two schedules gets no order from that | [1] | inferred |
| A run looks for schedules due within 5 hours and a pay date has no time of day, so the time zone decides which day a payment belongs to | [1] | inferred |
| The notes' tables are `Payee` (country, tax profile), `Schedule` (cadence, `next_pay_date`, amount, currency, active or not), `Payment` (pay date, gross, tax, net, pending, completed or failed) and `Outbox` | [1] | observed |
| The notes' API: create, change and deactivate a schedule, list one person's payments by date with a cursor, and start a run by hand | [1] | observed |
| A call outside the database is made safe by storing `started`, calling with a stable key, then storing the result; a job then finds rows left at `started` and calls again with the same key | `concepts/idempotency.md`, "When the work is outside the database" | observed |
| A provider may forget keys: one large one keeps them for at least 24 hours | `concepts/idempotency.md`, [4] there | observed |
| No design here pays people out. [job-scheduler](../job-scheduler/) runs steps that survive a crash, which is the nearest | `design_docs/` | observed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| Will the bank promise LLD3 in its contract: the key, 7 days, and a daily list with keys? | user | yes (a guess); without it NFR2 and NFR3 need rethinking |
| How long before the pay date must the bank have a payment? | user | one working day, by 17:00; runs start two working days before, at 08:00, which leaves 33 hours (a guess) |
| Who repays a payment that the bank sends back days later? | user | the payroll team, outside the system, where it still shows as paid |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| payroll-autopay | all | design | none | `/new-design payroll-autopay` |

## Reader test

01/01/27, phase 5. The reader got right: what paid means, the repeat under one key and the hold on day 6, how a refused payment is sent again, which payments a late change reaches, the old amount when a raise isn't confirmed, and the load. It found that the 5 hours have no start, that a payment refused for lack of money can't go out under its old key, and that "started to be sent", "their own schedule" and "original pay date" read two ways: all are in the sweep. Left to the design: the names of the states, holiday calendars, when tax is fetched again, how alerts arrive, two admins sending again at once, and how long the log is kept.

01/01/27, final check 1. No contradiction that blocks a builder. Two went to the sweep: a refusal that the bank's list later contradicts, and no speed for the tax service in NFR1. Reworded: bank details locked with the amounts, a change of pay day, periods and short months, deactivation, an admin's own schedule, who starts a run by hand. Left to the design: whether the key's 7 days count from the first request, how overlapping runs share the bank, grouping of alerts, calendars, and a net of zero or less.

01/01/27, final check 2. Six points reworded with the engineer's word: a run started by hand, the bounds of a period, new bank details on a resend, who can't act on their own pay, what the bank's list corrects, and a person the tax service refuses. Left to the design: where calendars and a person's country come from, how the bank's word on a dead request is recorded, and whether overlapping runs share one rate (S2 says they do).

Signed 01/01/27 by the staff engineer persona, on the user's delegation: "in the main session, you use these two skills, and you interact with the sub-agents running the staff engineer, and another agent running the system design coach, getting the feedbacks". The user has not read the doc. The coach's challenges are in the interview log; it decided nothing.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | FR2, EC5 | A schedule stopped after its run began still pays a person who has left | goes out as it was; stopped until it is sent; recalled at the bank | stopped until it is sent (1.12) | 01/01/27 |
| C2 | FR2, NFR3 | Every due payment is made in time, and an unclear one waits | send again and risk two; hold and be late | hold (F6, 2.2) | 01/01/27 |
| C3 | the caps | Nine features, where five fit | see 1.11 | five kept; returned payments, live counts and a second person's approval are out | 01/01/27 |
| C4 | NFR2, FR2 | 99.9% in time against every payment in time | count it as an exception; raise it to all | an exception (2.2) | 01/01/27 |
| C5 | FR1, the boundary | One admin could raise a wage alone, and approvals were out | nobody checks; a second admin for new schedules and big raises; for every change | a second admin for new schedules and raises above 20% (3.1), which brings that much of approvals back | 01/01/27 |
| C6 | NFR3, many countries | Where the bank remembers no key, 1 unclear answer in 1,000 uses up all that NFR2 allows | one bank with the promise everywhere; a bank for each country | one bank; countries without the promise are out (4.1) | 01/01/27 |
| C7 | EC4, FR5 | An empty company account refuses a whole run, which people would send again one by one | pause as in EC3; send again by group | pause (4.2) | 01/01/27 |
| C8 | FR2, FR5 | A refused payment sent again after a one-time schedule paid the same wage | accept; close the refused one; block it | the team can close it (4.3) | 01/01/27 |
| C9 | FR1, NFR2 | A confirmation that comes after the cutoff | nothing, or the old amount, is paid; the raise goes through | nothing, or the old amount, with a warning a day before (4.4) | 01/01/27 |
| C10 | NFR1, NFR2 | A run starts by each country's time, and the 5 hours had no start | one per country; one for everyone | one per country, all sharing 100 a second (S2) | 01/01/27 |
| C11 | NFR2, NFR3 | Whether unclear payments count against the 99.9% | they count; they don't | they count (S3) | 01/01/27 |
| C12 | LLD1, FR2 | A moved pay day allowed a second wage in one month | one payment a period; from the next period; refuse | one payment a period, and a rhythm can't change (S4) | 01/01/27 |
| C13 | EC3, LLD3 | A payment refused for lack of money gets the same refusal under its key | a new key; leave it to the design | a new key (S5) | 01/01/27 |
| C14 | EC2, FR5 | A payment shown as refused that the bank accepted | becomes paid; only blocked | becomes paid, and the team is told (S6) | 01/01/27 |
| C15 | FR1, the boundary | Confirmations, masking and view records don't shape the design | take them out; take out some; keep them | taken out, which reverses C5 and C9; one stolen login can have a payment sent before the daily list is read (S1) | 01/01/27 |
| C16 | FR5 | G1: nothing said where corrected bank details come from | another system; typed here | another system (S7) | 01/01/27 |
| C17 | NFR5 | G2: an admin could act on their own payment | forbid it; leave it | forbidden (S8) | 01/01/27 |
| C18 | EC5 | G3: when a payment has started to be sent | when it is marked for its first request; leave it | when it is marked (S9) | 01/01/27 |
| C19 | FR1 | G4: when a pay date can't be met, and who pays a late schedule | one hour before the cutoff; the run's start | one hour before the cutoff, paid at once (S10) | 01/01/27 |
| C20 | EC2, NFR3, FR2 | A refusal that the bank's list later contradicts makes a resend pay twice | assume a refusal is final; wait for the list | final, as LLD3 now says, and the list finds a broken promise (S11) | 01/01/27 |
| C21 | NFR1, NFR2, FR3 | No speed was named for the tax service | the same as the bank's; work tax out early | the same as the bank's (S12, SO1) | 01/01/27 |
| C22 | FR1, FR2 | A pay date that can't be met was both refused and moved to the next period | refuse; move; refuse only a one-time one | only a one-time schedule is refused (S13) | 01/01/27 |
| C23 | EC2, LLD3 | The list corrects a refusal that LLD3 says is final | drop it; only for our own errors | only where we wrongly show it as refused (SO2) | 01/01/27 |
| C24 | EC5, FR5 | Locked bank details, and a resend with new ones | name the exception; leave it | named (SO2) | 01/01/27 |
| C25 | EC4, NFR2, FR5 | A person the tax service refuses, or who has no bank details, had no row | treat as refused; leave it to the design | treated as refused, with NFR2 and FR5 reworded to fit (SO2) | 01/01/27 |

## Humanizer

01/01/27, by hand, since this session has no humanizer skill: every section rewritten after the sweep and checked against the Prose voice list. No line kept original.
