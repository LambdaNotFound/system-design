# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Distribution Centers (DCs) each deliver within their radius of at most 50 miles. Search and checkout query and order, DCs register and restock, and fulfillment reads orders. Nothing runs today.

## Problem Statement

Orders take units from several DCs all or nothing, never oversell, and survive a zone's loss (FR2, NFR1, NFR5). Queries, 100 per order, each sum 100 items over every covering DC (NFR4, FR1), and EC3 makes their source prove its age. The forcing question is how to keep counts that orders change atomically, beside copies that know how far behind they are.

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

- Payments, search, geocoding, routing, delivery and the item catalog: callers bring item IDs and coordinates; unknown items count 0.
- Cancellations, returns and stock-check adjustments: only orders and restocks change cells.
- Pushing orders to fulfillment, which reads them (FR5).
- Authentication, security and disaster recovery (NFR5 stops at one zone).

## Estimates

- **Query reads.** 35,000 queries/s × 100 items × 25 covering DCs (assumed) = 87,500,000 cell reads/s. So queries read in-memory copies.
- **Copy size.** 100,000 items × 16,384 DC slots (NFR4's 10,000, with headroom) × 4 bytes = 6.6 GB. So each query node holds it all.
- **Hot cell.** Decrement to commit holds a cell's lock: 2 round trips × 0.5 ms + a 2 ms consensus round (assumed) = 3 ms, about 333 orders/s, near NFR4's 350 in all. So striping waits for a benchmark (Open Question 1).

## Proposed Solution

### Overview

This RFC defines a delivery service on CockroachDB, a Raft-replicated SQL store with a replica in each of three zones: an order takes its cells (one item's count at one DC, LLD1) in one transaction (NFR1) that two zones hold before it returns (NFR5). Query nodes answer from in-memory copies whose changefeeds prove their age, failing at 29 s (EC3). NFR2 assumes clocks within 1 s; a cell takes about 333 orders/s (Open Questions 1, 3).

*Diagram: callers; order servers and query nodes in three zones; the store, one replica per zone; transactions in, changefeeds out.*

The deep dives are the Order Transaction, where NFR1 meets concurrency, and the Copy, where EC3 meets an unordered feed.

### API

No lists. A keyed write's repeat returns the first result (EC1), or `422` for another body. `503` and `504` carry a jittered `Retry-After`.

- `POST /v1/availability`, `lat`, `lng`, 1 to 100 distinct `item_ids` (FR1): `200` with `as_of` and `units` per item; `400`; `503 STALE` (EC3).
- `POST /v1/orders`, `key`, `lat`, `lng`, 1 to 50 distinct `items` of 1 to 10 `units` (FR2): `201`; `409 SHORT` naming items; `503 REFUSED` (NFR1); `504 IN_DOUBT`.
- `GET /v1/orders/{id}` (FR5): location and lines (item, DC, units); `404`.
- `PUT /v1/dcs/{id}`, `lat`, `lng`, `radius_miles` 0 to 50 (FR4): `200`; `409` on moved coordinates; `422` past 16,384 DCs.
- `POST /v1/dcs/{id}/restocks`, `key`, `item_id`, `units` (FR3): `200`; `404`; `422` past 32 bits.

### Data model and storage

Access patterns: take an order's cells atomically (FR2); find a key (EC1); stream changes with proof of completeness (EC3); read an order (FR5). CockroachDB serves all four, ranged by key:

```sql
CREATE TABLE dcs (dc_id STRING PRIMARY KEY, lat FLOAT, lng FLOAT,
  radius_miles FLOAT CHECK (radius_miles BETWEEN 0 AND 50),
  slot INT UNIQUE CHECK (slot < 16384));             -- copy column
CREATE TABLE counts (dc_id STRING, item_id STRING,
  units INT CHECK (units BETWEEN 0 AND 4294967295),  -- NFR1, u32
  PRIMARY KEY (dc_id, item_id));                     -- lock order
```

A missing row is 0; other tables: Appendix.

### Order Transaction

Order servers hold the DC directory from a feed on `dcs`, under the Copy's age rule (EC2). An order is one `READ COMMITTED` transaction with a 900 ms deadline (NFR3):

```text
1. key:  INSERT key row; SAVEPOINT. Same key committed first: its order (EC1).
         Same key pending at the deadline: IN_DOUBT, never REFUSED.
2. plan: SELECT candidate cells; fill items nearest first. Short: ROLLBACK, SHORT.
3. take: UPDATE in key order: units = units - n WHERE units >= n.
         All matched: insert order, COMMIT, 201. A miss: ROLLBACK TO SAVEPOINT, 2.
4. stop: third miss or deadline before COMMIT: ROLLBACK, REFUSED (NFR1).
         COMMIT unanswered: IN_DOUBT.
```

**No overselling.** A decrement meeting a concurrent write is retried on the newest committed row, under its lock, with the `CHECK` behind it (NFR1): [optimistic concurrency](../../concepts/optimistic-concurrency-control.md) on the business rule, so a rival sale forces a replan only when it leaves the cell short.

**Durable and fenced.** Commits need a Raft majority (NFR5), so a deposed leaseholder acknowledges nothing (NFR1). `REFUSED` follows only this attempt's own rollback; an `IN_DOUBT` retry waits at step 1 for the outcome (EC1).

```mermaid
sequenceDiagram
    participant C as Checkout
    participant O as Order server
    participant S as Store
    C->>O: POST /v1/orders with key, location, items
    O->>O: validate, covering DCs nearest first
    O->>S: insert key row, savepoint
    O->>S: select candidate cells
    O->>O: plan nearest first
    O->>S: guarded decrements in key order
    S-->>O: every planned row matched
    O->>S: insert order and lines, commit
    S->>S: replicate to a majority of zones
    S-->>O: committed
    O-->>C: 201 order
```

**Pros:** all or nothing, with no fencing code of ours. **Cons:** locks span a cross-zone consensus round, and a third miss refuses a fillable order.

### Copy

Each query node applies its own changefeed on `counts` and `dcs`, resolved every second (checkpoints lowered from 30 s). A resolved timestamp R promises no unseen change at or below R; duplicates may follow, and rows arrive unordered:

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

**Concurrency.** One apply thread stores `AtomicU32` cells `Relaxed`, then the watermark `Release`; a query loads it `Acquire` first, so it sees every change up to it. Item arrays are never freed (sketch: Appendix).

**Pros:** no network call per query; the store proves age. **Cons:** 6.6 GB a node, an initial scan per boot, a feed per node.

### Coverage

Distance is great-circle on a 3,958.8-mile sphere. A location is covered when the radius is above 0 and its squared chord to the DC is within the radius's (FR1, FR4): exact, since chord grows with arc.

### Other writes and reads

`PUT /v1/dcs` upserts the row; a new DC takes the next free slot (FR4, EC2). A restock adds its key and units in one transaction (FR3, EC1). Order reads use the primary key (FR5).

## Alternatives Considered

### Store

**Chosen:** CockroachDB across three zones, committing on a majority.

- **One PostgreSQL primary with synchronous standbys.** Pro: an order commits on one machine after one standby flush. Con: the database neither fences a deposed primary (NFR1, NFR5) nor proves its change stream's age (EC3); delivery-service v3 built both, and its review blocked on both.
- **PostgreSQL sharded by DC.** Pro: writes scale out. Con: orders span DCs (FR2), so each needs two-phase commit.

### Order Transaction

**Chosen:** An unlocked plan, then guarded decrements, at most three plans.

- **Lock every candidate cell first.** Pro: one plan, no refusals. Con: an order locks each item at about 25 DCs to use one or two, serializing a popular item across a metro.

### Query path

**Chosen:** An in-memory copy per query node, fed by a changefeed.

- **Follower reads.** Pro: nothing to build, bounded staleness included. Con: 87,500,000 cell reads/s land on the store orders need (NFR3).

## Failure Modes and Observability

Five failure modes matter:

- **A zone is lost.** Leases move to the surviving majority; acknowledged writes survive (NFR5); in-flight orders end `REFUSED` or `IN_DOUBT` (EC1).
- **The store is slow.** Orders are `REFUSED` at the deadline (NFR1); copies go `STALE` at 29 s (EC3).
- **A feed stops.** At 29 s its node fails readiness and drains; the feed resumes from its watermark.
- **A hot cell.** Past about 333 orders/s, orders are refused (Open Question 1).
- **A clock drifts.** Past 1 s NFR2 breaks silently, so nodes fail readiness at 500 ms off.

Metrics that track:

- p99 latency and errors per call, and orders by outcome.
- Copy age, lock waits and clock offset per node.

## Open Questions

1. **Does a cell's lock hold stay near 3 ms?** Current design: assumed yes, until Task 1 measures it. If not, hot cells split into stripes.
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

**Order and key tables.**

```sql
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

- **`SERIALIZABLE` with whole-transaction retries.** Pro: no hand-written guard. Con: a concurrent write to a cell the plan read aborts the attempt even with stock left, refusing fillable orders.
- **A cache sharded by item.** Pro: smaller nodes. Con: a query fans out to up to 100 shards, each still fed and age-checked.

## References

- [CockroachDB: Changefeed Messages](https://docs.cockroachlabs.com/docs/stable/changefeed-messages), the resolved timestamp promise, duplicates and the checkpoint interval.
- [CockroachDB: CREATE CHANGEFEED](https://docs.cockroachlabs.com/docs/stable/create-changefeed), sinkless feeds, `resolved` and the initial scan.
- [CockroachDB: Read Committed Transactions](https://docs.cockroachlabs.com/docs/stable/read-committed), statement retries on write conflicts.
- [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), lock waits and one-round parallel commits.
- [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), majority commits and leader leases.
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
| One cell takes about 333 orders/s | 1 / (2 × 0.5 ms + 2 ms) = 1 / 3 ms; both latencies none yet, measure in Task 1 | assumed |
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
| A PostgreSQL design lacked a watchdog fence and broke its feed at the timeline switch, two blocking findings after approval | `delivery-service-v3:design-doc/delivery-service/review.md`, Review 1, V1-1 and V1-2 | observed |
| Copies are complete at R, so commits older than 30 s are visible while age < 29 s and skew < 1 s | inferred: a commit at store time t < now - 30 s; R > now_local - 29 s ≥ now_store - 30 s | inferred |
| Chord length grows with arc length, so the chord test equals the great-circle test | chord = 2R sin(θ/2), increasing on 0 ≤ θ ≤ π | inferred |
| 3,958.8 miles as the Earth's mean radius | none yet; memory (IUGG mean radius 6,371.0 km) | assumed |
| Optimistic concurrency on the business rule avoids false conflicts | `concepts/optimistic-concurrency-control.md`, How it works | observed |
| No open questions carried from scoping | `design-doc/delivery-service/scoping.md`, Open questions table is empty | observed |

## Revision log

- R0: first draft, an interview-sized redesign on the unchanged 12/07/26 brief: CockroachDB across three zones; deep dives on the Order Transaction and the Copy; 1,499 of 1,500 words.

## Objection responses
