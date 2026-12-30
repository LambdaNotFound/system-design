# RFC: Whatnot

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A seller on live video puts up one item at a time, and viewers bid for seconds. Nothing exists yet.

## Problem Statement

The obvious version locks the item's database row for each bid that might win. That is correct, and enough for most shows, but 5 ms commits allow 200 changes a second where the biggest may bring 500 (assumed), and nobody watching is told. The forcing question is how to record bids in one order, several to a commit, so a machine can die mid-countdown without losing a leader or naming two winners.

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

- Chat, discovery, follows, notifications, shipping, tax, payouts, disputes, and refunds except EC4's reversal: other systems.
- Early bids, reserve prices, several copies, co-hosts, giveaways, fixed prices, offers: other products.
- Auctions that never extend: network delay would pick winners.
- Fraud detection, repeat offenders: policy.
- Delivering or recording video: bought (LLD1).
- Losing the region: disaster recovery.

## Estimates

All rest on NFR1's assumed loads.

- **Changes.** 500 + 1,000 = 1,500/s. The biggest item needs 500 / 200 = 2.5 a commit, so bids share commits.
- **Messages.** 5.5 million/s to phones (Appendix), 1.1 cores on each of 40 gateways. So 60 hold 50,000 viewers each, or 75,000 with a zone lost.

## Proposed Solution

### Overview

This RFC defines live auctions where one server per show, its owner, orders bids, commits them in batches to a replicated store, and announces only what is committed. Gateways hold connections and every show's latest state. A dead server's auctions stop until others take over, or are cancelled after 60 s (EC1).

*Diagram: phones and the seller's app on 60 gateways; bids to the owner among six auction servers; batches to the three-zone store; states to every gateway; charge workers; outside providers.*

Deep dives: the Auction Owner (NFR3 under failure) and Fan-out (NFR2, NFR5 at full scale).

### API

Each viewer has one WebSocket, `GET /v1/shows/{id}/live`: states down, bids up, one unanswered at a time. Gateways check sign-in tokens and cards (LLD2).

- `bid`: `bid_id`, `auction`, `amount`, `is_max` (FR2). Answers `LEADING`, `OUTBID`, `TOO_LATE`, or `REFUSED` with a reason (Appendix). A resend repeats `bid_id`.
- `PUT /v1/shows/{id}`: go live or end; `409` mid-auction.
- `POST .../auctions`: `start_id`, `item`, `first_price`, `step`, `seconds` (FR1). `201`, also for a repeated `start_id`; `400`; `409` while one runs.
- `POST .../auctions/{n}/cancel`: `200`, repeatable; `409 TOO_LATE`.
- `GET .../auctions/{n}/history?after`: for support, once ended (FR3).
- `GET .../sales?after`: for the seller, 50 a page (FR5).
- `POST .../sales/{n}/pay`: the buyer's new card; `202`; `409` unless declined.

### Data model and storage

Access patterns: change an auction, find a request, replay an auction, find due sales.

```text
shows    key show_id: version, owner, video_up, last_result, auction (item, first, step,
         price, leader, limit, ends_at, stopped_since)
history  key show_id, auction_no, seq: kind, actor, request_id, amount, is_max,
         answer, price, ends_at; unique show_id, actor, request_id; kept a year
sales    key show_id, auction_no: buyer, price, status, attempt, closed_at,
         due_at, barred; indexes due_at, and buyer if barred
servers  key server_id: address, beat
```

CockroachDB, a SQL database split into ranges, commits each write in two of three zones (NFR4, LLD3), and a close with its sale. A dead node stalls its ranges for 2 to 7 s.

### Auction Owner

Each show's loop takes everything in one order (NFR3) and delays no other show (NFR1):

```text
queue:    bids, cancels, video reports, timers, stamped on joining. New bids
          are BUSY if the oldest has waited 150 ms (EC3).
judge:    in order. Known bid_id: its first answer (FR2). Before the end: apply
          (Appendix); a price rise under 10 s sets the end to stamp + 10 s
          (FR3). Past it: Close first (EC2).
commit:   one in flight, all judged since the last: shows to v+1 if still v,
          history, a Close's sale.
release:  once committed: answers, then the state. Too-low bids get OUTBID at
          once: the price only rises.
no reply: repeat; the guard lands it once. After 2 s, or if this loop stalled
          1 s: stop the clock, drop an unsent Close, bids PAUSED (EC1).
refused:  another owner: drop everything, announce nothing.
```

**Why one winner.** Each commit names the version it follows, so a show's history is one chain whoever writes it. A takeover is a commit too, so the old owner's next is refused. No clock or lease decides.

```mermaid
sequenceDiagram
    participant P as Phone
    participant G as Gateway
    participant O as Owner
    participant S as Store
    P->>G: bid with bid_id
    G->>O: bid
    O->>O: stamp, judge in order
    O->>S: commit if version is v, with every change judged meanwhile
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
    else another server took over
        S-->>O: refused, version moved
        Note over O: announce nothing, the auction reopened elsewhere
    end
```

**Takeover.** Six auction servers, two a zone, commit a beat every second:

```text
claim:  another's beat unmoved for 3 s while mine land: per show, commit
        owner = me, Stopped since its last sign of life.
load:   the auction's bid IDs and answers, up to 150,000.
go on:  video up: commit Resumed, max(10 s, time left).
        Stopped 60 s: commit Cancelled (EC1).
```

Noticing takes 4 s, loading 2 (assumed): inside NFR4's 10, or 30 with the store's 7.

A drop reported by the provider or the seller's app stops the clock until both clear it (EC1, LLD1).

**Pros:** one guard covers order, close and failover. **Cons:** takeover is ours to build.

### Fan-out

Owners send each state (Appendix), never the leader's limit (FR4), to all gateways, at most every 200 ms. Each gateway keeps every show's highest version, 1 MB. A connection's one waiting slot takes the newest, so slow phones delay nobody.

**Price.** 200 ms waiting, 25 writing to 12,500 phones and 200 on the network (assumed) make 425 ms (NFR2). However many bid, a viewer costs 5 updates a second (NFR1).

**Countdown.** States carry the time left, so a phone errs only by the message's delay.

**Coming back.** Phones hear something every second. After 2 s of silence they reconnect within a random second to any gateway, which answers from memory: 4.5 s with one failed try (NFR5). A lost zone's million fit in 30 s (Appendix).

```mermaid
sequenceDiagram
    participant P as Phone
    participant G as Another gateway
    participant N as New owner
    participant S as Store
    Note over P,S: the phone's gateway and the show's owner are both lost
    P->>P: 2 s of silence, random wait up to 1 s
    P->>G: connect, token
    G-->>P: last state, paused
    N->>S: beat unmoved for 3 s, commit owner and Stopped
    S-->>N: committed
    N->>S: load bid IDs and answers
    N->>S: commit Resumed, at least 10 s left
    S-->>N: committed
    N->>G: state, running
    G-->>P: price, leader, time left
    P->>G: resend the unanswered bid, same bid_id
    G->>N: bid
    N-->>G: first answer if recorded, else judged as new
    G-->>P: answer
```

**Pros:** reconnects read no database. **Cons:** quiet shows cost a refresh a second.

### Charging

Workers charge under the key `sale/attempt` (LLD2), repeat it until answered, and try anew only after a decline, so nobody pays twice (FR5). A decline starts 10 minutes and bars the buyer; owners reread the barred list every second. While the provider is silent, `due_at` moves by the time lost. At 24 hours the sale is `VOID`: resends stop, since keys may be forgotten, and a charge found later is reversed (EC4).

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
    else declined
        P-->>W: declined
        W->>S: DECLINED, barred, due in 10 minutes
        B->>S: new card, via a gateway
        W->>P: charge, key sale/2
        Note over W,S: no new card by then, VOID
    else no answer
        W->>P: same key again, with backoff
        Note over W,S: 24 hours after the close, VOID
        W->>P: look up the charge
        W->>P: reverse it if it succeeded
    end
```

## Alternatives Considered

### Auction Owner

**Chosen:** One owner per show, committing batches guarded by a version.

- **The improved database row.** Pro: no takeover; better below about 200 changing bids a second on one item. Con: each holds the row for a 5 ms commit, so NFR1's 500 queue without end.
- **Kafka, a replicated log.** Pro: ordered batches, and a restarted producer fences the old one. Con: takeovers replay up to 150,000 changes, and sales need a table: two writes a crash can split.

### Fan-out

**Chosen:** Owners push the latest state to every gateway.

- **A publish-subscribe broker.** Pro: owners send once. Con: joiners need another source, and its failure silences every show.
- **Polling a cache.** Pro: no connections to lose. Con: a poll every 300 ms (NFR2) makes 10 million requests a second, against 5.5 million pushes.

### Store

**Chosen:** CockroachDB across three zones.

- **PostgreSQL with a synchronous standby.** Pro: simpler, and one primary carries the load. Con: losing it stops every auction, and Patroni, its failover manager, waits 20 s or more, past NFR4's 10.

## Failure Modes and Observability

Four modes matter:

- **An auction server dies or is cut off.** Its 833 shows stop for about 6 s.
- **A gateway dies.** 50,000 phones reconnect; auctions go on.
- **The store is slow or down.** Clocks stop; past 60 s, auctions are cancelled on return.
- **A video drop goes unreported.** Bidding goes on blind: a gap.

Metrics that track:

- Answer time by show size, commit time, `BUSY` answers.
- Ownerless shows, state age at gateways, oldest unpaid sale.

## Open Questions

1. **How many bids change the auction, and how long is a commit?** Current design: assumed 1 in 10, and 5 ms. If far fewer, or faster, the database row wins.
2. **How soon is a video drop reported?** Current design: assumed 5 s. If slower, bidding is blind longer.
3. **Does the provider keep keys 24 hours and find charges by sale?** Current design: assumed. If not, reversals wait for statements.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Auction loop | Judge, batch, close (FR1, FR2, FR3, NFR3, EC2, EC3, EC5). | Task 3 |
| 2 | Takeover | Beats, claims, stops (NFR4, EC1). | Task 1, **video provider** (external, drop reports) |
| 3 | Store | Schema, node-loss drill (NFR4). | none |
| 4 | Gateways | Fan-out, reconnect drill (FR4, NFR1, NFR2, NFR5). | Task 1 |
| 5 | Charging | Workers, barring, reversal, sales list (FR5, EC4). | Task 3, **payment provider** (external, keys) |

## Appendix

**Judging a bid.** `limit` is what the leader leads with: a bid's amount, or a maximum.

```text
seen bid_id:      its first answer, from history once the auction has ended.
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
    last_result: Option<AuctionResult>,
}
```

**Gateway state.** 5,000 shows × 200 bytes (assumed) = 1 MB.

**History.** 1,500 changes/s × 200 bytes (assumed) × 31.5 million s = 9.5 TB a year at constant peak, so no archive.

**Messages.** 500,000 phones × 5 updates/s + 1,000 changes/s × 500 phones + 2.5 million refreshes/s = 5.5 million/s, 137,500 for each of 40 gateways.

**Measured on 4 cores, 12/30/26.** A 200-byte TLS message costs 7.9 µs of CPU, a handshake 344 µs, over 9,000 local connections. So 12,500 messages take four cores 25 ms, and a lost zone's 1 million / 40 = 25,000 handshakes take two cores 4.3 s.

**Simulated bid answers,** 5,000 bids/s, 1 in 10 changing, 1 commit in 100 taking 50 ms:

| Usual commit | p99 answer |
| --- | --- |
| 5 ms | 51 ms |
| 20 ms | 60 ms |
| 50 ms | 115 ms |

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
| 425 ms from commit to phone | 200 (longest wait for the next send) + 25 + 200 (network, none yet, measure at phones in Task 4) | assumed |
| 4.5 s to reconnect after a gateway is lost | at most 2 s of silence, since something arrives each second, + up to 1 s of random wait + 1 s for a try at the dead address (1 in 60, so over 1% and counted) + 0.5 s to connect (assumed) | assumed |
| 1 million viewers back within 30 s | 1,000,000 / 40 = 25,000 a gateway × 344 µs = 8.6 core-seconds = 4.3 s on two cores, after at most 3 s of silence and waiting; a third of first tries hit a dead address and wait 1 s | assumed |
| Bid answers: p99 51, 60 and 115 ms at 5, 20 and 50 ms a commit | Python simulation, 300 s of Poisson arrivals at 5,000/s, 1 in 10 changing, one commit in flight, 1 commit in 100 taking 50 ms, 12/30/26; judging time and hops between servers left out | inferred |
| Two versions of an auction can't both close, no bid counts twice, and nothing uncommitted is announced, for any delay, repeat or lost reply | Python model, 20,000 random runs with three servers claiming a show at random, 79,724 takeovers, 12/30/26: no violation with the version guard; 19,006 runs with a violation without it | observed (the model) |
| The price rises on every rival bid taken, the highest limit leads, the earliest of equal limits leads, and replaying only the recorded changes gives the same state | Python check of the Appendix's rule, 200,000 random auctions, 1,300,303 bids, no violation, 12/30/26. It also gives the worked examples of `design-doc/whatnot/scoping-interview.md` 1.10 and C15 | observed |
| A too-low bid can be refused before the current commit ends | the committed price never falls while an auction runs (row above), so a bid under it stays under it | inferred |
| CockroachDB commits a write once a majority of a range's replicas have it, and a dead node's leases move within a few seconds | https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v26.3/architecture/replication-layer.md, read 12/30/26 | observed |
| The move takes 2.04 to 6.70 s | `pkg/base/config.go`, leader lease table, https://raw.githubusercontent.com/cockroachdb/cockroach/release-26.2/pkg/base/config.go, read 12/30/26; the code's own worst case, with round trips of up to 400 ms | observed |
| A transaction over several ranges commits in one round of consensus | https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v26.3/architecture/transaction-layer.md, Parallel Commits, read 12/30/26 | observed |
| A commit whose reply is lost is ambiguous, and is safe to repeat if it checks the expected state first | https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v26.3/common-errors.md, read 12/30/26 | observed |
| A lost auction server's shows are back within about 6 s, a lost zone's within 13 | beat every 1 s + unmoved for 3 s = 4 s; loading 30 MB in 2 s (none yet, Task 2 measures); a zone adds the store's 6.7 s | assumed |
| 833 shows a server | 5,000 / 6 | inferred |
| A decline bars the buyer within a second everywhere | servers reread the list with each beat, and one whose beats don't land for 2 s stops its auctions | inferred |
| Providers may forget a key after 24 hours, and then run a repeated charge again | Stripe, Idempotent requests, https://docs.stripe.com/api/idempotent_requests, search excerpt 12/30/26 | assumed |
| No resend is ever older than the key: the first charge is sent after the close, and resends stop 24 hours after the close | EC4 and the row above | inferred |
| A video provider's events can be lost, so the seller's app reports too | Amazon IVS sends change events on a best-effort basis, https://docs.aws.amazon.com/ivs/latest/LowLatencyUserGuide/eventbridge.html, search excerpt 12/30/26; no delay is documented there | assumed |
| Kafka fences a restarted producer that has a transaction ID | https://raw.githubusercontent.com/apache/kafka/trunk/docs/design/design.md, read 12/30/26, says a restarted application's ID aborts the previous one's transactions; the fencing of a live rival is from memory | assumed |
| Patroni waits at least 20 s | `ttl`, "minimum possible value: 20", https://raw.githubusercontent.com/patroni/patroni/master/docs/dynamic_configuration.rst, read 12/30/26 | observed |
| Publish-subscribe messages missed are gone | https://raw.githubusercontent.com/phoenixframework/phoenix/main/guides/real_time/channels.md and https://raw.githubusercontent.com/redis/docs/main/content/develop/pubsub/_index.md, read 12/30/26 | observed |
| 10 million polls a second | 3,000,000 / 0.3 s; 300 ms leaves 200 for the network inside NFR2's 500 | inferred |

## Revision log

- R0: first draft.

## Objection responses
