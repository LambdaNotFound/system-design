# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Checkout queries and orders from Distribution Centers (DCs), DCs restock, fulfillment reads orders. Nothing runs today.

## Problem Statement

Orders span DCs all or nothing, never overselling (FR2, NFR1); queries read data that proves its age (EC3). The forcing question is how to keep counts that orders change atomically beside copies that know their age.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A customer can query a location, given as latitude and longitude, for up to 100 item IDs and get each item's available units summed over every DC that covers it: one with a radius above 0 whose straight-line distance to the location is at most that radius. |
| FR2 | A customer can place one order of up to 50 distinct items, up to 10 units of each, for delivery to a location: the order is filled in full, with each item's units drawn from one or more DCs that cover that location, or it fails, names the items that were short, and takes no units. |
| FR3 | A DC can restock an item, and the added units become available to orders at once and to queries within NFR2's 30 seconds. |
| FR4 | A DC can register with fixed coordinates and a radius of up to 50 miles and change its radius later, where a radius of 0 stops it delivering. |
| FR5 | Fulfillment can read an order by its ID: its delivery location, its items, and how many of each item's units come from each DC. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **No overselling.** Orders together never take more units of an item from a DC than that DC holds, however many run at once, and an order whose units the system can't confirm is refused rather than risked, a third outcome beside FR2's two: it takes no units and gets an error distinct from a shortage. |
| NFR2 | **Query latency and freshness.** An availability query returns within 100 ms at p99, measured at the server, and reflects every order and restock committed more than 30 seconds before it. |
| NFR3 | **Order latency.** Placing an order completes within 1 second at p99, measured at the server. |
| NFR4 | **Scale.** The system serves 10,000 DCs, 100,000 items that any DC may stock, 10 million orders a day with a peak of about 350 a second (3 times the average), and about 35,000 availability queries a second at peak, from 100 queries per order (assumed). |
| NFR5 | **Durability.** An order, restock or DC change that returned success, and the units it took or added, survive the loss of any one machine or zone; losing a whole region is disaster recovery, which is out of scope. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A customer retries an order, or a DC a restock, after a timeout: it takes effect once. |
| EC2 | A DC registers or changes its radius: within 30 seconds, queries and orders use the new radius, and until then they may still use the old one (none for a new DC), as an exception to FR1 to FR4. |
| EC3 | The data behind availability queries stops refreshing: once it is more than 30 seconds old, queries fail rather than answer from it, as an exception to FR1. |

### Out of Scope

- Payments, search, geocoding, routing, delivery and the catalog: callers bring item IDs and coordinates.
- Cancellations, returns and stock-check adjustments: only orders and restocks change cells.
- Pushing orders to fulfillment, which reads them (FR5).
- Authentication, security and disaster recovery (NFR5).

## Estimates

- **Query reads.** 35,000 queries/s × 100 items × 25 covering DCs on average (assumed) = 87,500,000 cell reads/s, 9 cores at 100 ns each (assumed), or 35 at the maximum 100 everywhere (assumed). So queries read in-memory copies, one 48-core node carrying either.
- **Copy size.** 100,000 items × 16,384 DC slots × 4 bytes = 6.6 GB. So each node holds it all.
- **Query fleet.** A boot reads 10^9 rows (NFR4) × 50 B (assumed) = 50 GB, 33 minutes paced at 25 MB/s (Store), buffering 350 × 50 = 17,500 rows/s (FR2), 1.75 GB. So three nodes, one per zone, roll one at a time.
- **Hot cell.** A hold is 2 round trips × 0.5 ms + 2 consensus rounds × 2 ms = 5 ms, plus 0.5 ms and the queue per later DC. One worst-case order holds 17 ms over 25 DCs, 29.5 ms behind a 60% busy cell (M/D/1), 54.5 ms over 100. A tenth of peak orders, 35/s (assumed), saturates a 28 ms mean hold; stripe at 23 ms, 80% busy, where orders average 37 DCs before queues.
- **Store.** Peak orders cost 23 cores at 100 DCs, a boot 5, and 30 days of orders 210 GB (assumed, Appendix). So three 16-core nodes; two carry peak and a boot.

## Proposed Solution

### Overview

This RFC defines a delivery service on CockroachDB, replicated across three zones: an order takes its cells (one item's count at one DC, LLD1) in one transaction (NFR1) that two zones hold (NFR5). Query nodes answer from in-memory copies whose changefeeds prove their age, failing at 29 s (EC3), everywhere if one range sticks. It assumes clocks within 1 s and bounded hot cells (Open Questions 1 and 3).

Data takes these paths:

```mermaid
flowchart TB
  writers(["Checkout, DCs, fulfillment"]):::external
  searchers(["Search, checkout"]):::external

  subgraph region [Region, zones A B C]
    orders("Order servers ×N<br/>in every zone<br/>DC directory copy")
    subgraph crdb [CockroachDB range]
      lh[("Leaseholder<br/>zone A")]:::leader
      rb[("Replica<br/>zone B")]:::store
      rc[("Replica<br/>zone C")]:::store
    end
    qn("Query nodes ×3<br/>one per zone<br/>in-memory copy, 6.6 GB")
  end

  writers -->|orders, DC changes, restocks, order reads| orders
  orders ==>|READ COMMITTED transactions| lh
  lh -->|Raft log| rb
  lh -->|Raft log| rc
  lh -.->|changefeed on dcs| orders
  lh -.->|changefeed on counts and dcs, resolved every 1 s| qn
  searchers -->|POST /v1/availability| qn

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style crdb fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- **Blue** servers, **green** replicas.
- **One range** stands for every range.

The deep dives are the Order Transaction (NFR1 under concurrency) and the Copy (EC3 over an unordered feed).

### API

A repeated key returns its committed result (EC1), or `422` for another body; a repeat after `SHORT` or `REFUSED` runs again. `503` and `504` carry a jittered `Retry-After`.

- `POST /v1/availability`, `lat`, `lng`, 1 to 100 distinct `item_ids` (FR1): `200` with `as_of` and `units` per item; `400`; `503 STALE` (EC3).
- `POST /v1/orders`, `key`, `lat`, `lng`, 1 to 50 distinct `items` of 1 to 10 `units` (FR2): `201`; `409 SHORT` naming items; `503 REFUSED` (NFR1); `504 IN_DOUBT`.
- `GET /v1/orders/{id}` (FR5): location and lines (item, DC, units); `404`.
- `PUT /v1/dcs/{id}`, `lat`, `lng`, `radius_miles` 0 to 50 (FR4): `200`; `409` on moved coordinates; `422` past 16,384 DCs.
- `POST /v1/dcs/{id}/restocks`, `key`, `item_id`, `units` (FR3): `200`; `404`; `422` past 32 bits.

### Data model and storage

Access patterns: take an order's cells atomically (FR2), find a key (EC1), stream changes provably complete (EC3), read an order (FR5). CockroachDB serves all:

```sql
CREATE TABLE counts (dc_id STRING, item_id STRING,
  units INT CHECK (units BETWEEN 0 AND 4294967295),  -- u32
  PRIMARY KEY (dc_id, item_id));
```

A missing row or unknown item is 0; other tables: Appendix.

### Order Transaction

Order servers hold the DC directory as the Copy does (EC2), on their own feed, booting its 10,000 rows again at 20 s old. An order gets three `READ COMMITTED` attempts within 900 ms (NFR3):

```text
1. key:  BEGIN; INSERT key row. Same key committed first: its order (EC1).
         Same key pending at the deadline: IN_DOUBT.
2. plan: directory 29 s old: ROLLBACK, REFUSED (EC2). SELECT candidate cells;
         fill items nearest first. Short: ROLLBACK, SHORT.
3. take: per DC in dc_id order, one statement: units = units - n
         WHERE units >= n per cell, the last with the order's rows.
         All matched: COMMIT, 201. A miss or 40001: ROLLBACK, 1.
4. stop: third failure or deadline before COMMIT: ROLLBACK, REFUSED (NFR1).
         COMMIT unanswered: IN_DOUBT.
```

**No overselling.** A decrement meeting a concurrent write is retried on the newest committed row, under its lock (NFR1): [optimistic concurrency](../../concepts/optimistic-concurrency-control.md) that replans only when a rival leaves a cell short.

**Ordered DCs.** A range locks its cells at once, when none conflicts, and a DC usually fits one, so this order forms no cycle unless a split cuts one.

```mermaid
sequenceDiagram
    participant C as Checkout
    participant O as Order server
    participant S as Store
    C->>O: POST /v1/orders with key, location, items
    O->>O: validate
    O->>S: begin, insert key row
    O->>O: directory age check, covering DCs nearest first
    O->>S: select candidate cells
    O->>O: plan nearest first
    loop each planned DC, in dc_id order
        O->>S: one statement, guarded decrements
        S-->>O: every planned row matched
    end
    Note over O,S: the last statement also inserts the order
    O->>S: commit
    S->>S: replicate to a majority of zones
    S-->>O: committed
    O-->>C: 201 order
```

**Pros:** all or nothing; commits need a Raft majority (NFR5), so a deposed leaseholder acknowledges nothing (NFR1). **Cons:** earlier DCs stay locked through later queues; a third failure refuses a fillable order, large ones most.

### Copy

Each query node applies its own changefeed. Rows arrive unordered and may repeat; a resolved timestamp R promises no unseen change at or below it:

```text
boot:    read dcs, then counts, paced, as of one time S, into the copy;
         watermark = S; feed from S.
buffer:  keep each change above the watermark; drop the rest, duplicates.
resolve: on R, apply changes up to R in timestamp order; watermark = R.
query:   now - watermark >= 29 s: 503 STALE (EC3). Else covering DCs, sums.
```

With clocks within 1 s, the copy then holds every commit (NFR2) and DC change (EC2) over 30 s old.

```mermaid
sequenceDiagram
    participant S as Store
    participant Q as Query node
    participant C as Search
    S-->>Q: row changes with timestamps
    S-->>Q: resolved R
    Q->>Q: apply changes at or below R, then watermark R
    C->>Q: POST /v1/availability
    Q->>Q: age check, covering DCs, sums
    Q-->>C: units and as_of
```

**Concurrency.** One apply thread stores the watermark last (`Release`); queries load it first (`Acquire`).

**Pros:** no network call per query; the store proves age. **Cons:** per node, 6.6 GB, a 33-minute boot and a feed.

### Coverage and other writes

A radius above 0 covers a location whose squared chord to the DC is within the radius's, an exact great-circle test (FR1, FR4). `PUT /v1/dcs` upserts, a new DC taking the next free slot (FR4, EC2); a restock adds its key and units in one transaction (FR3, EC1).

## Alternatives Considered

### Store

**Chosen:** CockroachDB across three zones.

- **PostgreSQL with quorum standbys (delivery-service v3).** Pro: a 2.5 ms standby flush per lock, with v3's fence and feed-age proof. Con: a failover stack and two relays to run, and failovers refusing orders 25 s or more, against seconds.

### Order Transaction

**Chosen:** One guarded statement per DC, in order.

- **One statement for every cell.** Pro: no round trip per later DC. Con: parallel range locks let shared cells deadlock, each found after 100 ms: a quarter deadlocking holds a hot cell 30 ms before queues, against at most 17 ms at 25 DCs.

### Query path

**Chosen:** An in-memory copy per query node.

- **Follower reads.** Pro: nothing to build, staleness bounded. Con: 87,500,000 cell reads/s land on the store orders need (NFR3).

## Failure Modes and Observability

Four failure modes matter:

- **A zone is lost.** Leases move to the surviving majority within seconds (NFR5); in-flight orders end `REFUSED` or `IN_DOUBT` (EC1).
- **The store is slow, or a cell hot.** Orders are `REFUSED` at the deadline (NFR1); copies go `STALE` at 29 s (EC3).
- **A feed stops, or one range sticks.** A stopped feed's node drains at 29 s, resuming from its watermark. A stuck range holds back every feed's R, so queries everywhere fail `STALE`. Accepted: EC3 requires failing, and orders read no copied counts.
- **A clock drifts.** Past 1 s, NFR2 breaks silently; nodes fail readiness at 500 ms off.

Metrics that track:

- p99 latency and errors per call; orders by outcome and size; 40001 restarts per DC.
- Copy and directory age, lagging ranges, lock waits and clock offset.

## Open Questions

1. **Do hot cells stay under 23 ms mean holds and 6% deadlocks?** Current design: assumed; Task 1 measures. Past 23 ms, stripes; past 6%, a split DC takes one statement per cell.
2. **How long are orders and keys kept?** Current design: assumed 30 days and 24 hours. Older orders read `404`; a retry past its key orders twice.
3. **Are clocks within 1 s of the store's?** Current design: assumed (NTP). If not, the threshold drops by the skew.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order Transaction | Plan, take, refusal; hot-cell benchmark (FR2, NFR1, NFR3, EC1). | Task 6 |
| 2 | Copy | Feed apply, age rule (NFR2, EC2, EC3). | Task 6 |
| 3 | Queries | Coverage, sums (FR1, NFR4). | Task 2 |
| 4 | DC and restock calls | Slots, keyed restocks (FR3, FR4, EC1). | Task 6 |
| 5 | Order reads | Reads, expiry, metrics (FR5). | Task 1 |
| 6 | Store | Three-zone cluster, zone-loss drill (NFR5). | **CockroachDB** (external, three zones) |

## Appendix

**Order, key and DC tables.** Row TTL expires keys, then orders, then their lines.

```sql
CREATE TABLE dcs (dc_id STRING PRIMARY KEY, lat FLOAT, lng FLOAT,
  radius_miles FLOAT CHECK (radius_miles BETWEEN 0 AND 50),
  slot INT UNIQUE CHECK (slot < 16384));             -- copy column
CREATE TABLE order_keys (key STRING PRIMARY KEY, body_hash BYTES, order_id UUID);
CREATE TABLE restock_keys (key STRING PRIMARY KEY, body_hash BYTES);
CREATE TABLE orders (order_id UUID PRIMARY KEY, lat FLOAT, lng FLOAT);
CREATE TABLE order_lines (order_id UUID, item_id STRING, dc_id STRING, units INT,
  PRIMARY KEY (order_id, item_id, dc_id));
```

**Store load,** at peak.

- Plans: 350 orders/s × 50 items × 100 DCs = 1,750,000 cells/s; at 10 µs (assumed), 17.5 cores.
- Writes: 350 × 102 rows × 3 replicas = 107,100/s; at 50 µs (assumed), 5.4 cores.
- Boot: 500,000 rows/s × 10 µs = 5 cores.
- Orders: 10 million/day × 7 rows × 100 B (assumed) × 30 days = 210 GB.

**The copy.**

```rust
pub struct Copy {
    dcs: ArcSwap<Vec<DcEntry>>,                       // replaced whole on a DC change
    cells: DashMap<ItemId, Box<[AtomicU32; 16_384]>>, // by DC slot; never removed
    watermark_us: AtomicI64,                          // store time
}
impl Copy {
    fn apply(&self, changes: &[RowChange], resolved_us: i64);
    fn query(&self, at: LatLng, items: &[ItemId], now_us: i64) -> Result<Vec<u64>, Stale>;
}
```

**Minor rivals.**

- **Lock every candidate cell first.** Pro: one plan, no refusals. Con: locking an item at 25 DCs serializes it across a metro.
- **One statement per cell, in key order.** Pro: no deadlocks, even in a split DC. Con: 0.5 ms per later cell, so a 50-cell order holds its first lock 30 ms, against 17 ms for 25 DCs.
- **`SERIALIZABLE` with whole-transaction retries.** Pro: no hand-written guard. Con: a concurrent write to a planned cell aborts the attempt even with stock left.

## References

- [CockroachDB: Changefeed Messages](https://docs.cockroachlabs.com/docs/stable/changefeed-messages), the resolved timestamp promise, duplicates and the checkpoint interval.
- [CockroachDB: CREATE CHANGEFEED](https://docs.cockroachlabs.com/docs/stable/create-changefeed), sinkless feeds, `resolved`, and `cursor`, which skips the initial scan.
- [CockroachDB: Read Committed Transactions](https://docs.cockroachlabs.com/docs/stable/read-committed), statement retries on write conflicts and the 40001 on a deadlock.
- [CockroachDB: SAVEPOINT](https://docs.cockroachlabs.com/docs/stable/savepoint), row locks kept on a savepoint rollback, why a failed attempt restarts.
- [CockroachDB: Common Table Expressions](https://docs.cockroachlabs.com/docs/stable/common-table-expressions), data-modifying statements in one take statement.
- [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), lock waits, one-round parallel commits and waiting on `STAGING` records.
- [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), majority commits, leader leases and failover within seconds.
- [delivery-service v3](https://github.com/LambdaNotFound/system-design/blob/bb3b0a7550594f4ca8bfec65302e61a41853428a/design-doc/delivery-service/design.md), the archived PostgreSQL design, for the rival's costs.
- [CockroachDB: Configure Replication Zones](https://docs.cockroachlabs.com/docs/stable/configure-replication-zones), three replicas spread across localities.
- [CockroachDB: Common Errors](https://docs.cockroachlabs.com/docs/stable/common-errors), the ambiguous commit result.
- [Optimistic concurrency control](../../concepts/optimistic-concurrency-control.md), the concept note on guarded decrements.
- [CockroachDB: `lock_table_waiter.go`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/kvserver/concurrency/lock_table_waiter.go), the 100 ms wait before a deadlock push.
- [CockroachDB: `concurrency_control.go`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/kvserver/concurrency/concurrency_control.go), a request waiting with latches dropped and locking at evaluation.
- [CockroachDB: AS OF SYSTEM TIME](https://docs.cockroachlabs.com/docs/stable/as-of-system-time), the boot's reads as of one time S.
- [CockroachDB: `frontier.go`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/util/span/frontier.go), the resolved timestamp as the slowest range's.
- [CockroachDB: Row-Level TTL](https://docs.cockroachlabs.com/docs/stable/row-level-ttl), expiry of orders and keys.
- [CockroachDB: Load-Based Splitting](https://docs.cockroachlabs.com/docs/stable/load-based-splitting), split keys chosen by load, which can cut a hot DC.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Queries outnumber orders 100 to 1 | NFR4 (100 queries per order, assumed) | assumed |
| 87,500,000 cell reads/s at peak on average density | NFR4: 35,000 queries/s × 100 items (FR1) × 25 covering DCs; 25 DCs a location on average is v2 NFR7, moved to Estimates by scoping 2.4 | assumed |
| A location has about 25 covering DCs on average and at most 100 | `design-doc/delivery-service/scoping-interview.md`, 2.4 ("about 25 DCs a location, at most 100; v2 NFR7"); v2 called 100 a sizing bound that registration never enforces (`delivery-service-v2:design-doc/delivery-service/requirement.md:54`), so a location past 100 still gets correct answers, more slowly | assumed |
| 6.6 GB per copy | NFR4: 100,000 items × 16,384 slots × 4 B = 6,553,600,000 B | inferred |
| A cell's lock, as a waiter sees it, lasts 5 ms, plus 0.5 ms and the queue at each later DC | the last take statement's end (1 round trip, since its writes are pipelined) + COMMIT (1 round trip + 1 consensus round) + the record's move from `STAGING` to `COMMITTED`, which a waiter on a heartbeating `STAGING` record waits for (1 consensus round): 2 × 0.5 ms + 2 × 2 ms = 5 ms; a cell in the first of d DCs also waits d - 1 later statements of 1 round trip each, and keeps its lock while any of them queues, since a transaction holds its locks to commit; at d = 25 with no queue: 5 + 24 × 0.5 = 17 ms; at d = 100: 5 + 99 × 0.5 = 54.5 ms; an order at one DC waits with latches dropped and no cell locked (the `concurrency_control.go` row), so it adds no queue to anyone's hold; both latencies none yet, measure in Task 1 | assumed |
| A later DC's busy cell adds about 12.5 ms: an order over 25 DCs with a busy cell later holds its first cell 29.5 ms, against 17 ms before queues; a cell's mean hold averages over orders that mostly touch fewer DCs | M/D/1 mean queue wait W = ρ S / (2 (1 - ρ)) (Pollaczek-Khinchine with fixed service; memory, and Poisson arrivals assumed): a later cell at the 35/s demand row with a 17 ms hold has ρ = 35 × 0.017 = 0.595, so W = 0.595 × 17 / (2 × 0.405) = 12.5 ms; 17 + 12.5 = 29.5 ms; 1 / 29.5 ms = 33.9/s, under 35/s. It is one bad order (all 25 average covering DCs, the hot cell first, a second hot cell later), not a mean, and an order over more DCs holds longer still; none yet, measure holds per cell in Task 1. The term is common to the one-statement rival, which holds the ranges it has locked while it waits at others | assumed |
| A hot cell saturates at a 28 ms mean hold, so Open Question 1 stripes when a cell's mean hold, not one order's, passes 23 ms, 80% busy, where queue waits still fit the deadline | 1 / 35 s = 28.6 ms, from the hot-cell demand row; with the M/D/1 wait above, a 28 ms hold is 35 × 0.028 = 98% busy and waits 0.98 × 28 / (2 × 0.02) = 686 ms on average, most of the 900 ms deadline (NFR3), while 80% busy (a chosen threshold) is 0.8 / 35 s = 22.9 ms, about 23 ms, and waits 0.8 × 22.9 / (2 × 0.2) = 46 ms; 1 / 5 ms = 200/s at one DC | assumed |
| Hot-cell demand is about 35 orders/s | NFR4 350 orders/s × a tenth sharing one nearest DC and wanting one item (assumed) = 35/s; none yet, measure from order logs per (DC, item) | assumed |
| An order takes from at most the covering DCs, 100 at most and about 25 on average | the plan draws each item from covering DCs only (FR2), counts from the covering row; nearest-first filling makes most orders touch fewer; none yet, measure from order logs | assumed |
| A hot cell's mean hold reaches the 23 ms trigger when its orders average 37 DCs, before queues | 5 + 0.5 × (d - 1) = 23 gives d = 37; at the 25 average it can't happen without queues, in a dense area (up to 100 covering DCs) it can, only if the mean order there draws on 37; none yet, measure DCs per order in Task 1. Queues lower it: if every order also waited 12.5 ms at a busy later cell (the queue row), 5 + 0.5 × (d - 1) + 12.5 = 23 gives d = 12, so the trigger tests the measured mean hold, queues included, not a DC count | assumed |
| One statement per cell makes the first lock's hold grow with cells, not DCs | a 50-cell order (FR2) issues 50 more statements after its first lock: 50 × 0.5 ms = 25 ms + 5 ms = 30 ms, against 17 ms for one statement per DC at 25 DCs | assumed |
| One statement for every cell acquires its cells' locks in parallel across ranges, not in key order, so two such orders can deadlock | none yet; memory of DistSender splitting a batch by range and sending the parts in parallel; the Transaction Layer page says only that requests pass to `DistSender`. The chosen per-DC order needs no such assumption across DCs: each DC's statement returns before the next is sent | assumed |
| A waiter blocked on a lock pushes its holder, starting deadlock detection, only after a 100 ms delay, unless a priority or wait policy lets it push at once | `kv.lock_table.deadlock_detection_push_delay`, default `100*time.Millisecond`, "the delay before pushing in order to detect dependency cycles between transactions": CockroachDB `lock_table_waiter.go`, https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/kvserver/concurrency/lock_table_waiter.go, read 12/16/26 | observed |
| A request on one range waits for every conflicting lock with its latches dropped, then evaluates and writes its own locks during evaluation, so it holds none of that request's locks while it waits, and locks the range's cells together | CockroachDB `concurrency_control.go`, https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/kvserver/concurrency/concurrency_control.go, read 12/16/26 ("the request enters the corresponding lockWaitQueue and its latches are dropped"; "observes no conflicting locks ... can proceed to evaluate"; "During evaluation, the request may insert ... locks") | observed; "holds none while waiting" inferred |
| Statements per DC in `dc_id` order form no wait cycle when each DC's cells share a range | inferred: a transaction waits only inside its current DC's statement, holding locks in earlier DCs only, and a range locks its cells together (row above), so every wait edge points from a DC to a later one or to the same DC's holder, which waits only on later DCs; key rows join no cycle (a same-key attempt waits holding nothing), nor do restocks (key row, then one cell; orders never touch restock keys) | inferred |
| A DC usually fits one range; a split can still cut one, a hot one by load | 100,000 items × 50 B (assumed, Query fleet) = 5 MB a DC, against ranges merged below 128 MiB and split at 512 MiB (CockroachDB: Configure Replication Zones, read 12/16/26): at most 50 GB / 128 MiB = 373 size boundaries, so at most 373 of 10,000 DCs straddle one; load-based splitting picks keys from per-key load, not table prefixes (CockroachDB: Load-Based Splitting, https://docs.cockroachlabs.com/docs/stable/load-based-splitting, read 12/16/26) | assumed (50 B); boundary count inferred |
| One statement for every cell holds a hot cell 30 ms if a quarter of its orders deadlock, against 17 ms for the chosen take at 25 DCs, both before queues | 5 ms + 0.25 × 100 ms (the push delay above) = 30 ms; chosen 5 + 24 × 0.5 = 17 ms (the hold row), reaching 30 ms only when a cell's orders average 51 DCs (5 + 50 × 0.5); the queue term is left out of both, since both pay it (the queue row); the deadlock rate is none yet | assumed |
| Open Question 1 switches a DC to one statement per cell past 6% of its orders deadlocking | each deadlock holds the waiting orders' cells 100 ms (the push delay above), so a fraction p of a cell's orders deadlocking adds p × 100 ms to its mean hold; the 23 ms trigger less the 17 ms hold over 25 DCs leaves 6 ms, and 6 ms / 100 ms = 6%; a cell whose orders average more DCs has less room, and the 23 ms trigger, which measures the hold itself, fires for it first; the DC's 40001 rate stands in for its hot cell's; none yet, measure 40001 restarts per DC in Task 1 | assumed |
| One statement per cell inside a split DC leaves no wait cycle | inferred: cells then lock one at a time in `item_id` order within `dc_id` order, which is the `counts` primary key order, so every wait edge points to a later key; the per-cell rival in the Appendix prices it at 0.5 ms per later cell | inferred |
| Restarts gain no priority, and a large order is refused most often | each attempt is a new transaction (step 1 BEGIN), and a transaction's priority is `NORMAL` by default (CockroachDB: Transactions, https://docs.cockroachlabs.com/docs/stable/transactions, read 12/16/26); a miss needs only one of an order's cells to go short between plan and take, so an order with more cells misses more often; priority would not prevent a miss, which is stock genuinely taken, only which side a split DC's deadlock aborts | observed (`NORMAL` default); rest inferred |
| One statement can decrement the planned cells, return the matched rows and insert the order | CockroachDB: UPDATE, https://docs.cockroachlabs.com/docs/stable/update, read 12/16/26 (`FROM table_ref`, `RETURNING`); CockroachDB: Common Table Expressions, https://docs.cockroachlabs.com/docs/stable/common-table-expressions, read 12/16/26 (data-modifying statements allowed in a top-level `WITH`). A `VALUES` list as the per-cell `n` source is not shown on either page | observed; `VALUES` assumed |
| A deadlock between transactions aborts one at random with a 40001 error returned to the client; READ COMMITTED returns 40001 only in such limited cases | CockroachDB: Read Committed Transactions, read 12/16/26; CockroachDB: Transaction Layer, read 12/16/26 | observed |
| CockroachDB keeps row locks on `ROLLBACK TO SAVEPOINT`, unlike PostgreSQL | CockroachDB: SAVEPOINT, https://docs.cockroachlabs.com/docs/stable/savepoint, read 12/16/26 | observed |
| A failed attempt that rolls back the whole transaction releases its locks, so the next attempt holds none of the first plan's cells | inferred from the row above: only a savepoint rollback is documented as keeping locks; `ROLLBACK` ends the transaction | inferred |
| A query costs about 250 µs of a core at 25 DCs and 1 ms at 100: 9 cores at peak, 35 if every query hits a dense area; one 48-core node carries either, at 73% busy | NFR4 35,000 queries/s × 100 items (FR1) × 25 DCs × 100 ns per cache-missing cell read (assumed) = 8.75 core-seconds per second; × 100 DCs = 35; 35 / 48 = 73%; none yet, measure in Task 3 | assumed |
| A boot reads up to 50 GB, about 33 minutes at its 25 MB/s pace | NFR4 10,000 DCs × 100,000 items = 10^9 rows × 50 B (assumed) = 50 GB; 50 GB / 25 MB/s = 2,000 s. The pace is chosen, not measured: the query node limits its own read, to 500,000 rows/s, so that a boot fits the store's spare cores after a zone's loss (the Store rows); unpaced at 100 MB/s it would take 500 s and 20 cores | assumed |
| A paced boot costs the store 5 cores, and peak orders plus a boot fit two nodes | 25 MB/s / 50 B = 500,000 rows/s × 10 µs, the plans' assumed cost a cell (a sequential scan may cost less) = 5 cores; 22.9 + 5 = 27.9 of 32 cores, 87%, with every order at 50 items and 100 DCs; at 25 DCs orders cost 4.4 + 5.4 = 9.8, so 14.8, 46%. With all three zones up, three boots at once take 22.9 + 15 = 37.9 of 48, 79%. Two boots after a zone's loss take 32.9 of 32 in the 100-DC case, with no query node left serving: a third fault on top of the zone, not sized for. None yet, measure rows/s per core in Task 2 | assumed |
| Each node's feed carries at most 17,500 rows/s | NFR4 350 orders/s × FR2's 50 items, one DC each = 17,500 changed `counts` rows/s, plus restocks (no rate in the brief) | inferred |
| The changes a boot buffers are at most about 1.75 GB, on top of the 6.6 GB copy | 17,500 rows/s (row above) × 2,000 s × 50 B (assumed) = 1.75 GB; restocks have no rate in the brief and add to it; none yet, measure in Task 2 | assumed |
| A changefeed with an initial scan emits no resolved timestamp until its scan ends, so a node that buffers until R would hold every scanned row | CockroachDB `changefeed_processors.go`, https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/ccl/changefeedccl/changefeed_processors.go#L2294-L2297, read 12/25/26 (`maybeEmitResolved` returns when the new resolved timestamp is empty; an empty frontier is the initial scan) | observed; the 50 GB buffer inferred |
| A feed opened with `cursor` = S does no initial scan and emits every change after S, so a read as of S plus that feed misses nothing | CockroachDB: CREATE CHANGEFEED, `cursor` row, and AS OF SYSTEM TIME, docs source at https://raw.githubusercontent.com/cockroachdb/docs/main/src/current/v26.1/create-changefeed.md and `as-of-system-time.md`, read 12/25/26; S must be inside the table's garbage-collection window, whose documented example is 14,400 s (`configure-replication-zones.md`, same source), against a 2,000 s boot | observed; "misses nothing" inferred |
| Boot order `dcs` then `counts` gives every count row a slot | inferred: both are read as of one S, and a restock to an unregistered DC is `404`, so a `counts` row's DC is in `dcs` at S; a node stays `STALE` through the boot because its watermark, S, is minutes old until the feed catches up | inferred |
| A feed's resolved timestamp is the minimum over every range it watches, so one stuck range holds back all three query nodes | CockroachDB `frontier.go`, https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/util/span/frontier.go#L70-L74, read 12/25/26 ("Frontier returns the minimum timestamp being tracked"); each node's feed watches all of `counts` and `dcs` | observed; the three nodes inferred |
| Failing every query on one stuck range is allowed, and costs no order | EC3 requires failure past 30 s and no row sets a query availability target; orders read `counts` in the store and the directory from a `dcs`-only feed, so only orders on the stuck range fail, as they would without the copy; a feed per DC group would confine it, at that many more feeds a node | inferred |
| `changefeed.lagging_ranges` counts the ranges behind in a feed | CockroachDB: Monitor and Debug Changefeeds, docs source `src/current/v26.1/monitor-and-debug-changefeeds.md`, read 12/25/26 | observed |
| An order server's directory never ages past 20 s while the store answers, and an order past 29 s is `REFUSED` with nothing taken | inferred: the boot rule re-reads `dcs` as of a new S, 10,000 rows (NFR4), and restarts the feed from S, once per server per 20 s; the 29 s check meets EC2's 30 s with 1 s of skew, as the Copy's does; it follows the key step, so a repeat of a committed order still gets that order (EC1) | inferred |
| Peak orders cost the store about 23 cores, 72% of two 16-core nodes | plans: NFR4 350/s × 50 items (FR2) × 100 DCs = 1,750,000 cells/s × 10 µs (assumed) = 17.5 cores, or 437,500 cells/s and 4.4 cores at 25 DCs, where three attempts an order make 13.1; writes: 350 × (50 counts + 50 lines + key + order = 102 rows) × 3 replicas = 107,100/s × 50 µs (assumed) = 5.4 cores; 22.9 / 32 = 72%. Every order retrying in dense areas passes it, and is `REFUSED` at the deadline. A boot is priced in its own row; feeds are left out, 3 × 17,500 rows/s × 10 µs = 0.5 cores; none yet, measure in Task 1 | assumed |
| 30 days of orders take 210 GB on each node, beside 50 GB of counts | NFR4 10 million a day × 7 rows (order, key and 5 lines; 5 items an order is v2 NFR8, assumed) × 100 B (assumed) × 30 days = 210 GB; three replicas on three nodes put one full copy on each | assumed |
| Retention of orders and keys is the design's to choose | `design-doc/delivery-service/scoping-interview.md`, 2.5 ("key and order retention (NFR15, NFR16) ... are the design's to decide"); 30 days and 24 hours are v2 NFR16 and NFR15 | observed |
| The store deletes expired rows itself | CockroachDB: Row-Level TTL, docs source `src/current/v26.1/row-level-ttl.md`, read 12/25/26; expiring lines after their order leaves no readable order with missing lines | observed; the order inferred |
| Dead-node failover completes within a few seconds (failure detection, Raft election, lease acquisition) | CockroachDB: Replication Layer, read 12/16/26 | observed |
| A resolved timestamp promises no previously unseen row at or below it; per-row first emissions are in timestamp order; duplicates may arrive; no order across rows or transactions | CockroachDB: Changefeed Messages, https://docs.cockroachlabs.com/docs/stable/changefeed-messages, read 12/16/26 | observed |
| Resolved messages follow checkpoints, every 30 s by default; faster needs `min_checkpoint_frequency` lowered too | same page, read 12/16/26 | observed |
| A changefeed without a sink streams to the SQL client and supports `resolved`; `initial_scan` and `cursor` exist | CockroachDB: CREATE CHANGEFEED, https://docs.cockroachlabs.com/docs/stable/create-changefeed, read 12/16/26 | observed |
| Under READ COMMITTED a statement hitting a write conflict is retried transparently unless it already streamed partial results; no `RETRY_SERIALIZABLE` errors | CockroachDB: Read Committed Transactions, https://docs.cockroachlabs.com/docs/stable/read-committed, read 12/16/26 | observed |
| The guarded decrement rechecks `units >= n` on the newest committed row | inferred from the transparent statement retry above: the retried statement reads a new snapshot under the row lock | inferred |
| READ COMMITTED is enabled by default by a cluster setting; disabled, it runs as SERIALIZABLE | CockroachDB: Read Committed Transactions, read 12/16/26 | observed |
| A deposed leaseholder acknowledges no commit, since every commit needs a Raft majority | inferred from the Replication Layer rows above | inferred |
| Under SERIALIZABLE a lost-update conflict aborts with `RETRY_WRITE_TOO_OLD` | same page, read 12/16/26 | observed |
| A conflicting transaction waits in the lock table or `TxnWaitQueue`; parallel commits commit in one consensus round; writes are pipelined | CockroachDB: Transaction Layer, https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer, read 12/16/26 | observed |
| Writes commit on a Raft majority; 3 replicas tolerate one failure; only the leaseholder proposes writes, and leader leases need a quorum | CockroachDB: Replication Layer, https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer, read 12/16/26 | observed |
| Default 3 replicas, spread across localities | CockroachDB: Configure Replication Zones, https://docs.cockroachlabs.com/docs/stable/configure-replication-zones, read 12/16/26 | observed |
| An ambiguous result (40003) can come only from the last statement, COMMIT; a connection lost before COMMIT means aborted | CockroachDB: Common Errors, https://docs.cockroachlabs.com/docs/stable/common-errors, read 12/16/26 | observed |
| A same-key INSERT waits on the first attempt's uncommitted key row until it commits or aborts | inferred from the lock table wait above, applied to the `order_keys` primary key | inferred |
| delivery-service v3 (PostgreSQL with quorum standbys) fixed its fence (required watchdog, session-cutting routing) and its feed's timeline handling, and its review called the commit-ordered heartbeat a sound age proof | `delivery-service-v3:design-doc/delivery-service/review.md`, Review 1 ("Strong:") and Review 1 check 1, V1-1 and V1-2 resolved, verdict approve-with-risks | observed |
| v3's lock waits on one standby flush, 2.5 ms; each v3 failover refuses orders for at least 25 s (20 s key expiry + 5 s loop, plus promotion) and fails every query for about 9 s more, plus promotion and re-decoding; v3 runs Patroni, etcd, HAProxy, watchdogs and two relays | `delivery-service-v3:design-doc/delivery-service/design.md`, Estimates (Hot cell), Failure Modes, Appendix ("Query outage per failover", cluster settings) | observed |
| Copies are complete at R, so commits older than 30 s are visible while age < 29 s and skew < 1 s | inferred: a commit at store time t < now - 30 s; R > now_local - 29 s ≥ now_store - 30 s | inferred |
| Chord length grows with arc length, so the chord test equals the great-circle test | chord = 2R sin(θ/2), increasing on 0 ≤ θ ≤ π | inferred |
| 3,958.8 miles as the Earth's mean radius | none yet; memory (IUGG mean radius 6,371.0 km) | assumed |
| Optimistic concurrency on the business rule avoids false conflicts | `concepts/optimistic-concurrency-control.md`, How it works | observed |
| No open questions carried from scoping | `design-doc/delivery-service/scoping.md`, Open questions table is empty | observed |

## Revision log

- R0: first draft, an interview-sized redesign on the unchanged 12/07/26 brief: CockroachDB across three zones; deep dives on the Order Transaction and the Copy; 1,499 of 1,500 words.
- R1: R1-1 to R1-5 accepted. The take is one guarded statement per attempt, and a miss or a deadlock's 40001 restarts the transaction instead of rolling back to a savepoint; the hold is 5 ms (200 orders/s) against a 35/s hot-cell demand; a Query fleet estimate (cores, feed rows, boot scan); the PostgreSQL rival steel-manned as v3 fixed; the API says which repeats replay. Paid for by moving the `dcs` table and the sharded-PostgreSQL rival to the Appendix, merging Coverage with Other writes, folding the hot-cell failure mode into the slow store, and trimming throughout. 1,500 of 1,500 words; Appendix 258 of 300. changes confirmed: R1-1, R1-2
- editorial: adopted with corrections: R2-1 answered (Appendix, Minor rivals: the per-cell rival's con now kills it on the hold growing with order size, not 33/s against 35/s; Evidence: the per-cell row restated to match). The rewrite's only change, a comma in Failure Modes, held the meaning. 1,500 of 1,500 words; Appendix 271 of 300.
- diagram: embedded (Mermaid, from diagrams/architecture.md); the `*Diagram:` line replaced by a one-sentence lead-in, the block verbatim and a two-item legend (colors, one range for all). 1,500 of 1,500 words; Appendix 271 of 300.
- V1.1: V1-1 and V1-2 accepted: the take is one guarded statement per DC in `dc_id` order, so ordered DCs, each usually one range locked together, leave no deadlock cycle; the hold is 5 ms plus 0.5 ms per later DC, 59 to 200 orders/s against 35/s; the parallel one-statement take moved to Alternatives with its 100 ms deadlock cost. Sections edited: Estimates (Hot cell), Overview, Order Transaction (intro line trimmed, step 3, Ordered DCs, sequence diagram, Durable and fenced folded into Pros and Cons), Alternatives (Store, Order Transaction), Failure Modes (slow store), Open Questions (1), Appendix (Minor rivals), References, Evidence. 1,500 of 1,500 words; Appendix 288 of 300. changes confirmed: V1-1, V1-2
- V1.2: V1.1-1 and V1.1-2 accepted: a cell's hold adds the queue at each later DC, held behind the earlier DCs' locks, 29.5 ms at 25 DCs behind a 60% busy cell (M/D/1), and a one-DC order adds none; striping fires at 23 ms (80% busy), below the 28 ms where a cell falls under its 35/s demand and queue waits near the deadline. Sections edited: Estimates (Hot cell), Overview (last sentence), Order Transaction (Cons), Alternatives (Order Transaction, the one-statement rival's Pro), Open Questions (1), Evidence (the hold row; new queue and trigger rows). 1,500 of 1,500 words; Appendix 288 of 300.
- V1.3: V1.2-1, V1.2-2, V1-3 and V1-4 accepted, and the Store rival reshaped to the spec's bullet form (check_rfc.py: 0 errors, 0 warnings). 29.5 ms is labeled one worst-case order and the trigger a cell's mean hold; the one-statement rival is compared at 30 ms against 17 ms, both before queues; large-order refusals are a named cost, since restarts start at NORMAL priority; Metrics count 40001 restarts per DC and orders by size; Open Question 1 adds a 6% deadlock trigger, past which a split DC takes one statement per cell. Paid for by trimming the Store rival, the Overview's last sentence (its numbers now in Open Question 1), the Copy's Concurrency (the `AtomicU32` type and never-freed arrays, both in the Appendix sketch) and Cons, the Coverage chord sentence (the sphere radius and exactness reason, kept in Evidence), and a conjunction in Query fleet. Sections edited: Estimates (Query fleet, Hot cell), Overview (last sentence), Order Transaction (Cons), Copy (Concurrency, Cons), Coverage and other writes, Alternatives (Store, Order Transaction), Failure Modes (Metrics), Open Questions (1), Evidence (the queue, trigger and rival rows; new deadlock-trigger, per-cell and priority rows). 1,500 of 1,500 words; Appendix 288 of 300. changes confirmed: none (the per-cell take for a split DC is a contingency in Open Question 1, not today's flow)
- V2.1: V2-1 to V2-5 accepted: a boot rule (read as of S, feed from S) that buffers 0.4 GB, not 50 GB; average and maximum density separated (17 and 54.5 ms holds, 9 and 35 cores, 48-core query nodes); a Store estimate (23 cores, 210 GB of orders in 30 days, three 16-core nodes) with order retention in Open Question 2; one stuck range named as a failure of every query; a directory age check in step 2 with `REFUSED` at 29 s and a re-read at 20 s. Sections edited for the fixes: Estimates (Query reads, Query fleet, Hot cell, new Store), Overview, Order Transaction (intro, step 2, sequence diagram), Copy (boot rule, Cons), Alternatives (Order Transaction, the rival's Con), Failure Modes (feed bullet, Metrics), Open Questions (2), Work Breakdown (Task 5), Appendix (tables lead-in, new Store load), References, Evidence. Paid for by dropping two Appendix rivals (PostgreSQL sharded by DC, whose write scaling the Store estimate shows isn't needed; a cache sharded by item, since 6.6 GB fits every node) and by trimming wording, with no mechanism changed: Background, Problem Statement (the 100 queries per order and NFR5, both in Requirements), Out of Scope (unknown items count 0, now in Data model), Estimates (Copy size, the headroom note), Overview (first and last sentences, roadmap), API ("No lists"), Data model (`CHECK` comment, closing lines), Order Transaction (step 1, "No overselling", "Ordered DCs"), Copy (intro, `buffer:` and `resolve:` lines, the 30 s sentence, Concurrency), Alternatives (three Chosen lines; the Store rival's part names and 9 s query outage, both kept in Evidence), Failure Modes (zone loss, slow store, clock), Open Questions (1, 3), Appendix (the other rivals). 1,500 of 1,500 words; Appendix 294 of 300. changes confirmed: V2-3, V2-5
- V2.2: V2.1-1 and V2.1-2 accepted: a boot is paced at 25 MB/s and priced at 5 store cores, so peak orders and a boot fit the two nodes left after a zone's loss (28 of 32 cores), for a 33-minute boot that buffers 1.75 GB; the per-DC holds are labeled one worst-case order's, and the 37 DCs before queues. Sections edited for the fixes: Estimates (Query fleet, Hot cell, Store), Copy (`boot:` rule, Cons), Alternatives (Order Transaction, the rival's Con), Appendix (Store load), Evidence (the 37-DC, boot, buffer, cursor and store-load rows; a new paced-boot row). Paid for by trimming wording, with no mechanism changed: Background (the 50 miles, in FR4), Problem Statement (the NFR4 cite), Estimates (Store, "one per zone", in the Overview), Copy (intro, "resolved every second", in the architecture diagram), Alternatives (the Store rival's requirement IDs), Appendix (the `apply` comment, in Concurrency). 1,500 of 1,500 words; Appendix 300 of 300. changes confirmed: none

## Objection responses

### Round 1

- **R1-1 | accepted.** The objection holds: "UPDATE in key order" read as one statement per cell, and each later statement extends the first lock. Step 3 is now one statement per attempt that decrements every planned cell under its guard and inserts the order's rows. The Hot cell estimate restates the hold from that shape and adds the waiter's second consensus round (the record's move from `STAGING` to `COMMITTED`, Transaction Layer): 2 × 0.5 ms + 2 × 2 ms = 5 ms, 200 orders/s, against a per-cell demand of 35/s (a tenth of peak orders on one item at one DC, assumed). The per-cell shape is an Appendix rival with its own arithmetic: 30 ms, about 33/s, under the demand. Overview, Failure Modes and Open Question 1 now say 200 orders/s and 5 ms. Sections: Estimates, Overview, Order Transaction (steps, "One statement, then restart", sequence diagram, Cons), Alternatives (Chosen line), Failure Modes, Open Questions, Appendix, Evidence.
- **R1-2 | accepted.** Confirmed in CockroachDB: SAVEPOINT (read 12/16/26): row locks survive `ROLLBACK TO SAVEPOINT`. The savepoint is gone: every attempt is its own transaction, so a miss or a deadlock's 40001 rolls the whole transaction back, releasing its locks, and starts again at step 1, up to three attempts within the deadline. A 40001 is a definite abort (only 40003 is ambiguous, Common Errors), so it counts as a failed attempt, and the third failure or the deadline before COMMIT answers `REFUSED`, nothing taken (NFR1). Since one statement locks its cells in parallel rather than in key order, deadlocks are expected and handled the same way. Sections: Order Transaction, Data model (the `-- lock order` comment removed), Evidence, References.
- **R1-3 | accepted.** The rival is now v3 as fixed: one PostgreSQL primary with quorum standbys, whose watchdog fence and commit-ordered heartbeat held after Review 1 check 1. Its real advantage is a hold of one standby flush, 2.5 ms against this design's 5 ms. Its cost is Patroni, etcd, HAProxy, watchdogs and two relays, and v3's own failover estimate: orders refused for at least 25 s and every query `STALE` for about 9 s more, where CockroachDB fails a dead node's leases over within a few seconds (Replication Layer, read 12/16/26). Sharded PostgreSQL moved to the Appendix's minor rivals verbatim to pay for it. Sections: Alternatives (Store), Appendix, Evidence, References.
- **R1-4 | accepted.** A Query fleet estimate now sizes it: 9 cores at peak (folded into Query reads: 87,500,000 cell reads/s at 100 ns each, assumed), so one 16-core node carries peak and three nodes, one per zone, survive a zone loss with one rolling; each feed carries at most 350 × 50 = 17,500 rows/s; a boot scans up to 10^9 rows × 50 B = 50 GB, about 8 minutes at 100 MB/s (assumed), so nodes roll one at a time. The Copy's Cons cite it. Sections: Estimates, Copy (Cons), Evidence.
- **R1-5 | accepted.** The API now says a repeated key returns its committed result, and a repeat after `SHORT` or `REFUSED`, whose key row rolled back, runs again. Sections: API.

### Round 2 (Unaddressed, answered at adoption)

- **R2-1 | accepted.** The rival was killed by setting a worst-case hold (every order 50 cells, the hot cell first in key order) against average demand. Its con now rests on the hold growing with order size: each later cell adds a 0.5 ms round trip, so a 50-cell order holds the first lock 30 ms against the chosen statement's 5 ms. The 33/s against 35/s comparison is gone. Sections: Appendix (Minor rivals, first bullet), Evidence (the per-cell row).

### Review 1 (pass 1: V1-1, V1-2)

- **V1-1 | accepted.** The objection holds: the take locked its cells in parallel, so it expected deadlocks, and CockroachDB's waiter pushes for deadlock detection only after 100 ms (`lock_table_waiter.go`, read 12/16/26), 20 times the 5 ms hold; the hot-cell bound priced none of that. The fix removes the cycles rather than sizing them (the objection's second option, the one V1-2 names): the take is one guarded statement per planned DC, in `dc_id` order. A range waits for every conflicting lock with its latches dropped and writes its locks at evaluation (`concurrency_control.go`, read 12/16/26), so a DC whose cells share a range is locked together, and ordered DCs leave no wait cycle; key rows and restocks join none. The Hot cell estimate now adds 0.5 ms per later DC: 17 ms at 25 DCs (assumed), 59 to 200 orders/s, still above the 35/s demand. The residual is stated: a range split that cuts a hot DC can still deadlock inside it (at most 373 of 10,000 DCs straddle a size boundary, and load-based splitting picks keys by load), detected after 100 ms and restarted as before. The parallel statement moves to Alternatives with its real advantage, a 5 ms hold at any size, and its arithmetic: a quarter of a hot cell's orders deadlocking gives 5 + 0.25 × 100 = 30 ms, 33 orders/s. Sections: Estimates (Hot cell), Overview, Order Transaction (step 3, "Ordered DCs", sequence diagram, Pros and Cons), Alternatives (Order Transaction), Failure Modes, Open Question 1, Evidence, References.
- **V1-2 | accepted.** The per-DC rival was the stronger shape, and it is now the chosen one, answering both questions the objection asks. How many DCs an order touches: at most the covering DCs, 25 (assumed), and nearest-first filling makes most touch fewer; each later DC adds one round trip to the first DC's hold, not one per cell. Whether one DC's cells lock atomically: yes when they share a range, which a 5 MB DC (assumed 50 B a row) usually does, against 128 to 512 MiB ranges; no when a split cuts the DC, which is the stated residual. The per-cell rival stays in the Appendix, its con now set against 17 ms at 25 DCs: the hold grows with cells, not DCs. To fit the budget the body's "Lock every candidate cell first" rival moved to the Appendix's minor rivals, the "Durable and fenced" paragraph folded into the deep dive's Pros, the savepoint reason moved to the SAVEPOINT reference line and Evidence, and the Store rival's "half this hold" became "2.5 ms", which stays true now the hold varies. Sections: as V1-1, plus Alternatives (Store), Appendix (Minor rivals).

### Review 1 (pass 2: V1.1-1, V1.1-2)

- **V1.1-1 | accepted.** The objection holds: a transaction keeps every lock to commit, so a cell in an early DC stays locked while the order queues at a later DC's busy cell, and the 17 ms hold counted the later DCs' round trips but none of their queues. The Hot cell estimate now adds the queue: at 25 DCs (assumed), a later cell held 17 ms at the 35/s demand is 35 × 0.017 = 60% busy, and its M/D/1 mean wait, 0.595 × 17 / (2 × 0.405) = 12.5 ms, makes the first cell's hold 29.5 ms, 33.9 orders/s, under demand, as the objection computed. When it matters: only for an order spanning DCs that meets a busy cell after its first DC. An order at one DC waits in one statement with its latches dropped and no cell locked (`concurrency_control.go`), so it adds no queue to anyone's hold. The Cons now name the cost: earlier DCs stay locked through later queues. The term is not ordered locking's alone: the one-statement rival also holds the ranges it has locked while it waits at others, so its Pro changed from "a 5 ms hold at any size" to "no round trip per later DC", and its con, the 100 ms deadlock term, stands. The Appendix per-cell rival's "30 ms against 17 ms" compares round-trip terms both shapes pay alike, and stays. Sections: Estimates (Hot cell), Order Transaction (Cons), Alternatives (Order Transaction, the rival's Pro), Evidence (the hold row, a new queue row).
- **V1.1-2 | accepted.** The 17 ms trigger was a hold where a cell still takes 59/s, so it said nothing about demand. The trigger is now set from demand, below the hold where a cell falls under it: 1 / 35 s = 28.6 ms saturates a cell, but at that hold an M/D/1 queue is 98% busy and waits 0.98 × 28 / (2 × 0.02) = 686 ms on average, most of the 900 ms deadline (NFR3), so a trigger at saturation would let fillable orders be refused before it fired. Open Question 1 stripes at 80% busy (a chosen threshold), 0.8 / 35 s = 23 ms, where the mean wait is 46 ms. The Overview, which said a cell takes 59 to 200 orders/s, now names the 23 ms hold as what the design assumes. Sections: Estimates (Hot cell), Overview (last sentence), Open Questions (1), Evidence (a new trigger row).

### Review 1 (pass 3: V1.2-1, V1.2-2, V1-3, V1-4)

- **V1.2-1 | accepted.** The objection holds: Estimates set 29.5 ms beside the 28 ms saturation and 23 ms trigger as if it were the cell's hold. The Hot cell bullet now reads "at worst 17 ms at 25 DCs (assumed), 29.5 ms behind a 60% busy cell", so 29.5 ms is one worst-case order, and the saturation point is "a 28 ms mean hold"; Open Question 1 asks about "23 ms mean holds", so the trigger tests a cell's mean over its orders, most of which touch fewer DCs. Sections: Estimates (Hot cell), Open Questions (1), Evidence (the queue and trigger rows).
- **V1.2-2 | accepted.** Both sides now leave the queue out, since both pay it (the one-statement rival holds the ranges it has locked while it waits at others, V1.1-1): the rival's con reads "a quarter deadlocking holds a hot cell 30 ms before queues, against 17 ms", and Estimates now states the chosen take's 17 ms before queues at 25 DCs. The 33/s figure is gone. Sections: Alternatives (Order Transaction), Estimates (Hot cell), Evidence (the rival row).
- **V1-3 | accepted.** Restarts don't keep priority: each attempt is a new transaction, at the default `NORMAL` priority (CockroachDB: Transactions, read 12/16/26). Priority would change little here, which is why the fix names the cost rather than adding a mechanism. Since V1.1 ordered the DCs, deadlocks happen only inside a split DC, so most restarts are misses, and a miss is stock really taken between plan and take, which priority doesn't prevent; it would only pick which side a split DC's deadlock aborts. A 50-cell order is still the likeliest to miss three times, since any one of its cells going short forces a restart. The Order Transaction's Cons now say a third failure refuses a fillable order, "large ones most", and Metrics count orders by size as well as outcome, so the cost is visible. Sections: Order Transaction (Cons), Failure Modes (Metrics), Evidence (a new row).
- **V1-4 | accepted.** Metrics now count 40001 restarts per DC, separate from orders by outcome, so deadlock thrash no longer shows only as refusals. Per DC rather than per cell: under ordered DCs a 40001 comes only from a split DC, so the DC locates it, and a per-cell series over 10^9 cells is not a metric anyone can keep. Open Question 1 gains the deadlock-rate trigger: past 6% of a DC's orders, that split DC takes one statement per cell, in `counts` key order, which leaves no cycle (the Appendix's per-cell rival prices it). The 6% comes from the hold budget: each deadlock holds cells 100 ms, and the 6 ms between the 17 ms worst-case hold and the 23 ms trigger allows 6 ms / 100 ms = 6%. Task 1's "hot-cell benchmark" stays, and Open Question 1 now says Task 1 measures both holds and deadlocks. Sections: Failure Modes (Metrics), Open Questions (1), Overview (last sentence), Evidence (two new rows).
- **Store rival shape | done.** The bold name ended in a comma, so `check_rfc.py` found no `**<Name>.** Pro: … Con: …` bullet. It now reads `**PostgreSQL with quorum standbys (delivery-service v3).** Pro: … Con: …`, with the same Pro and Con trimmed to pay for the fixes above, and the script reports 0 errors and 0 warnings on the export. Sections: Alternatives (Store).

### Review 2 (pass 1: V2-1, V2-2, V2-3, V2-4, V2-5)

- **V2-1 | accepted.** Confirmed at the source: a feed emits no resolved timestamp while its frontier is empty, which lasts until the initial scan ends (`changefeed_processors.go`, read 12/25/26), so the buffer rule held the whole scan, up to 50 GB. The boot now has its own rule: read `dcs`, then `counts`, as of one time S straight into the copy, set the watermark to S, and open the feed from S with no initial scan. The buffer, resolve and query rules are unchanged, and the node stays `STALE` until the feed catches up, since S is minutes old. What it buffers is the changes made during the boot, at most 17,500 rows/s × 500 s × 50 B = 0.4 GB, beside the 6.6 GB copy. Sections: Estimates (Query fleet), Copy (the `boot:` rule, Cons), References, Evidence.
- **V2-2 | accepted.** Scoping 2.4 does say about 25 on average, at most 100, and Evidence called 25 a maximum. The two are now separate. Hold: 17 ms at 25 DCs, 54.5 ms at 100, for an order that draws on all of them; what decides a hot cell is the mean, which passes the 23 ms trigger when a cell's orders average 37 DCs, so a dense area reaches striping sooner and Open Question 1's trigger, a measured mean hold, already covers it. Fleet: 9 cores at 25, 35 at 100 everywhere, so the three query nodes grow from 16 to 48 cores, one still carrying peak alone. The one-statement rival's comparison now says "at 25 DCs". Sections: Estimates (Query reads, Hot cell), Alternatives (Order Transaction), Evidence.
- **V2-3 | accepted.** A Store estimate sizes it, its arithmetic in the Appendix: plans read at most 1,750,000 cells/s, every order holding 50 items in a 100-DC area (437,500 at 25 DCs, the objection's figure, where three attempts still fit under it), and orders write 107,100 replica rows/s, 23 cores together at assumed per-row costs. Orders kept 30 days take 210 GB. That drives three 16-core store nodes, one per zone, two carrying peak after a zone's loss. Retention was the design's to choose (scoping 2.5), so Open Question 2 now covers orders at an assumed 30 days as well as keys at 24 hours; an older order reads `404`, and the store's row expiry deletes it. The per-row costs are assumed, for Task 1 to measure. Sections: Estimates (Store), Open Questions (2), Work Breakdown (Task 5), Appendix (tables lead-in, Store load), References, Evidence.
- **V2-4 | accepted.** The resolved timestamp is the minimum over every range a feed watches (`frontier.go`, read 12/25/26), so one stuck range fails every query at 29 s. Failure Modes now names that blast radius beside a single feed's stop, and accepts it: EC3 requires failing rather than answering from old data, no requirement sets a query availability target, and orders read counts from the store, not the copy. A feed per DC group would confine it, at many more feeds on the store; Evidence records that option. Metrics add the feed's count of lagging ranges, so the stuck range shows. Sections: Overview, Failure Modes (feed bullet, Metrics), Evidence.
- **V2-5 | accepted.** Step 2 now checks the directory's age on every attempt: at 29 s it answers `REFUSED`, nothing taken. The check follows the key step, so a repeat of a committed order still gets that order (EC1). So that a stalled feed alone never stops orders on a healthy store, an order server runs the V2-1 boot rule on its directory again at 20 s old: 10,000 rows read as of a new S, once per server per 20 s. The 29 s refusal is reached only when that read fails too. Order servers use a feed on `dcs` alone, so a stuck `counts` range doesn't age the directory. Sections: Order Transaction (intro, step 2, sequence diagram), Failure Modes (Metrics), Evidence.

### Review 2 (pass 2: V2.1-1, V2.1-2)

- **V2.1-1 | accepted.** The objection holds: at the Store estimate's own 10 µs a cell, an unpaced boot reads 2,000,000 rows/s for 500 s, 20 cores, and 43 with peak orders is past the 32 that survive a zone's loss. The boot's rate is now bounded. The query node paces its own read at 25 MB/s, 500,000 rows/s, which costs 5 cores, so peak orders and a boot take 28 of 32 cores (87%) with every order in a 100-DC area, and 15 (46%) at the average 25. The 100 MB/s it replaces was an assumption nothing justified. Bounding the rate covers a crash at peak, which bounding the timing would not, and costs no hardware, where fitting the unpaced boot takes three 24-core nodes, two of them 89% busy. The cost is a longer boot, 33 minutes instead of 8, with 1.75 GB buffered instead of 0.4: the other query nodes carry peak meanwhile, and S stays well inside the store's garbage-collection window. If all three copies are lost at once, queries stay `STALE` for those 33 minutes: EC3 requires failing over answering from old data, and no requirement sets a query availability target. Sections: Estimates (Query fleet, Store), Copy (the `boot:` rule, Cons), Appendix (Store load), Evidence.
- **V2.1-2 | accepted.** Pass 1 dropped "at worst" when 25 DCs turned from a maximum into the average. The Hot cell bullet now gives 17, 29.5 and 54.5 ms as the holds of "one worst-case order", beside the 28 ms mean hold that saturates a cell, and says the 37 DCs are "before queues". The one-statement rival is compared with "at most 17 ms at 25 DCs". Evidence adds what queues do to the 37: if every order also waited 12.5 ms at a busy later cell, 12 DCs would reach 23 ms, which is why Open Question 1 triggers on the measured mean hold, not on a DC count. Sections: Estimates (Hot cell), Alternatives (Order Transaction, the rival's Con), Evidence (the 37-DC row).
