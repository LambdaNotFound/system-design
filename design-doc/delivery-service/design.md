# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Distribution Centers (DCs) each deliver within a radius of at most 50 miles. Checkout queries and orders, DCs restock, fulfillment reads orders. Nothing runs today.

## Problem Statement

Orders take units from several DCs all or nothing, never oversell, and survive a zone's loss (FR2, NFR1, NFR5); queries, 100 per order, read data that proves its age (NFR4, EC3). The forcing question is how to keep counts that orders change atomically, beside copies that know how far behind they are.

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

- Payments, search, geocoding, routing, delivery and the catalog: callers bring item IDs and coordinates; unknown items count 0.
- Cancellations, returns and stock-check adjustments: only orders and restocks change cells.
- Pushing orders to fulfillment, which reads them (FR5).
- Authentication, security and disaster recovery (NFR5 stops at one zone).

## Estimates

- **Query reads.** 35,000 queries/s × 100 items × 25 covering DCs (assumed) = 87,500,000 cell reads/s, 9 cores at 100 ns each (assumed). So queries read in-memory copies, and one 16-core node carries peak.
- **Copy size.** 100,000 items × 16,384 DC slots (10,000 with headroom) × 4 bytes = 6.6 GB. So each node holds it all.
- **Query fleet.** A boot scans 10^9 rows (NFR4) × 50 B (assumed) = 50 GB, 8 minutes at 100 MB/s (assumed). So three nodes, one per zone, roll one at a time, and each feed carries at most 350 × 50 = 17,500 rows/s (FR2).
- **Hot cell.** A waiter waits 2 round trips × 0.5 ms (take, COMMIT) + 2 consensus rounds × 2 ms (commit, record) = 5 ms (assumed): 200 orders/s, against 35/s if a tenth of peak orders (assumed) take one item from one DC. So no striping yet (Open Question 1).

## Proposed Solution

### Overview

This RFC defines a delivery service on CockroachDB, a Raft replica in each of three zones: an order takes its cells (one item's count at one DC, LLD1) in one transaction (NFR1) that two zones hold before returning (NFR5). Query nodes answer from in-memory copies whose changefeeds prove their age, failing at 29 s (EC3). NFR2 assumes clocks within 1 s; a cell takes about 200 orders/s (Open Questions 1, 3).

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

The deep dives are the Order Transaction, where NFR1 meets concurrency, and the Copy, where EC3 meets an unordered feed.

### API

No lists. A repeated key returns its committed result (EC1), or `422` for another body; a repeat after `SHORT` or `REFUSED` runs again. `503` and `504` carry a jittered `Retry-After`.

- `POST /v1/availability`, `lat`, `lng`, 1 to 100 distinct `item_ids` (FR1): `200` with `as_of` and `units` per item; `400`; `503 STALE` (EC3).
- `POST /v1/orders`, `key`, `lat`, `lng`, 1 to 50 distinct `items` of 1 to 10 `units` (FR2): `201`; `409 SHORT` naming items; `503 REFUSED` (NFR1); `504 IN_DOUBT`.
- `GET /v1/orders/{id}` (FR5): location and lines (item, DC, units); `404`.
- `PUT /v1/dcs/{id}`, `lat`, `lng`, `radius_miles` 0 to 50 (FR4): `200`; `409` on moved coordinates; `422` past 16,384 DCs.
- `POST /v1/dcs/{id}/restocks`, `key`, `item_id`, `units` (FR3): `200`; `404`; `422` past 32 bits.

### Data model and storage

Access patterns: take an order's cells atomically (FR2), find a key (EC1), stream changes provably complete (EC3), read an order (FR5). CockroachDB serves all four:

```sql
CREATE TABLE counts (dc_id STRING, item_id STRING,
  units INT CHECK (units BETWEEN 0 AND 4294967295),  -- NFR1, u32
  PRIMARY KEY (dc_id, item_id));
```

A missing row is 0; `dcs` and the order tables: Appendix.

### Order Transaction

Order servers hold the DC directory by the Copy's feed and age rule (EC2). An order gets three `READ COMMITTED` attempts within a 900 ms deadline (NFR3):

```text
1. key:  BEGIN; INSERT key row. Same key committed first: its order (EC1).
         Same key pending at the deadline: IN_DOUBT, never REFUSED.
2. plan: SELECT candidate cells; fill items nearest first. Short: ROLLBACK, SHORT.
3. take: one statement: units = units - n WHERE units >= n per planned
         cell, and the order's rows. All matched: COMMIT, 201.
         A miss, or a deadlock's 40001: ROLLBACK, 1.
4. stop: third failure or deadline before COMMIT: ROLLBACK, REFUSED (NFR1).
         COMMIT unanswered: IN_DOUBT.
```

**No overselling.** A decrement meeting a concurrent write is retried on the newest committed row, under its lock, the `CHECK` behind it (NFR1): [optimistic concurrency](../../concepts/optimistic-concurrency-control.md) on the business rule, so a rival sale forces a replan only when it leaves a cell short.

**One statement, then restart.** One statement holds a cell 5 ms, one per cell far longer (Estimates, Appendix). Its locks come in parallel, so deadlocks happen; a failure restarts, since a savepoint rollback keeps locks.

**Durable and fenced.** Commits need a Raft majority (NFR5), so a deposed leaseholder acknowledges nothing (NFR1).

```mermaid
sequenceDiagram
    participant C as Checkout
    participant O as Order server
    participant S as Store
    C->>O: POST /v1/orders with key, location, items
    O->>O: validate, covering DCs nearest first
    O->>S: begin, insert key row
    O->>S: select candidate cells
    O->>O: plan nearest first
    O->>S: one statement, guarded decrements and order insert
    S-->>O: every planned row matched
    O->>S: commit
    S->>S: replicate to a majority of zones
    S-->>O: committed
    O-->>C: 201 order
```

**Pros:** all or nothing, no fencing code. **Cons:** locks span two consensus rounds, deadlocks cost attempts, and a third failure refuses a fillable order.

### Copy

Each query node applies its own changefeed on `counts` and `dcs`, resolved every second. A resolved timestamp R promises no unseen change at or below R; duplicates may follow, and rows arrive unordered:

```text
buffer:  keep each change with its timestamp; drop one at or below the
         watermark, a duplicate.
resolve: on R, apply buffered changes at or below R in timestamp order,
         then watermark = R.
query:   now - watermark >= 29 s: 503 STALE (EC3). Else covering DCs, sums.
```

The copy then holds every commit at or below R: with clocks within 1 s, every commit over 30 s old (NFR2) and DC change (EC2).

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

**Concurrency.** One apply thread stores `AtomicU32` cells `Relaxed`, then the watermark `Release`; a query loads it `Acquire` first, so sees every change up to it. Item arrays are never freed (Appendix).

**Pros:** no network call per query; the store proves age. **Cons:** 6.6 GB a node, an 8-minute boot scan, a feed per node (Estimates).

### Coverage and other writes

A radius above 0 covers a location whose squared chord to the DC, on a 3,958.8-mile sphere, is within the radius's: exact, since chord grows with arc (FR1, FR4). `PUT /v1/dcs` upserts, a new DC taking the next free slot (FR4, EC2); a restock adds its key and units in one transaction (FR3, EC1).

## Alternatives Considered

### Store

**Chosen:** CockroachDB across three zones, committing on a majority.

- **One PostgreSQL primary with quorum standbys,** delivery-service v3. Pro: a lock waits on one standby flush, half this hold, and v3 fenced the primary and proved feed age (NFR1, NFR5, EC3). Con: Patroni, etcd, HAProxy, watchdogs and two relays, and each failover refuses orders 25 s or more and fails queries about 9 s more; CockroachDB moves a dead node's leases within seconds.

### Order Transaction

**Chosen:** An unlocked plan, then one guarded statement, three attempts.

- **Lock every candidate cell first.** Pro: one plan, no refusals. Con: locking an item at about 25 DCs to use one or two serializes a popular item across a metro.

### Query path

**Chosen:** An in-memory copy per query node, fed by a changefeed.

- **Follower reads.** Pro: nothing to build, staleness bounded. Con: 87,500,000 cell reads/s land on the store orders need (NFR3).

## Failure Modes and Observability

Four failure modes matter:

- **A zone is lost.** Leases move to the surviving majority within seconds; acknowledged writes survive (NFR5); in-flight orders end `REFUSED` or `IN_DOUBT` (EC1).
- **The store is slow, or a cell hot.** Orders are `REFUSED` at the deadline (NFR1), on a cell past about 200 orders/s (Open Question 1); copies go `STALE` at 29 s (EC3).
- **A feed stops.** At 29 s its node fails readiness and drains; the feed resumes from its watermark.
- **A clock drifts.** Past 1 s, NFR2 breaks silently, so nodes fail readiness at 500 ms off.

Metrics that track:

- p99 latency and errors per call, and orders by outcome.
- Copy age, lock waits and clock offset per node.

## Open Questions

1. **Does a cell's hold stay near 5 ms?** Current design: assumed, until Task 1 measures it; if not, hot cells split into stripes.
2. **How long are keys kept?** Current design: assumed 24 hours. A retry after its key expires orders twice.
3. **Are clocks within 1 s of the store's?** Current design: assumed, by NTP. If not, the threshold drops by the skew.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order Transaction | Plan, take, refusal; hot-cell benchmark (FR2, NFR1, NFR3, EC1). | Task 6 |
| 2 | Copy | Feed apply, age rule (NFR2, EC2, EC3). | Task 6 |
| 3 | Queries | Coverage, sums (FR1, NFR4). | Task 2 |
| 4 | DC and restock calls | Slots, keyed restocks (FR3, FR4, EC1). | Task 6 |
| 5 | Order reads | Reads, key cleanup, metrics (FR5). | Task 1 |
| 6 | Store | Three-zone cluster, zone-loss drill (NFR5). | **CockroachDB** (external, three zones) |

## Appendix

**Order, key and DC tables.**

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

**The copy.**

```rust
pub struct Copy {
    dcs: ArcSwap<Vec<DcEntry>>,                       // replaced whole on a DC change
    cells: DashMap<ItemId, Box<[AtomicU32; 16_384]>>, // by DC slot; never removed
    watermark_us: AtomicI64,                          // store time
}
impl Copy {
    fn apply(&self, changes: &[RowChange], resolved_us: i64); // apply thread only
    fn query(&self, at: LatLng, items: &[ItemId], now_us: i64) -> Result<Vec<u64>, Stale>;
}
```

**Minor rivals,** one line each.

- **One decrement statement per cell, in key order.** Pro: no deadlocks. Con: each later cell adds a 0.5 ms round trip to the first lock's hold, so a 50-cell order holds it 25 ms longer, 30 ms in all, against the chosen statement's 5 ms: a cell's ceiling falls as orders grow.
- **PostgreSQL sharded by DC.** Pro: writes scale out. Con: orders span DCs (FR2), so each needs two-phase commit.
- **`SERIALIZABLE` with whole-transaction retries.** Pro: no hand-written guard. Con: a concurrent write to a cell the plan read aborts the attempt even with stock left, refusing fillable orders.
- **A cache sharded by item.** Pro: smaller nodes. Con: a query fans out to up to 100 shards, each still fed and age-checked.

## References

- [CockroachDB: Changefeed Messages](https://docs.cockroachlabs.com/docs/stable/changefeed-messages), the resolved timestamp promise, duplicates and the checkpoint interval.
- [CockroachDB: CREATE CHANGEFEED](https://docs.cockroachlabs.com/docs/stable/create-changefeed), sinkless feeds, `resolved` and the initial scan.
- [CockroachDB: Read Committed Transactions](https://docs.cockroachlabs.com/docs/stable/read-committed), statement retries on write conflicts and the 40001 on a deadlock.
- [CockroachDB: SAVEPOINT](https://docs.cockroachlabs.com/docs/stable/savepoint), row locks kept on a savepoint rollback, why a failed attempt restarts.
- [CockroachDB: Common Table Expressions](https://docs.cockroachlabs.com/docs/stable/common-table-expressions), data-modifying statements in one take statement.
- [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), lock waits, one-round parallel commits and waiting on `STAGING` records.
- [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), majority commits, leader leases and failover within seconds.
- [delivery-service v3](https://github.com/LambdaNotFound/system-design/blob/bb3b0a7550594f4ca8bfec65302e61a41853428a/design-doc/delivery-service/design.md), the archived PostgreSQL design, for the rival's costs.
- [CockroachDB: Configure Replication Zones](https://docs.cockroachlabs.com/docs/stable/configure-replication-zones), three replicas spread across localities.
- [CockroachDB: Common Errors](https://docs.cockroachlabs.com/docs/stable/common-errors), the ambiguous commit result.
- [Optimistic concurrency control](../../concepts/optimistic-concurrency-control.md), the concept note on guarded decrements.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Queries outnumber orders 100 to 1 | NFR4 (100 queries per order, assumed) | assumed |
| 87,500,000 cell reads/s at peak | NFR4: 35,000 queries/s × 100 items (FR1) × 25 covering DCs; 25 DCs a location is v2 NFR7, moved to Estimates by scoping 2.4 | assumed |
| 6.6 GB per copy | NFR4: 100,000 items × 16,384 slots × 4 B = 6,553,600,000 B | inferred |
| A cell's lock, as a waiter sees it, lasts 5 ms, so one cell takes about 200 orders/s | the take statement's end (1 round trip, since its writes are pipelined) + COMMIT (1 round trip + 1 consensus round) + the record's move from `STAGING` to `COMMITTED`, which a waiter on a heartbeating `STAGING` record waits for (1 consensus round): 2 × 0.5 ms + 2 × 2 ms = 5 ms; 1 / 5 ms = 200/s; both latencies none yet, measure in Task 1 | assumed |
| Hot-cell demand is about 35 orders/s | NFR4 350 orders/s × a tenth sharing one nearest DC and wanting one item (assumed) = 35/s; none yet, measure from order logs per (DC, item) | assumed |
| One statement per cell makes the first lock's hold grow with order size | a 50-cell order (FR2) issues 50 more statements after its first lock: 50 × 0.5 ms = 25 ms + 5 ms = 30 ms, against one statement's 5 ms | assumed |
| One take statement acquires its cells' locks in parallel across ranges, not in key order | none yet; memory of DistSender splitting a batch by range and sending the parts in parallel; the Transaction Layer page says only that requests pass to `DistSender`. The design restarts on a deadlock either way | assumed |
| One statement can decrement the planned cells, return the matched rows and insert the order | CockroachDB: UPDATE, https://docs.cockroachlabs.com/docs/stable/update, read 12/16/26 (`FROM table_ref`, `RETURNING`); CockroachDB: Common Table Expressions, https://docs.cockroachlabs.com/docs/stable/common-table-expressions, read 12/16/26 (data-modifying statements allowed in a top-level `WITH`). A `VALUES` list as the per-cell `n` source is not shown on either page | observed; `VALUES` assumed |
| A deadlock between transactions aborts one at random with a 40001 error returned to the client; READ COMMITTED returns 40001 only in such limited cases | CockroachDB: Read Committed Transactions, read 12/16/26; CockroachDB: Transaction Layer, read 12/16/26 | observed |
| CockroachDB keeps row locks on `ROLLBACK TO SAVEPOINT`, unlike PostgreSQL | CockroachDB: SAVEPOINT, https://docs.cockroachlabs.com/docs/stable/savepoint, read 12/16/26 | observed |
| A failed attempt that rolls back the whole transaction releases its locks, so the next attempt holds none of the first plan's cells | inferred from the row above: only a savepoint rollback is documented as keeping locks; `ROLLBACK` ends the transaction | inferred |
| A query costs about 250 µs of a core, 9 cores at peak | NFR4 35,000 queries/s × 100 items (FR1) × 25 DCs × 100 ns per cache-missing cell read (assumed) = 8.75 core-seconds per second; none yet, measure in Task 3 | assumed |
| A boot's initial scan reads up to 50 GB, about 8 minutes | NFR4 10,000 DCs × 100,000 items = 10^9 rows × 50 B (assumed) = 50 GB; 50 GB / 100 MB/s (assumed) = 500 s; none yet, measure in Task 2 | assumed |
| Each node's feed carries at most 17,500 rows/s | NFR4 350 orders/s × FR2's 50 items, one DC each = 17,500 changed `counts` rows/s, plus restocks (no rate in the brief) | inferred |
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

## Objection responses

### Round 1

- **R1-1 | accepted.** The objection holds: "UPDATE in key order" read as one statement per cell, and each later statement extends the first lock. Step 3 is now one statement per attempt that decrements every planned cell under its guard and inserts the order's rows. The Hot cell estimate restates the hold from that shape and adds the waiter's second consensus round (the record's move from `STAGING` to `COMMITTED`, Transaction Layer): 2 × 0.5 ms + 2 × 2 ms = 5 ms, 200 orders/s, against a per-cell demand of 35/s (a tenth of peak orders on one item at one DC, assumed). The per-cell shape is an Appendix rival with its own arithmetic: 30 ms, about 33/s, under the demand. Overview, Failure Modes and Open Question 1 now say 200 orders/s and 5 ms. Sections: Estimates, Overview, Order Transaction (steps, "One statement, then restart", sequence diagram, Cons), Alternatives (Chosen line), Failure Modes, Open Questions, Appendix, Evidence.
- **R1-2 | accepted.** Confirmed in CockroachDB: SAVEPOINT (read 12/16/26): row locks survive `ROLLBACK TO SAVEPOINT`. The savepoint is gone: every attempt is its own transaction, so a miss or a deadlock's 40001 rolls the whole transaction back, releasing its locks, and starts again at step 1, up to three attempts within the deadline. A 40001 is a definite abort (only 40003 is ambiguous, Common Errors), so it counts as a failed attempt, and the third failure or the deadline before COMMIT answers `REFUSED`, nothing taken (NFR1). Since one statement locks its cells in parallel rather than in key order, deadlocks are expected and handled the same way. Sections: Order Transaction, Data model (the `-- lock order` comment removed), Evidence, References.
- **R1-3 | accepted.** The rival is now v3 as fixed: one PostgreSQL primary with quorum standbys, whose watchdog fence and commit-ordered heartbeat held after Review 1 check 1. Its real advantage is a hold of one standby flush, 2.5 ms against this design's 5 ms. Its cost is Patroni, etcd, HAProxy, watchdogs and two relays, and v3's own failover estimate: orders refused for at least 25 s and every query `STALE` for about 9 s more, where CockroachDB fails a dead node's leases over within a few seconds (Replication Layer, read 12/16/26). Sharded PostgreSQL moved to the Appendix's minor rivals verbatim to pay for it. Sections: Alternatives (Store), Appendix, Evidence, References.
- **R1-4 | accepted.** A Query fleet estimate now sizes it: 9 cores at peak (folded into Query reads: 87,500,000 cell reads/s at 100 ns each, assumed), so one 16-core node carries peak and three nodes, one per zone, survive a zone loss with one rolling; each feed carries at most 350 × 50 = 17,500 rows/s; a boot scans up to 10^9 rows × 50 B = 50 GB, about 8 minutes at 100 MB/s (assumed), so nodes roll one at a time. The Copy's Cons cite it. Sections: Estimates, Copy (Cons), Evidence.
- **R1-5 | accepted.** The API now says a repeated key returns its committed result, and a repeat after `SHORT` or `REFUSED`, whose key row rolled back, runs again. Sections: API.

### Round 2 (Unaddressed, answered at adoption)

- **R2-1 | accepted.** The rival was killed by setting a worst-case hold (every order 50 cells, the hot cell first in key order) against average demand. Its con now rests on the hold growing with order size: each later cell adds a 0.5 ms round trip, so a 50-cell order holds the first lock 30 ms against the chosen statement's 5 ms. The 33/s against 35/s comparison is gone. Sections: Appendix (Minor rivals, first bullet), Evidence (the per-cell row).
