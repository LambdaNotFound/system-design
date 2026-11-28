# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A local delivery service promises items within 1 hour from inventory across its Distribution Centers (DCs). Search needs to know how many units of each item can reach a location within the hour, and checkout needs a multi-item order filled without selling a unit twice. Nothing is live today (NFR13): counts arrive through restocks, DCs supply their service areas and open status, and fulfillment reads orders by ID.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Serving DC** | A DC that is open and whose 1-hour service area contains the location (FR3). |
| **Feed** | A per-zone process that relays the store's change stream to query nodes. |
| **Lag** | How far a node's copy trails the store, from the last commit it applied. |

## Problem Statement

Search asks 35,000 times a second at peak (NFR5) for up to 100 items (FR1), each summed across serving DCs (FR2), within 100 ms at p99 (NFR1). Orders are 100 times rarer (NFR4), but each takes units across up to 50 items and several DCs atomically, never selling a unit twice (NFR2), with up to 100 orders a second on one item at one DC (NFR15). Queries want the counts copied wide and read without coordination; orders want them in one place behind locks. The forcing question is how to keep a strongly consistent copy for orders and a bounded-stale one for queries, whose lag queries can measure and enforce (NFR6, NFR7).

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A customer can query availability with a location, given as latitude and longitude, and a list of up to 100 item IDs. |
| FR2 | For each queried item, the answer gives its available quantity: the sum of its units across every DC that serves the location. |
| FR3 | A DC serves a location when the DC is open and the location falls inside its 1-hour service area, both of them inputs to the system (the area a radius or a polygon) whose changes take effect within NFR11's 1 minute. |
| FR4 | A customer can place one order for up to 50 distinct items, each with a quantity of up to 10, for delivery to a location given as latitude and longitude. |
| FR5 | An order succeeds only if every item in it can be filled in full from DCs that serve its location, including a DC that closed less than NFR11's 1 minute ago; otherwise it fails, takes no units, and names the items that were short. |
| FR6 | An order may take its units from several DCs that serve its location; the system picks the DC for each unit and records it in the order. |
| FR7 | A DC adds units of an item through a restock call, and removes units or sets the count of sellable units after a stock check through an adjustment call; these calls and successful orders are the only things that change a DC's count. |
| FR8 | An order carries a key the client picks, and a repeat of a successful order's key with the same items within its retention (NFR14) returns that order and never creates a second one. |
| FR9 | An item that no serving DC has ever stocked has quantity 0, as does every item at a location no DC serves, and neither case is an error. |
| FR10 | A restock or an adjustment carries a key the DC picks, and a repeat with the same key within its retention (NFR14) is never applied twice. |
| FR11 | Anyone holding an order's ID can read the order (its items, their units, and the DC each unit comes from) as soon as placing it has returned success. |
| FR12 | No adjustment or order ever takes a DC's count of an item below 0. |
| FR13 | A repeat of a failed order's key with the same items tries the order again, and any order key reused with different items is rejected with an error. |
| FR14 | An adjustment that sets a count carries the time of its stock check, and the system subtracts the units that orders took after that time before setting it. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Availability latency.** An availability query returns within 100 ms at p99, measured at the server from request received to response sent. |
| NFR2 | **Order consistency.** No unit in a DC's count is ever sold to two orders, and an order whose units the system can't confirm is refused rather than risked. |
| NFR3 | **Scale.** The system supports 10,000 DCs and a catalog of 100,000 distinct items, any of which any DC may stock. |
| NFR4 | **Order volume.** The system handles 10 million orders a day, with a peak of about 350 orders a second, 3 times the average (assumed). |
| NFR5 | **Query volume.** The system handles about 35,000 availability queries a second at peak, from 100 queries per order (assumed). |
| NFR6 | **Freshness.** Outside the degraded mode of NFR7, an availability answer reflects every restock, adjustment and order committed more than 5 seconds before the query. |
| NFR7 | **Degraded freshness.** When the data behind availability queries can't be refreshed, queries keep answering from data up to 60 seconds old, and fail past that. |
| NFR8 | **Order latency.** Placing an order completes within 1 second at p99, measured at the server. |
| NFR9 | **Order uptime.** Ordering is available 99.99% of the time, and an order refused under NFR2 counts against it, while an order that fails as short under FR5 does not, and where this bar and NFR2 conflict, NFR2 wins. |
| NFR10 | **Query uptime.** Availability queries are answered 99.99% of the time, and a query that fails under NFR7 counts against it. |
| NFR11 | **Input propagation.** A change to a DC's open or closed status or to its service area takes effect in queries and orders within 1 minute, so an order placed in that minute may take units from a DC that has just closed. |
| NFR12 | **Operability.** The system reports p99 latency and error rate per call, the lag of the data behind availability queries, and the count of orders refused for shortage, and alerts if any DC's count for an item goes below zero, which FR12 forbids. |
| NFR13 | **Existing state.** Nothing is live today: the first counts arrive through restock calls, and nothing is migrated. |
| NFR14 | **Key retention.** An order, restock or adjustment key is remembered for at least 24 hours after its first use. |
| NFR15 | **Hot items.** One item at one DC sustains up to 100 orders a second. |

### Out of Scope

- Payments and purchases. An order here allocates units; charging belongs to checkout.
- Driver routing and deliveries. The 1-hour reach is an input, the service area (FR3).
- Search and catalog APIs. Callers bring item IDs; one never stocked answers 0 (FR9).
- Cancellations and returns. No call gives units back (FR7).
- Pushing orders to fulfillment. Fulfillment reads orders by ID (FR11).
- Turning an address into coordinates. Every call takes latitude and longitude (FR1, FR4).
- Privacy, security and authentication. Anyone holding an order ID can read it (FR11).
- Disaster recovery. The store survives one zone's loss (NFR9), not a region's.

## Estimates

NFR4 and NFR5 are assumed, so every result is. K, the number of DCs serving one location, is not in the brief; this RFC assumes K = 30 (Open Question 1).

- **Query reads.** 35,000 queries/s × 100 items × 30 DCs = 105,000,000 count reads/s at peak, 60,000 times the order path's 1,750 count writes, so queries read local memory rather than the store.
- **Copy size.** NFR3's worst case is 100,000 items × 10,000 DCs × 4 bytes = 4 GB, which fits one node's memory, so every query node holds a full copy and no query fans out.
- **Order writes.** 350 orders/s × 5 lines (assumed, Open Question 2) = 1,750 count updates/s at peak; the worst case, 50 lines each, is 17,500. That is one primary's load, so the store is one PostgreSQL primary, not a sharded store, if Task 1's benchmark confirms the worst case.
- **Hot row budget.** NFR15's 100 orders/s on one count leaves 10 ms per order. A lock hold under 5 ms keeps the row half busy and its queue short against NFR8. So an order is one server-side call, with no client round trip while a lock is held.
- **Feed volume.** 1,750 changes/s × 100 bytes (assumed) = 175 KB/s at peak, so one Feed per zone serves its whole zone.
- **Order storage.** 10,000,000 orders/day × 600 bytes (assumed) = 6 GB/day, 180 GB over 30 days (Open Question 5). Orders are partitioned by day, so retention drops partitions.
- **Downtime budget.** 0.01% of 365.25 × 86,400 s = 3,156 s, about 52.6 minutes a year each for NFR9 and NFR10. A failover that waits for a person can spend that in one incident, so failover is automatic.

## Proposed Solution

### Overview

This RFC defines a service with two paths over one PostgreSQL 17 cluster: orders take units in one server-side transaction on the primary, and queries sum counts from an in-memory copy on each query node, kept current by the store's logical change stream and never served past 60 s of lag. The primary has two synchronous standbys across three zones and an external failover manager. Three conditions bound this: a primary down over 60 s fails every query too (NFR7, NFR10); NFR15 holds only if Task 1 measures a hot-row lock hold under 5 ms; and NFR6 holds only while node clocks stay within 1 s of the primary's (assumed).

Orders, stock calls and queries take these paths:

*Diagram: three zones in one region. Order nodes in each zone call the primary in zone A, which replicates synchronously to standbys in B and C. A Feed per zone holds a slot on the primary and streams to its zone's query nodes. Arrows: checkout to order node (place, read order); DC to order node (restock, adjust, DC config); order node to primary (one call per order); primary to Feed (pgoutput); Feed to query node (snapshot, changes); search to query node (availability). Label the order path, the query path and the 60 s cutoff.*

- **Order node:** stateless Rust, every write and every order read.
- **Order store:** PostgreSQL 17, the source of truth.
- **Feed:** one per zone, the store's only change-stream consumer.
- **Query node:** Rust, counts and DC directory in memory.

### API

JSON over HTTPS; nothing pages, as answers hold at most 100 items.

- `POST /v1/availability` with `lat`, `lng`, `item_ids` (≤ 100) returns each item's `quantity` and the answer's `as_of` (FR1, FR2, FR9).
- `POST /v1/orders` with `key`, `lat`, `lng`, `items` (≤ 50 distinct, quantity 1 to 10) returns `201` and the order (FR4, FR6); a repeated item ID is `400`. A repeat of a committed key with the same items returns `200` and the stored order (FR8). A shortage is `409 SHORT`, naming each short item with its available units, and leaves the key free (FR5, FR13). A key reused with different items is `422 KEY_REUSED` (FR13). An order the system can't confirm is `503 REFUSED` (NFR2). "Same items" means the same item IDs and quantities; the location isn't compared (Open Question 3).
- `GET /v1/orders/{order_id}` reads the primary, so it sees every returned order (FR11).
- `POST /v1/dcs/{dc_id}/restocks` with `key` and `lines` of `item_id` and `units` (FR7). A repeat changes nothing and returns `200`; the same key with other lines is `422` (FR10).
- `POST /v1/dcs/{dc_id}/adjustments` with `key`, `checked_at` and `lines` of `remove: n` or `set: n` returns each resulting count and whether it was clamped (FR7, FR12, FR14). Keys work as for restocks.
- `PUT /v1/dcs/{dc_id}` with `open` and `area` (center and radius in meters, or a polygon) creates or replaces a DC's inputs (FR3). Absolute, so retries are harmless.

Only `503` and other `5xx` count as errors for NFR12 and against NFR9 and NFR10; `400`, `409` and `422` are answers.

### Data model and storage

The access patterns, most frequent first:

1. Sum one item's counts over a set of DCs, 3,500,000 items/s, from memory (Query Node).
2. Check and decrement up to 50 × K counts by `(dc_id, item_id)`, atomically.
3. Find a key and its result: order keys globally, stock keys per DC.
4. Sum units orders took from one `(dc_id, item_id)` after a time (FR14).
5. Read one order by ID (FR11), and DC inputs changed since a version.

Pattern 2 needs multi-row atomicity under row locks and pattern 1 a commit-ordered change stream, so the store is PostgreSQL 17: logical decoding emits transactions in commit order, never a rolled-back one, and synchronous replication puts each acknowledged commit on a second zone's disk (NFR2, NFR9). Sketch of the tables orders touch; the rest are in the Appendix:

```sql
CREATE TABLE counts (
  dc_id int, item_id text,
  units int NOT NULL CHECK (units >= 0),      -- FR12: a violating statement aborts
  PRIMARY KEY (dc_id, item_id));              -- also the global lock order
CREATE TABLE order_keys (
  key text PRIMARY KEY, fingerprint bytea,    -- sha256 of sorted (item_id, qty)
  order_id uuid, created_at timestamptz);
CREATE TABLE order_allocations (order_id uuid, dc_id int, item_id text, units int,
  created_at timestamptz) PARTITION BY RANGE (created_at);   -- daily, like orders
CREATE INDEX ON order_allocations (dc_id, item_id, created_at);   -- FR14
```

A missing count row is 0 (FR9). Items need no registry; a DC exists from its first `PUT`.

### DC Directory

Both node kinds find serving DCs in an in-memory directory of each DC's `open` flag and area (FR3): a scan of 10,000 bounding boxes, then great-circle distance against a radius or ray casting against a polygon, boundary inside (Open Question 6). No requirement forces a spatial index; an R-tree replaces the scan only if Task 4's benchmark asks.

Changes take effect within 1 minute (NFR11). Each `PUT` takes the next `dc_config_version` under that row's lock, so versions commit in order.

- **Order nodes** poll `SELECT now(), ... FROM dcs WHERE version > $last` every 10 s and stamp the directory with that `now()`. Past a 50 s stamp they refuse orders with `503` (NFR2). A change committed at t is in every later stamp, so orders see it by t + 50 s, with 10 s left for clock offset.
- **Query nodes** take `dcs` from the Feed under the counts' lag rule, so no query uses a directory over 60 s old (NFR7, NFR11).

A rebuilt directory is swapped in whole behind an `ArcSwap`; readers never lock.

### Order Transaction

The order node validates the request, checks its directory stamp, sorts serving DCs nearest first (ties by `dc_id`), and makes one autocommit call, `SELECT place_order(...)`, so no round trip happens under a row lock. A shortage or key mismatch raises an error with its detail, which rolls back the statement and its key row, so a failed key stays free (FR13).

Sketch of the function's contract:

```sql
-- Returns the order as jsonb. Raises SHORT (detail: short items) or KEY_REUSED.
place_order(p_key text, p_fingerprint bytea, p_lat float8, p_lng float8,
            p_dcs int[],                  -- serving DCs, nearest first (FR3, FR6)
            p_items text[], p_qty int[])  -- distinct items, quantity 1..10 (FR4)
  RETURNS jsonb
```

Phases inside the call:

```text
1. key:   INSERT INTO order_keys ON CONFLICT DO NOTHING; an in-flight duplicate
          waits for its transaction to end. Conflict, same fingerprint: return the
          stored order (FR8). Different: raise KEY_REUSED (FR13).
2. plan:  read counts unlocked; fill each item nearest DC first (FR6), or raise
          SHORT (FR5).
3. take:  in a BEGIN ... EXCEPTION block, for each planned (dc_id, item_id, n) in
          key order: UPDATE counts SET units = units - n WHERE ... AND units >= n.
          A miss raises in the block, undoing the attempt and its locks; go to 2.
4. last:  attempt 3 locks the candidate rows with ORDER BY dc_id, item_id
          FOR UPDATE, plans on locked values and updates. Nothing can miss.
5. write: insert the order and its allocations; return the order.
```

**Why the guarded update is safe.** At Read Committed, an `UPDATE` whose row a concurrent transaction changed waits for it to end, then re-checks `units >= n` on the committed version. It applies only if the units are still there, so no unit is taken twice (NFR2), and the `CHECK` turns a count below 0 into an aborted statement (FR12).

**Why sorted order.** Every writer to `counts` locks rows in `(dc_id, item_id)` order, so no wait cycle forms; the deadlock detector is the backstop.

**MVP choice: optimistic first, pessimistic last.** Attempts 1 and 2 lock only the rows an order takes; locking every candidate would turn NFR15's 100 orders/s per DC into 100 per item per metro. Attempt 3 bounds the retries, paying that wider lock once.

**Timeout.** Under an 800 ms `statement_timeout`, a timeout, a lost connection or an unconfirmed commit returns `503 REFUSED` (NFR2 over NFR9). A same-key retry returns the order if the first committed, else tries again (FR8, FR13).

```mermaid
sequenceDiagram
    participant C as Checkout
    participant O as Order node
    participant P as Primary
    participant S as Standby
    C->>O: POST /v1/orders with key and items
    O->>O: check directory stamp, find serving DCs nearest first
    O->>P: SELECT place_order(key, fingerprint, dcs, items)
    P->>P: insert key, plan, guarded updates in (dc_id, item_id) order
    P->>S: WAL for the commit
    S-->>P: flushed
    P-->>O: order with allocations
    O-->>C: 201 order
```

**Pros:** multi-DC atomicity with no distributed commit, and a hot row locked for in-database work plus one commit. **Cons:** write scale ends at one machine; the logic lives in PL/pgSQL beside the Rust service; and the hot-row bound rests on cross-zone commit latency, which only Task 1 measures.

### Stock Calls

A restock or an adjustment is one call, `apply_stock_op`, with the order's key handling scoped per DC and storing its result, so a repeat returns it (FR10). Lines apply in `item_id` order.

- **Restock:** `INSERT ... ON CONFLICT (dc_id, item_id) DO UPDATE SET units = counts.units + n` (FR7).
- **Remove:** `units = greatest(units - n, 0)`, clamped and reported (FR12).
- **Set:** lock the row `FOR UPDATE`, which waits out orders holding it, sum `order_allocations.units` for the row with `created_at > checked_at`, and store `greatest(n - taken, 0)` (FR14, FR12). A `checked_at` over 24 h old or 5 s ahead of the primary's clock is `400`, so the sum stays inside allocation retention.

Clamping, not rejecting, keeps the count from staying above the shelf (NFR2). Restocks after `checked_at` aren't added back (Open Question 4).

### Feed

Query nodes need every committed change to counts and DCs, in commit order, with a measurable lag (NFR6, NFR7). Each zone's Feed holds a logical slot on the primary, decoding the `feed` publication with `pgoutput`; the slot keeps unconfirmed WAL, so a restarted Feed resumes.

- **Lag clock.** Each commit carries the primary's commit timestamp, and each Feed updates its `feed_heartbeat` row every second, so the watermark moves at least that often. A transaction acknowledged before a commit's timestamp has a smaller LSN, so applying that commit implies applying it.
- **Failover.** Slots are created with `failover = true`, standbys run `sync_replication_slots`, and the primary lists both standbys' physical slots in `synchronized_standby_slots`. The Feed never gets a change the standbys lack, so after a promotion it resumes from its LSN and skips re-sent commits by LSN.
- **Restart.** Every 60 s a Feed writes its copy and last applied LSN to disk, then confirms that LSN to the slot. On restart it loads the file and resumes, skipping replays. With no file it creates a fresh slot and copies the tables from its exported snapshot.
- **Serving.** A ring of the last 5 minutes of commits serves `Subscribe(from_lsn)`, and a copy taken between two commits serves `Snapshot()`. A subscriber older than the ring takes a snapshot.

A `dcs` update may mark an untouched `area` unchanged rather than send it; the Feed keeps the old value.

**Pros:** three slots on the primary however many query nodes run, and nodes boot from a Feed, not the primary. **Cons:** a relay hop and a stateful process; one standby that stops confirming stalls every Feed until it leaves `synchronized_standby_slots`.

### Query Node

A query node holds the counts and directory in memory and answers with no network call (NFR1, NFR10). It boots from a Feed snapshot and subscribes from its LSN. LSNs are positions in the primary's one WAL, so a node can resume on another zone's Feed.

Sketch of the copy:

```rust
/// One replica of the counts. A single apply task writes; request tasks read.
pub struct CountCopy {
    /// item -> counts by DC slot. Write-locked only for a new item or DC;
    /// a query takes the read lock once and clones its rows' Arcs.
    rows: RwLock<HashMap<ItemId, Arc<[AtomicU32]>>>,
    dc_slots: ArcSwap<DcDirectory>,       // dc_id -> slot, open, area, bbox
    /// Commit timestamp (µs, primary clock) of the last fully applied transaction.
    watermark_us: AtomicI64,
    applied_lsn: AtomicU64,
}

pub enum Freshness { Fresh, Degraded, Expired }   // lag ≤ 5 s, ≤ 60 s, > 60 s

impl CountCopy {
    pub fn apply(&self, txn: CommittedTxn);         // cells, then watermark (Release)
    pub fn query(&self, at: LatLng, items: &[ItemId]) -> Result<Answer, Expired>;
}
```

**Concurrency.** The apply task stores cells with `Relaxed` ordering, then the commit timestamp with `Release`. A query loads the watermark with `Acquire` first, so every cell it reads is at least that new. It may see part of a newer transaction; nothing requires cross-item atomicity in an answer (FR2), and NFR6 bounds only age. A query's 100 × K loads and one scan are short CPU work, so it runs inline on the Tokio worker, not through `spawn_blocking`.

**The lag rule.** Lag is the node's clock minus the watermark. Past 5 s the node reports not ready, so the balancer prefers fresh peers (NFR6), but it still answers. Past 60 s it fails queries with `503` (NFR7). Each answer carries the watermark as `as_of`.

```mermaid
sequenceDiagram
    participant P as Primary
    participant F as Feed
    participant Q as Query node
    participant S as Search
    P->>F: pgoutput: begin, row changes, commit with LSN and timestamp
    F->>F: apply, append to ring
    F->>Q: committed transaction
    Q->>Q: store cells, then watermark
    S->>Q: POST /v1/availability with location and items
    Q->>Q: lag check, serving DCs, sum each item's row
    Q-->>S: quantities and as_of
```

**Pros:** no network and no lock per query, and NFR7's cutoff is one comparison. **Cons:** up to 4 GB per node, a custom replica to build, and query uptime tied to the Feed and primary.

### Example

DC 7 and DC 9 serve two customers; DC 7 is nearer, with 1 milk, and DC 9 has 5. Both order 2 milk at once and plan "1 from DC 7, 1 from DC 9". A commits first. B's update on DC 7 re-checks `units >= 1`, finds 0, and B replans: 2 from DC 9. Both succeed, leaving DC 7 at 0 and DC 9 at 2, and query nodes show 2 milk within a second or two.

## Alternatives Considered

### Order store

**Chosen:** One PostgreSQL 17 primary with two synchronous standbys across three zones.

- **Distributed SQL, such as CockroachDB.** Pro: a zone loss heals without an external failover manager, and writes scale out. Con: an order across ranges becomes a distributed commit, lengthening the hot row's hold against NFR15's 10 ms, and its changefeed emits resolved timestamps only after a checkpoint, every 30 s by default, six times NFR6's 5 s. No estimate needs more than one primary.
- **PostgreSQL sharded by DC.** Pro: writes and hot rows spread across primaries. Con: an order spans DCs (FR6), so orders need cross-shard commits, for write scale no estimate needs.

### Order Transaction

**Chosen:** One server-side call with guarded decrements in key order, retried twice, then locked pessimistically.

- **Lock every candidate row first.** Pro: one plan, no retries. Con: each order locks its items at all K serving DCs, so NFR15 holds per metro, not per DC.
- **A client-side Serializable transaction.** Pro: no PL/pgSQL, and the database finds every conflict. Con: each statement is a round trip under lock, and a hot row becomes serialization failures the client retries, a retry storm at NFR15's rate.

### DC choice per unit

**Chosen:** Nearest serving DC first, ties by `dc_id`.

- **Fewest DCs per order.** Pro: fewer pickups per order. Con: it is set cover, NP-hard in general, and no requirement asks for it.

### Query path

**Chosen:** A full in-memory copy on every query node, fed from the store's change stream.

- **Query PostgreSQL hot standbys.** Pro: no custom replica, and standbys report replay lag. Con: 105,000,000 count reads a second at peak (Estimates), growing with K.
- **A sharded key-value cache of counts.** Pro: off the shelf, scales out. Con: a query reads 100 × K keys across every shard, so its p99 is the slowest shard's (NFR1), and with no watermark NFR7's cutoff can't be enforced.
- **Precomputed sums per map cell.** Pro: 100 reads per query, whatever K is. Con: each count change updates every cell its DC covers and each area change rebuilds them, to save work Task 4 expects to fit NFR1 anyway.

### Feed

**Chosen:** One logical slot per zone, relayed to query nodes.

- **A slot per query node.** Pro: no relay hop. Con: each node adds a decoder and a WAL-retaining slot on ordering's primary (NFR9), and each new node copies the tables from it.
- **Polling counts by an update timestamp.** Pro: no replication protocol. Con: a timestamp is set before commit, so a row committing after a poll with an older stamp is missed (NFR6).
- **Debezium into Kafka.** Pro: durable, replayable fan-out. Con: two more clusters on the query path, each an outage for NFR10, and it still holds a slot.

## Failure Modes and Observability

Seven failure modes matter for this design; each names what fails and how it recovers.

- **The primary is down.** Writes return `503` until the failover manager fences it and promotes a standby. Queries fail at 60 s of lag, so a failover over 60 s costs NFR10 too. Slow: orders time out at 800 ms, and Feed lag grows.
- **A standby is down or slow.** Commits proceed on the other (`ANY 1`); with both gone, commits time out and ordering refuses (NFR2 over NFR9). One down also stalls every Feed until the failover manager drops it from `synchronized_standby_slots`, or queries fail at 60 s.
- **A hot count saturates.** Orders queue on its lock and time out with `503`, seen as lock wait and attempt-3 rate.
- **A Feed is down.** Its nodes resume on another Feed by LSN, or snapshot.
- **A query node lags.** Not ready at 5 s, failing at 60 s. With every node past 5 s, the balancer is assumed to keep routing: the degraded mode.
- **An order node's directory is stale.** Past 50 s it refuses orders, visible as that node's `503` rate.
- **A count below 0.** The `CHECK` makes it unreachable; nodes still check applied values and alert (NFR12).

Metrics that track:

- p99 latency and `5xx` rate per call (NFR12).
- `copy_lag_seconds` per node and Feed, and each slot's retained WAL (NFR12).
- `orders_short_total`, and `orders_refused_total` by cause (NFR12, NFR9).
- `place_order_attempts` by attempt, and lock wait per hot count.
- `negative_count_alert` (NFR12, FR12) and `adjustment_clamped_total`.

Debug endpoints that:

- Show a count on the primary beside a node's copy, with the node's lag and LSN.

## Open Questions

1. **How many DCs serve one location?** A query costs 100 × K loads. Current design: assumed K = 30. Near 10,000, a query does a million loads, which Task 4 measures against NFR1.
2. **How many lines does an average order carry?** Current design: assumed 5. At 50 the primary takes 17,500 updates a second, which Task 1 must show it sustains.
3. **Does a repeat key with the same items and another location return the first order?** FR8 compares items only. Current design: assumed yes. If not, the fingerprint adds the location and the repeat is `422`.
4. **Should a set adjustment add back restocks after `checked_at`?** FR14 subtracts orders only. Current design: assumed no, so such a restock is lost from the count. If yes, `apply_stock_op` adds them.
5. **How long are orders kept?** Current design: assumed 30 days, by dropping daily partitions; FR14 needs 24 h.
6. **How are service areas measured?** Current design: assumed great-circle radius, planar polygon, no area across the antimeridian, boundary inside.
7. **Are clocks close?** NFR6's lag and FR14's `checked_at` compare machines' clocks. Current design: assumed within 1 s of the primary's.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order function and hot-row benchmark | `place_order`; benchmark one count at 100 orders/s and 17,500 updates/s, with synchronous standbys (FR5, FR6, FR8, FR12, FR13, NFR2, NFR8, NFR15). | Task 2 |
| 2 | Order store | Primary, two synchronous standbys, failover manager, slot settings, schema; a failover drill timed against 60 s (NFR9, NFR10). | **Failover manager** (external, PostgreSQL has none) |
| 3 | Feed | `pgoutput` consumer, heartbeat, checkpoint, ring, `Subscribe`, `Snapshot` (NFR6, NFR7). | Task 2 |
| 4 | Query node | `CountCopy`, the lag rule, the availability call, a 35,000 queries/s benchmark (FR1, FR2, FR9, NFR1, NFR5, NFR10). | Task 3, Task 5 |
| 5 | DC directory | Geometry, `PUT /v1/dcs`, versioned polling (FR3, NFR11). | Task 2 |
| 6 | Stock calls | `apply_stock_op` for restock, remove and set (FR7, FR10, FR12, FR14). | Task 2 |
| 7 | Order API | Validation, `POST` and `GET /v1/orders`, error mapping (FR4, FR11). | Task 1, Task 5 |
| 8 | Retention | Drop key rows after 25 h and order partitions after 30 days (NFR14). | Task 2 |
| 9 | Metrics and alerts | The metrics and debug endpoints above (NFR12). | Task 4, Task 7 |

## Appendix

**The other tables.**

```sql
CREATE TABLE dcs (
  dc_id int PRIMARY KEY, open bool NOT NULL,
  area jsonb NOT NULL,                        -- {"circle":{lat,lng,m}} or {"polygon":[[lat,lng],...]}
  version bigint NOT NULL UNIQUE);            -- taken from dc_config_version
CREATE TABLE dc_config_version (one bool PRIMARY KEY, v bigint NOT NULL);
CREATE TABLE stock_keys (
  dc_id int, key text, fingerprint bytea, result jsonb, created_at timestamptz,
  PRIMARY KEY (dc_id, key));
CREATE TABLE orders (order_id uuid, created_at timestamptz, lat float8, lng float8, key text)
  PARTITION BY RANGE (created_at);            -- index on order_id in each daily partition
CREATE TABLE feed_heartbeat (feed text PRIMARY KEY, beat_at timestamptz);
CREATE PUBLICATION feed FOR TABLE counts, dcs, feed_heartbeat;
```

**Minor rivals.**

- **Most stock first, for the DC per unit.** It spreads depletion, but nothing asks for that, and it sends units from farther DCs.
- **Reserve, then confirm, for orders.** It gives a payment step a hold to confirm, but payments are out of scope.

## References

- [PostgreSQL 17: Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), the Read Committed re-check the guarded update relies on.
- [PostgreSQL 17: Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), lock release on savepoint rollback and consistent lock order.
- [PostgreSQL 17: Logical Decoding Concepts](https://www.postgresql.org/docs/17/logicaldecoding-explanation.html), slots, exported snapshots, redelivery and failover slots.
- [PostgreSQL 17: Logical Decoding Output Plugins](https://www.postgresql.org/docs/17/logicaldecoding-output-plugin.html), commit order of decoded transactions.
- [PostgreSQL 17: Logical Replication Message Formats](https://www.postgresql.org/docs/17/protocol-logicalrep-message-formats.html), commit LSN and timestamp, and unchanged TOAST values.
- [PostgreSQL 17: Log-Shipping Standby Servers](https://www.postgresql.org/docs/17/warm-standby.html), synchronous and quorum commit.
- [PostgreSQL 17: Failover](https://www.postgresql.org/docs/17/warm-standby-failover.html), failure detection left to external tools, and fencing.
- [Follower reads](../../concepts/follower-reads.md), this repository's note on bounded-stale replica reads.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Peak query reads are 105,000,000 counts/s | NFR5 × FR1's 100 items × K = 30 (assumed) | assumed |
| Worst-case copy is 4 GB | NFR3: 100,000 × 10,000 × 4 B | inferred |
| Query count reads are 60,000 times the order path's count writes | 105,000,000 / 1,750, both assumed | assumed |
| A distributed commit across ranges lengthens a hot row's lock hold | a cross-range commit adds a coordination step before locks release; not measured | inferred |
| A `dcs` update that leaves `area` alone may arrive without it, so the Feed keeps the old value | the pgoutput message-formats row below (`u`) | inferred |
| Peak count updates 1,750/s, worst 17,500/s | NFR4 × 5 lines (assumed); NFR4 × FR4's 50 | assumed |
| One primary sustains 17,500 updates/s with synchronous standbys | none yet; Task 1 benchmark | assumed |
| A hot count allows 10 ms per order; 5 ms keeps it half busy | NFR15: 1 s / 100; utilization 100/s × 5 ms = 0.5 | inferred |
| Hot-row lock hold under 5 ms with a cross-zone synchronous commit | none yet; Task 1 benchmark | assumed |
| Feed volume 175 KB/s peak | 1,750 changes/s × 100 B (assumed) | assumed |
| Order storage 6 GB/day, 180 GB for 30 days | NFR4 × 600 B (assumed) × 30 days (assumed) | assumed |
| 99.99% is about 52.6 min/year | 0.0001 × 365.25 × 86,400 s = 3,156 s | inferred |
| At Read Committed an UPDATE waits for a concurrent updater, then re-evaluates its WHERE on the updated row | https://www.postgresql.org/docs/17/transaction-iso.html, Transaction Isolation, read 11/28/26 | observed |
| Locks taken after a savepoint are released when it is rolled back to; consistent lock order avoids deadlocks; deadlocks are detected and one transaction aborted | https://www.postgresql.org/docs/17/explicit-locking.html, Explicit Locking, read 11/28/26 | observed |
| A PL/pgSQL EXCEPTION block rolls back the block's database changes when it catches an error, and costs more to enter | https://www.postgresql.org/docs/17/plpgsql-control-structures.html, Control Structures, read 11/28/26 | observed |
| Raising inside a BEGIN ... EXCEPTION block releases that attempt's row locks | the two rows above: the block is rolled back like a savepoint | inferred |
| ORDER BY is applied before FOR UPDATE locks, so rows are locked in sort order | https://www.postgresql.org/docs/17/sql-select.html, SELECT, Locking Clause caution, read 11/28/26 ("sorts the result, but might then block trying to obtain a lock") | inferred |
| An inserter that conflicts with an uncommitted insert waits for that transaction to end | https://www.postgresql.org/docs/17/index-unique-checks.html, Index Uniqueness Checks, read 11/28/26 | observed |
| `ON CONFLICT DO NOTHING` waits the same way on an in-flight duplicate key | the row above | inferred |
| Concurrent transactions are decoded in commit order; rolled-back ones are never decoded | https://www.postgresql.org/docs/17/logicaldecoding-output-plugin.html, Output Plugins 47.6.4, read 11/28/26 | observed |
| Slots retain WAL until confirmed; after a crash a slot may resend recent changes; slot creation exports a snapshot | https://www.postgresql.org/docs/17/logicaldecoding-explanation.html, Logical Decoding Concepts, read 11/28/26 | observed |
| Failover slots need `failover`, `sync_replication_slots`, a physical slot and `hot_standby_feedback`; `synchronized_standby_slots` holds logical changes until those standbys confirm | logicaldecoding-explanation.html and https://www.postgresql.org/docs/17/runtime-config-replication.html, read 11/28/26 | observed |
| One stopped standby listed in `synchronized_standby_slots` stalls every Feed | runtime-config-replication.html says logical senders wait for the listed slots | inferred |
| pgoutput Commit carries the commit LSN and commit timestamp; Update carries the new tuple; `u` marks an unchanged TOASTed value not sent | https://www.postgresql.org/docs/17/protocol-logicalrep-message-formats.html, read 11/28/26 | observed |
| A transaction acknowledged before a later commit's timestamp has a smaller commit LSN | commit timestamps are taken as the commit record is written, and an acknowledgment follows its own commit record | assumed |
| `max_replication_slots` and `max_wal_senders` default to 10; `max_slot_wal_keep_size` defaults to unlimited | runtime-config-replication.html, read 11/28/26 | observed |
| Synchronous commit waits for the standby to write the commit to durable storage; `ANY n` is quorum commit; commits may never complete if the synchronous standbys are gone | https://www.postgresql.org/docs/17/warm-standby.html, Synchronous Replication, read 11/28/26 | observed |
| PostgreSQL provides no failure detection or failover; a promoted standby needs the old primary fenced | https://www.postgresql.org/docs/17/warm-standby-failover.html, Failover, read 11/28/26 | observed |
| CockroachDB resolved timestamps emit only after a checkpoint; `min_checkpoint_frequency` defaults to 30 s | https://docs.cockroachlabs.com/docs/stable/create-changefeed, CREATE CHANGEFEED, read 11/28/26 | observed |
| A consistent leader read costs a round trip; a stale local read is about one millisecond | concepts/follower-reads.md:7 | observed |
| Versions taken under `dc_config_version`'s row lock commit in version order | the row lock is held until commit (explicit-locking.html) | inferred |
| LSNs are positions in the primary's one WAL, shared across slots and preserved by promotion | none yet; check in Task 3's failover drill | assumed |
| The balancer keeps routing when every node is not ready | none yet; depends on the balancer chosen | assumed |
| A 10,000-box scan and 100 × K loads fit NFR1 | none yet; Task 4 benchmark | assumed |
| Node clocks stay within 1 s of the primary | none yet; measure clock offset in production | assumed |
| The scoping record has no open questions | design-doc/delivery-service/scoping.md, Open questions table, empty | observed |

## Revision log

- R0: first draft.

## Objection responses
