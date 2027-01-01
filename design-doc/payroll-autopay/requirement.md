# Requirement doc: Payroll Autopay

Status: draft
Slug: payroll-autopay
Route: undecided
Scoping record: design-doc/payroll-autopay/scoping.md

## Problem Statement

A payroll team pays up to 1 million people in many countries on set dates, and a payment that is late, missing or sent twice is somebody's wages. By hand or with a script that is run again after a crash, nobody can say for certain who was paid (assumed). Out of scope: writing the tax rules, which an outside tax service holds; filing taxes with the authorities (assumed); working out pay from hours worked (assumed); collecting and checking people's bank details (assumed); converting between currencies (assumed).

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A payroll admin can create, change and deactivate a schedule that pays one person a gross amount every month, every two weeks or once. |
| FR2 | Each payment that falls due on an active schedule is paid exactly once: never twice and never skipped. |
| FR3 | The payroll team can page through all payments ever made to one person and filter them by date. |
| FR4 | Before a payment goes out, the tax of the person's country is taken off, and the payment shows its gross, tax and net amounts. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** A run of 1 million payments is finished within 5 hours, 56 a second on average, and the system is sized for 100 a second. |
| NFR2 | **Correctness.** One schedule never has two payments for one pay date, and a payment that was created is never lost, also when a machine dies in the middle (assumed). |
| NFR3 | **Freshness.** Payment history, dashboards and totals may be a few minutes old. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | The timer and an admin start a run for the same pay date: each payment is made once (assumed). |
| EC2 | The bank accepts a payment and the system dies before recording it: the person isn't paid again, and the payment ends up shown as paid (assumed). |
| EC3 | The bank or the tax service is down during a run: payments wait and go out once it is back, and the payroll team can see which are waiting (assumed). |
| EC4 | The bank refuses a payment for good: it shows as failed with the reason, the payroll team is told, and nobody else's payment waits for it, as an exception to FR2 (assumed). |
| EC5 | An admin changes or deactivates a schedule while one of its payments is being made: that payment goes out as it was. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The user's earlier answer is the starting point, and the design leaves it only where a row here can't be met: PostgreSQL with a unique key on schedule and pay date; the payment and an outbox row written in one transaction; Kafka, split by schedule; workers that call the tax service, then the bank, then record the result; a separate queue with an alarm for payments that keep failing; amounts stored as whole numbers of the currency's smallest unit. |
