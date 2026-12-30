# RFC: Ticketmaster

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A popular event draws about 1 million fans for 50,000 seats. Nothing runs today.

## Problem Statement

Checking a seat, charging, then marking it sold lets two fans pay for one seat, or one pay for none. The forcing question is how to decide each seat once while clocks, pauses, banks and a million fans compete.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A fan can join an event's line, one place at a time per account, kept while offline, drawn at random when the sale opens and by arrival after that, and then see how many are ahead. |
| FR2 | Once the sale opens, the next in line gets a turn while the event's cap allows and more seats are free than turns without a hold; only a turn lets a fan see or take free seats. |
| FR3 | A turn gives a fan 10 minutes to pick exact seats on a map and hold them, all or none, one hold at a time, and ends when they buy; a hold lasts 10 minutes, unless paid for or given up with no payment running. |
| FR4 | A fan can pay for their hold, one attempt at a time, and always see its state (paid, failed or being checked) and the seats they own. |
| FR5 | An operator can cap an event's turns, and pause its sale: until it resumes, no turn or hold starts or runs out, clocks stop with at least 2 minutes left, and fans can still pay, as an exception to FR2, FR3 and EC1 (assumed). |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **One owner per seat.** No seat ever has two paid owners, and no account holds and owns more seats than the event's limit. |
| NFR2 | **No lost money.** Every payment attempt ends once, within 5 minutes: paid if the system can get the bank's yes by then, else failed, its authorization cancelled afterwards, never captured (assumed). |
| NFR3 | **Scale and isolation.** All rows hold while 50 events open together, with 5 million fans in line, 1 million at one; each has 5,000 turns, 500 hold attempts a second and 2,500 payments started in the first 2 minutes; no event's trouble reaches another (assumed). |
| NFR4 | **Speed.** At each event, 99% of hold attempts are answered within 500 ms, 99% of maps shown are at most 2 seconds old, 99% of places shown at most 10, and 99% of free turns reach the next fan, if online, within 10 seconds (assumed). |
| NFR5 | **Surviving a failure.** Losing one machine or zone never changes what a fan or operator was told, and sales work again within 1 minute, as an exception to the other rows' times. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A hold's time runs out during a payment attempt: the fan keeps the seats until it ends, as an exception to FR3, and loses them if it fails. |
| EC2 | The payment provider goes silent: once most of 20+ attempts sent in a minute go unanswered, every sale pauses as in FR5, as an exception to NFR3, until answers return or an operator resumes it (assumed). |
| EC3 | Every unsold seat is held: the line keeps its places, and nobody is told "sold out" until the last seat is sold. |
| EC4 | A fan sends the same request twice: the same hold comes back with its time unchanged, and a repeated Pay starts no second attempt. |
| EC5 | Two fans ask at once for overlapping sets of seats: one gets all, the other gets none and is told which were taken. |

### Out of Scope

- Search, the event's public page: fans arrive by a link.
- General admission, resale, transfers, dynamic pricing, promo codes, taxes, currencies, accessible seating, notices, barcodes, creating or changing events, cancellations, disputes: none is needed to sell a seat.
- Payments without prior authorization (NFR2).
- Sign-in (LLD2), telling bots from people, second regions, region loss.

## Estimates

Inputs are assumed.

- **Joins.** 500,000 in the last minute = 8,300/s; at 5 ms a commit, 42 share each.
- **Place checks.** 1 s tick + 1 s copy + 7 s polling + 0.3 s network = 9.3 s (NFR4). 1 million ÷ 7 s ÷ 20,000/s a server = 8 servers; 12 survive a lost zone.
- **Maps.** 50,000 bits × 5,000 fans/s = 250 Mbit/s: no deltas.
- **Payments.** 600/s ÷ 50 events = 12/s. 2,500 ÷ 12 = 208 s: the last still leaves its bank 90 s.

## Proposed Solution

### Overview

This RFC gives each big event a cell: one PostgreSQL database and its servers, deciding line, seats and payments, if the provider honors cancels and failover takes 34 s (Open Questions 1, 2).

*Diagram: fans and operators, through a router, to a cell: twelve servers, primary, two standbys, lock servers, three zones; provider calls and callbacks; sign-in; control database.*

A **tick**, one database call a second per event, alone starts turns and ends anything by time. Whatever else changes a hold, turn or attempt shares a per-event lock, the **gate**; ticks and pauses take it alone.

Deep dives: Line (a million fans, one draw) and Seat Ledger (clocks against banks).

### API

Joining needs sign-in and returns a signed pass, enough for later calls (LLD2). Pages pick `hold_id` and `attempt_id`, so repeats find the original (EC4).

- `POST /events/{id}/line` (FR1): a repeat keeps its place. `409 AT_LIMIT`, `410 ENDED`.
- `GET /events/{id}/me` (FR1, FR4): fans ahead, unsold count, clocks, hold, payment, owned seats.
- `GET /events/{id}/map` (FR2): `403 NO_TURN`.
- `POST /events/{id}/holds {hold_id, seats}` (FR3): `403 NO_TURN`, `409 TAKEN` naming seats, `HOLDING`, `OVER_LIMIT`, `PAUSED`, `503` if unsure.
- `DELETE` on a line or hold gives it up: `409 PAYING`.
- `POST /holds/{hold_id}/payments {attempt_id, card_token}` (FR4): `202`, `410 ENDED`.
- `PUT /admin/events/{id} {cap, paused}` (FR5): operators only.
- `POST /provider/callback`, signed.

### Data model and storage

Access patterns: take named seats, read a fan, find next places, count free seats and turns. All stay inside one event, so `event_id` leads every key:

```text
events      opens_at, closes_at, seat_limit, cap, pay_share, paused_at,
            operator_paused, provider_paused, seed, drawn, next_seq, head
seats       key: seat_id. price, state, account_id. index: free; account_id
fans        key: account_id. seq, state, turn_until, hold_id, hold_until, owned
            index: seq; in a turn
departures  key: n. seq
attempts    key: attempt_id. account_id, seats, amount, state, provider_id,
            fail_at. unique: one running per fan
```

PostgreSQL, a relational database, changes them in one transaction (NFR1), confirmed once a second zone has it (NFR5). Its clock times everything.

### Line

**Joining.** Servers commit joins in batches, numbered from `next_seq` under a row lock: arrival order without clocks.

**The draw.** The opening tick stores a random `seed` and `drawn`, the last number taken. Every server shuffles 1 to `drawn` into the same places, a million in 14 ms; later joins keep their number (FR1). If a zone dies mid-draw, another has the seed or nobody saw it (NFR5).

**Fans ahead.** Each second, servers copy `head`, the last place given a turn, and `departures`, fans who left waiting. The waiting places before mine, counted in memory, never rise.

```text
tick(event, next_places):      -- gate held alone
  1. Fail attempts past fail_at; send the oldest pay_share queued.
  2. Paused: stop.
  3. End holds past hold_until with no running attempt, and turns past
     turn_until with no hold.
  4. Opening: store seed, drawn. Past closes_at: stop.
  5. Start min(cap - turns, free seats - turns without hold) turns.
```

The gate keeps those counts exact (FR2). With every seat held, nobody gets a turn; `me` says "sold out" once all are sold (EC3).

```mermaid
sequenceDiagram
    participant F as Fan's page
    participant S as Cell server
    participant DB as Primary
    participant Z as Standby, other zone
    F->>S: POST line, signed in
    S->>DB: a batch of joins, next numbers
    DB->>Z: log
    Z-->>DB: stored
    S-->>F: pass, joined
    Note over S,DB: opening time
    S->>DB: tick: store seed and last number
    DB->>Z: log
    Z-->>DB: stored
    S->>S: shuffle with the seed, same on every server
    S->>DB: tick: next places in order
    DB-->>S: turns started, head moved
    loop every 1 s, each server
        S->>DB: head and new departures
    end
    loop every 7 s, each page
        F->>S: GET me
        S-->>F: number ahead, from memory
    end
    F->>S: GET me, place now behind head
    S->>DB: read this fan
    S-->>F: your turn, time left
```

**Pros:** one row places a million fans. **Cons:** a turn can start 9.3 s unseen.

### Seat Ledger

The fan's row lock orders one account's clicks; seat locks order fans:

```text
both:  Share the gate; lock the fan.
hold:  Same hold_id or seats held: return it.
       Refuse if paused, closed, turnless, holding or over the limit.
       Lock seats in seat order. Any not free: change nothing, name them.
       Mark them held; hold_until = now + 10 min.
pay:   Attempt running, or same attempt_id: return it.
       Hold live: queue one, fail_at = now + 4 min 58 s.
```

**Overlap (EC5).** One lock order can't deadlock. Simulated, not load-tested, 99% of 500 attempts/s finish within 101 ms (NFR4).

**Late answers (EC1).** If the attempt fails, the next tick frees the seats. A yes sells them only while the attempt runs; a later one is cancelled.

**No lost money (NFR2).** A server opens a payment with `attempt_id` as idempotency key, stores its ID, then authorizes that ID; once cancelled, the ID refuses even a late authorization. It looks up lost replies, and any attempt in its last 30 s. `paid` is captured, `failed` cancelled, until confirmed. A small model, searched exhaustively, broke neither this nor NFR1.

```mermaid
sequenceDiagram
    participant F as Fan's page
    participant S as Cell server
    participant DB as Primary
    participant P as Payment provider
    F->>S: POST hold, seats 11 and 12
    S->>DB: lock fan, lock seats in order, mark held
    S-->>F: held, 10:00 left
    F->>S: POST payment at 9:59 of the hold
    S->>DB: attempt queued, fails at +4:58
    S-->>F: 202, being checked
    DB-->>S: tick marks it sent, 12 a second per event
    S->>P: open payment, key attempt_id
    P-->>S: payment ID
    S->>DB: store the ID
    S->>P: authorize the ID
    Note over DB: 10:00, tick leaves the seats: attempt running
    alt yes before +4:58
        P-->>S: yes, in the reply or a callback
        S->>DB: paid, seats sold, turn over
        S->>P: capture, repeated until confirmed
    else no
        P-->>S: declined
        S->>DB: failed, next tick frees the seats
    else no final answer
        S->>P: look the ID up, last 30 s
        DB-->>S: tick marks it failed and frees the seats
        S->>P: cancel, repeated until confirmed
        P-->>S: a late yes changes nothing
    end
    F->>S: GET me
    S-->>F: paid with seats, or failed
```

**Pros:** no refunds. **Cons:** abandoned payments tie up seats 5 minutes; 600 payments take 1,800 calls.

### Pauses

The gate lets nothing slip past a pause (FR5). Resuming moves hold clocks and unexpired turn clocks on by its length, to at least 2 minutes left.

**Provider silence (EC2).** Cells report attempts sent, and those unanswered after 10 s, to a shared control database. Over half of 20 or more in a minute pauses every cell, 51 s into a simulated silence. Any reply, even "too many requests", is an answer. Test authorizations every 3 s keep counting: a minute mostly answered lifts all but operators' pauses. An operator can resume sooner, until silence pauses again.

### Cells

Quiet events share one under per-event limits, so a crowd slows only itself (NFR3). Payment shares never total over 600/s (LLD1). The primary stops unless lock servers in three zones renew its 20 s lease; only a standby with every confirmed commit replaces it (NFR5). 20 s + 14 s to notice, promote and reconnect (assumed) = 34 s.

## Alternatives Considered

### Line

**Chosen:** One stored seed; servers compute places in memory.

- **A sorted set in Redis, an in-memory store.** Pro: counts fans ahead in one fast call. Con: it confirms writes before copying them: failover can lose a promised place (NFR5).

### Seat Ledger

**Chosen:** Seat rows locked in order, freed only by ticks.

- **Redis holds that expire alone, late payers refunded.** Pro: no ticks. Con: expiry can't see a running payment, so a yes finds the seats gone (EC1, NFR2).

### Store

**Chosen:** PostgreSQL, one primary per cell.

- **CockroachDB, SQL spread over many machines.** Pro: grows and fails over without cells. Con: events share machines, so one crowd slows others (NFR3).

## Failure Modes and Observability

Three modes matter:

- **A zone is lost.** `503` for about 34 s; clocks run on, pages retry at random, overdue attempts are looked up before failing.
- **The primary is slow.** Calls end at 2 s with `503`; a repeat tells the truth.
- **A crowd outgrows its cell.** Checks spread out, so places age. 10 million fans need ten times the servers.

Metrics that track:

- Per event: hold p99, tick time, map and line age, unused turns.
- Attempts unanswered; failed not cancelled; paid not captured.

## Open Questions

1. **Does cancelling block late authorizations?** Current design: assumed, as at Stripe. If not, cancels repeat for a day.
2. **Do failover and ticks fit 34 s and 100 ms?** Current design: assumed. If not, smaller ticks.
3. **Do scoping's defaults stand?** Current design: assumed: 8 seats at most, lines opening 30 minutes early, closing times, unsold counts, absent fans using turns.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Cell | Schema, gate, failover drill, load test (NFR3, NFR5). | none |
| 2 | Seat Ledger | Holds, map (FR3, NFR1, NFR4, EC4, EC5). | Task 1 |
| 3 | Payments | Attempts, imitation provider (FR4, NFR2, EC1, LLD1). | Task 2, **provider** (external, contract) |
| 4 | Line | Joins, draw, pauses (FR1, FR2, FR5, EC2, EC3, LLD2). | Task 3, **sign-in** (external, tokens) |

## Appendix

**Hold simulation.** 50,000 seats, a 7-second-old view, 1 to 8 adjacent seats, 1% of commits at 100 ms; times in ms:

| Attempts/s | Commit | Tick | p50 | p99 | Max |
| --- | --- | --- | --- | --- | --- |
| 500 | 5 | 30 | 1 | 38 | 167 |
| 500 | 5 | 100 | 1 | 101 | 218 |
| 500 | 20 | 100 | 1 | 118 | 252 |
| 5,000 | 5 | 100 | 1 | 94 | 194 |

**Map age (NFR4).** 0.5 s copy + 1 s refresh + 0.3 s network (assumed) = 1.8 s.

**Attempt states.**

| State | Meaning |
| --- | --- |
| queued | Waiting for its event's 12/s; never sent, so failing it needs no cancel |
| sent | The provider may have it; carries the hold |
| paid | Seats sold; capture until confirmed, within 7 days; if refused, the fan keeps them |
| failed | Final; cancel until confirmed, within 15 minutes of the start or the provider's return |

**Minor rivals.**

- Writing every place at the opening: plain columns, but a million updates at 50,000/s (assumed) take 20 s, past NFR4's 10.
- One in-memory process per event, its log replicated: no locks, but a hand-built failover, when locks already meet NFR4.
- Pushing turns over open connections: instant, but 5 million connections, all reconnecting after a zone loss.
- Lending idle payment shares: shorter waits, but one event's burst could use another's (NFR3).
- Authorizing in one call: two calls a payment, but a cancel can overtake the authorization and find nothing.

## References

- [PostgreSQL: Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html), row locks, their order, and the per-event lock.
- [PostgreSQL: Log-Shipping Standby Servers](https://www.postgresql.org/docs/current/warm-standby.html), commits that wait for a standby.
- [Patroni: Replication modes](https://patroni.github.io/latest/replication_modes.html), promoting only a standby with every confirmed commit.
- [Stripe: How Payment Intents work](https://docs.stripe.com/payments/paymentintents/lifecycle), opening, authorizing and cancelling a payment.
- [Stripe: Place a hold on a payment method](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method), authorizing now and capturing within 7 days.
- [Stripe: Rate limits](https://docs.stripe.com/rate-limits), limits that count calls, and testing against an imitation.
- [Redis replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/), confirmed writes a failover can lose.
- [Hello Interview: Ticketmaster](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ticketmaster), the usual answer: expiring holds, and refunds for late payers.
- [Ordered vs optimistic locking](../../trade-offs/ordered-vs-optimistic-locking.md) and [Deadlock handling](../../concepts/deadlock-handling.md), why seats are locked in order.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| 8,300 joins/s at the biggest event, 42 to a commit | NFR3: 500,000 ÷ 60 s, half joining in the last minute (`scoping.md`, Moved out of the rows); 5 ms a commit is `trade-offs/ordered-vs-optimistic-locking.md`'s figure, not measured on PostgreSQL | assumed |
| A turn reaches an open page in 9.3 s at worst, 8.55 s at the 99th percentile | 1 + 1 + 7 + 0.3 s; `times.py`, a million random phases. The 0.3 s of network is assumed | assumed |
| 8 servers for 143,000 place checks a second, 12 with a spare zone | 1,000,000 ÷ 7 ÷ 20,000 = 7.1; 12 over three zones leave 8. A Go probe on a Core i7-8700B answered 114,000 checks/s from memory over loopback HTTP, client and server sharing 12 threads. It did not test encryption, a real network, or a million connections, hence 20,000 | assumed |
| A million places drawn in 14 ms, the same from the same seed, one fan to a place; no relation to arrival (correlation -0.001; the first 5,000 turns spread 451 to 524 over each tenth of the arrivals) | the same probe: a Fisher-Yates shuffle fed by ChaCha8. Every server must run the same shuffle version | observed |
| The number ahead equals a recount with 50,000 departures | the same probe, 300 of 300 random fans | observed |
| 250 Mbit/s of maps an event | NFR3: 5,000 fans × 50,000 bits, once a second | inferred |
| A map is at most 1.8 s old | 0.5 + 1 + 0.3 s; the 0.3 s of network is assumed | assumed |
| 12 payments/s an event; the last of a wave waits 208 s, or 88 s if the wave is spread over its 2 minutes | LLD1: 600 ÷ 50; NFR3: 2,500 ÷ 12 = 208; 208 - 120 = 88; `times.py` gives 207 and 88. 298 - 208 = 90 s left for the bank | assumed |
| 99% of hold attempts finish within 101 ms at 500/s | `holds.py`, a discrete-event model of the gate, the seat locks, 64 connections, 1 ms of work, a 5 ms commit (1% take 100 ms) and a 100 ms tick every second, for 30 s. It tests queueing only. It did not run PostgreSQL, the network to the fan, or the size of a real tick; Task 1 must | assumed |
| No paid order without its seat, no second paid order, no capture without a paid order, no reserved money without a cancel on its way | `pay.py`, a breadth-first search of all 23,716 states of 1 seat, 2 fans and 3 attempts, with messages lost, repeated, delayed and reordered, and pauses. The same checks fail when a fan may give up a hold mid-payment, when time frees a paying hold, when capture comes before the record, and when opening and authorizing are one call. It did not test failover, several seats, or the lengths of clocks, and it takes each call as atomic, which the gate and the row locks must provide | observed |
| Pay must share the gate too | PostgreSQL re-checks only the updated row after a lock wait, not other rows, so a tick that waited on the fan's row could miss a new attempt: [Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html), read 12/30/26 | inferred |
| A per-event lock can be shared or exclusive and ends with its transaction | [PostgreSQL: System Administration Functions](https://www.postgresql.org/docs/current/functions-admin.html) and [Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html), read 12/29/26 | observed |
| A steady run of holds can't starve a pause or a tick | conflicting lock requests are granted in order of arrival: [PostgreSQL lock manager README](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/storage/lmgr/README), a branch, not a pinned commit, read 12/29/26 | observed |
| Locking in one order avoids deadlock | [PostgreSQL: Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html), read 12/29/26 | observed |
| A commit returns only after a standby has it on disk | [PostgreSQL: Log-Shipping Standby Servers](https://www.postgresql.org/docs/current/warm-standby.html), read 12/29/26 | observed |
| A crashed primary must rejoin as a standby: on restart it would show commits no standby has | the same page: waiting transactions "will be marked fully committed once the primary database recovers" | observed |
| Only a standby with every confirmed commit is promoted; with no standby, writes stop | [Patroni: Replication modes](https://patroni.github.io/latest/replication_modes.html), read 12/29/26 | observed |
| Failover takes 34 s | a 20 s lease, Patroni's [documented minimum](https://patroni.github.io/latest/dynamic_configuration.html), read 12/29/26; 4 s to notice, 5 s to promote and 5 s to reconnect are assumed. Task 1's drill settles it | assumed |
| A payment is opened, then authorized by ID; cancelling it blocks later attempts, releases the money and can't be undone | [Stripe: How Payment Intents work](https://docs.stripe.com/payments/paymentintents/lifecycle), read 12/29/26. LLD1 doesn't promise it of the provider: Open Question 1 | observed |
| A lost reply is looked up rather than resent | a repeated key returns the saved reply, `500` included: [Stripe: Idempotent requests](https://docs.stripe.com/api/idempotent_requests), read 12/29/26. If opening failed, no ID exists and nothing was authorized | observed |
| Callbacks repeat and arrive out of order | [Stripe: webhooks](https://docs.stripe.com/webhooks), read 12/29/26 | observed |
| An online card authorization lasts 7 days | [Stripe: Place a hold on a payment method](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method), read 12/29/26 | observed |
| 600 payments/s are 1,800 calls/s, and limits count calls | open, authorize, capture; [Stripe: Rate limits](https://docs.stripe.com/rate-limits), read 12/29/26 | inferred |
| Sales pause 51 s after the provider goes silent | `times.py`: at 60 payments/s over all events, 30 s for half the minute's window, 10 s until an attempt counts, up to 10 s to report and act. At 1/s, up to 60 s; at 0.5/s, up to 73 s; near 20 a minute, minutes, since EC2 needs 20 attempts. A steady rate only | inferred |
| Redis can lose confirmed writes in a failover | [Redis replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/), read 12/29/26 | observed |
| The usual answer uses expiring Redis locks and refunds the buyer who loses the seat | [Hello Interview: Ticketmaster](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ticketmaster), read 12/30/26 | observed |
| CockroachDB spreads events over shared machines | ranges are distributed among the cluster's nodes: [Architecture Overview](https://docs.cockroachlabs.com/docs/stable/architecture/overview), read 12/30/26; that one event's crowd then slows others follows, not measured | inferred |
| Writing a million places takes 20 s | 1,000,000 ÷ 50,000 rows/s; the rate is assumed, none measured | assumed |

## Revision log

- R0: first draft, 1,468 words. Departures from the defaults in `scoping.md`: seats come back at the next tick, up to 1 s after a hold ends, not at once, so that one step a second does everything time does; an attempt fails at 4 min 58 s, not 5 min, so that the tick lands inside NFR2; a payment takes three provider calls, not two, so that a cancel can't miss an authorization still on its way. Defaults kept but not written in the body: orders kept 7 years, and the page's warning that a failed first card may still reserve the money.

## Objection responses

