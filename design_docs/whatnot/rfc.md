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

