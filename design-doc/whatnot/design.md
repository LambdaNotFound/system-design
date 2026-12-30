# RFC: Whatnot

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A seller on live video puts up one item at a time, and viewers bid for seconds. Nothing exists yet.

## Problem Statement

The obvious version locks the item's database row for each bid. It's correct, but 5 ms commits allow 200 changes a second, not the biggest's 500 (assumed), and tell nobody watching. The forcing question is how to record bids in one order, several to a commit, so a machine can die mid-countdown without losing a leader or naming two winners.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A seller can put up one item at a time in their live show, with a first price, a step and a length that don't change, cancel it until its clock runs out, and start the next one without waiting for payment. |
| FR2 | A signed-in viewer with a saved card, not the seller, can place a bid or a maximum of at least the first price, then at least a step above the price; a bid becomes the price unless a rival's maximum answers it, while a maximum, which can only be raised, bids no more than it needs to lead (the first price, or a step above rivals, up to its amount) and beats a later equal bid or maximum; each is answered (leading, outbid, too late, or refused and why), and a resend never counts twice: it gets the first answer if the bid changed the auction, and is judged as new if not. |
| FR3 | With under 10 seconds left, every rise in price, the first bid included, sets the clock back to 10; when it runs out the auction names at most one winner, and its history of everything that changed it, in order, kept for a year, is enough to work out the winner and price again (assumed). |
| FR4 | Everyone watching, however late they join or return, sees the latest price, leader, time left and result, but not how high an unbeaten maximum goes while the auction runs. |
| FR5 | The winner is charged in the background, never twice; a decline, but not a charge still waiting, gives them 10 minutes to pay before the sale is void, and bars them from new bids and raised maximums in every show until it is paid or void, though standing ones stay and can win; the seller sees pending, paid or void (assumed). |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale and isolation.** All rows hold with 5,000 auctions at once, one per show, 3 million viewers, 500,000 of them at one show, 5,000 bids a second for 5 minutes on that show's item, 500 of them changing the auction, and 1,000 bids a second over all the others; that show, busy or failing, slows no other, except that auctions on the same lost machine pause as in NFR4 (assumed). |
| NFR2 | **Speed.** 99% of bids are answered within 200 ms at the server, and 99% of connected viewers see the latest price within 500 ms of its change, though prices in between may be skipped, and a countdown within 500 ms of the server's, except for the auctions and viewers that a failure in NFR4 or NFR5 is touching (assumed). |
| NFR3 | **One winner.** By the order in which the auction received the bids, it never announces two winners or a lead that isn't recorded, even from a machine that is cut off, slow or replaced. |
| NFR4 | **Surviving a failure.** Losing a machine or zone loses no accepted bid, cancel, close or charge, and its auctions go on within 10 seconds, or 30 for a zone, with at least 10 left on the clock (assumed). |
| NFR5 | **Coming back.** When a machine's loss cuts off 50,000 viewers, 99% are connected and see the current price within 5 seconds, or 30 for a zone's 1 million, and can bid once their auction is running; no auction waits for them (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | The seller's video drops, or the auction can't take bids: the clock stops and no bid is taken until it goes on with at least 10 seconds left, or, as an exception to NFR4's promise that it goes on, is cancelled once one unbroken stop, whatever its causes, reaches 60 seconds (assumed). |
| EC2 | A bid or cancel that reaches the auction before the clock runs out is answered before the close, and one that reaches it after is too late, whatever the phone showed; nobody is told "too late" or "sold" until the close is recorded, and a machine lost before that reopens the auction as in NFR4, where a bid or cancel it had received but not recorded counts only if sent again, judged by when it arrives again. |
| EC3 | More bids arrive than NFR1's loads: those that can't be answered in time are refused at once as busy, latest arrivals first whatever their amount, and don't hold the auction open. |
| EC4 | The payment provider is down: auctions go on, and charges and FR5's 10 minutes wait until at most 24 hours after the close, when the sale is void, and a charge that turns out to have succeeded is reversed, as an exception to FR5 (assumed). |
| EC5 | The leader bids again: only a maximum higher than what they lead with is taken, and it moves neither price nor clock until a rival bids, as an exception to FR2. |

### Out of Scope

- Chat, discovery, follows, notifications, shipping, tax, payouts, disputes, fraud, repeat offenders, refunds except EC4's reversal: other systems.
- Early bids, reserve prices, several copies, co-hosts, giveaways, fixed prices, offers: other products.
- Auctions that never extend: network delay would pick winners.
- Delivering or recording video: bought (LLD1).
- Losing the region: disaster recovery.

## Estimates

- **Changes.** 500 + 1,000 = 1,500/s (NFR1, assumed). The biggest item needs 500 / 200 = 2.5 a commit, so bids share commits.
- **Messages.** 5.5 million/s to phones (assumed, Appendix), 1.1 cores on each of 40 gateways, so 60 hold 50,000 viewers each, 75,000 with a zone lost.

## Proposed Solution

### Overview

This RFC defines live auctions where one server per show, its owner, orders bids, commits them in batches to a replicated store, and announces only what is committed. An auction that can't commit, or reach most gateways, shows paused, then goes on or is cancelled after 60 s (EC1).

*Diagram: phones, seller's app, 60 gateways, six auction servers, three-zone store, charge workers, outside providers; bids up, states and heartbeats down.*

Deep dives: Auction Owner (NFR3 under failure), Fan-out (NFR2, NFR5 at scale).

### API

Each viewer has one WebSocket, `GET /v1/shows/{id}/live`, or briefly two (Fan-out): states down, bids up, one unanswered at a time, none for a second after `BUSY`. Gateways check sign-in tokens and cards (LLD2).

- `bid`: `bid_id`, `auction`, `amount`, `is_max` (FR2). Answers `LEADING`, `OUTBID`, `TOO_LATE`, or `REFUSED` with a reason (Appendix). A resend repeats `bid_id`.
- `PUT /v1/shows/{id}`: go live or end; `409` mid-auction.
- `POST .../auctions`: `start_id`, `item`, `first_price`, `step`, `seconds` (FR1). `201`, also for a repeated `start_id`; `400`; `409` while one runs.
- `POST .../auctions/{n}/cancel`: `200`, repeatable; `409 TOO_LATE`.
- `GET .../auctions/{n}/history?after`: for support, once ended (FR3).
- `GET .../sales?after`: for the seller, 50 a page (FR5).
- `POST .../sales/{n}/pay`: the buyer's new card; `202`; `409` unless declined.

### Data model and storage

Access patterns: change or replay an auction; find requests, due sales.

```mermaid
erDiagram
    shows ||--o{ history : "one chain per show"
    history ||--o| sales : "a sold Close writes one"
    shows {
        id show_id PK
        int version "guards every commit"
        id owner "a server_id"
        bool video_up
        json last_result
        json auction "current item: number, item, first, step, price, leader, limit, ends_at, stopped_since"
    }
    history {
        id show_id PK
        int auction_no PK
        int seq PK "gives the order; 1 is Start"
        enum kind "Start, Bid, Stopped, Resumed, Cancelled, Close"
        time at "stamped by the owner"
        json terms "Start only: item, first, step, seconds"
        id actor
        id request_id "unique with show_id, actor"
        cents amount
        bool is_max
        enum answer
        cents price
        time ends_at
    }
    sales {
        id show_id PK
        int auction_no PK
        id buyer "indexed if barred"
        cents price
        enum status "CHARGING, DECLINED, PAID, VOID"
        int attempt
        time closed_at
        time due_at "next step, indexed"
        time pay_by "set by the first decline only"
        bool barred
    }
    servers {
        id server_id PK "new at each start"
        string address
        time beat "all rows share one range"
    }
```

History, kept a year, replays an auction alone (FR3).

CockroachDB, a SQL database split into ranges, commits each write in two of three zones (NFR4, LLD3). A dead node stalls its ranges 2 to 7 s.

### Auction Owner

Each show's loop takes everything in one order (NFR3):

```text
queue:    starts, bids, cancels, video reports, timers, stamped on joining.
admit:    a new bid is BUSY if judging those ahead, the commit in flight and
          its own would pass 150 ms at the recent pace (EC3), an overdue
          commit counting its age. Never if nothing is ahead or in flight.
judge:    known bid_id: its first answer (FR2). Before the end: apply
          (Appendix); a price rise under 10 s sets the end to stamp + 10 s
          (FR3). Past it: Close first (EC2).
commit:   one in flight, all judged since the last: shows to v+1 if still v,
          history, a Close's sale.
release:  once committed: answers, then the state. Too low for the last
          committed price: OUTBID at once, since it only rises (NFR3).
```

**Isolation.** A loop fills one core at most. Each gateway passes on 500 bids a second a show, `BUSY` beyond, so refusing a flood costs half a core. Other shows keep the rest of eight (NFR1, assumed).

**Why one winner.** Each commit names the version it follows, so a show's history is one chain. A takeover is a commit too, so the old owner's next is refused. No clock decides.

```mermaid
sequenceDiagram
    participant P as Phone
    participant G as Gateway
    participant O as Owner
    participant S as Store
    P->>G: bid with bid_id
    G->>O: bid
    O->>O: stamp, judge in order
    opt too low for the last committed price
        O-->>G: OUTBID at once
        G-->>P: answer
    end
    O->>S: commit if version is v, with every change judged meanwhile
    Note over O: hold every other answer
    S->>S: two of three zones
    S-->>O: committed, v+1
    O-->>G: LEADING or OUTBID
    G-->>P: answer
    O->>G: state v+1, to every gateway
    Note over O: the clock runs out
    O->>S: commit if version is v+1, Close and sale
    alt committed
        S-->>O: v+2
        O->>G: sold, then TOO_LATE to later bids
        G->>P: result
    else refused, version moved
        O->>S: reread the row
        alt still the owner, at v+2
            Note over O: its own earlier try landed: go on as committed
        else another server took over
            Note over O: drop everything, announce nothing, the auction goes on elsewhere
        end
    else no reply, here or above
        O->>S: repeat the same commit, the guard lands it once
        Note over G,S: after 2 s, or if this loop stalled 1 s, stop the clock (EC1)
        Note over G,S: drop an unsent Close, answer bids PAUSED
        O->>G: last committed state again, flagged paused
        G->>P: countdown stopped
        alt the stalled commit lands, a Close or Cancelled
            S-->>O: committed
            O->>G: result, no flag
            G->>P: result
        else it lands, anything else
            S-->>O: committed
            O->>G: the new state, still flagged
        end
        O->>S: unless ended, commit the stop, then Resumed, or Cancelled at 60 s
        S-->>O: committed
        O->>G: state, no flag
    end
```

**Takeover.** Six auction servers, two a zone, commit a beat every second while most gateways echo their heartbeats. A server claims another's shows once that beat stays still through 3 s of its own unbroken beats. A store stall breaks both, so healthy servers keep theirs.

**Losing the gateways.** Most means over half of 60, dead ones included. After 2 s without most echoes, an owner commits Stopped and stops beating, so its shows are claimed. It counts from sending and gateways from receiving, so its clock stops before most of theirs. Once most echo, it beats again and resumes unclaimed shows.

```mermaid
sequenceDiagram
    participant P as Phone
    participant G as Another gateway
    participant N as New owner
    participant S as Store
    Note over P,S: the phone's gateway and the show's owner are both lost
    Note over P,S: an owner cut off only from the gateways has already committed Stopped
    Note over P,S: if no server reaches most gateways, shows stay stopped until one does, or 60 s
    P->>P: 2 s of silence, random wait up to 1 s
    Note over G: 2 s without the old owner's heartbeat: show its auctions paused
    P->>G: connect, token
    G-->>P: last state, paused
    Note over N: the old beat stayed still through 3 s of N's own beats
    N->>S: per show, commit owner = me, Stopped since the old owner's last sign of life
    S-->>N: committed
    N->>G: state, stopped
    N->>S: load the auction's bid IDs and answers, up to 150,000
    alt video up
        N->>S: commit Resumed, max(10 s, time left)
        S-->>N: committed
        N->>G: state, running
        G-->>P: price, leader, time left
        P->>G: resend the unanswered bid, same bid_id
        G->>N: bid
        N-->>G: first answer if recorded, else judged as new
        G-->>P: answer
    else stopped for 60 s
        N->>S: commit Cancelled
        S-->>N: committed
        N->>G: result, cancelled
        G-->>P: result
    end
```

Noticing takes 4 s, or 6 without gateways, loading 2 (assumed): inside NFR4's 10, or 30 with the store's 7.

A drop reported by provider or seller's app stops the clock until both clear it (EC1, LLD1).

**Pros:** one guard covers order, close, failover. **Cons:** we build takeover; some losers await a commit.

### Fan-out

Owners send each state (FR4, Appendix) to all gateways, at most every 200 ms. Gateways keep each show's highest version. A connection's one waiting slot takes the newest, so slow phones delay nobody (NFR1).

**Price.** 200 ms waiting, 25 writing, 200 on the network (assumed): 425 ms (NFR2).

**Countdown.** States carry the time left, so phones err only by message delay.

**Unrecorded pauses.** Auction servers send every gateway a heartbeat a second. After 2 s without one, a gateway stops that server's countdowns and answers bids `PAUSED`, until an owner resends states (EC1). At equal versions an owner's `paused_unrecorded` flag wins, so late messages can't restart countdowns.

**Cut-off gateways.** A gateway can't tell a dead owner from being cut off, so its phones ask another zone:

```mermaid
sequenceDiagram
    participant P as Phone
    participant A as Its gateway
    participant B as Gateway in another zone
    participant O as Owner
    O--xA: heartbeats lost, or marked as lacking most echoes
    O->>B: states, heartbeats
    Note over A: 2 s without a heartbeat, or a marked one: pause
    A-->>P: paused, owner unheard
    Note over P,B: its gateway's whole zone may be cut off
    P->>P: random wait up to 2 s
    P->>B: second connection, keeping the first
    B-->>P: latest state
    alt running, or a higher version
        P->>A: close
        P->>B: resend the unanswered bid, same bid_id
    else no newer: the owner is dead, or both are cut off
        P->>B: close
        Note over P,B: after 10 s, try again if its gateway still hears no owner
    end
    Note over P,O: an owner's pause under unmarked heartbeats, flagged or committed, never starts this,<br/>or a store outage would move everyone
```

An owner lacking most echoes may be cut off with them, so its heartbeats, marked, count as silence.

**Coming back.** After 2 s of silence, phones reconnect within a random second to any gateway. Cut off or lost, one gateway's phones are back in 4.5 s, a zone's within 30 (NFR5).

**Pros:** reconnects read no database. **Cons:** quiet shows cost a refresh a second; up to 916,000 phones retry for nothing when an owner dies.

### Charging

Workers charge under the key `sale/attempt` (LLD2), repeat it until answered, and use a new key only after a decline, so nobody pays twice (FR5).

**Known limit:** owners reread the barred list every second, so bans start and lift a second late; bids taken meanwhile stand.

```mermaid
sequenceDiagram
    participant W as Charge worker
    participant S as Store
    participant P as Payment provider
    participant B as Buyer
    W->>S: take a due sale
    W->>P: charge, key sale/1
    alt paid
        P-->>W: succeeded
        W->>S: PAID, if still CHARGING
    else first decline
        P-->>W: declined
        W->>S: DECLINED, barred, pay_by = now + 10 minutes
        B->>S: new card, via a gateway, CHARGING
        W->>P: charge, key sale/2
        Note over W,P: declined again: pay_by stays, so a card failing at 9:50 leaves 10 s
        Note over W,S: at pay_by, VOID once no charge is unanswered
    else no answer
        W->>P: same key again, with backoff
        Note over W,S: pay_by, if set, moves by the time the provider was down
        Note over W,S: 24 hours after the close, VOID
        Note over W,P: no resend after that: the provider may have forgotten the key
        W->>P: look up the charge
        W->>P: reverse it if it succeeded (EC4)
    end
```

## Alternatives Considered

### Auction Owner

**Chosen:** One owner per show, committing batches guarded by a version.

- **The improved database row.** Pro: no takeover; better below 200 changes a second. Con: each holds the row 5 ms, so NFR1's 500 queue without end.
- **Kafka, a replicated log, with a consumer writing each sale from its logged Close.** Pro: ordered batches, old producers fenced, repeated sales harmless. Con: sales, bans and history lookups (FR3, FR5) still need a database, which can do it all.

### Fan-out

**Chosen:** Owners push the latest state to every gateway.

- **A publish-subscribe broker.** Pro: owners send once. Con: joiners need another source; its failure silences every show.
- **Polling a cache.** Pro: no connections to lose. Con: polls every 300 ms (NFR2) make 10 million requests a second.
- **Pausing only on a committed stop.** Pro: phones see only recorded states. Con: countdowns outrun a dead owner (EC1).

### Store

**Chosen:** CockroachDB across three zones.

- **PostgreSQL with a synchronous standby.** Pro: simpler. Con: Patroni, its failover manager, waits at least 20 s, past NFR4's 10.

## Failure Modes and Observability

Three modes matter:

- **An auction server dies, or loses the store or most gateways.** Its 833 shows pause until claimed.
- **The store slows or stops.** Past 75 ms a commit, busy shows refuse most bids; past 2 s, clocks stop; past 60, auctions are cancelled.
- **A video drop goes unreported.** Bidding goes on blind: a gap.

Metrics that track:

- Answer and commit times, `BUSY` answers, ownerless shows, partial pauses, oldest unpaid sale.

## Open Questions

1. **How many bids change the auction, and how long is a commit?** Current design: assumed 1 in 10, 5 ms. If far fewer or faster, the row wins.
2. **How soon is a video drop reported?** Current design: assumed 5 s. If slower, bidding is blind longer.
3. **Does the provider keep keys 24 hours and find charges by sale?** Current design: assumed. If not, reversals wait.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Auction loop | Judge, batch, close (FR1, FR2, FR3, NFR3, EC2, EC3, EC5). | Task 3 |
| 2 | Takeover | Beats, claims, stops (NFR4, EC1). | Task 1, **video provider** (external, drop reports) |
| 3 | Store | Schema, node-loss drill (NFR4). | none |
| 4 | Gateways | Fan-out, heartbeats, reconnect drill (FR4, NFR1, NFR2, NFR5, EC1). | Task 1 |
| 5 | Charging | Workers, barring, reversal, sales list (FR5, EC4). | Task 3, **payment provider** (external, keys) |

## Appendix

**Judging a bid.** `limit`: the leader's amount or maximum.

```text
seen bid_id:      its first answer, even once ended.
from the leader:  a maximum above limit: limit = it, LEADING; price, clock stay.
                  Anything else: REFUSED, NOT_HIGHER (EC5).
too low:          under first, or under price + step: OUTBID.
no leader yet:    leads; price = amount, or first for a maximum.
above limit:      leads; price = amount, or min(limit + step, amount) for a maximum.
at or below:      OUTBID; leader stays; price = min(amount + step, limit).
```

**Refusals.** `NO_CARD`, `OWN_SHOW`, `BARRED`, `PAUSED`, `BUSY`, `NOT_HIGHER`, `INVALID`.

**What gateways push.**

```rust
struct ShowState { // never the leader's limit (FR4)
    version: u64, auction: u32, status: Status,
    price: Cents, leader: Option<Username>,
    time_left_ms: u32, // phones keep the earliest end for a version
    paused_unrecorded: bool, // never stored
    owner_unheard: bool, // the gateway's
    last_result: Option<AuctionResult>,
}
```

**History.** 1,500 changes/s × 200 B (assumed) × 31.5 million s = 9.5 TB.

**Messages.** 500,000 × 5 updates/s + 1,000 changes/s × 500 phones + 2.5 million refreshes/s = 5.5 million/s, 137,500 at each of 40.

**Measured locally.** A 200-byte TLS message costs 7.9 µs of CPU, a handshake 344 µs. 12,500 messages take four cores 25 ms; 25,000 handshakes (a lost zone's million / 40) take two 4.3 s, and 15,267 (a dead owner's 916,000 / 60) 2.6.

**Simulated p99,** commits of 5 to 50 ms: at most 109 ms at 5,000 bids/s, 195 at ten times the judge's pace.

**Rejected.**

- **`OUTBID` at once against the judged price.** Pro: no waiting. Con: a refused commit leaves losers beaten by nothing.
- **10 minutes from each decline.** Pro: fairer. Con: sellers may wait 24 hours.
- **Waiting out a cut-off gateway.** Pro: no spare connections. Con: a million may watch a pause while items sell (NFR5).

## References

- [CockroachDB: Replication Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/replication-layer.md), majority commits and leases that move off a dead node.
- [CockroachDB: Transaction Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/architecture/transaction-layer.md), commits in one round of consensus.
- [CockroachDB: Common Errors](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v26.3/common-errors.md), the unanswered commit, and checking the expected state before a retry.
- [CockroachDB: `config.go`](https://github.com/cockroachdb/cockroach/blob/00273bd1ed9c4fbf59f1f6494a9b0d2158759959/pkg/base/config.go#L182-L190), the 2 to 7 seconds a lease takes to move.
- [Kafka: Design](https://github.com/apache/kafka/blob/15f080391ad9962f9849a6cc2a693fe654b21dd4/docs/design/design.md), committed messages and transactional producers.
- [Patroni: Dynamic Configuration](https://github.com/patroni/patroni/blob/acc735604c26f877fb1ca171b208b56c622c1d8f/docs/dynamic_configuration.rst), the 20-second minimum lease.
- [Phoenix: Channels](https://github.com/phoenixframework/phoenix/blob/e12122d59dfeb7b4f1c822e59ec9d53620590e5e/guides/real_time/channels.md) and [Redis: Pub/Sub](https://github.com/redis/docs/blob/4233ea4cfc4b81081243da27aac04a8ac6070e7b/content/develop/pubsub/_index.md), delivery at most once.
- [Stripe: Idempotent requests](https://docs.stripe.com/api/idempotent_requests), one provider's 24 hours for a key.
- [Optimistic concurrency control](../../concepts/optimistic-concurrency-control.md), the concept note behind the version guard.
- *Designing Data-Intensive Applications*, chapter 8, on fencing a deposed leader.

<!-- loop state below: not part of the RFC -->

## Evidence

URLs under `raw.githubusercontent.com` were read at the branch head on 12/30/26; the references pin that day's commit. `docs.stripe.com` and `docs.aws.amazon.com` are blocked here, so their claims rest on search excerpts.

| Claim | Source | Label |
| --- | --- | --- |
| Loads: 5,000 bids/s and 500 changes/s on one item, 1,000 bids/s over the others, 3 million viewers, 500,000 at one show, 5 minutes | NFR1; every one of the other shows' bids is taken as a change, `design-doc/whatnot/scoping.md`, Left to the design (C10) | assumed |
| A 5 ms commit, so 200 changes a second on one row | Problem Statement; a row lock is held until its commit; none yet, Task 1 measures the commit | assumed |
| A year of history is at most 9.5 TB, 28 TB in three copies | 1,500 × 200 B × 31,536,000 s = 9.46 TB; × 3 = 28.4 TB; the 200 B is assumed | assumed |
| 150,000 changes in the longest history | NFR1: 500/s × 300 s | assumed |
| 5.5 million messages/s | 500,000 × 5 + 1,000 × (2,500,000 / 4,999 = 500) + 2,500,000 × 1; the refresh is counted even where a change already sent something | assumed |
| 7.9 µs of CPU a 200-byte TLS message, 344 µs a TLS handshake | Go probe, server process CPU only, 9,000 loopback connections on 4 cores, 12/30/26: 6.6, 7.3 and 7.9 µs in three rounds, the highest used. No WebSocket framing or real network card in it, so Task 4 measures again | observed (the probe), assumed (for production) |
| 1.1 cores a gateway after a zone loss | 5.5 million / 40 = 137,500/s × 7.9 µs = 1.09 core-seconds a second | assumed |
| 25 ms to write one state to the big show's phones on one gateway | 500,000 / 40 = 12,500 × 7.9 µs = 99 ms of CPU / 4 cores | assumed |
| 425 ms from commit to phone | 200 (longest wait for the next send) + 25 (row above) + 200 (network, none yet, measure at phones in Task 4) | assumed |
| 4.5 s to reconnect after a gateway is lost | at most 2 s of silence, since something arrives each second, + up to 1 s of random wait + 1 s for a try at the dead address (1 in 60, so over 1% and counted) + 0.5 s to connect (assumed) | assumed |
| 1 million viewers back within 30 s | 1,000,000 / 40 = 25,000 a gateway × 344 µs = 8.6 core-seconds = 4.3 s on two cores, after at most 3 s of silence and waiting; a third of first tries hit a dead address and wait 1 s | assumed |
| Bid answers within NFR1's loads: p99 52, 56 and 109 ms at usual commits of 5, 20 and 50 ms, none `BUSY` | Python simulation, 6 s of Poisson arrivals at 5,000/s, a judge of 20,000/s (assumed), one commit in flight, 1 commit in 100 taking 50 ms, 12/30/26. It holds every bid for its commit, so it bounds the design, which answers some at once; hops between servers left out | inferred |
| Past the loads, admission keeps 99% of accepted bids under 200 ms: p99 190, 154 and 197 ms at twice the judge's pace, 192, 174 and 195 ms at ten times, for the same three commits | the same simulation. The rule adds up the bids ahead at the judge's pace, the commit in flight (the median of the last nine, or its age if longer) and one more commit. The rule it replaces, refusing only once the oldest bid had waited 150 ms, gave p99 309 to 390 ms and 1,500 to 1,564 ms | inferred |
| A slow store can't lock an auction into `BUSY` | a bid is always taken when nothing is ahead or in flight, so a commit keeps being timed. Simulated: 160 ms commits for 3 s, then 5 ms: bids are taken again once commits are fast | observed (the simulation) |
| Past 75 ms a commit, a busy show refuses most bids | two commits at 75 ms use up the 150 ms, leaving only bids that find nothing ahead or in flight | inferred |
| Refusing a flood costs an owner at most half a core | 60 gateways × 500 bids/s = 30,000/s; × 2 messages, in and out, × 7.9 µs = 0.47 core; receiving is taken to cost what sending does, and eight cores a server is assumed. Task 1 measures both | assumed |
| The gateways' limit doesn't touch NFR1's loads | 5,000 bids/s over 40 gateways after a zone loss = 125/s each, a quarter of 500; phones pick a gateway at random, so one gateway is full only when the show is near 20,000/s in all | assumed |
| An owner's clock stops before a majority of gateways answer `PAUSED` | a gateway receives a heartbeat no earlier than it was sent; both sides count 2 s from the last one, the owner from sending, the gateway from receiving, and only the length of 2 s is compared, not the clocks. The rest, fewer than half, can show a pause while bidding goes on; their phones then move to another zone (the rows on cut-off gateways) | inferred |
| An owner cut off from the gateways is replaced within about 8 s | cut to the last beat, at most 2 s; that beat noticed as still, 4 s; loading 2 s (none yet, Task 2 measures) | assumed |
| Viewers of a cut-off gateway see the running auction within 4.5 s | 2 s without a heartbeat + a random wait of up to 2 s + 0.5 s to connect (assumed). No failed try is counted: no gateway is dead, and the other zones' are not cut off | assumed |
| A cut-off zone's 1 million viewers are current within 10 s when the show's owner is outside the zone, and within 25 s when it was inside and is replaced 14 s after the cut | Python simulation, 1 million phones scaled 1 in 10, 40 live gateways that each also take 22,000 spare connections, 344 µs a handshake on two cores, 0.5 s to connect, 12/30/26: p99 9.7 s and 24.4 s. The replacement is the store's 6.7 s + 4 + 2 = 12.7 s, rounded up | assumed |
| The second connection must go to another zone, not just another gateway | the same simulation with any other gateway: 19 of the 59 others are cut off too, 32% of tries, and each failure waits 10 s, so only 96.6% are current within 30 s, p99 44 s, short of NFR5's 99% | inferred |
| Heartbeats from an owner without most echoes must count as silence | such an owner still reaches the gateways cut off with it. If its own pause kept their phones waiting, none would learn of the new owner elsewhere: 0% current in the same simulation (NFR5, FR4). In a store outage the echoes go on, so no heartbeat is marked and no phone moves | inferred |
| An owner's death costs up to 916,000 phones one spare connection, 15,267 a gateway, 2.6 s of two cores, for nothing | 500,000 + 832 other shows × 500 = 916,000; / 60 = 15,267 × 344 µs = 5.25 core-seconds; the big show alone is 8,333 a gateway and 2.9 core-seconds. 50,000 + 15,267 = 65,267 connections, under the 75,000 planned for a lost zone. The new owner is heard within about 6 s, before the 10 s retry | assumed |
| If no server reaches most gateways, retries stay bounded | 3 million / 60 = 50,000 handshakes a gateway every 10 s at most × 344 µs = 17.2 core-seconds, under two cores | assumed |
| A store stall makes no healthy server look dead | Python model, 20,000 random stalls of 2 to 7 s with six servers beating and retrying, 12/30/26: 0 runs with a wrong claim when the count starts again after a gap in the watcher's own beats, 19,188 when it runs on wall time. A server that did die is claimed within 3.8 s either way. It rests on the six rows sharing a range, so they stall together | observed (the model) |
| Being still the owner, one version on, means an owner's own commit landed | an owner has one commit in flight, a claim names its claimant, and a server's ID is new at each start. Python model, 100,000 random runs with lost replies, late copies and 194,440 takeovers, servers claiming shows back included, 12/30/26: 350,100 refusals, 0 judged wrongly | observed (the model) |
| A server that restarts quickly doesn't orphan its shows | its new ID leaves the old one's beat still, so the shows are claimed like a dead server's | inferred |
| Two versions of an auction can't both close, no bid counts twice, and nothing uncommitted is announced, for any delay, repeat or lost reply | Python model, 20,000 random runs with three servers claiming a show at random, 79,724 takeovers, 12/30/26: no violation with the version guard; 19,006 runs with a violation without it | observed (the model) |
| The price rises on every rival bid taken, the highest limit leads, the earliest of equal limits leads, and replaying only the recorded changes gives the same state | Python check of the Appendix's rule, 200,000 random auctions, 1,300,303 bids, no violation, 12/30/26. It also gives the worked examples of `design-doc/whatnot/scoping-interview.md` 1.10 and C15 | observed |
| Only a bid too low for the last committed price can be told `OUTBID` before the current commit ends | the committed price never falls while an auction runs (row above), so such a bid stays too low even if the commit is refused. Python model, 100,000 random auctions with 3 commits in 10 refused, 12/30/26: 0 answers rested on a price that was never recorded or not yet; answering from the judged price instead gave 212,585 that did, of 659,477 | observed (the model) |
| History entries alone give the leader, price and clock | the same model: each auction rebuilt from its Start entry, stamps and later entries, no difference in 100,000 | observed (the model) |
| The new history fields fit in 200 B an entry | a stamp is 8 B on every entry; the terms are on Start only | inferred |
| Heartbeats and their echoes cost 720 messages a second, 12 at each gateway | 6 servers × 60 gateways × 1 a second × 2 | inferred |
| A stop without a commit costs one extra state a show at each gateway: 300,000 in total when the store stops for every show, once an outage | NFR1's 5,000 shows × 60 gateways; 5,000 at each gateway, 1 MB at 200 B a state (assumed) | assumed |
| With the flag winning at equal versions, no late or repeated message restarts a countdown that an owner stopped without a commit | Python model, 200,000 random runs of one show's states, delivered to a gateway in random order with repeats, 12/30/26: 0 restarts and 0 wrong final states; letting the last message win at equal versions gave 34,714 and 10,834 | observed (the model) |
| A Close that lands after an uncommitted stop must be sent without the flag | no Resumed or Cancelled follows a Close, so the flag would never go: phones would show a recorded sale as paused (FR4), and later bids would get `PAUSED`, not `TOO_LATE` (EC2) | inferred |
| Gateways show a dead server's auctions paused within 2 s of its death, before the new owner's claim at 4 s | the last heartbeat is sent no later than the death, and the limit is 2 s without one; the claim is the row on lost servers | inferred |
| With a deadline from each decline, a sale could stay unpaid for 24 hours; with one deadline, 10 minutes and the provider's downtime | FR5, EC4: each decline would restart 10 minutes, and only the 24-hour cap ends that | inferred |
| CockroachDB commits a write once a majority of a range's replicas have it, and a dead node's leases move within a few seconds | https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v26.3/architecture/replication-layer.md, read 12/30/26 | observed |
| The move takes 2.04 to 6.70 s | `pkg/base/config.go`, leader lease table, https://raw.githubusercontent.com/cockroachdb/cockroach/release-26.2/pkg/base/config.go, read 12/30/26; the code's own worst case, with round trips of up to 400 ms | observed |
| A transaction over several ranges commits in one round of consensus | https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v26.3/architecture/transaction-layer.md, Parallel Commits, read 12/30/26 | observed |
| A commit whose reply is lost is ambiguous, and is safe to repeat if it checks the expected state first | https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v26.3/common-errors.md, read 12/30/26 | observed |
| A lost auction server's shows are back within about 6 s, a lost zone's within 13 | beat every 1 s + still through 3 s of the watcher's own beats = 4 s; loading 30 MB in 2 s (none yet, Task 2 measures); a zone adds the store's 6.7 s, before the count can start | assumed |
| 833 shows a server | 5,000 / 6 | inferred |
| A ban starts and lifts within about a second everywhere, and bids taken before then stand | servers reread the list with each beat, and one whose beats don't land for 2 s stops its auctions; FR5 sets no time, and the delay was accepted at checkpoint 1 (`loop.md`, D1) | inferred |
| Providers may forget a key after 24 hours, and then run a repeated charge again | Stripe, Idempotent requests, https://docs.stripe.com/api/idempotent_requests, search excerpt 12/30/26 | assumed |
| No resend is ever older than the key: the first charge is sent after the close, and resends stop 24 hours after the close | EC4 and the row above | inferred |
| A video provider's events can be lost, so the seller's app reports too | Amazon IVS sends change events on a best-effort basis, https://docs.aws.amazon.com/ivs/latest/LowLatencyUserGuide/eventbridge.html, search excerpt 12/30/26; no delay is documented there | assumed |
| Kafka with sales derived from each logged Close has no split write | a sale keyed by show and auction can be written again harmlessly; it loses on running a log, a consumer and the database that sales, bans and a year of lookups need | inferred |
| Kafka fences a restarted producer that has a transaction ID | https://raw.githubusercontent.com/apache/kafka/trunk/docs/design/design.md, read 12/30/26, says a restarted application's ID aborts the previous one's transactions; the fencing of a live rival is from memory | assumed |
| Patroni waits at least 20 s | `ttl`, "minimum possible value: 20", https://raw.githubusercontent.com/patroni/patroni/master/docs/dynamic_configuration.rst, read 12/30/26 | observed |
| Publish-subscribe messages missed are gone | https://raw.githubusercontent.com/phoenixframework/phoenix/main/guides/real_time/channels.md and https://raw.githubusercontent.com/redis/docs/main/content/develop/pubsub/_index.md, read 12/30/26 | observed |
| 10 million polls a second | 3,000,000 / 0.3 s; 300 ms leaves 200 for the network inside NFR2's 500 | inferred |

## Revision log

- R0: first draft.
- C1: made the four corrections and stated the known limit. (1) `history` entry 1 is a Start holding item, first price, step and length, and every entry carries the owner's stamp. (2) `OUTBID` goes at once only to a bid too low for the last committed price; every other judged answer waits for its commit. (3) `pay_by` is set by the first decline and moved only by provider downtime; a charge unanswered at `pay_by` settles before the sale is void. (4) Auction servers send gateways heartbeats, and a gateway shows a silent server's auctions paused; an owner resends its states on reconnecting, so a gateway that missed some is current again. The ban's one-second lag is a stated limit. No conflict with a requirement. The replaced options are in Alternatives, except keeping the terms only in `shows`, which breaks FR3 outright and was a gap, not an option. To stay at 1,500 words, the schema moved from a text block to an `erDiagram` and the takeover steps, the lost reply and the refused commit into the sequence diagrams, the takeover one now under Auction Owner; nothing else confirmed changed. Edited: Problem Statement, Estimates (wording only), Overview, Data model and storage, Auction Owner, Fan-out, Charging, Alternatives Considered, Failure Modes and Observability, Work Breakdown, Evidence.
- C2: made correction a. An owner that stops a clock without a commit resends its last committed state to every gateway, same version, price and leader, flagged `paused_unrecorded`; gateways then stop the countdown and answer bids `PAUSED`. The flag wins at equal versions, stays on when a stalled commit lands, goes when Resumed or Cancelled commits, and yields to a new owner's higher version. It is never stored and decides nothing. One conflict with a requirement: a stalled commit can be the Close itself, and no Resumed or Cancelled ever follows a Close, so the flag as worded would leave a recorded sale showing paused (FR4) and later bids answered `PAUSED`, not `TOO_LATE` (EC2). So a committed Close clears it too. Point b: no change. The replaced option, pausing only on a committed stop, is in Alternatives and takes in the old "No heartbeats" bullet, whose con is the same. The API, the schema and the store are unchanged; `ShowState` gains one field. To stay at 1,500 words, wording was cut elsewhere without changing the design; the length of the pay window, what a second decline leaves and the `VOID` at 24 hours are now stated in the charging diagram only. Edited: Problem Statement (wording), Overview, Data model and storage (wording), Auction Owner, Fan-out, Charging (wording), Alternatives Considered, Failure Modes and Observability (wording), Appendix, Evidence.
- R1: accepted all six. An owner that loses most gateways commits Stopped, stops beating and is replaced (R1-1). `BUSY` bounds the new bid's own wait, both commits included (R1-2). Takeover counts only through the watcher's own unbroken beats, so a store stall names nobody dead (R1-3). An owner recognizes its own landed commit by rereading the row; server IDs are new at each start (R1-4). Gateways cap a show's bids at 500 a second each, and a phone waits a second after `BUSY`, so a flood takes at most 1.5 of eight cores (R1-5). Kafka is answered in its derived-sale form (R1-6). To stay at 1,500 words, two rejected variants moved to the Appendix, the "gateway dies" mode, already under Coming back, and some restated text went, and the 24-hour resend limit moved into the charging diagram. Edited: Problem Statement, Out of Scope and Estimates (wording), Overview, API, Data model and storage, Auction Owner, Fan-out, Charging (wording), Alternatives Considered, Failure Modes and Observability, Open Questions (wording), Appendix, Evidence. changes confirmed: R1-1, R1-2, R1-3, R1-4, R1-5
- C4: made the correction and both wordings. A gateway that pauses a show because it hears no heartbeat says so (`owner_unheard`); each phone waits a random time up to 2 s, opens a second connection, keeps the first, switches if the second shows the auction running or a higher version, and otherwise closes it and may retry after 10 s. "Most" is over half of all 60, dead ones included; an owner that stepped down beats again once most echo, and resumes unclaimed shows. Two departures, both to keep NFR5 and FR4 when a zone is cut off. (1) The second connection goes to another zone, not just another gateway: 19 of the 59 others are cut off too, so with any gateway only 96.6% are current within 30 s, short of 99%. (2) An owner without most echoes marks its heartbeats, and gateways count those as silence. It still reaches the gateways cut off with it, so its own pause would otherwise hold their phones there while a new owner sells elsewhere. An owner in a store outage still gets its echoes, so its pause moves nobody, as asked. One number differs: a dying owner of the big show also has 832 other shows, so 916,000 phones try once for nothing, 15,267 handshakes and 5.3 core-seconds a gateway, not 8,333 and 2.9. The replaced option, waiting out the pause, is in the Appendix's Rejected list. The schema, the store, the endpoints and the bid, takeover and charging flows are unchanged; `ShowState` gains one field and Fan-out one sequence diagram. To stay at 1,500 words, text that a diagram or the schema already shows went: how an owner spots its own landed commit, the resend of the flagged state, and what moves `pay_by`. The simulated p99 lost its split by commit time, kept in Evidence. Edited: API, Data model and storage (wording), Auction Owner, Fan-out, Charging (wording), Alternatives Considered (wording), Appendix, Evidence, Objection responses (R1-1 and R1-4, pointers).

## Objection responses

- R1-1 | accepted | Gateways echo heartbeats. Without echoes from most of them for 2 s, counted from sending, an owner commits Stopped and stops beating, and a server that does reach most claims its shows, within about 8 s. Its clock stops before most gateways answer `PAUSED`, so it can't sell to a room that can't bid. If no server reaches most, the stop runs to 60 s (EC1). A minority of gateways can still show a pause while bidding goes on; since C4 their phones move to another zone. Auction Owner, Losing the gateways; the takeover diagram.
- R1-2 | accepted | The rule measured the wrong bid; my simulation gives the same 309 and 1,500 ms. A new bid is now `BUSY` if judging those ahead, the commit in flight and its own commit would pass 150 ms. Accepted bids then have a p99 of 154 to 197 ms at two and ten times the judge's pace. A bid that finds nothing ahead or in flight is always taken, so a slow store can't lock an auction shut. Auction Owner, `admit`; Appendix.
- R1-3 | accepted | A watcher counts another's still beat only through 3 s of its own unbroken beats. The six beats share a range, so a stall breaks the watcher's too and the count starts again: 0 wrong claims in 20,000 modeled stalls, against 19,188 before. Auction Owner, Takeover.
- R1-4 | accepted | On a refusal the owner rereads the row. Still the owner and one version on means its own first try landed, since it has one commit in flight; anything else is a takeover, and it drops the show. A server's ID is new at each start, which also keeps a quick restart from orphaning its shows. Auction Owner, the bid diagram; the schema.
- R1-5 | accepted | By a limit, not placement. A show's loop is one core at most. Each gateway passes on at most 500 bids a second a show, four times its share at NFR1's load with a zone lost, so refusing a flood costs the owner half a core. That is 1.5 of eight cores (assumed), wherever the big show sits. Auction Owner, Isolation.
- R1-6 | accepted | The con was wrong: a consumer can derive each sale, keyed by show and auction, with no split write. Kafka now loses on its real cost: sales, bans and history lookups still need the database, which alone already orders and commits this load. Alternatives Considered, Auction Owner.
