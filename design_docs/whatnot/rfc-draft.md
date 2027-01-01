# RFC: Whatnot

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A seller on live video puts up one item at a time, and viewers bid for seconds. Nothing exists yet.

## Problem Statement

The obvious version locks the item's database row per bid. It's correct, but 5 ms commits allow 200 changes/s, not the biggest item's 500 (assumed), and tell nobody watching. The forcing question is how to record bids in one order, several to a commit, so a machine can die mid-countdown without losing a leader or naming two winners.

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
- **Messages.** 5.5 million/s to phones (assumed, Appendix), 1.1 cores on each of 40 gateways, so 60 hold 50,000 viewers each.

## Proposed Solution

### Overview

This RFC defines live auctions where one server per show, its owner, orders bids, commits them in batches to a replicated store, and announces only what is committed. An auction that can't commit, or reach most gateways, shows paused until it can, or is cancelled at 60 s (EC1).

Each bid passes through its show's owner:

```mermaid
flowchart TB
  phones(["Viewers' phones"]):::external
  seller(["Seller's app"]):::external

  subgraph region [Region, three zones]
    gateways("Gateways ×60")
    owners("Auction servers ×6<br/>one owns each show")
    db[("CockroachDB<br/>shows, history, sales, cards")]:::store
    charges("Charge workers")
  end

  video["Video provider"]:::external
  payments["Payment provider"]:::external

  phones <==>|bids up, states down| gateways
  seller <-->|auctions, video reports| gateways
  gateways <==>|bids, then committed states| owners
  owners -.->|heartbeats| gateways
  owners ==>|batches of changes| db
  video -->|list of live shows| owners
  db -->|sales due| charges
  charges <-->|charges| payments

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** ours; **green:** store; **gray:** outside.
- **Thick:** the bid path; **dashed:** heartbeats.

Deep dives: Auction Owner (NFR3 under failure), Fan-out (NFR2, NFR5 at scale).

### API

Each viewer has one WebSocket, `GET /v1/shows/{id}/live`, or briefly two; one bid unanswered at a time, none for a second after `BUSY` or `NO_CARD`. Gateways check sign-in tokens and, on a connection's first bid, the `cards` table, not the provider (LLD2, EC4); slow reads answer `BUSY`.

- `bid`: `bid_id`, `auction`, `amount`, `is_max` (FR2). Answers `LEADING`, `OUTBID`, `TOO_LATE`, or `REFUSED` with a reason (Appendix). A resend repeats `bid_id`.
- `PUT /v1/card`: saves the provider's `token`; `200`.
- `PUT /v1/shows/{id}`: go live, or end and clear the owner; `409` mid-auction.
- `POST .../auctions`: `start_id`, `item`, `first_price`, `step`, `seconds` (FR1). `201`, also for a repeated `start_id`; `400`; `409` while one runs.
- `POST .../auctions/{n}/cancel`: `200`, repeatable; `409 TOO_LATE`.
- `GET .../auctions/{n}/history?after`: support's, once ended (FR3).
- `GET .../sales?after`: the seller's, 50 a page (FR5).
- `POST .../sales/{n}/pay`: new card `token`; `202`; `409` unless declined.

### Data model and storage

Access patterns: change or replay an auction; find requests, cards, due sales.

```mermaid
erDiagram
    shows ||--o{ history : "one chain per show"
    history ||--o| sales : "a sold Close writes one"
    cards ||--o{ sales : "pays"
    shows {
        id show_id PK
        int version "guards every commit"
        id owner "a server_id, none unless live"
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
        string card "a copied token, fixed for the attempt"
        time closed_at
        time due_at "next step, indexed"
        time pay_by "set by the first decline only"
        bool barred
    }
    cards {
        id buyer PK
        string token "the provider's, replaced but never removed"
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

Gateways pass a show's traffic to whoever sent its highest version. Load picks first owners:

```mermaid
sequenceDiagram
    participant A as Seller's app
    participant G as Any gateway
    participant O as Server with the fewest shows
    participant S as Store
    O->>G: heartbeats carry its show count
    A->>G: go live
    Note over G: choose among servers it hears, marked heartbeats left out
    G->>O: take this show
    O->>S: commit owner = me, if the show has no owner
    alt committed
        S-->>O: committed, a new version
        O->>G: state, to every gateway: they now know its owner
        G-->>A: 200
    else it has an owner: a repeat, or another gateway was first
        S-->>O: refused, unchanged
        O-->>G: already live
        G-->>A: 200
    else no answer
        G->>O: ask again, or another server: only one can commit
        Note over O,S: an owner that died after committing is replaced by a takeover
    end
```

Its loop orders everything (NFR3):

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
release:  once committed: answers, bar an early OUTBID, then the state.
```

**Isolation.** A loop fills at most one of eight cores. Each gateway passes on 500 bids/s a show, `BUSY` beyond, so refusing a flood costs half another (NFR1, assumed).

**Why one winner.** Each commit names the version it follows, so a show's history is one chain. A takeover is a commit too, so the old owner's next is refused.

```mermaid
sequenceDiagram
    participant P as Phone
    participant G as Gateway
    participant O as Owner
    participant S as Store
    P->>G: bid with bid_id
    opt the connection's first bid
        G->>S: read the bidder's row in cards
        S-->>G: a saved card, or none: REFUSED, NO_CARD
    end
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
    O->>G: heartbeat, to every gateway
    G-->>O: echoed by most
    break 2 s without most echoes
        O->>S: no Close: commit Stopped (EC1)
        O-->>G: PAUSED, not TOO_LATE, to bids waiting behind the Close: the auction reopens (EC2)
    end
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
        O->>G: last committed state again, flagged paused, which wins at equal versions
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

**Takeover.** Six auction servers, two a zone, commit a beat every second while most gateways echo their heartbeats. A server claims another's shows once that beat stays still through 3 s of its own unbroken beats. A store stall breaks both, naming nobody dead.

**Losing the gateways.** Most means over half of 60, dead ones included. After 2 s without most echoes, an owner commits Stopped and stops beating, so its shows are claimed. Once most echo, it beats again and resumes unclaimed shows. A Close waits until most echo a heartbeat sent after the end, so nothing sells during a cut (EC1); one that heals within 2 s is network delay (EC2).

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
    alt no video stop, and the app or a page tells N it is up
        N->>S: commit Resumed, max(10 s, time left)
        S-->>N: committed
        N->>G: state, running
        G-->>P: price, leader, time left
        P->>G: resend the unanswered bid, same bid_id
        G->>N: bid
        N-->>G: first answer if recorded, else judged as new
        G-->>P: answer
    else still stopped at 60 s
        N->>S: commit Cancelled
        S-->>N: committed
        N->>G: result, cancelled
        G-->>P: result
    end
```

Noticing takes 4 s (6 without gateways) and loading 2 (assumed): inside NFR4's 10, or 30 with the store's 7.

A drop the provider or seller's app reports, or app silence, stops the clock (LLD1). The lowest-numbered beating server lists all live shows:

```mermaid
sequenceDiagram
    participant A as Seller's app
    participant O as Owner
    participant L as Listing server
    participant V as Video provider
    participant S as Store
    A->>O: video up or dropped, every second
    V->>O: drop event, may be lost
    Note over A,V: a phone without signal reports nothing, and the event may be lost: so silence counts,<br/>once it outlasts a change of gateway
    O->>S: at either's drop, or 6 s without word from the app, commit Stopped
    loop page after page, then from the first again
        L->>V: next 100 live shows
        alt answered within 1 s
            V-->>L: page
            L->>O: page, to every server
            Note over O: ignore pages in the stop's first 2 s: they may predate it
            opt the show is listed, live and healthy, and the app reports no drop, or nothing
                O->>S: commit Resumed, at least 10 s left
            end
        else late, failed, or refused over the call limit
            Note over L,V: no page: ask again
        end
    end
    Note over A,S: not listed: stay stopped, whatever the app says
    opt resumed, but the app is still silent, and no page has listed the show for 20 s
        O->>S: commit Stopped
    end
    opt no page at all for 5 s, and the app has said up for 5 s
        O->>S: commit Resumed on the app's word
    end
    O->>S: still stopped at 60 s: commit Cancelled (EC1)
```

A pass takes 10 s at 5 calls/s (assumed), so stops outlast drops by about 5 s. Of videos back in a stop's last 10 s, 61% are cancelled, 11% overall if returns spread evenly over 60 s (simulated).

**Pros:** one guard covers order, close and failover. **Cons:** building takeover; some losers await a commit.

### Fan-out

Owners send each state (FR4, Appendix) to all gateways, at most every 200 ms. Gateways keep each show's highest version. A connection's one waiting slot takes the newest, so slow phones delay nobody (NFR1).

**Price.** 200 ms waiting, 25 writing, 200 on the network (assumed): 425 ms (NFR2).

**Countdown.** States carry the time left, so phones err by message delay.

**Silent owners.** After 2 s without a server's heartbeat, gateways stop its countdowns and answer `PAUSED` until an owner resends states (EC1). Phones ask another zone:

```mermaid
sequenceDiagram
    participant P as Phone
    participant A as Its gateway
    participant B as Gateway in another zone
    participant O as Owner
    O--xA: heartbeats lost, or marked as lacking most echoes: that owner may be cut off too
    O->>B: states, and a heartbeat every second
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

**Coming back.** One cut-off or lost gateway's phones are back in 4.5 s, a zone's within 30 (NFR5).

**Pros:** reconnects read no database. **Cons:** quiet shows cost a refresh a second; up to 916,000 phones retry vainly when an owner dies.

### Charging

Workers use a new key only after a decline, so nobody pays twice (FR5, LLD2).

**Known limit:** bans start and lift a second late, as owners reread the list; bids taken meanwhile stand.

```mermaid
sequenceDiagram
    participant W as Charge worker
    participant S as Store
    participant P as Payment provider
    participant B as Buyer
    W->>S: take a due sale, copy the saved card into it
    W->>P: charge, key sale/1
    alt paid
        P-->>W: succeeded
        W->>S: PAID, if still CHARGING
    else first decline
        P-->>W: declined
        W->>S: DECLINED, barred, pay_by = now + 10 minutes
        B->>S: new card, via a gateway: save it, copy it into the sale, CHARGING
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

- **The improved database row.** Pro: no takeover; better below 200 changes/s. Con: NFR1's 500 queue endlessly.
- **Kafka, a replicated log, with a consumer writing each sale from its logged Close.** Pro: ordered batches, old producers fenced, repeated sales harmless. Con: sales, bans and history lookups (FR3, FR5) still need a database, which alone suffices.

### Fan-out

**Chosen:** Owners push the latest state to every gateway.

- **A publish-subscribe broker.** Pro: owners send once. Con: joiners need another source; its failure silences every show.
- **Polling a cache.** Pro: no connections to lose. Con: polls every 300 ms (NFR2) make 10 million requests/s.

### Store

**Chosen:** CockroachDB across three zones.

- **PostgreSQL with a synchronous standby.** Pro: simpler. Con: Patroni, its failover manager, waits at least 20 s, past NFR4's 10.

## Failure Modes and Observability

Three modes:

- **An auction server dies, or loses the store or most gateways.** Its 833 shows pause until claimed.
- **The store slows or stops.** Past 75 ms a commit, busy shows refuse most bids; past 2 s, clocks stop.
- **Video drops undetected.** Auctions ending within 5 to 6 s can sell (EC1). If the app wrongly says up with the provider's event or pages lost, bidding continues blind: a gap.

Metrics that track:

- Answer and commit times, `BUSY` answers, ownerless shows, partial pauses, app-only resumes, oldest unpaid sale.

## Open Questions

1. **How many bids change the auction, and how long is a commit?** Current design: assumed 1 in 10, 5 ms. If far fewer or faster, the row wins.
2. **How soon are video drops reported, how long do they last, and can the provider list live shows?** Current design: assumed 5 s; under 50 s; 5 calls/s, 200 ms each. Slower reports prolong blind bidding; longer drops cancel healthy auctions; without a list, 5 s of the app's word ends stops.
3. **Does the provider keep keys 24 hours and find charges by sale?** Current design: assumed. If not, reversals wait.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Auction loop | Judge, batch, close (FR1, FR2, FR3, NFR3, EC2, EC3, EC5). | Task 3 |
| 2 | Takeover | Beats, claims, stops, listing (NFR4, EC1). | Task 1, **video provider** (external, video state) |
| 3 | Store | Schema, node-loss drill (NFR4). | none |
| 4 | Gateways | Fan-out, routing, card check, drills killing and cutting off gateways and zones (FR2, FR4, NFR1, NFR2, NFR5, EC1). | Task 1 |
| 5 | Charging | Workers, barring, reversal, sales list (FR5, EC4). | Task 3, **payment provider** (external, keys) |

## Appendix

**Judging a bid.** `limit`: the leader's amount or maximum.

```text
seen bid_id:      its first answer, even once ended.
from the leader:  a maximum above limit: limit = it, LEADING; price, clock stay.
                  Else: REFUSED, NOT_HIGHER (EC5).
under first:      REFUSED, TOO_LOW.
too low:          under price + step: OUTBID.
no leader yet:    leads; price = amount, or first for a maximum.
above limit:      leads; price = amount, or min(limit + step, amount) for a maximum.
at or below:      OUTBID; price = min(amount + step, limit).
```

**Refusals.** `NO_CARD`, `OWN_SHOW`, `BARRED`, `PAUSED`, `BUSY`, `NOT_HIGHER`, `TOO_LOW`, `INVALID`.

**State pushed.**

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

**Messages.** 500,000 × 5 updates/s + 1,000 changes/s × 500 phones + 2.5 million refreshes/s = 5.5 million/s.

**CPU, measured.** A 200-byte TLS message costs 7.9 µs, a handshake 344 µs.

**Simulated p99,** commits of 5 to 50 ms: at most 109 ms at 5,000 bids/s, 195 at ten times the judge's pace.

**Rejected.**

- **`OUTBID` at once against the judged price.** Pro: faster. Con: a refused commit leaves losers beaten by nothing.
- **10 minutes from each decline.** Pro: fairer. Con: sellers may wait 24 hours.
- **Pausing only on a committed stop.** Pro: phones see recorded states. Con: countdowns outrun a dead owner.
- **The app's word alone.** Pro: no calls. Con: a wrong app resumes (EC1).
- **Owners asking about their own stops.** Pro: lone stops end sooner. Con: past the call limit, 78% of 1,000 rest on the app.
- **Waiting out a cut-off gateway.** Pro: no spare connections. Con: a million may miss sales (NFR5).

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
| Loads: 5,000 bids/s and 500 changes/s on one item, 1,000 bids/s over the others, 3 million viewers, 500,000 at one show, 5 minutes | NFR1; every one of the other shows' bids is taken as a change, `design_docs/whatnot/scoping-record.md`, Left to the design (C10) | assumed |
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
| No sale is decided while its owner is cut off from most gateways | a Close needs most gateways to echo a heartbeat sent once the clock has run out, so both directions worked after the end. Python model, 200,000 random cuts around the end of a clock, 12/30/26: 0 sales inside a cut, against 60,287 when only the 2 s count protected them. The rest, fewer than half, can be cut off; their phones move (the rows on cut-off gateways) | observed (the model) |
| A cut that starts and heals within the last 2 s can still end in a sale | a bid held up by it reaches the auction after the clock ran out, which EC2 calls too late; 14,569 of the same 200,000 runs, half of them cuts under 2 s | inferred |
| The extra heartbeat adds one round trip to a close and little traffic | 5,000 shows × 1 close a minute (`scoping-record.md`, a guess) = 83/s × 60 × 2 = 10,000 messages/s, 167 at each gateway; closes that end together on one server can share one. Bids inside the clock don't wait for it | assumed |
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
| The price rises on every rival bid taken, the highest limit leads, the earliest of equal limits leads, and replaying only the recorded changes gives the same state | Python check of the Appendix's rule, 200,000 random auctions, 1,300,303 bids, no violation, 12/30/26. It also gives the worked examples of `design_docs/whatnot/scoping-interview.md` 1.10 and C15 | observed |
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
| A ban starts and lifts within about a second everywhere, and bids taken before then stand | servers reread the list with each beat, and one whose beats don't land for 2 s stops its auctions; FR5 sets no time, and the delay was accepted at checkpoint 1 (`decisions.md`, D1) | inferred |
| The saved card check doesn't touch the provider | `cards` is our own table, written by `PUT /v1/card` and `pay`; with the provider down nobody can add a card, but everyone who has one bids on (FR2, EC4) | inferred |
| Card checks cost at most 6,000 reads a second at NFR1's loads, 30,000 for one flooded show | 5,000 + 1,000 bids/s, if each were its connection's first; 60 gateways × 500 bids/s, the limit applied before the read; one row by key, spread over ranges by buyer. A connection that has shown a card isn't checked again, and no endpoint removes one; were a provider to drop a card, the charge is declined and FR5 applies. `NO_CARD` costs a phone a second's wait, as `BUSY` does | assumed |
| A bid is stamped after its card check, so a connection's first bid arrives a few milliseconds later than a rival's | NFR3 orders bids as the auction receives them; none yet, Task 4 measures the read | inferred |
| Each attempt must keep one card | a key reused with other parameters is an error at Stripe: "errors unless they're the same", https://docs.stripe.com/api/idempotent_requests, search excerpt 12/30/26. So the sale holds a copied token, and a card saved mid-charge waits for the next attempt | assumed |
| A lost event cancels nothing, and a wrong app can't end a stop while pages arrive | D7's rule: a stop ends when a page lists its show live and healthy while the app reports no drop. Python simulation, 12/30/26: 1,000 of 5,000 shows drop together, 20 runs, video back 1 to 50 s later, the provider noticing up to 3 s after the app, 1 app in 100 wrong, 100 shows a page, 5 calls/s each answered in 50 to 200 ms (all assumed): 0 of 224 stops with a wrong app ended early, and none ended on the app's word. With 1 app in 10 wrong, 0 of 1,998 | observed (the simulation), assumed (its inputs) |
| 61% of videos back in a stop's last 10 s are cancelled, 11% overall when returns spread evenly over 60 s | the same script with other return times, 1,000 shows dropping together, 12/30/26. Back at 1 to 45 s: 0 of 19,748. 45 to 50 s: 3.1%. 50 to 60 s: 5,974 of 9,874, 61%. Even over 1 to 60 s: 2,152 of 19,776, 10.9%, past the 1% that D7 set for another look; with 1, 100, 300 and 5,000 shows, 11.4, 11.5, 11.9 and 10.6%, so it isn't a mass-drop effect. The 0.39% stated before holds only for returns by 50 s. How long drops last: none yet, Task 2 measures it | assumed |
| No rule that waits for the provider gets that under 1% | with a perfect reading at 60 s and nothing else, a video is still missed if the provider notices it after 60: 1.5 s on average (up to 3 s, assumed) / 59 = 2.5%. A `GetStream` for each stop at 58 s: 3.5 / 59 = 5.9% for lone stops, and about 10 shows of 1,000 in time. The app's word at once in the last 10 s: 0.5 / 59 = 0.8%, but every wrong app then resumes, which D6 refused | assumed |
| The app's silence for 6 s stops the clock, and a seller's app that only loses a gateway doesn't trigger it | an app reports every second and is back within 4.5 s of losing its gateway or seeing it cut off (the rows on reconnecting), so at most 5.5 s pass between two reports. A phone that loses signal takes video and reports with it: blind for 5 to 6 s at most, less if the event arrives. An auction whose clock runs out inside them can still sell; a shorter limit would stop shows whose app only changes gateways | inferred (the rule), assumed (the times) |
| A silent app whose video is fine costs a pause of about 7 s, never a cancel | Python model, 12/30/26, the call pace above: the first page to list the show 2 s or more after the stop ends it. Median 7.0 s, worst 12.1; if the lister's zone went too, 10.5 and 16.0. All run again within 21 s of the loss, inside NFR4's 30 for a zone, and none of 24,000 is cancelled. With the provider silent as well, nothing says the video is up, and the auction is cancelled at 60 s | observed (the model), assumed (its inputs) |
| A show running on pages alone stops within 23 s of a later drop | its app is still silent, so it needs a page every 20 s, two passes: median 16.5 s, worst 23, in the same model; healthy shows are listed every 10 s, and none of 24,000 stopped again | observed (the model), assumed (its inputs) |
| A show missing from the pages doesn't stop while its app says up | an answer that leaves out many live shows, or a list whose order shifts under a pass, would stop healthy auctions at once and cancel them at 60 s, all 5,000 in the worst case. Limited to silent apps, it can touch only those. The cost is the gap in Failure Modes: a wrong app with a lost event | inferred |
| A new owner doesn't resume on an event only the old one saw | it resumes once the app, which repeats its state every second to whoever sent the highest version, or a page tells it the video is up; the report arrives while the bid IDs load, so NFR4's 10 s hold. An app silent too waits for a page, as above | inferred |
| Silence gives the seller no new power | a seller who switches the app off to stop a low sale could already cancel it until the clock runs out (FR1) | inferred |
| A stop outlasts its drop by about 5 s, 10 at most, rarely more | the same runs, from the provider seeing the video to the resume: median 4.3 s, p99 9.7, worst 10.8 (a page can pass before the app's report); 5,000 shows: median 2.0, since fewer live shows make shorter passes. An ordinary day, a drop an hour per show, back within 20 s (both guesses), 28,018 stops: median 5.1, p99 10.0, 2 healthy auctions cancelled, and none in the same day with no wrong app | assumed |
| Slower calls cancel more | a page's token comes from the page before, so one pass can't overlap its own calls. The same simulation at 300 ms a call: 14 s a pass, 3.2% cancelled, against 0.39% at 200 ms, for returns by 50 s; at 500 ms: 23 s, 11%. For returns over 60 s, 300 ms gives 14.8%, against 10.9%. 1 call in 20 lost: 0.5%. A show that moves between pages, modeled by a new order each pass: 1.8%. None yet: Task 2 measures the call and the order. Starting a second pass while one runs would win back what slow calls lose | assumed |
| A page that counts can't predate its stop | it arrives at least 2 s after the stop, its call took at most 1 s, so it was asked at least 1 s after, if forwarding takes under 1 s (inside one region, none yet) | inferred |
| One lister is enough, and losing its machine doesn't hand stops to the app | the lister is the lowest `server_id` that takeover's test doesn't call dead, so a store stall changes nothing. A dead one is replaced in at most 4 s, under the 5 s without a page. Two at once share the 5 calls/s, but every page still goes to every server. For returns by 50 s, if it dies 30 s into the 1,000-show drop, 0.4% are cancelled; at 48 s, 3.6%, which needs two failures at once | inferred (the rule), assumed (the numbers) |
| Asking for each stopped show instead leaves most of a mass drop to the app's word | the replaced rule (C6), simulated the same way, 20 runs each. 100 shows: 0.4%. 300: 37%. 1,000: 78%, with 0.3% healthy but cancelled, and 148 of 197 wrong apps believed. 5,000: 95%, 0.6%, and 957 of 1,006 | assumed |
| The app can wrongly end a stop only when no page reaches the owner for 5 s | the app reports that its connection is up; the provider may get no picture all the same, and bidding then goes on blind until a new drop is reported. Besides a silent provider, losing the lister's zone does this: the store's 6.7 s, then takeover's 4, make up to 11 s without a page. Simulated with 1 app in 10 wrong: 1,411 of 1,998 wrong apps believed after a zone loss, all 1,998 with a silent provider. A server cut off from the lister alone is the same for its own shows. Stated as a gap in Failure Modes | inferred (the rule), assumed (the counts) |
| A provider can list its live streams with their state and health | Amazon IVS has `ListStreams`: at most 100 a call, a token for the next page, state LIVE, and health HEALTHY, STARVING or UNKNOWN; only HEALTHY counts. A stream that isn't live has no state to read, so absence must mean "keep waiting". https://raw.githubusercontent.com/boto/botocore/develop/botocore/data/ivs/2020-07-14/service-2.json, read 12/30/26. The order of the list is not documented there | observed |
| The limit is 5 calls a second an account | Amazon IVS, `ListStreams` and `GetStream` at 5 a second each by default, API call rates not adjustable, https://docs.aws.amazon.com/ivs/latest/LowLatencyUserGuide/service-quotas.html, search excerpt 12/30/26; a community answer the search summarized says support can raise it. Another provider's may differ | assumed |
| A pass takes 10 s however many shows are stopped | 5,000 live shows / 100 a page = 50 calls / 5 a second = 10 s; stopped shows aren't live, so a mass drop only shortens it | assumed |
| A provider that leaves out a healthy show cancels its auction at 60 s | D6 and D7 accept this: while pages arrive, absence outweighs the app's word | inferred |
| A show going live gets one owner, whichever gateways and servers are asked | the claim commits only if the show has no owner, the same guard as a takeover; a server that dies after committing leaves a still beat, so its show is claimed | inferred |
| Gateways need no directory to find an owner | every owner sends its states to every gateway, and again to one that reconnects, and a takeover raises the version, so the sender of the highest version is the latest owner a gateway has heard. A bid sent to a replaced owner gets no answer, since its commit is refused, and is sent again | inferred |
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
- R2: accepted all five, and made D5's wording. A Close waits until most gateways echo a heartbeat sent after the clock ran out; a cut that heals within 2 s is stated as network delay (R2-1). A `cards` table of our own holds each buyer's provider token, written by a new `PUT /v1/card` and by `pay`; gateways read it on a connection's first bid, and a sale copies the token for each attempt (R2-2). The seller's app repeats its video state, and its word alone ends a stop after 5 s, with no new drop from the provider (R2-3). A gateway asks the least loaded server to own a show going live, and passes traffic to whoever sent the show's highest version (R2-4). A bid under the first price is `REFUSED`, `TOO_LOW` (R2-5). Task 4's drills kill and cut off gateways and zones (D5). To stay within 1,500 words: "Pausing only on a committed stop" moved to the Appendix, whose storage arithmetic is now in Evidence only; the flag's rule at equal versions and why marked heartbeats count as silence moved into the diagrams; the argument that an owner's clock stops before most gateways pause, which the Close rule makes redundant, stays in Evidence. Edited: Estimates and Overview (wording), API, Data model and storage, Auction Owner, Fan-out, Charging, Alternatives Considered, Failure Modes and Observability, Work Breakdown, Appendix, Evidence. changes confirmed: R2-1, R2-2, R2-3, R2-4, R2-5
- C6: made correction 3 and both wordings. During a video stop the owner asks the provider every second; "up" with no drop from the app resumes, "down" holds whatever the app says and is cancelled at 60 s, and only without an answer does 5 s of the app's word end the stop. Open question 2 now asks whether the provider can be asked, with the rule before this one as the fallback. Ending a show clears its owner. Bids waiting behind a Close given up for lack of echoes are answered `PAUSED`. Under the provider's call limit, which D6 was not told of (Amazon IVS: 5 calls a second for the whole account, a search excerpt): a refused call counts as no answer, because waiting for one would cancel at least 700 of 1,000 stopped shows. At a drop an hour per show (a guess) the rule fits and the app's word is almost never used. When many shows drop at once it mostly falls back to the app's word, simulated at 37% of 300 shows and 78% of 1,000, so the hole D6 closes is open again for most of a mass drop: a wrong app then resumes blind bidding (EC1). No setting of this rule avoids that at 5 calls a second. One departure: the owner asks only while the app reports no drop, since an answer then couldn't end the stop; asking from the start needs 18 calls a second on an ordinary day, against 4. One reading: "down" holds until the provider next answers, even if later calls are refused or lost; the cost is 0.3% of 1,000 stops cancelled with healthy video. Not adopted, for the staff engineer to weigh: one lister that pages through every live show, 50 calls and 10 s a pass, whatever the number stopped. The replaced option, the app's word alone for 5 s, is in the Appendix's Rejected list. The schema's columns, the store, the endpoints and the takeover and charging flows are unchanged; the bid flow gains the `PAUSED` answers, and Auction Owner a video-stop diagram. To stay at 1,500 words: Unrecorded pauses and Cut-off gateways are one paragraph, phones' reconnect wait and why an early `OUTBID` is safe are left to the diagrams and Evidence, and other wording was cut. Edited: API, Data model and storage (wording), Auction Owner, Fan-out (wording), Alternatives Considered (wording), Failure Modes and Observability, Open Questions, Work Breakdown (wording), Appendix, Evidence, Objection responses (R2-3, pointer).
- C7: made the correction as written. The auction server with the lowest ID among those beating pages through all live shows without pause and forwards every page to the others; a video stop ends when a page that arrives 2 s or more after it lists the show live and healthy while the app reports no drop; calls time out after 1 s; an unlisted show stays stopped and is cancelled at 60 s; only when no page at all has arrived for 5 s do 5 s of the app's word end a stop. The 1,000-show drop, simulated again: 0.39% of healthy auctions cancelled, 0.81% in the worst of 20 runs, so under the 1% that asks for another look; no stop rests on the app's word (78% before); a stop ends a median of 4.3 s and at most 10.8 s after the provider sees the video, against D7's 5 to 10. That 0.39% assumes each call is answered within 200 ms, since a page's token comes from the one before: at 300 ms it is 3.2%, at 500 ms 11%, and 1.8% if the list's order changes between passes. Open question 2 states the 200 ms. One correction to the note: the gap left isn't only a silent provider. Losing the lister's zone leaves up to 11 s without a page, so a wrong app is believed then too; Failure Modes names both. One reading: "whose beats land" is takeover's own test, so a store stall doesn't change the lister. No conflict with a requirement. The replaced option, each owner asking about its own stops, is in the Appendix's Rejected list. No component, endpoint, table or column was added; of the flows, only the video-stop diagram changed. To stay at 1,500 words, the wrong "down" that cancels a show moved to Evidence with the Appendix's handshake times, and some wording was cut. Edited: Problem Statement (wording), Auction Owner, Fan-out (wording), Failure Modes and Observability, Open Questions, Work Breakdown, Appendix, Evidence, Objection responses (R2-3, pointer).
- R3: accepted both. Six seconds without word from the seller's app now stop the clock like a reported drop, longer than the app takes to change gateways; a page that lists the show live and healthy still ends the stop, and a show running while its app stays silent stops again after 20 s without such a page. A new owner resumes only once the app or a page tells it the video is up, so an event that reached only the dying owner loses nothing. Missing from the pages stops only shows whose app is silent, or one bad list could stop every show (R3-1). The cancellation figure now covers the whole stop: 61% of videos back in its last 10 s are cancelled, 11% overall if returns spread evenly over 60 s, and open question 2 asks how long drops last (R3-2). For the decider, since 11% is past D7's 1%: D7's rule stands as written, on the assumption that drops end within 50 s. No rule that waits for the provider gets under 1% on an even spread (2.5% at best). Taking the app's word at once in the last 10 s gives 0.8%, but resumes every wrong app blind, as D6 refused. Cancelling later than 60 s needs an amendment to EC1. No component, endpoint, table or column was added; the video-stop and takeover diagrams changed. To stay at 1,500 words, some wording was cut. Edited: Problem Statement (wording), API (wording), Auction Owner, Fan-out (wording), Failure Modes and Observability, Open Questions, Evidence. changes confirmed: R3-1
- editorial: adopted with corrections: R4-1 and D9, the third failure mode is now an undetected video drop: auctions ending within 5 to 6 s can sell (EC1), and the wrong-app gap follows with its claim unchanged (Failure Modes and Observability). To stay at 1,500 words, "Three modes matter" is "Three modes" (Failure Modes and Observability); "Perhaps they're cut off, so" is cut before the silent-owner diagram, whose notes say it (Fan-out); and the database row's con drops "at 5 ms each", which the Problem Statement gives, and says "endlessly" (Alternatives Considered, Auction Owner). The audited text's own changes kept every claim, number, label and qualifier.
- diagram: embedded (Mermaid, from diagrams/architecture.md); 1,500 of 1,500 words. Edited: Overview, the `*Diagram:` line only.

## Objection responses

- R1-1 | accepted | Gateways echo heartbeats. Without echoes from most of them for 2 s, counted from sending, an owner commits Stopped and stops beating, and a server that does reach most claims its shows, within about 8 s. Its clock stops before most gateways answer `PAUSED`, so it can't sell to a room that can't bid. If no server reaches most, the stop runs to 60 s (EC1). A minority of gateways can still show a pause while bidding goes on; since C4 their phones move to another zone. Auction Owner, Losing the gateways; the takeover diagram.
- R1-2 | accepted | The rule measured the wrong bid; my simulation gives the same 309 and 1,500 ms. A new bid is now `BUSY` if judging those ahead, the commit in flight and its own commit would pass 150 ms. Accepted bids then have a p99 of 154 to 197 ms at two and ten times the judge's pace. A bid that finds nothing ahead or in flight is always taken, so a slow store can't lock an auction shut. Auction Owner, `admit`; Appendix.
- R1-3 | accepted | A watcher counts another's still beat only through 3 s of its own unbroken beats. The six beats share a range, so a stall breaks the watcher's too and the count starts again: 0 wrong claims in 20,000 modeled stalls, against 19,188 before. Auction Owner, Takeover.
- R1-4 | accepted | On a refusal the owner rereads the row. Still the owner and one version on means its own first try landed, since it has one commit in flight; anything else is a takeover, and it drops the show. A server's ID is new at each start, which also keeps a quick restart from orphaning its shows. Auction Owner, the bid diagram; the schema.
- R1-5 | accepted | By a limit, not placement. A show's loop is one core at most. Each gateway passes on at most 500 bids a second a show, four times its share at NFR1's load with a zone lost, so refusing a flood costs the owner half a core. That is 1.5 of eight cores (assumed), wherever the big show sits. Auction Owner, Isolation.
- R1-6 | accepted | The con was wrong: a consumer can derive each sale, keyed by show and auction, with no split write. Kafka now loses on its real cost: sales, bans and history lookups still need the database, which alone already orders and commits this load. Alternatives Considered, Auction Owner.
- R2-1 | accepted | A Close now needs fresh proof: once the clock runs out the owner sends a heartbeat, and commits the Close only when most gateways have echoed it. No echo means Stopped, and the auction reopens elsewhere with at least 10 s. In 200,000 modeled cuts, no sale is decided inside one, against 60,287 before. The limit that remains is stated: a cut that heals within 2 s counts as network delay (EC2). Auction Owner, Losing the gateways; the bid diagram.
- R2-2 | accepted | The check reads our own `cards` table, one row a buyer with the provider's token, on a connection's first bid. It never calls the provider, so with the provider down everyone with a saved card bids on. `PUT /v1/card` and `pay` write the table. A slow read answers `BUSY`. Each sale copies the token for its attempt, since a repeated charge must carry the same card. API; Data model and storage; the charging diagram.
- R2-3 | accepted | The seller's app repeats its state every second, and video counts as back when both agree or when the app alone has said so for 5 s with no new drop, so a lost clear costs 5 s, not the auction. Polling the provider instead was rejected: one provider allows 5 calls a second. The cost is that a wrong report from the app ends a stop; Failure Modes says so. Auction Owner, after the takeover diagram. Since C6 the owner asks the provider after all, within its call limit, and the app's word alone counts only without an answer. Since C7 one auction server lists every live show for all owners, and the app's word counts only when no page arrives for 5 s.
- R2-4 | accepted | Any gateway that gets "go live" asks the server with the fewest shows, which commits itself as owner if there is none; a repeat or a second gateway finds that owner. Every owner sends states to every gateway, so each passes bids to whoever sent the show's highest version, with no directory. Auction Owner, the first diagram.
- R2-5 | accepted | It is now `REFUSED` with `TOO_LOW`, whether or not anyone has bid. Appendix, Judging a bid and Refusals.
- R3-1 | accepted | The app's silence now counts as a drop. After 6 s without a report, longer than the app takes to change gateways, the owner commits Stopped, so a phone that loses signal leaves bidding blind for at most 6 s even if the event is lost; an auction that ends inside them still sells. A page listing the show ends the stop, so an app that merely crashed costs about 7 s, 16 at worst. While the app stays silent the show needs a page every 20 s, or it stops again. A new owner resumes only on fresh word from the app or a page. A show missing from the pages isn't stopped while its app says up: one incomplete list would then stop and cancel every show. A wrong app with a lost event stays the stated gap. Auction Owner, the takeover and video diagrams; Failure Modes.
- R3-2 | accepted | The figure left out returns after 50 s, the ones its sentence was about. Rerun over the whole stop: 61% of videos back in its last 10 s are cancelled, and 10.9% of all if returns spread evenly over 60 s, for a lone drop as for 1,000. The body states both, and open question 2 rests on drops ending within 50 s. It is past D7's 1%, so the R3 log entry puts it to the decider with what each other rule would give; the rule is unchanged until then. Auction Owner, after the video diagram; Open Questions.
- R4-1 | accepted | Failure Modes now says that an auction ending within 5 to 6 s of an undetected drop can sell, as D9 asked; the app's silence stops the clock after that. A shorter limit would stop shows whose app only changes gateways (Evidence). The wrong app with a lost event or lost pages stays in the same bullet as the gap with no such bound. Failure Modes and Observability.
