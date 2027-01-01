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

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| 8,300 joins/s at the biggest event, 42 to a commit | NFR3: 500,000 ÷ 60 s, half joining in the last minute (`scoping-record.md`, Moved out of the rows); 5 ms a commit is `trade_offs/ordered-vs-optimistic-locking.md`'s figure, not measured on PostgreSQL | assumed |
| A turn reaches an open page in 9.3 s at worst, 8.55 s at the 99th percentile | 1 + 1 + 7 + 0.3 s; `times.py`, a million random phases. The 0.3 s of network is assumed | assumed |
| 8 servers for 143,000 place checks a second, 12 with a spare zone | 1,000,000 ÷ 7 ÷ 20,000 = 7.1; 12 over three zones leave 8. A Go probe on a Core i7-8700B answered 114,000 checks/s from memory over loopback HTTP, client and server sharing 12 threads. It did not test encryption, a real network, or a million connections, hence 20,000 | assumed |
| A million places drawn in 14 ms, the same from the same seed, one fan to a place; no relation to arrival (correlation -0.001; the first 5,000 turns spread 451 to 524 over each tenth of the arrivals) | the same probe: a Fisher-Yates shuffle fed by ChaCha8. Every server must run the same shuffle version | observed |
| The number ahead equals a recount with 50,000 departures | the same probe, 300 of 300 random fans | observed |
| A map is at most 1.8 s old | 0.5 + 1 + 0.3 s; the 0.3 s of network is assumed. `r2map.py`, 5,000 pages and 12 servers for a minute, with the text's 0.5 s and 1 s: at most 1.85 s old when a copy takes 10 to 200 ms to read; with 1 refresh in 100 also lost, 0.26% of the time shown is over 2 s, inside NFR4's 1%. The read times and losses are inputs | assumed |
| 5,000 fans' maps cost the primary 24 reads a second | 12 servers (the place-check row) × 2 copies a second; NFR3's 5,000 turns refreshing each second are 5,000 answers from memory. Each read lists the unsold seats, up to 50,000, through their index, and the 5,000 turns; that is no more than the free seats alone at the opening, when every unsold seat is free. An index can't answer alone for rows changed recently ([PostgreSQL: Index-Only Scans](https://www.postgresql.org/docs/current/indexes-index-only-scans.html), read 12/30/26), so its cost has to be measured: no PostgreSQL was available here, `holds.py` leaves these reads out, and Task 1's load test must include them. A server learns of a new or ended turn up to one copy late, so a first map can be refused once and a last one shown 0.5 s too long. The page asks for the map again while `me`, which reads the row, shows a turn (Task 2); `hold` reads the row itself | assumed |
| "Sold out" never shows while a seat is only held | the count is taken over the unsold seats, held ones included, and a sold seat never comes back, so an old copy can only show too many. A server with no copy yet answers `503`, not 0. `r3zone.py`, 50 imitation sales of 300 seats: counting unsold seats, no copy showed 0 early; counting free seats, over half did. It checked the rule, not a database | observed |
| Each event can have a hostname that leads to its own cell | AWS describes this form of cell router: "Give each tenant a custom DNS record", pointed at the tenant's cell: [Using Amazon Route 53](https://docs.aws.amazon.com/wellarchitected/latest/reducing-scope-of-impact-with-cell-based-architecture/using-amazon-route-53.html), read 12/30/26 | observed |
| A shared router is the part to avoid | it "presents itself as a single point of failure" and must scale with all cells together: [About resilience of the cell router](https://docs.aws.amazon.com/wellarchitected/latest/reducing-scope-of-impact-with-cell-based-architecture/about-resilience-of-the-cell-router.html), read 12/30/26. At NFR3's size it would carry 5 million ÷ 7 s = 714,000 place checks a second, and one event's surge would use up what the others need | inferred |
| Cached DNS answers outlast a DNS outage | an event's cell and its load balancers' addresses don't change during its sale, even when a zone is lost, since pages change hostname instead, so the answers can be cached for as long. The addresses must be fixed ones: a balancer can have one static address in each zone, while AWS's own balancer names are cached for only 60 s ([How Elastic Load Balancing works](https://docs.aws.amazon.com/elasticloadbalancing/latest/userguide/how-elastic-load-balancing-works.html), read 12/30/26). A fan whose resolver has no cached answer can't arrive until DNS is back | inferred |
| A page can choose its zone | a load balancer has one address in each zone and a DNS name for each: [AWS: Network Load Balancers](https://docs.aws.amazon.com/elasticloadbalancing/latest/network/network-load-balancers.html), read 12/30/26. With one name for all zones, "the client determines which IP address to use" ([How Elastic Load Balancing works](https://docs.aws.amazon.com/elasticloadbalancing/latest/userguide/how-elastic-load-balancing-works.html), read 12/30/26), and a page has no say in that. A page can give up on a call after a time it sets: [MDN: AbortSignal.timeout](https://developer.mozilla.org/en-US/docs/Web/API/AbortSignal/timeout_static), read 12/30/26. The three names follow from the event's ID and the zone, so no table is needed; the servers must allow calls from the CDN's hostname. Changing zone is safe for a hold or a Pay, whose repeats find the original (EC4) | observed |
| The page itself can't come from the cell | the link would have one hostname, so a fan arriving while a zone is down would meet the same problem before any of our code ran. A CDN keeps copies in "multiple edge locations around the world": [What is Amazon CloudFront?](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Introduction.html), read 12/30/26. The files are the same for every event. At 200 KB a page (assumed), the 41,700 joins a second of all events (`scoping-record.md`, Moved out of the rows) are 8.3 GB/s, which the vendor must confirm it can carry. If the CDN is down, open pages go on and nobody new can open one | inferred |
| Pages leave a lost zone, silent or cut off from the primary, inside NFR5's minute | silent: 34 s of failover + a 2 s call that ends in a `503` + 5 s until the retry + 3 s if that retry meets the lost zone = 44 s. Cut off: the last tick may be copied up to 1 s after the cut, servers there answer from an old copy for 40 s, a page asks within 7 s and gets a `503`, and calls another zone within 5 s = 53 s. `r4zone.py`, 6,000 pages of each kind (waiting in line, showing a map, making a call that needs the primary) over 5 runs, using only the text's rules, saw at most 43.7 s and 52.2 s, inside the two sums, whether the primary was in that zone or not. Under round 3's text a third were still there at 60 s. It has no network delay (0.3 s assumed), no load and no real servers. The 40, 3 and 5 s are design choices; the 34 s is assumed, so the result is. Task 1's drill must cut a zone off as well as kill it | assumed |
| The rule leaves the line where it is in a healthy zone | `r4zone.py`: when the primary stops for 3, 10, 30 or 38 s and every zone is healthy, no page waiting in line or showing a map changes zone, since the limit is longer than the stop. With a 5 s limit, 87% of the line would change zone in a 10 s stop and all of it in a failover, with up to 41% of it connecting in one second. A page whose own call fails does change zone, and at random, so healthy zones trade such pages evenly. In a 3 s stop at the busiest minute of joining that is 8,300 × 3 = 25,000 of a million. In a 34 s failover it is 8,300 × 34 = 282,000, each calling again about every 3.5 s: 81,000 calls a second, 10,000 on each of 8 servers. Not tested; Task 1's load test must | assumed |
| 40 s fits between a failover and the minute | a new tick shows up to 3 s after a failover ends (1 s to run, 1 s to be copied, and the last one seen was up to 1 s old), so the limit must be over 34 + 3 = 37 s; and 1 + limit + 7 + 5 + 0.3 must stay under 60, so at most 46 s. If Task 1's drill finds a failover of 37 to 43 s, the limit moves up with it; past 43 s the pages' own waits must shrink too (next row). Leaving the limit at 40 with a 45 s failover makes 42% of the pages ask in the busiest second (`r4zone.py`): 420,000/s at the biggest event, over the 240,000 that 12 servers are sized for | assumed |
| A failover longer than 34 s still fits the minute, up to 47 s with the waits chosen here | *To 43 s:* limit 46, and 1 + 46 + 7 + 5 + 0.3 = 59.3 s. *To 47 s:* polls every 4 s, retries within 3 s and a limit of 51: 1 + 51 + 4 + 3 + 0.3 = 59.3 s. `r4zone.py`'s model with those numbers (`e_failover2.py`, 20,000 pages of each kind over 5 runs) saw at most 58.5 and 58.4 s, and no page waiting in line or showing a map left a healthy zone; with a 45 s failover, a limit of 49 and the old waits, some pages passed 61 s. It has no network, load or real failover. *The price:* old copies are served for up to 46 or 51 s; 1,000,000 ÷ 4 ÷ 20,000 = 13 servers for place checks, 21 with a spare zone, not 12; more retries, which Task 1's load test must cover; and the last bank, if a server dies too, gets 70 - 43 - 10 = 17 s, or 13, not 26. *Why 47 s is the line:* it is as far as polls every 4 s and retries within 3 s reach. Still shorter waits would reach a little further, for more servers and more retries, and the design chooses to stop here. Past 47 s the failover must get faster, or NFR5's minute goes back to the user, who signed it. Task 1's drill measures it | assumed |
| Pages never go back to an older answer | every answer carries the `last_tick` it was read with, and the page keeps the newest answer it has shown in the browser's storage, which a reload doesn't clear: "saved across browser sessions" ([MDN: localStorage](https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage), read 12/30/26), kept for each event and account. It compares maps with maps, and `me` with `me` and with the replies to a hold, a give-up or a Pay; after such a reply it also ignores a `me` with the same tick unless it shows the change. `last_tick` doesn't go back in a failover, since only confirmed ticks are visible and only a standby that has them all takes over. `e_older.py`, 12,000 pages, one call in 100 failing and a reload every 200 s on average, zone cut off for good: without the rule 4.8% of pages in line and 15.9% of those showing a map went back, by up to 33 and 38 s; with it, none, and pages left the zone no later. In healthy zones it ignored nothing. In a failover it ignored 4% of the line's answers, one tick older, which is why an older answer is ignored and not treated as a `503`: that made pages change zone six times as often. The rates are inputs; replies to changes, storage and real browsers were not tested. *Where it fails:* a second device, a private window opened again or a browser that stores nothing has no earlier answer, so it can still show an old one until the 40 s limit; the turn is safe, and a hold or Pay sent there gets `503` and changes zone. Task 4 tests a reload into a cut-off zone | assumed |
| Servers must watch `last_tick`, not whether the primary answers | a primary cut off along with its zone still answers reads there until its 20 s lease ends. `r4zone.py`: counting any answered copy as fresh, a third of the pages were still there at 60 s, the last until 71.7. It can't confirm a tick, though, and an unconfirmed commit isn't visible to others: PostgreSQL waits for the standby while the transaction must "still show as running" ([xact.c](https://github.com/postgres/postgres/blob/2e2730908632ce3cc3a2427f3cae249242060402/src/backend/access/transam/xact.c#L1563-L1567), read 12/30/26). A server times the 40 s on its own clock from when it last saw the value change. Every tick sets it, also in a pause and outside opening hours, from the moment the line opens until the event's last payment is settled; after that `me` is read from the rows and the limit doesn't apply. A server that has no copy yet answers `503` | inferred |
| How each other failure meets the rule | *Slow zone:* answers over 3 s count as unanswered; calls to the primary over 2 s end in `503`; copies over 2 s fail, and 40 s of failures is a zone cut off. Copies that take under 2 s leave places at most about 3 s older. *Control database out of reach:* the rule doesn't use it. *One server cut off, not its zone:* its pages change zone in the same way. *A zone that gets one copy through now and then* never reaches 40 s, so its waiting pages can see places up to 40 s old: the gap that is left. Line age for each zone shows it: an alert fires when one zone's passes 10 s, NFR4's bound, while another zone's doesn't; in a failover they all pass it together, so it stays quiet (Task 1). An operator can take that zone's servers out, which makes it a silent one. If the alert is missed, the gap stays. Reasoned from the text, not simulated | inferred |
| Servers must give up on a slow call, not cancel it | a cancelled wait leaves the change "already committed locally, but might not have been replicated" ([syncrep.c](https://github.com/postgres/postgres/blob/2e2730908632ce3cc3a2427f3cae249242060402/src/backend/replication/syncrep.c#L311-L325), read 12/30/26), so others could see a hold, or a tick, that a failover then loses (NFR5). After 2 s the server answers `503` and lets the call finish or fail by itself; the repeat finds what happened. Task 1 | observed |
| A lost server can't leave the gate locked | otherwise one server lost between two statements would block every tick, in every zone. Each change is one function call, which removes the "extra round trips between client and server" ([PL/pgSQL overview](https://www.postgresql.org/docs/current/plpgsql-overview.html)); if the caller disappears, "the backend will probably finish the query before noticing the disconnection", and an open transaction is rolled back ([Message flow, Termination](https://www.postgresql.org/docs/current/protocol-flow.html)), both read 12/30/26. `holds.py` already assumes no round trip while locks are held | observed |
| What `me` and the tick must not get wrong in the build | an answer from memory has no owned seats, so it leaves that field out rather than sending it empty; the page reads the fan's row when it opens, and whenever its pass is for a place already left (FR1, FR4). Step 5 of the tick skips only places that someone has left or used, never numbers nobody has taken yet, or the next fan to join would get a number `head` has passed (FR2). Task 4 tests both, the second by letting the line run empty before a fan joins | inferred |
| Callbacks need a shared address, and losing it loses no payment | an account can register up to 16 destinations, fewer than 50 cells: [Stripe: webhooks](https://docs.stripe.com/webhooks), read 12/30/26; failed deliveries are repeated for up to three days. At most 600 payments/s pass, whatever the crowd. Without callbacks, the look-ups at 10 s and at 293 s find any yes the bank gave by then, so an attempt still ends within NFR2's 5 minutes, only later. The hostnames come from the event that the payment names, so the servers keep no table; they try the next zone after a `503` or 3 s, as pages do, and if none answers they return an error, so the provider repeats the callback | inferred |
| 11 payments/s for a big event; the last of 2,500 waits 228 s, or 107 s if the wave is spread over its 2 minutes | NFR3 and LLD1: 2,500 ÷ 11 = 227.3; 227.3 - 120 = 107.3 | assumed |
| Payments stay within 600/s over all events | 50 big events (NFR3) × 11 = 550, and 50 for quiet events and test authorizations (one every 3 s). Each tick sends at most its event's stored `pay_share`, `last_tick` stops a second tick in a second, and the quiet events' cell counts its events' sends against one total of 50. A share is lowered in one cell before it is raised in another, so moving one never passes the total; with the control database down, shares stay as they are. With 12 for each big event nothing was left for quiet ones. That 50/s is enough for quiet events is assumed, since no row gives their load, but it is about 7 times the whole platform's average: 646 million tickets in 2025 (`scoping-record.md`, Evidence) ÷ 31.5 million s = 20.5 a second, ÷ 3 to an order = 6.8 payments/s | inferred |
| The last bank gets 70 s, 60 if a server dies, 26 if the database also fails over | 298 - 228 = 70; - 10 s of claim = 60; - 34 s of failover = 26. `crash3.py`, 60 runs of 2,500 payments a case, each with one crash at a random time, saw at least 70 s with one server lost and 36 s with a zone and the primary lost, so the worst case is arithmetic, not observed. Call and bank times are inputs | assumed |
| Any server can finish any attempt | `crash3.py`: with a server lost, every payment reached the bank. With the card token kept only by the server that took Pay, 4,668 of 150,000 never did; with nobody taking over a sent attempt, 11. With a zone lost, 1 yes of 150,000 was missed (the run was not traced). It did not run a database or a provider | observed |
| Overdue attempts must be looked up after a failover | `crash3.py`: 60 runs with the database lost 1 to 28 s before a wave's deadline and half the banks taking 5 to 120 s. Failing them at the first tick failed 437 of 150,000 whose yes had come in time; waiting for a look-up after the ticks restart failed none. The longest attempt took 340 s, which NFR5 allows. Ticks count as restarted after 5 s without one (assumed) | observed |
| A look-up that times out must count | `crash3.py`, 10 runs of 2,500 payments opened at a provider that then falls silent: counted, every attempt ends within 299 s; if only an answered look-up counted, none ended while the silence lasted. Look-ups begin by 294 s, time out by 297, and the tick after 298 fails the attempt | observed |
| Looking up 5 s before the deadline, not 30, narrows the missed yes to those last seconds | a yes at 290 s whose callback is lost is found by a look-up at 293, not by one at 268. `crash3.py` with every callback and reply lost and half the banks slow: 192 of 50,000 missed, against 443 when look-ups start 30 s before and repeat every 10 s. The gap that is left needs both the reply and the callback lost. The last look-up goes out on time whoever has claimed the row: a claim lasts up to 10 s, and waiting for one could carry the attempt past NFR2's 5 minutes (Task 3) | observed |
| Calls to a silent provider: up to 2,140/s, against 1,650 to 1,800 to a healthy one | each payment sent into silence makes 3: open, again after 10 s, again 5 s before its deadline. Sends are held to 550/s, so 1,100; the last look-up follows the time Pay was pressed, 50 × 2,500 ÷ 120 s = 1,040/s in NFR3's wave. If a whole wave pays in one second, its last look-ups fall in one second too; only unanswered payments make one. This corrects the first draft's claim of no more calls than usual | inferred |
| 99% of hold attempts finish within 101 ms at 500/s, the slowest in 218 ms | `holds.py`, a discrete-event model of the gate, the seat locks, 64 connections, 1 ms of work, a 5 ms commit (1% take 100 ms) and a 100 ms tick every second, for 30 s. With 20 ms commits, 118 and 252 ms; at 5,000/s, 94 and 194. It tests queueing only. It did not run PostgreSQL, the network to the fan, or the size of a real tick; Task 1 must | assumed |
| No paid order without its seat, no second paid order, no capture without a paid order, one payment for each attempt; from every state, servers alone can still pay a running attempt and settle every ended one | `pay3.py`, a breadth-first search in which a Pay can arrive at any time for any hold, and the server makes only the checks written in the `pay` sketch; every server action is computed from the stored row, and a crash loses every reply not yet stored: 535,134 states of 1 seat, 2 fans and 3 attempts, and 42,050 of one fan paying at two events with one page ID. Without the check that the hold still exists, two fans pay for one seat, and one fan pays twice, which `pay2.py` had hidden by assuming the check. The search also fails when the token or the owed captures and cancels live in one server's memory, and when a payment is authorized before its ID is stored; `pay2.py` failed when the page's ID was the provider's key. It did not test failover, several seats in a hold, the lengths of clocks, or `hold`'s refusal of a fan whose turn has ended, and it takes each database call as atomic, which the gate and the row locks must provide | observed |
| A fan can't give up a hold mid-payment, time can't free a paying hold, capture follows the record, and opening is a call of its own | `pay.py`, the first draft's search of 23,716 states: its checks fail when any of the four is dropped | observed |
| Pay must share the gate too | PostgreSQL re-checks only the updated row after a lock wait, not other rows, so a tick that waited on the fan's row could miss a new attempt: [Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html), read 12/30/26 | inferred |
| A per-event lock can be shared or exclusive and ends with its transaction | [PostgreSQL: System Administration Functions](https://www.postgresql.org/docs/current/functions-admin.html) and [Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html), read 12/29/26 | observed |
| A steady run of holds can't starve a pause or a tick | conflicting lock requests are granted in order of arrival: [PostgreSQL lock manager README](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/storage/lmgr/README), a branch, not a pinned commit, read 12/29/26 | observed |
| Locking in one order avoids deadlock | [PostgreSQL: Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html), read 12/29/26 | observed |
| A commit returns only after a standby has it on disk | [PostgreSQL: Log-Shipping Standby Servers](https://www.postgresql.org/docs/current/warm-standby.html), read 12/29/26 | observed |
| A crashed primary must rejoin as a standby: on restart it would show commits no standby has | the same page: waiting transactions "will be marked fully committed once the primary database recovers" | observed |
| Only a standby with every confirmed commit is promoted; with no standby, writes stop | [Patroni: Replication modes](https://patroni.github.io/latest/replication_modes.html), read 12/29/26 | observed |
| Failover takes 34 s | a 20 s lease, Patroni's [documented minimum](https://patroni.github.io/latest/dynamic_configuration.html), read 12/29/26; 4 s to notice, 5 s to promote and 5 s to reconnect are assumed. Task 1's drill settles it | assumed |
| A payment is opened, then authorized by ID; cancelling it blocks later attempts, releases the money and can't be undone | [Stripe: How Payment Intents work](https://docs.stripe.com/payments/paymentintents/lifecycle), read 12/29/26. LLD1 doesn't promise it of the provider: Open Question 1 | observed |
| Repeating a call with its key does nothing twice; a repeated open returns the same payment | [Stripe: Idempotent requests](https://docs.stripe.com/api/idempotent_requests), read 12/30/26: keys are kept at least 24 hours, a key reused with other parameters is refused, and a saved reply can be a `500`, so the payment is looked up before anything is repeated. LLD1 promises keys, not these details | observed |
| A card token can wait 298 s and be stored | Stripe's [ConfirmationToken](https://docs.stripe.com/api/confirmation_tokens/object), read 12/30/26, stands for the fan's payment details and lasts 12 hours unused. LLD1 doesn't name a token's life | observed |
| A payment can name its event, and a bank's second step shows as a state of the payment | [Stripe: Metadata](https://docs.stripe.com/api/metadata) and [How Payment Intents work](https://docs.stripe.com/payments/paymentintents/lifecycle), read 12/30/26. Without the name, callbacks can't be routed, and the two look-ups still find the answer | observed |
| Callbacks repeat and arrive out of order | [Stripe: webhooks](https://docs.stripe.com/webhooks), read 12/29/26 | observed |
| An online card authorization lasts 7 days | [Stripe: Place a hold on a payment method](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method), read 12/29/26 | observed |
| 600 payments/s are 1,800 calls/s, and limits count calls | open, authorize, capture; [Stripe: Rate limits](https://docs.stripe.com/rate-limits), read 12/29/26. LLD1 says payments, and `scoping-record.md` (Left to the design) reads it so: "at least twice as many calls". If it counted calls: 600 ÷ 3 = 200 payments/s, 200 ÷ 50 = 4 an event, 2,500 ÷ 4 = 625 s; with a third of the turns, 833 ÷ 4 = 208 s | inferred |
| Sales pause about 51 s after authorizations stop | `times.py`: at 60 payments/s over all events, 30 s for half the minute's window, 10 s until an attempt counts, up to 10 s to report and act. At 1/s, up to 60 s; at 0.5/s, up to 73 s; near 20 a minute, minutes, since EC2 needs 20 attempts. A steady rate only. The count restarting after an operator's resume was not simulated | inferred |
| Only a reply to the authorization, or a refusal, can count as an answer | `silence.py`, 20 runs a case: when payments open but authorizations hang, counting any reply paused no sale in 20 runs; counting the authorization's reply paused all 20 within 51 s at 60 payments/s and 56 s at 1/s, and never paused with a healthy provider. A refused opening counts because scoping has a "too many requests" reply count; that case was not simulated | observed |
| Redis can lose confirmed writes in a failover, a hold's extension included | [Redis replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/), read 12/30/26: even when a write waits for copies (`WAIT`), "acknowledged writes can still be lost during a failover", though far less often | observed |
| The usual answer uses expiring Redis locks, extends one when payment starts, and refunds the buyer who still loses the seat | [Hello Interview: Ticketmaster](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ticketmaster), read 12/30/26: "consider extending the lock when payment is initiated" | observed |
| CockroachDB spreads events over shared machines | ranges are distributed among the cluster's nodes: [Architecture Overview](https://docs.cockroachlabs.com/docs/stable/architecture/overview), read 12/30/26; that one event's crowd then slows others follows, not measured | inferred |

## Revision log

- R0: first draft, 1,468 words. Departures from the defaults in `scoping-record.md`: seats come back at the next tick, up to 1 s after a hold ends, not at once, so that one step a second does everything time does; an attempt fails at 4 min 58 s, not 5 min, so that the tick lands inside NFR2; a payment takes three provider calls, not two, so that a cancel can't miss an authorization still on its way. Defaults kept but not written in the body: orders kept 7 years, and the page's warning that a failed first card may still reserve the money.
- C1: revised to D1, 1,469 words, Appendix 300. **Blocking.** P1: `attempts` stores the card token, the payment's ID, when its next call is due and whether its capture or cancel is confirmed, so any server can finish it from the row. P2: attempts are keyed by event, account and `attempt_id`, and the provider's key is a random one our server makes for each attempt. **Notes, all taken.** P3: `pay` compares `hold_until` with the clock, except in a pause, when every hold can still pay. P4: every fan path carries the event, and the payment names it for callbacks. P5: `PATCH`, each field alone. P6: a resume restarts the event's count. P7: `me` and flow 2 show the bank's request. P8: `last_tick`. P9: a repeat of an ended hold gets `410`; only the account's latest `hold_id` is remembered, so a copy of an older one can still take seats. P10: in Failure Modes. P11: a sent attempt fails only once looked up after the ticks restart. **Sections edited:** Problem Statement, Out of Scope, Estimates, Overview, API, Data model and storage, Line (tick), Seat Ledger (sketch, prose, flow 2), Pauses, Cells, Alternatives, Failure Modes, Open Questions, Appendix, References, Evidence. **Moved to the Appendix to make room:** the CockroachDB comparison, the page-age, map and failover arithmetic, and the simulated times of holds and silence. **Dropped:** two minor rivals (one in-memory process per event, lending idle payment shares). The replaced option, a payment left to the server that took it, is now a minor rival there. Kept from scoping but no longer named in Open Questions: closing times, unsold counts, absent fans using up their turns. No signed row and none of SO1 to SO6 changes.
- R1: revised to round 1, 1,449 words, Appendix 299. All six objections accepted (below), and with them all the notes on D2: P12 is R1-1, P13 and P14 are R1-3, P15 is R1-5. **Departure from a default in `scoping-record.md`:** a big event's share is 11 payments a second, not 12, because 50 × 12 uses all of LLD1's 600 and leaves quiet events none; the last of a wave paid all at once waits 228 s, not 208, and its bank gets 70 s, not 90. **Sections edited:** Estimates, Overview, API (wording), Data model and storage, Line (tick), Seat Ledger (sketch, prose, flow 2), Pauses, Cells, Alternatives, Open Questions, Appendix, Evidence. **Moved to the Appendix to make room:** the place-check servers and the 26 s left after a failover. **Dropped:** the rival of writing every place at the opening, the size of the maps, how far apart captures and cancels repeat (scoping sets no value), the simulated time to pause (in Evidence), the sentence about the model (in Evidence), and the 30-minute opening of lines from Open Question 4, which stays a default. No signed row and none of SO1 to SO6 changes. changes confirmed: R1-3, R1-5
- R2: revised to round 2, 1,470 words, Appendix 298. Both objections accepted (below). Of the notes on D3, P17 is taken in the Evidence row on payment shares; P16 asks for no change. **Added:** how servers copy the map (Line, flow 2); each event's own hostname, load balancers for each cell and the callback servers, in place of a shared router (Cells, the diagram brief, Task 1); what happens when DNS or the callback servers are down (Failure Modes). **Sections edited:** Out of Scope (two bullets joined), Overview, API ("sold out" moved there from Line), Data model (a comment's wording), Line, Seat Ledger (wording, flow 2), Pauses (wording), Cells, Failure Modes, Open Question 3 (wording), Work Breakdown, Appendix, References, Evidence. **Moved to the Appendix:** the draw when a zone is lost. **Dropped to make room:** the minor rival of authorizing in one call (its reason is in R0) and the 1,800 calls a second (in Evidence). No default in `scoping-record.md`, no signed row and none of SO1 to SO6 changes. changes confirmed: R2-1, R2-2
- R3: revised to round 3, 1,480 words, Appendix 300. Both objections accepted (below), and the notes on D4: P18 is R3-2 and P19 is R3-1; P20, step 4 of the tick now stops before `opens_at`; P21, in the Evidence row on map reads, as the note asks, not in the RFC; P22, sign-in is named in Failure Modes. **Added:** a hostname per zone, and a CDN for the page's files (Cells, flow 1, the diagram brief, Failure Modes); how long a page waits before it changes zone; the unsold seats among what servers copy, with the index they are read through (Data model, Line, flow 2); step 5 of the tick skips places no longer waiting, since a server's list can be a second old. **Corrected:** pages recover within 41 s, not 39, because a call can take 2 s to fail; the rival of pushing turns no longer says that a zone loss drops every connection. **Sections edited:** Problem Statement and Estimates (wording), Overview, API, Data model, Line, Seat Ledger (lead-in, flow 2), Cells, Alternatives (wording), Failure Modes, Open Question 4 (wording), Appendix, References, Evidence. **Dropped to make room:** the words "with no shared router" (the reason is in Evidence) and the cell's inner parts from the diagram brief (load balancers, servers, primary, standbys, lock servers), which the drawing still needs. No default in `scoping-record.md`, no signed row and none of SO1 to SO6 changes. changes confirmed: R3-1, R3-2
- R4: revised to round 4, 1,490 words, Appendix 300. The objection accepted (below). **Added:** servers copy `last_tick` too and answer `503` after 40 s without a new one (Line, flow 1, step 1 of the tick, which now says that it sets `last_tick`); a `503` also makes a page change zone (Cells); the zone cut off from the primary, with its 53 s (Failure Modes, Appendix); metrics by zone. **Also added,** found while testing the rule: every change is one call to the database, so a server lost halfway can't hold the gate and stop the ticks (Data model). **Corrected:** pages leave a silent zone within 44 s, not 41, since a retry can now land on the lost zone. **The notes on D5:** P23, P24 and P25 are in the Evidence table with their tasks. P26 is left: the drawing starts from Cells and Data model, and R3's entry lists the parts the brief leaves out; the brief's words are needed for the legend. **Sections edited:** Background, Problem Statement, Data model, Line (prose, tick, flow 1), Seat Ledger (a word), Cells, Alternatives (a word), Failure Modes, Open Question 3 (wording), Appendix, Evidence. **Dropped to make room:** "Nothing runs today", what a CDN is (the reference says it) and that it works whichever zone is down (in Evidence), "a repeat gets the truth" (the API says that repeats find the original), and "Twelve servers: 24 reads a second" (in Evidence, with the servers in the Appendix). No default in `scoping-record.md`, no signed row and none of SO1 to SO6 changes. changes confirmed: R4-1
- editorial: adopted with corrections, 1,489 words, Appendix 299. The audited text's meaning held; every correction is ours. **Overview:** ticks and pauses alone end anything by time, not the tick alone, since Pauses says that a pause first ends what has run out. **Data model and storage:** the database's clock times "these rows", not "everything", since servers time the 40 s limit themselves. **Line, Places and maps (R5-1):** pages, even reloaded, ignore answers with an older `last_tick`. **Open Question 2 (R5-2):** a fallback for a slow failover. **Evidence:** a new row for each of R5-1 and R5-2, the row on 40 s now points to the second, and the alert on line age from D6's P29 is in the row on other failures. **Cut to make room, each said elsewhere:** Overview, "the assumptions in Open Questions 1-3" shortened; Line, Joining, "without clocks" (the row lock's numbers show it); Line, Places and maps, "Maps show free seats" (flow 2) and "their zone may be cut off" (Failure Modes); Failure Modes, "cached addresses and passes work (LLD2)", now "only newcomers wait" (the API has the pass, Evidence the addresses). No endpoint, key, index or signed row changes; the answers to pages carry one more field, `last_tick`.
- E1: revised to editorial check 1, 1,492 words, Appendix 299. E1-1 accepted (below). **Section edited:** Open Questions, entry 2 only: it now gives the 47 s past which only a faster failover keeps NFR5, and its question and first fallback are worded more tightly to make room. No threshold or fallback that was there is dropped, and no signed row changes.
- E2: revised to editorial check 2, 1,492 words, Appendix 299. E2-1 accepted (below). **Sections edited:** Open Questions, entry 2, its last clause only; Evidence, the row on a failover longer than 34 s, which now says why 47 s is the line. No threshold, fallback or signed row changes.
- diagram: embedded (Mermaid, from diagrams/architecture.md), 1,499 of 1,500 words, Appendix 299. The `*Diagram:` line replaced by a one-sentence lead-in, the block verbatim and a two-item legend (colors, arrows). Nothing else changes.

## Objection responses

### Round 1

- R1-1: accepted. The sketch didn't say what the API's `410 ENDED` implied, and the model assumed it. `pay` now refuses a hold that has ended, in a pause too, and `hold_until` is empty once a hold ends, so the row shows it. `hold` refuses a fan who is not in a turn, and buying ends one (FR2). The search now makes only the sketch's checks, and it finds both of the objection's failures when the new one is dropped.
- R1-2: accepted. A payment is answered only by a reply to its authorization, or by a refusal; an opened payment isn't. Test authorizations go through the same count. A simulation of hanging authorizations paused no sale under the old rule and every one under the new.
- R1-3: accepted, both halves. A look-up that times out counts, so silence can't outlast NFR2. The last look-up moves from 30 s to 5 s before the deadline, which finds the 4:50 yes. The gap that is left, a yes in the last seconds with its reply and its callback both lost, is stated in the Appendix.
- R1-4: accepted. Open Question 3 asks what 600 counts. The fallback is a larger contract, or a cap of a third of the turns, which keeps the waits and misses NFR3.
- R1-5: accepted. Shares come from one total: 11/s for each of 50 big events and 50/s for all quiet ones, and a share is taken back before it is granted again. Twelve each left quiet events nothing.
- R1-6: accepted. The alternative is now the extended hold. What kills it is a failover that loses the hold or its extension, since Redis confirms a write before copying it.

### Round 2

- R2-1: accepted. Line now says who copies what: every 0.5 s each server copies the free seats and the current turns from the primary, and pages in a turn refresh from that copy every second, so 5,000 refreshes a second cost the database 24 reads. Flow 2 draws both loops. The cost of one such read on PostgreSQL is not measured; Task 1's load test does that.
- R2-2: accepted, by removing the shared router. DNS points each event's own hostname at load balancers that belong to its cell, one in each zone, so no crowd passes through a part that another event needs. A page whose zone is lost tries another. What is still shared is named in Failure Modes: DNS, whose answers stay cached because an event keeps its cell, and the small servers that forward the provider's callbacks, which look-ups replace.

### Round 3

- R3-1: accepted. Each event now has a hostname for each zone, so a page chooses a zone by the name it calls: one at random, then another after 3 s without an answer. The page's own files come from a CDN, because a fan who arrives during the loss would otherwise face the same problem with the link's hostname. The bound was rerun with only these means and is 41 s. With one hostname and an address the browser keeps, a third of the pages were still stuck after a minute, as the objection says.
- R3-2: accepted. Servers copy every unsold seat, free or held, in place of the free ones. The map shows the free ones; the count includes both, so it reaches 0 only when the last seat is sold. The read is no larger than before at its peak.

### Round 4

- R4-1: accepted, both halves. A `503` now sends a page to another zone, as silence does. Servers stop answering from memory once they have seen no new `last_tick` for 40 s, and answer `503`. They watch the tick because a primary cut off along with its zone goes on answering reads but can't confirm a tick. The limit is 40 s, not a few, because in a failover every zone's copy stands still: a short limit would send a million pages from one healthy zone to another, and 40 s outlasts the 34 s. The last page is back within 53 s, inside NFR5's minute; a simulation that uses only the text's rules saw 52.2.

### Round 5

- R5-1: accepted, in Places and maps, beside the 40 s limit it follows from. Every answer carries its `last_tick`, and a page ignores one older than it has shown, after a reload too, since it keeps the newest in the browser's storage. An ignored answer doesn't send the page to another zone: in a failover, servers of a healthy zone differ by a tick, and pages would move for nothing. A second device has nothing to compare with and can still see an old answer until the 40 s limit; the turn is safe. That gap is in the Evidence table.
- R5-2: accepted, in Open Question 2. Smaller ticks answer only the tick half. For the failover half, the 40 s limit rises past 37 s, and past 43 s the pages' polls and retries get shorter as well, which holds the minute up to a 47 s failover, for more servers. Past that only a faster failover helps, or NFR5 goes back to the user; the Evidence table says so.

### Editorial check 1

- E1-1: accepted, in Open Question 2, as D7 asks. Past a 47 s failover, only a faster failover keeps NFR5: shorter waits no longer help, and if the failover can't get faster, NFR5's minute goes back to the user. The Evidence row on failovers longer than 34 s has the sums.

### Editorial check 2

- E2-1: accepted, in Open Question 2, as D8 asks. The entry now says what to do past a 47 s failover, make it faster or renegotiate NFR5, and no longer says that nothing else could fit. 47 s follows from the waits the design chose, and the Evidence row on failovers longer than 34 s now says so. This corrects the answers to R5-2 and E1-1, which said that past 47 s shorter waits no longer help.
