# Scoping record: Payroll Autopay

Mode: interview
Origin: scope-problem 12/31/26

The draft comes from the user's own worked answer to an interview question, written in 2026 and kept outside this repository ("the notes" below). On 12/31/26 the user asked to have it brought here. Nobody has confirmed the frame yet, so scoping resumes at phase 1, with the open questions in the [interview log](scoping-interview.md). The notes had four functional and three non-functional requirements and no edge cases: EC1 to EC4 are proposals, and EC5 is from the notes.

## Round plan

| Round | Theme | State |
| --- | --- | --- |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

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
| No design here pays people out. [job-scheduler](../job-scheduler/) runs steps that survive a crash, which is the nearest | `design-doc/` | observed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| Does the bank remember a key sent with each payment, and for how long? | user | yes, for longer than any retry; without it, the system asks the bank for the payment's state before sending again |
| Which day and time zone does a pay date mean, and what happens on a weekend or on the 31st of a short month? | user | the person's own country; the last working day before; the last day of the month |
| Must anyone approve a run or a changed amount before money moves? | user | no, and every change is recorded with who made it |
| Does one person's order of payments matter? | user | no |
| How long is payment history kept? | user | 7 years |
| Does a payment that the bank sends back days later belong here? | user | no: it shows as failed and is paid again by hand |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
