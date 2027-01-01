# RFC: Ticketmaster

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A popular event draws about 1 million fans for 50,000 seats.

## Problem Statement

Checking a seat, charging, then marking it sold lets two fans pay for it. The forcing question is how to decide each seat once while clocks, banks and fans compete.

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

- Search, the event's public page: fans arrive by a link. Sign-in: an existing service (LLD2).
- General admission, resale, transfers, dynamic pricing, promo codes, taxes, currencies, accessible seating, notices, barcodes, creating or changing events, cancellations, disputes, payments without prior authorization, bot detection, second regions, region loss: not needed to sell a seat.

## Estimates

Inputs are assumed.

- **Joins.** 500,000 in the last minute = 8,300/s: 42 share a 5 ms commit.
- **Payments.** Of LLD1's 600/s, 50 big events get 11 each; quiet ones share 50. If 2,500 pay at once, the last waits 2,500 ÷ 11 = 228 s. Failing at 298 s leaves its bank 70 s.

## Proposed Solution

### Overview

This RFC sells each big event from its own cell, one PostgreSQL database and its servers, given Open Questions 1-3's assumptions.

One big event's cell:

```mermaid
flowchart TB
  arrive["CDN, DNS,<br/>sign-in"]:::external
  fans(["Fans' pages"]):::external
  operators(["Operators"]):::external
  callbacks("Callback servers"):::shared
  provider["Payment provider"]:::external

  subgraph cell [One event's cell]
    locks("Lock servers<br/>one per zone")
    lb{{"Load balancers<br/>one per zone"}}
    servers("Servers ×12, three zones<br/>line and map in memory")
    primary[("PostgreSQL primary<br/>in one zone")]:::leader
    standbys[("Standbys<br/>in the other two")]:::store
  end

  control[("Control database")]:::shared

  arrive -->|"page files, addresses,<br/>token to join"| fans
  fans ==>|"line, map,<br/>holds, payments"| lb
  operators -->|cap, pause| lb
  provider -->|callbacks| callbacks
  callbacks -->|to the event's cell| lb
  provider <-->|"open, authorize,<br/>capture, cancel"| servers
  lb ==>|requests| servers
  servers ==>|"ticks, holds,<br/>payments"| primary
  servers <-.->|"counts out,<br/>pauses, shares in"| control
  locks -..->|20 s lease| primary
  primary -->|log| standbys

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef shared fill:#ede9fe,stroke:#7c3aed,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style cell fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers; **green:** databases; **purple:** shared by all events; **gray:** external.
- **Thick:** sale traffic; **dotted:** background work.

Only the **tick**, one database call a second per event, starts turns; `last_tick` stops duplicates. Whatever else changes a hold, turn or attempt shares a per-event lock, the **gate**; ticks and pauses, which alone end anything by time, take it exclusively, so counts are exact (FR2) and nothing slips past a pause (FR5).

Deep dives: Line (a million fans), Seat Ledger (clocks against banks).

### API

Joining needs sign-in and returns a signed pass, enough for later calls (LLD2). Pages pick `hold_id` and `attempt_id`, so repeats find the original (EC4).

- `POST /events/{id}/line` (FR1): a repeat keeps its place. `409 AT_LIMIT`, `410 ENDED`.
- `GET /events/{id}/me` (FR1, FR4): fans ahead, unsold count, clocks, hold, payment, the bank's request, owned seats.
- `GET /events/{id}/map` (FR2): `403 NO_TURN`.
- `POST /events/{id}/holds {hold_id, seats}` (FR3): `403 NO_TURN`, `409 TAKEN` naming seats, `HOLDING`, `OVER_LIMIT`, `PAUSED`, `410 ENDED`, `503` if unconfirmed.
- `DELETE /events/{id}/line`, `DELETE /events/{id}/holds/{hold_id}`: `409 PAYING`.
- `POST /events/{id}/holds/{hold_id}/payments {attempt_id, card_token}` (FR4): `202`, `410 ENDED`.
- `PATCH /admin/events/{id} {cap?, paused?}` (FR5): operators only.
- `POST /provider/callback`, signed: shared servers forward it to the named event's cell.

### Data model and storage

Taking or counting seats and finding fans, next places or due payments stay in one event, so `event_id` leads every key:

```text
events      opens_at, closes_at, seat_limit, cap, pay_share, paused_at,
            operator_paused, provider_paused, resumed_at, last_tick,
            ticking_since, seed, drawn, next_seq, head
seats       key: seat_id. price, state, account_id.
            index: unsold, by state; account_id
fans        key: account_id. seq, state, turn_until, hold_id,
            hold_until (empty once ended), owned
            index: seq; in a turn
departures  key: n. seq (a waiting fan who left)
attempts    key: account_id, attempt_id. seats, amount, state, fail_at,
            card_token (not the card), pay_key,
            provider_id, bank_step, due_at, checked_at, settled
            unique: one running per fan. index: fail_at; due_at
```

PostgreSQL, a relational database, changes them in one call and transaction (NFR1), so lost servers hold no locks; it confirms once a second zone has the change (NFR5). Its clock times these rows.

### Line

**Joining.** Servers commit joins in batches, numbered from `next_seq` under a row lock: arrival order.

**The draw.** The opening tick stores a random `seed` and `drawn`, the last number taken. Every server shuffles 1 to `drawn` the same way; later joins keep their number (FR1).

**Places and maps.** Servers answer from memory. Each second they copy `last_tick`, `head` (the last place given a turn) and new `departures`; every 0.5 s, turns and unsold seats, free or held (NFR4). "Sold out" waits until none is unsold (EC3). Servers without a new `last_tick` for 40 s, longer than a failover, answer `503` (NFR5). Pages, even reloaded, ignore answers with an older `last_tick` (FR1).

```text
tick(event, next_places):
  1. Set last_tick. Fail attempts past fail_at. One with a provider_id
     first needs a look-up, answered or timed out, begun after both
     fail_at-5s and ticking_since, when ticks last restarted.
     Mark the oldest pay_share queued sent, due now.
  2. Paused: stop.
  3. End holds past hold_until with no running attempt (EC1), and turns past
     turn_until with no hold.
  4. Before opens_at or past closes_at: stop. No seed: draw.
  5. Start min(cap-turns, free_seats-turns_without_hold) turns,
     skipping places no longer waiting.
```

```mermaid
sequenceDiagram
    participant F as Fan's page
    participant S as Cell server
    participant DB as Primary
    participant Z as Standby, other zone
    Note over F: page from the CDN picks a zone's hostname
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
        S->>DB: last_tick, head, new departures
    end
    loop every 7 s, each page
        F->>S: GET me
        S-->>F: fans ahead and unsold count, from memory
    end
    F->>S: GET me, place now behind head
    S->>DB: read this fan
    S-->>F: your turn, time left
```

**Pros:** one row places a million fans. **Cons:** a turn can go 9.3 s unseen.

### Seat Ledger

One owner per seat (NFR1), within NFR4's time (Appendix):

```text
hold:  Lock the fan's row. Same hold_id or seats held: return it, or 410 if ended.
       Refuse if paused, closed, holding, over the limit, or not in a
       turn, which buying or turn_until ends.
       Lock seats in seat order, so none deadlock (EC5). Any not free:
       change nothing, name them.
       Mark them held; hold_until: now+10:00.
pay:   Lock the fan's row. Attempt running, or this account's attempt_id:
       return it. 410 if that hold has ended or, outside a pause,
       is past hold_until. Else queue one, fail_at: now+4:58.
step:  Each second, any server claims rows past due_at for up to 10 s and
       makes each one's next call.
```

**No lost money (NFR2).** If a server dies, another looks the payment up and finishes from the row. Calls carry idempotency keys built on `pay_key`, a server-made random value per attempt, so repeats change nothing and no two attempts share a payment. The payment's ID is stored before authorizing, and only while the attempt runs, so failures without one need no cancel. Once cancelled, a payment refuses late authorizations.

```mermaid
sequenceDiagram
    participant F as Fan's page
    participant S as Cell server
    participant DB as Primary
    participant P as Payment provider
    loop every 0.5 s, each server
        S->>DB: copy unsold seats and turns
    end
    loop every 1 s, page in its turn
        F->>S: GET map
        S-->>F: free seats, from memory
    end
    F->>S: POST hold, seats 11 and 12
    S->>DB: lock fan, lock seats in order, mark held
    S-->>F: held, 10:00 left
    F->>S: POST payment at 9:59 of the hold
    S->>DB: attempt queued, fails at +4:58
    S-->>F: 202, being checked
    DB-->>S: tick marks it sent, 11 a second per event
    Note over S,DB: any server takes it, another if that one dies
    S->>P: open payment, key from pay_key
    P-->>S: payment ID
    S->>DB: store the ID, if the attempt still runs
    S->>P: authorize the ID with card_token
    opt bank wants a second step
        P-->>S: the bank's request
        S->>DB: store it
        F->>S: GET me
        S-->>F: the bank's request
        F->>P: approve at the bank
    end
    Note over DB: 10:00, tick leaves the seats: attempt running
    alt yes before +4:58
        P-->>S: yes, in the reply or a callback
        S->>DB: paid, seats sold, turn over
        S->>P: capture, repeated until confirmed
        S->>DB: settled
    else no
        P-->>S: declined
        S->>DB: failed, next tick frees the seats
        S->>P: cancel, repeated until confirmed
        S->>DB: settled
    else no final answer
        S->>P: look the ID up, 5 s before the deadline
        DB-->>S: tick marks it failed and frees the seats
        S->>P: cancel, repeated until confirmed
        S->>DB: settled
        P-->>S: a late yes changes nothing
    end
    F->>S: GET me
    S-->>F: paid with seats, or failed
```

**Pros:** no refunds. **Cons:** abandoned payments tie up seats 5 minutes.

### Pauses

A pause first ends whatever has run out. Resuming moves hold clocks and unexpired turn clocks on by its length, leaving each at least 2 minutes (FR5).

**Provider silence (EC2).** A shared control database counts payments sent, and those unanswered: no refusal or authorization reply after 10 s. Over half unanswered, of 20+ in a minute, pauses every event. Test authorizations go out every 3 s; a mostly answered minute lifts all but operators' pauses. Operators can resume an event sooner, restarting its count.

### Cells

Quiet events share a cell, under per-event limits. DNS points an event's hostname for each zone at its cell's load balancer there, so crowds slow only themselves (NFR3). Pages load from a CDN and call a random zone's hostname, then another's after 3 s unanswered, or at random within 5 s of a `503`.

The control database takes payment shares back before regranting, to stay within 600/s (LLD1). Each primary stops unless lock servers in three zones renew its 20 s lease; only a standby with every confirmed commit replaces it (NFR5).

## Alternatives Considered

### Line

**Chosen:** One stored seed; servers compute places in memory.

- **A sorted set in Redis, an in-memory store.** Pro: counts fans ahead in one call. Con: it confirms writes before copying them: failover can lose a promised place (NFR5).

### Seat Ledger

**Chosen:** Seat rows in PostgreSQL, never freed while a payment runs.

- **Redis holds that expire alone, extended when payment starts.** Pro: no ticks, few writes. Con: failover can lose the hold or its extension, freeing the seats mid-payment (EC1, NFR5).

## Failure Modes and Observability

Three modes matter:

- **A zone is lost, or cut off from the primary.** `503` for up to 34 s while clocks run on; pages recover within 53 s.
- **The primary is slow.** Calls end at 2 s with `503`.
- **A shared part is down.** Sales go on (NFR3). DNS, CDN, sign-in: only newcomers wait. Callback servers: look-ups replace them. Control database: operators pause and resume by hand.

Metrics that track:

- Per event and zone: hold p99, tick time, map and line age, unused turns; attempts unanswered or unsettled.

## Open Questions

1. **Does cancelling block late authorizations?** Current design: assumed, as at Stripe. If not, repeat cancels for a day.
2. **Does failover fit 34 s, ticks 100 ms?** Current design: assumed. Else smaller ticks; past 37 s, raise the 40 s limit; past 43, shorten pages' waits; past 47, speed failover or renegotiate NFR5.
3. **Does LLD1's 600 count payments or calls?** Current design: assumed payments, each three calls. If calls, 2,500 payments take 625 s: contract for more, or cap turns at a third, missing NFR3.
4. **Do scoping's defaults (8 seats an account) stand?** Current design: assumed. If not, settings change.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Cell | Schema, gate, hostnames, failover drill, load test (NFR3, NFR5). | none |
| 2 | Seat Ledger | Holds, map (FR3, NFR1, NFR4, EC4, EC5). | Task 1 |
| 3 | Payments | Attempts, imitation provider (FR4, NFR2, EC1, LLD1). | Task 2, **provider** (external, contract) |
| 4 | Line | Joins, draw, pauses (FR1, FR2, FR5, EC2, EC3, LLD2). | Task 3, **sign-in** (external, tokens) |

## Appendix

**Hold simulation (NFR4).** 500 attempts/s, 100 ms ticks: 99% within 101 ms with 5 ms commits, 118 with 20 ms.

**Page age (NFR4).** Maps, 1.8 s: 0.5 s copy, 1 s refresh, 0.3 s network (assumed). A new turn, 9.3 s: 1 s tick, 1 s copy, 7 s polling, 0.3 s. Place checks: 1 million ÷ 7 s ÷ 20,000/s = 8 servers, 12 with a spare zone; 10 million: ten times more.

**Failover (NFR5).** 34 s: 20 s lease, 4 s to notice, 5 s to promote, 5 s to reconnect (assumed). Pages in a lost zone, 44 s: failover, 2 s call, 5 s retry, 3 s unanswered. Cut off, 53 s: 1 s copy, 40 s limit, 7 s polling, 5 s retry. If a server dies too, the last bank gets 70 - 34 - 10 = 26 s.

**Draw (NFR5).** Places show only once a second zone has the seed.

**Attempt states.**

| State | Meaning |
| --- | --- |
| queued | Waiting for its event's share |
| sent | The provider may have it |
| paid | Seats sold; capture within 7 days; if refused, the fan keeps them |
| failed | Final; cancel within 15 minutes of the start or the provider's return |

Unanswered attempts are looked up after 10 s and again 5 s before their deadline, with a 3 s timeout. A later yes whose reply and callback are lost is missed, its money released.

**Minor rivals.**

- CockroachDB, a distributed SQL database: grows and fails over without cells, but crowds share its machines (NFR3).
- Pushing turns: instant, but 5 million connections.
- Leaving each payment to the server that took it: no stored token, but dies with that server (NFR5).

## References

- [PostgreSQL: Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html), row locks, their order, and the per-event lock.
- [PostgreSQL: Log-Shipping Standby Servers](https://www.postgresql.org/docs/current/warm-standby.html), commits that wait for a standby.
- [Patroni: Replication modes](https://patroni.github.io/latest/replication_modes.html), promoting only a standby with every confirmed commit.
- [Stripe: How Payment Intents work](https://docs.stripe.com/payments/paymentintents/lifecycle), opening, authorizing and cancelling a payment.
- [Stripe: Idempotent requests](https://docs.stripe.com/api/idempotent_requests), repeating a call without doing it twice.
- [Stripe: Place a hold on a payment method](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method), authorizing now and capturing within 7 days.
- [Stripe: Rate limits](https://docs.stripe.com/rate-limits), limits that count calls, and testing against an imitation.
- [AWS: Using Amazon Route 53](https://docs.aws.amazon.com/wellarchitected/latest/reducing-scope-of-impact-with-cell-based-architecture/using-amazon-route-53.html), a DNS name for each tenant that leads to its cell.
- [AWS: Network Load Balancers](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/network-load-balancers.html), one address and one DNS name in each zone.
- [AWS: What is Amazon CloudFront?](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Introduction.html), what a CDN does.
- [Redis replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/), confirmed writes a failover can lose.
- [Hello Interview: Ticketmaster](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ticketmaster), the usual answer: expiring holds, and refunds for late payers.
- [Ordered vs optimistic locking](../../trade_offs/ordered-vs-optimistic-locking.md) and [Deadlock handling](../../concepts/deadlock-handling.md), why seats are locked in order.

