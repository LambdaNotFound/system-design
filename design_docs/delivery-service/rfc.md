# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Checkout queries and orders from Distribution Centers (DCs), DCs restock, fulfillment reads orders. Nothing runs today.

## Problem Statement

Orders span DCs all or nothing (FR2), never overselling (NFR1). The forcing question is how to keep counts that orders change atomically beside copies that prove their age (EC3).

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

- **Query reads.** 35,000 queries/s × 100 items × 25 covering DCs on average (assumed) = 87,500,000 cell reads/s, 9 cores at 100 ns each, or 35 at 100 DCs everywhere (assumed). So queries read in-memory copies, 6.6 GB each (Appendix), one 48-core node carrying either.
- **Query fleet.** A boot takes 33 minutes, paced to spare the store, or 34 s from a saved copy (assumed, Appendix). So three nodes save copies and roll one at a time.
- **Hot cell.** A hold is 5 ms, plus 0.5 ms and the queue per later DC (Appendix). A tenth of peak orders, 35/s (assumed), keeps a cell 80% busy at a 23 ms mean hold. So busy share triggers spreading (Open Question 1).
- **Store.** Peak orders cost 23 cores at 100 DCs, a boot 5, and 30 days of orders 210 GB (assumed, Appendix). So three 16-core nodes; two carry peak and a boot.

## Proposed Solution

### Overview

This RFC defines a delivery service on three-zone CockroachDB: an order takes its cells (one item's count at one DC, LLD1) in one transaction (NFR1) that two zones hold (NFR5). Query nodes answer from in-memory copies whose changefeeds prove their age, failing at 29 s (EC3), everywhere if one range sticks. It assumes clocks within 1 s and bounded hot cells (Open Questions 1 and 3).

Data paths:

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
- **Range box** stands for every range.

Deep dives: the Order Transaction (NFR1 under concurrency) and the Copy (EC3 over an unordered feed).

### API

A repeated key returns its committed result (EC1), or `422` for another body; a repeat after `SHORT` or `REFUSED` runs again. `503` and `504` carry a jittered `Retry-After`.

- `POST /v1/availability`, `lat`, `lng`, 1 to 100 distinct `item_ids` (FR1): `200` with `as_of` and `units` per item; `400`; `503 STALE` (EC3).
- `POST /v1/orders`, `key`, `lat`, `lng`, 1 to 50 distinct `items` of 1 to 10 `units` (FR2): `201`; `409 SHORT` naming items; `503 REFUSED` (NFR1); `504 IN_DOUBT`.
- `GET /v1/orders/{id}` (FR5): location and lines (item, DC, units); `404`.
- `PUT /v1/dcs/{id}`, `lat`, `lng`, `radius_miles` 0 to 50 (FR4): `200`; `409` on moved coordinates; `422` past 16,384 DCs.
- `POST /v1/dcs/{id}/restocks`, `key`, `item_id`, `units` (FR3): `200`; `404`; `422` past 32 bits.

### Data model and storage

Access patterns: take cells atomically (FR2), find a key (EC1), stream changes provably complete (EC3), read an order (FR5). CockroachDB serves all:

```sql
CREATE TABLE counts (dc_id STRING, item_id STRING,
  units INT CHECK (units BETWEEN 0 AND 4294967295),
  PRIMARY KEY (dc_id, item_id));
```

A missing row or unknown item is 0; other tables: Appendix.

### Order Transaction

Order servers hold the DC directory as the Copy does (EC2), rereading it at 20 s old. An order gets three `READ COMMITTED` attempts within 900 ms (NFR3):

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

**No overselling.** A decrement meeting a concurrent write retries on the newest committed row, under its lock (NFR1): [optimistic concurrency](../../concepts/optimistic-concurrency-control.md) that replans only when a cell runs short.

**Ordered DCs.** A range locks its cells together, and a DC usually fits one, so this order forms no cycle unless a split cuts one.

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

Each query node's changefeed may reorder and repeat rows; a resolved timestamp R promises no unseen change up to R:

```text
boot:    load a saved copy under 30 minutes old, watermark = its stamp;
         else read dcs, then counts, paced, as of time S, watermark = S;
         feed from the watermark.
save:    every 10 minutes, to disk, stamped with the starting watermark.
buffer:  keep changes above the watermark; drop the rest.
resolve: on R, apply changes up to R in timestamp order; watermark = R.
query:   now - watermark >= 29 s: 503 STALE (EC3). Else covering DCs, sums.
```

Counts newer than the stamp converge: replayed changes are absolute. With clocks within 1 s, the copy holds every commit (NFR2) and DC change (EC2) over 30 s old.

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

**Concurrency.** One apply thread stores the watermark last; readers load it first.

**Pros:** no network call per query. **Cons:** a feed, memory, disk and slow first boot per node.

### Coverage and other writes

A radius above 0 covers a location whose squared chord to the DC is within the radius's, an exact great-circle test (FR1, FR4). `PUT /v1/dcs` upserts, a new DC taking the next free slot (FR4, EC2); a restock adds its key and units in one transaction (FR3, EC1).

## Alternatives Considered

### Store

**Chosen:** CockroachDB across three zones.

- **PostgreSQL with quorum standbys (delivery-service v3).** Pro: a 2.5 ms standby flush per lock, with v3's fence and feed-age proof. Con: a failover stack, two relays, and failovers refusing orders 25 s or more, against seconds.

### Order Transaction

**Chosen:** One guarded statement per DC, in order.

- **One statement for every cell.** Pro: no round trip per later DC. Con: parallel range locks deadlock, found after 100 ms: a quarter deadlocking holds a hot cell 30 ms, against at most 17 ms at 25 DCs, before queues.
- **`SERIALIZABLE`.** Pro: no hand-written guard. Con: a concurrent write to a planned cell aborts the attempt even with stock left.
- **Lock candidate cells first.** Pro: no misses. Con: serializes an item's orders across a metro.

### Query path

**Chosen:** An in-memory copy per query node.

- **Follower reads.** Pro: nothing to build, staleness bounded. Con: 87,500,000 cell reads/s land on the store orders need (NFR3).

## Failure Modes and Observability

Five failure modes matter:

- **A zone is lost.** Leases move to surviving zones within seconds (NFR5); in-flight orders end `REFUSED` or `IN_DOUBT` (EC1).
- **The store is slow, or a cell hot.** Orders are `REFUSED` at the deadline (NFR1); copies go `STALE` (EC3).
- **A feed stops, or one range sticks.** A stopped feed's node drains at 29 s, resuming from its watermark. A stuck range holds back every R, so all queries fail `STALE`. Accepted: EC3 requires failing, and orders read no copied counts.
- **Every query node crashes.** A bad release fails all queries until rollback, then about a minute from saved copies, 33 without. Accepted: no requirement sets query availability.
- **A clock drifts.** Past 1 s, NFR2 breaks silently; nodes fail readiness at 500 ms.

Metrics that track:

- p99 latency and errors per call; orders by outcome and size; 40001 restarts per DC.
- Copy and directory age, lagging ranges, clock offset; busiest cells' orders/s, holds, lock waits.

## Open Questions

1. **Do hot cells stay under 80% busy (orders/s × mean hold) and 6% deadlocks?** Current design: assumed; Task 1 measures. Past 80%, an operator flags the item, which plans fill from covering DCs at random until filled or `SHORT`: no count splits or migrates. A sole holder's excess stays `REFUSED`. Past 6%, a split DC takes one statement per cell.
2. **How long are orders and keys kept?** Current design: assumed 30 days and 24 hours. Older orders read `404`; a retry past its key orders twice.
3. **Are clocks within 1 s?** Current design: assumed (NTP). Otherwise the threshold drops by the skew.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order Transaction | Plan, take, refusal; hot-cell benchmark (FR2, NFR1, NFR3, EC1). | Task 6 |
| 2 | Copy | Feed apply, age rule, saved copy (NFR2, EC2, EC3). | Task 6 |
| 3 | Queries | Coverage, sums (FR1, NFR4). | Task 2 |
| 4 | DC and restock calls | Slots, keyed restocks (FR3, FR4, EC1). | Task 6 |
| 5 | Order reads | Expiry, metrics (FR5). | Task 1 |
| 6 | Store | Cluster, zone-loss drill (NFR5). | **CockroachDB** (external, three zones) |

## Appendix

**Order, key and DC tables.** Row TTL expires keys, then orders, then their lines.

```sql
CREATE TABLE dcs (dc_id STRING PRIMARY KEY, lat FLOAT, lng FLOAT,
  radius_miles FLOAT CHECK (radius_miles BETWEEN 0 AND 50),
  slot INT UNIQUE CHECK (slot < 16384));
CREATE TABLE order_keys (key STRING PRIMARY KEY, body_hash BYTES, order_id UUID);
CREATE TABLE restock_keys (key STRING PRIMARY KEY, body_hash BYTES);
CREATE TABLE orders (order_id UUID PRIMARY KEY, lat FLOAT, lng FLOAT);
CREATE TABLE order_lines (order_id UUID, item_id STRING, dc_id STRING, units INT,
  PRIMARY KEY (order_id, item_id, dc_id));
```

**Peak load.**

- Plans: 350 orders/s × 50 items × 100 DCs = 1,750,000 cells/s; at 10 µs (assumed), 17.5 cores.
- Writes: 350 × 102 rows × 3 replicas = 107,100/s; at 50 µs (assumed), 5.4 cores.
- Boot: 10^9 rows (NFR4) × 50 B (assumed) = 50 GB, 33 minutes at 25 MB/s; 500,000 rows/s × 10 µs = 5 cores. It buffers 350 × 50 = 17,500 rows/s, 1.75 GB.
- Saved copy: 6.6 GB at 500 MB/s (assumed) + 10 minutes' changes, 525 MB, at 25 MB/s = 34 s.
- Hold: 2 round trips × 0.5 ms + 2 consensus rounds × 2 ms = 5 ms. A worst-case order: 17 ms over 25 DCs, 29.5 ms behind a 60% busy cell (M/D/1), 54.5 ms over 100.
- Orders: 10 million/day × 7 rows × 100 B (assumed) × 30 days = 210 GB.

**The copy,** 100,000 items × 16,384 slots × 4 bytes = 6.6 GB.

```rust
pub struct Copy {
    dcs: ArcSwap<Vec<DcEntry>>,
    cells: DashMap<ItemId, Box<[AtomicU32; 16_384]>>, // by DC slot
    watermark_us: AtomicI64, // Release store, Acquire load
}
impl Copy {
    fn apply(&self, changes: &[RowChange], resolved_us: i64);
    fn query(&self, at: LatLng, items: &[ItemId], now_us: i64) -> Result<Vec<u64>, Stale>;
}
```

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
- [CockroachDB: `catchup_scan.go`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/kvserver/rangefeed/catchup_scan.go), a resumed feed emitting only versions newer than its start.
- [CockroachDB: Row-Level TTL](https://docs.cockroachlabs.com/docs/stable/row-level-ttl), expiry of orders and keys.
- [CockroachDB: Load-Based Splitting](https://docs.cockroachlabs.com/docs/stable/load-based-splitting), split keys chosen by load, which can cut a hot DC.

