# Requirement doc: Payroll Autopay

Status: signed-off 01/01/27
Slug: payroll-autopay
Route: design
Scoping record: design_docs/payroll-autopay/scoping-record.md

## Problem Statement

One company pays up to 1 million people in many countries, and a payment that is late, missing or sent twice is somebody's wages. Today a script does it, and after a crash the payroll team must either run it again and risk paying people twice, or stop and leave people unpaid; nobody can check 1 million payments by hand (assumed). A payment is "paid" once the bank has accepted it, which is as far as the system tracks it. Out of scope: tax rules, which an outside tax service holds; paying and filing the tax (assumed); working out pay from hours worked (assumed); collecting and checking bank details, which another system holds (assumed); converting between currencies (assumed); approvals, and rules on who may see what (assumed); countries where the bank can't give LLD3's promise (assumed); payments that the bank sends back after accepting them, which are repaid outside the system (assumed).

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A payroll admin can create a schedule that pays one person, who may have several, a gross amount in one currency every month, every two weeks or once, can change its amount and pay day or deactivate it for good, and can start a run by hand from its planned start on, where a pay date can be met until one hour before its cutoff, a one-time schedule whose pay date can't be met is refused, and a schedule added after its run began gets its payment at once (assumed). |
| FR2 | Each schedule owes one payment for each of its periods (a calendar month, two weeks counted from its first pay date, or its one time), whose bounds a changed pay day doesn't move, where a day that a month doesn't have means its last one, and a first or changed pay day that can't be met in the current period counts from the next, and the bank accepts that payment exactly once, in time for the money to be in the person's account on the pay date, or on the last working day before it in their country (assumed). |
| FR3 | Before a payment is sent, the tax that the tax service gives for the person's country is taken off and the person's bank details are read from the system that holds them, and the payment keeps its gross, tax and net amounts. |
| FR4 | The payroll team can page through the payments of the last 7 years to one person by date, and through the payments of one pay date that aren't paid, by their state, in lists that are at most 5 minutes old (assumed). |
| FR5 | The payroll team can send a refused payment again with the same amounts, where EC5 has locked them, and the bank details then on record, as an exception to EC5, or close it for good, also while it waits under EC3, and settle a payment held under NFR3 as paid, with the bank's reference, or send it again once the bank confirms that the old request is dead (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** 1 million payments, even if all are in one country's run, are accepted within 5 hours of its start when the tax service and the bank take 100 a second, and 30 million payments a year are kept for 7 years (assumed). |
| NFR2 | **On time.** A run for each country and pay date starts at 08:00 two working days before the money is due, and 99.9% of its payments, not counting those refused under EC4, are accepted before the bank's cutoff at 17:00 one working day before, in that country's time, while the tax service and the bank each take at least 20 payments a second, as an exception to FR2 (assumed). |
| NFR3 | **Late over twice.** While it is unclear whether the bank accepted a payment, the system repeats the same request under the same key, tells the payroll team after an hour, and a day before the bank may forget the key stops and holds the payment for them, and no payment goes out under a new key before the bank has refused the old request or confirmed that it is dead, as an exception to FR2 (assumed). |
| NFR4 | **Surviving a failure.** Losing a machine or a zone loses nothing recorded, and a run goes on by itself within 5 minutes (assumed). |
| NFR5 | **Accountability.** Nobody on the payroll team, who are the payroll admins, can create or change a schedule that pays them, or send, settle or close a payment to them, and every change is recorded with who and when, where no admin can edit it, and listed daily for the payroll owner, who isn't an admin (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | The timer and an admin start the same run, or a run skips schedules or never starts: each payment is created once, and within an hour of the planned start, and hourly until the cutoff, the payroll team and the engineer on call are told of every schedule that is owed a payment and has none (assumed). |
| EC2 | The bank accepts a payment and its answer is lost, or the machine dies before recording it: the payment isn't made twice, and it shows as paid once the bank answers a repeat or has it on its daily list, which also turns a payment wrongly shown as refused or closed into a paid one, and the payroll team is told of every difference between that list and ours (assumed). |
| EC3 | The bank or the tax service is down or slow, or the company's account is short of money: payments wait and go out once that is over, under a new key if they were refused for lack of money, and the payroll team is told as soon as a run won't make its cutoff, as an exception to FR2, NFR1 and NFR2 (assumed). |
| EC4 | The bank refuses a payment for a reason other than EC3's, or the tax service refuses it, or the person has no bank details: it shows as refused with the reason, the payroll team is told, and nobody else's payment waits for it, as an exception to FR2 (assumed). |
| EC5 | An admin changes or deactivates a schedule after its payment was created: the change, also one of its pay day, reaches that payment if it is recorded before the payment is marked for its first request to the bank, which locks its amounts and bank details, and otherwise only later ones, as an exception to FR2 (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | From the user's earlier answer, these stay: PostgreSQL with a unique key on schedule and period; a payment and the record of the work it needs written in one transaction; amounts as whole numbers of the currency's smallest unit. |
| LLD2 | The rest of that answer is a starting point, and any part no row needs may be dropped: Kafka split by schedule, workers that call the tax service and then the bank, and a separate queue with an alarm for payments that keep failing (assumed). |
| LLD3 | One bank serves every country, takes a key with each payment, for 7 days answers a repeated request under that key with the first one's result, never accepts a request that it has refused or called dead, and gives a daily list of accepted payments with their keys (assumed). |

## Amendment 01/01/27

Made by the staff engineer, on the user's delegation, during the design loop and before any approval of the design. The user has not read it. One row changes, and the row below replaces it:

| ID | Edge case |
| --- | --- |
| EC3 | The bank, the tax service or the bank details system is down or slow, or the company's account is short of money: payments wait and go out once that is over, under a new key if they were refused for lack of money, and the payroll team is told as soon as a run won't make its cutoff, as an exception to FR2, NFR1 and NFR2 (assumed). |

**Why:** FR3 needs the bank details system before every payment, but the signed row named only the bank and the tax service. Paying from an older copy of the details could send a wage to a closed or wrong account, and late is better.

**The cost:** the on-time promise now excuses a third system, so its owner needs an uptime target of their own.
