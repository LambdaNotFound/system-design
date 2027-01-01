# Requirement doc: Ticketmaster

Status: signed-off 12/29/26
Slug: ticketmaster
Route: design
Scoping record: design_docs/ticketmaster/scoping-record.md

## Problem Statement

When a popular event goes on sale, about 1 million fans want its 50,000 seats at once (assumed), so at most 1 in 20 can get even one (inferred). The obvious version finds a seat free, charges the fan and then marks the seat sold, so two fans can pay for one seat, and money can be taken with no seat behind it. Out of scope: search (fans arrive by a link); the event's public page; general admission; resale and transfers; dynamic pricing; creating events, or changing one on sale; cancelled orders and events, and card disputes; payment methods that can't be authorized before they are charged; telling bots from people; sign-in; accessible seating; notices and barcodes; promo codes, taxes and currencies; a second region, or losing the only one.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A fan can join an event's line, one place at a time per account, kept while offline, drawn at random when the sale opens and by arrival after that, and then see how many are ahead. |
| FR2 | Once the sale opens, the next in line gets a turn while the event's cap allows and more seats are free than turns without a hold; only a turn lets a fan see or take free seats. |
| FR3 | A turn gives a fan 10 minutes to pick exact seats on a map and hold them, all or none, one hold at a time, and ends when they buy; a hold lasts 10 minutes, unless paid for or given up with no payment running. |
| FR4 | A fan can pay for their hold, one attempt at a time, and always see its state (paid, failed or being checked) and the seats they own. |
| FR5 | An operator can cap an event's turns, and pause its sale: until it resumes, no turn or hold starts or runs out, clocks stop with at least 2 minutes left, and fans can still pay, as an exception to FR2, FR3 and EC1 (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **One owner per seat.** No seat ever has two paid owners, and no account holds and owns more seats than the event's limit. |
| NFR2 | **No lost money.** Every payment attempt ends once, within 5 minutes: paid if the system can get the bank's yes by then, else failed, its authorization cancelled afterwards, never captured (assumed). |
| NFR3 | **Scale and isolation.** All rows hold while 50 events open together, with 5 million fans in line, 1 million at one; each has 5,000 turns, 500 hold attempts a second and 2,500 payments started in the first 2 minutes; no event's trouble reaches another (assumed). |
| NFR4 | **Speed.** At each event, 99% of hold attempts are answered within 500 ms, 99% of maps shown are at most 2 seconds old, 99% of places shown at most 10, and 99% of free turns reach the next fan, if online, within 10 seconds (assumed). |
| NFR5 | **Surviving a failure.** Losing one machine or zone never changes what a fan or operator was told, and sales work again within 1 minute, as an exception to the other rows' times. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A hold's time runs out during a payment attempt: the fan keeps the seats until it ends, as an exception to FR3, and loses them if it fails. |
| EC2 | The payment provider goes silent: once most of 20+ attempts sent in a minute go unanswered, every sale pauses as in FR5, as an exception to NFR3, until answers return or an operator resumes it (assumed). |
| EC3 | Every unsold seat is held: the line keeps its places, and nobody is told "sold out" until the last seat is sold. |
| EC4 | A fan sends the same request twice: the same hold comes back with its time unchanged, and a repeated Pay starts no second attempt. |
| EC5 | Two fans ask at once for overlapping sets of seats: one gets all, the other gets none and is told which were taken. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | One outside provider authorizes payments before it captures them, accepts idempotency keys, reports results by callback and on request, and is contracted for 600 payments a second, so faster bursts wait (assumed). |
| LLD2 | Sign-in is an existing service, needed to join a line but not to keep a place, hold or pay. |

