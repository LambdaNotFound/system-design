# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A local delivery service promises items within 1 hour from inventory across its Distribution Centers (DCs). Nothing is live today (NFR13): counts arrive through restocks, DCs supply their service areas and open status, search asks what can reach a location, and fulfillment reads orders by ID.

## Problem Statement

Search asks 35,000 times a second at peak (NFR5) for up to 100 items (FR1), each summed across serving DCs (FR2), within 100 ms at p99 (NFR1). Orders are 100 times rarer (NFR4) but take units across up to 50 items and several DCs atomically, never selling a unit twice (NFR2), up to 100 a second on one item at one DC (NFR15). The forcing question is how to keep a strongly consistent copy for orders and a bounded-stale one for queries, whose lag queries can measure and enforce (NFR6, NFR7).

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
| FR8 | An order carries a key the client picks, and a repeat of a successful order's key with the same items within its retention (NFR14) returns that order and never creates a second one, whatever location the repeat carries. |
| FR9 | An item that no serving DC has ever stocked has quantity 0, as does every item at a location no DC serves, and neither case is an error. |
| FR10 | A restock or an adjustment carries a key the DC picks, and a repeat with the same key within its retention (NFR14) is never applied twice. |
| FR11 | Anyone holding an order's ID can read the order (its items, their units, and the DC each unit comes from) as soon as placing it has returned success. |
| FR12 | No adjustment or order ever takes a DC's count of an item below 0. |
| FR13 | A repeat of a failed order's key with the same items tries the order again, and any order key reused with different items is rejected with an error; "the same items" means the same item IDs with the same quantities, and the location is not compared. |
| FR14 | An adjustment that sets a count carries the time of its stock check, and before setting it the system subtracts the units that orders took after that time and adds the units that restocks added after that time. |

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
| NFR16 | **Order retention.** An order stays readable by its ID (FR11) for at least 30 days after it is placed. |
| NFR17 | **Serving density.** A location is served by about 10 DCs at most (assumed). |
| NFR18 | **Order size.** An order holds 5 distinct items on average (assumed); FR4's 50 remains the limit. |

### Out of Scope

- Payments and purchases. An order allocates units; checkout charges.
- Driver routing and deliveries. The 1-hour reach arrives as the service area (FR3).
- Search and catalog APIs. Callers bring item IDs (FR9).
- Cancellations and returns. No call gives units back (FR7).
- Pushing orders to fulfillment. Fulfillment reads orders by ID (FR11).
- Turning an address into coordinates. Calls take latitude and longitude (FR1, FR4).
- Privacy, security and authentication. Anyone holding an order ID can read it (FR11).
- Disaster recovery. The store survives one zone's loss (NFR9), not a region's.

## Estimates

NFR4, NFR5, NFR17 and NFR18 are assumed, so every result from them is. K, the number of DCs serving one location, is about 10 at most (NFR17).

- **Query reads.** 35,000 queries/s × 100 items × 10 DCs = 35,000,000 count reads/s at peak, 20,000 times the order path's 1,750 writes, so queries read local memory, not the store.
- **Copy size.** NFR3's worst case is 100,000 items × 10,000 DCs × 4 bytes = 4 GB, so every query node holds a full copy and no query fans out.
- **Order writes.** 350 orders/s × 5 items (NFR18) = 1,750 count updates/s at peak; the worst case, 50 lines each, is 17,500. So the store is one PostgreSQL primary, not a sharded one, if Task 1's benchmark confirms the worst case.
- **Hot row budget.** NFR15's 100 orders/s on one count leaves 10 ms per order. A lock hold under 5 ms keeps the row half busy, so an order is one server-side call (fallback: Open Question 8).
- **Order storage.** 10,000,000 orders/day × 600 bytes (assumed) = 6 GB/day, 186 GB over 31 daily partitions (NFR16's 30 days and the day filling), so orders are partitioned by day and retention drops partitions.
- **Downtime budget.** 0.01% of 365.25 × 86,400 s = 3,156 s a year each for NFR9 and NFR10, which one failover waiting for a person spends, so failover is automatic.

## Proposed Solution

### Overview

This RFC defines a service with two paths over one PostgreSQL 17 cluster: orders take units in one server-side transaction on the primary, and queries sum counts from an in-memory copy on each query node, fed by the store's logical change stream and never served past 60 s of lag. The primary has two synchronous standbys across three zones and an external failover manager that never lets it commit unreplicated. Four conditions bound this: a failover over 59 s fails queries too (Failure Modes), NFR15 rests on Task 1's hot-row benchmark (Open Question 8), NFR6 on clocks within 1 s (Open Question 7), and NFR6 and NFR7's degraded mode on the balancer (Open Question 9).

Orders, stock calls and queries take these paths:

*Diagram: three zones in one region. Order nodes call the primary in zone A, which replicates synchronously to standbys in B and C, beside the failover manager. A Feed per zone holds a slot on the primary and streams to its zone's query nodes. Arrows: checkout and DCs to order node; order node to primary (one call per order); primary to Feed (pgoutput); Feed to query node (snapshot, changes); search to query node. Label the 59 s cutoff.*

- **Order node:** stateless Rust, every write and every order read.
- **Order store:** PostgreSQL 17, the source of truth.
- **Feed:** one per zone, the store's only change-stream consumer.
- **Query node:** Rust, counts and DC directory in memory.
- **Failover manager:** external, promotes a standby (Failover).

### API

JSON over HTTPS; nothing pages, as answers hold at most 100 items.

- `POST /v1/availability` with `lat`, `lng`, `item_ids` (≤ 100) returns each item's `quantity` and the answer's `as_of` (FR1, FR2, FR9).
- `POST /v1/orders` with `key`, `lat`, `lng`, `items` (≤ 50 distinct, quantity 1 to 10) returns `201` and the order (FR4, FR6); a repeated item ID is `400`. A committed key with the same items, whatever its location, returns `200` and the stored order (FR8). A shortage is `409 SHORT`, naming each short item with its available units, and leaves the key free (FR5, FR13). A key reused with other items or quantities is `422 KEY_REUSED`; the location is never compared (FR13). With no synchronous standby replying, the attempt is `503 REFUSED` and takes nothing, leaving an earlier unconfirmed one open (NFR2). Past the deadline it is `503 UNCONFIRMED`: it may hold units, and the client settles it by retrying the key within NFR14 (FR8, FR13); unsettled, its units stay taken until a set adjustment.
- `GET /v1/orders/{order_id}` reads the primary (FR11). Its ID came from a `201` or `200`, both durable on a standby, so it needs no wait.
- `POST /v1/dcs/{dc_id}/restocks` with `key` and `lines` of `item_id` and `units` (FR7). A repeat changes nothing and returns `200`; the same key with other lines is `422` (FR10).
- `POST /v1/dcs/{dc_id}/adjustments` with `key`, `checked_at` and `lines` of `remove: n` or `set: n` returns each resulting count and whether it was clamped (FR7, FR12, FR14), with keys as for restocks.
- `PUT /v1/dcs/{dc_id}` with `revision`, `open` and `area` (center and radius in meters, or a polygon) creates or replaces a DC's inputs (FR3). A `revision` not above the stored one changes nothing, so a delayed retry can't undo a newer `PUT`.

Only `5xx` count as errors for NFR9, NFR10 and NFR12; other codes are answers.

### Data model and storage

The access patterns, most frequent first:

1. Sum one item's counts over a set of DCs, 3,500,000 items/s (Query Node).
2. Check and decrement up to 50 × K counts by `(dc_id, item_id)`, atomically.
3. Find a key and its result: order keys globally, stock keys per DC.
4. Sum units orders took from, and restocks added to, one `(dc_id, item_id)` after a time (FR14).
5. Read one order by ID (FR11), and DC inputs changed since a version.

Pattern 2 needs multi-row atomicity under row locks and pattern 1 a commit-ordered change stream, so the store is PostgreSQL 17: logical decoding emits committed transactions in commit order, and synchronous replication puts each acknowledged commit on a second zone's disk (NFR2, NFR9). Sketch of the tables orders touch (the rest are in the Appendix):

```sql
CREATE TABLE counts (
  dc_id int, item_id text,
  units int NOT NULL CHECK (units >= 0),      -- FR12: a violating statement aborts
  PRIMARY KEY (dc_id, item_id));              -- also the global lock order
CREATE TABLE order_keys (
  key text PRIMARY KEY, fingerprint bytea,    -- sha256 of sorted (item_id, qty), no location (FR13)
  order_id uuid, created_at timestamptz);
CREATE TABLE order_allocations (order_id uuid, dc_id int, item_id text, units int,
  created_at timestamptz) PARTITION BY RANGE (created_at);   -- daily, like orders
CREATE INDEX ON order_allocations (dc_id, item_id, created_at);   -- FR14
```

A missing count row is 0 (FR9). Items need no registry; a DC exists from its first `PUT`.

### DC Directory

Both node kinds find serving DCs in an in-memory directory of each DC's `open` flag and area (FR3): a scan of 10,000 bounding boxes, then a radius or polygon test (Open Question 6).

Each `PUT` takes the next `dc_config_version` under that row's lock, so versions commit in order and reach both kinds within 1 minute (NFR11):

- **Order nodes** poll `SELECT now(), ... FROM dcs WHERE version > $last` every 10 s and stamp the directory with that `now()`. Past a 50 s stamp they refuse orders with `503 REFUSED` (NFR2), so a change committed at t reaches orders by t + 50 s.
- **Query nodes** take `dcs` from the Feed under the counts' lag rule (NFR7, NFR11).

### Order Transaction

The order node validates the request, checks its directory stamp, sorts serving DCs nearest first (ties by `dc_id`), and makes one autocommit call, `SELECT place_order(...)`. A shortage or key mismatch raises an error, which rolls back the key row too, so a failed key stays free (FR13).

Phases inside the call (its signature is in the Appendix):

```text
0. check: raise REFUSED unless a quorum standby's reply_time is under 3 s old.
1. key:   INSERT INTO order_keys ON CONFLICT DO NOTHING; an in-flight duplicate
          waits for it to end. Same fingerprint: touch the key row, so the call
          waits for a standby, and return the stored order (FR8). Different:
          raise KEY_REUSED (FR13).
2. plan:  read counts unlocked; fill each item nearest DC first (FR6), or raise
          SHORT (FR5).
3. take:  in a BEGIN ... EXCEPTION block, for each planned (dc_id, item_id, n) in
          key order: UPDATE counts SET units = units - n WHERE ... AND units >= n.
          A miss raises in the block, undoing the attempt and its locks; go to 2.
4. last:  attempt 3 locks the candidate rows with ORDER BY dc_id, item_id
          FOR UPDATE, plans on locked values and updates. Nothing can miss.
5. write: insert the order and its allocations; return the order.
```

**Why the guarded update is safe.** At Read Committed, an `UPDATE` whose row a concurrent transaction changed waits for it to end, then re-checks `units >= n` on the committed version, so no unit is taken twice (NFR2); the `CHECK` backs FR12.

**Why sorted order.** Every writer to `counts` locks rows in `(dc_id, item_id)` order, so no wait cycle forms.

**MVP choice: optimistic first, pessimistic last.** Attempts 1 and 2 lock only the rows an order takes, keeping NFR15 per DC (Alternatives); attempt 3 bounds the retries.

**Timeout.** PostgreSQL disables `statement_timeout` (800 ms) before commit, so it doesn't bound the synchronous wait. On its own 900 ms deadline (NFR8) or a lost connection, the order node sends a cancel and returns `503 UNCONFIRMED` (NFR2 over NFR9). A cancel either rolls back execution or ends the synchronous wait with the commit on the primary alone, and releases the locks. A same-key retry returns that order only once a standby holds it, since a standby that flushed phase 1's touch holds every earlier commit; else it tries again (FR8, FR13). Standbys report each second (`wal_receiver_status_interval`), so phase 0 narrows the both-standbys-gone case to 3 s, allowing 1 s of clock offset.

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

**Pros:** multi-DC atomicity with no distributed commit, and a hot row locked only for in-database work and one commit. **Cons:** write scale ends at one machine, the logic lives in PL/pgSQL beside the Rust service, and the hot-row bound rests on cross-zone commit latency.

### Stock Calls

A restock or an adjustment is one call, `apply_stock_op`, with order-style keys scoped per DC that store the result a repeat returns (FR10). Lines apply in `item_id` order.

- **Restock:** `INSERT ... ON CONFLICT (dc_id, item_id) DO UPDATE SET units = counts.units + n`, logging the line to `restock_lines` in the same transaction (FR7, FR14).
- **Remove:** `units = greatest(units - n, 0)`, clamped and reported (FR12).
- **Set:** create the row at 0 if missing, so a first restock queues behind it, then lock it `FOR UPDATE`, waiting out orders and restocks holding it. Sum the row's `order_allocations.units` (taken) and `restock_lines.units` (added) with `created_at > checked_at`, and store `greatest(n - taken + added, 0)` (FR14, FR12). A `checked_at` over 24 h old or 5 s ahead of the primary's clock is `400`.

Clamping, not rejecting, keeps the count from staying above the shelf (NFR2).

### Failover

PostgreSQL detects no failures, so an external manager promotes a standby (NFR9). The assumed choice is Patroni in quorum mode with `synchronous_mode_strict`; any manager needs three properties:

- **Never asynchronous.** The synchronous set never empties, so with both standbys gone ordering refuses (NFR2 over NFR9); Patroni's non-strict default would accept unreplicated writes.
- **Promote only a holder of every acknowledged commit.** That is the one with the highest flushed LSN among the standbys that could have acknowledged one; a standby dropped from the set counts until the other flushes past the primary's WAL position at the drop. If the manager can't read them all, it promotes none (NFR2).
- **Fence first.** Patroni demotes a primary that loses its leader lock before promoting another.

With Patroni's defaults (`ttl` 30 s, `loop_wait` 10 s), a lost primary is replaced in about 40 s, inside the 59 s query cutoff (Task 2's drill).

### Feed

Query nodes need every committed change to counts and DCs, in commit order, with a measurable lag (NFR6, NFR7). Each zone's Feed holds a logical slot on the primary, decoding the `feed` publication with `pgoutput`.

- **Lag clock.** Each commit carries the primary's commit timestamp, and each Feed updates its `feed_heartbeat` row every 500 ms, so the watermark moves at least that often. A transaction acknowledged before a commit's timestamp has a smaller LSN, so applying that commit implies applying the transaction.
- **Hold-back.** A Feed applies a commit only once some `quorum` standby's `flush_lsn` (`pg_stat_replication`, polled every 100 ms) passes it. Promotion takes the highest flushed standby (Failover), so no promoted standby trails a Feed, and one slow or stopped standby holds no Feed back; `synchronized_standby_slots` stays empty (Alternatives).
- **Failover.** Slots are created with `failover = true` and standbys run `sync_replication_slots`, so after a promotion a Feed resumes from its LSN, skipping replays; a standby skips syncing a slot ahead of its own WAL. As a backstop the Feed reads the new timeline's switch point with `TIMELINE_HISTORY`, and past it re-snapshots, as must its subscribers past it.
- **Restart.** Every 60 s a Feed saves its copy and applied LSN, then confirms that LSN to the slot. With no file, or its slot missing or `lost`, it recreates its zone's slot and copies the tables from the exported snapshot. `max_slot_wal_keep_size` caps a slot at one hour of Task 1's peak WAL, alerting at half.

**Pros:** three slots on the primary however many query nodes run, and nodes boot from a Feed. **Cons:** a relay hop, a stateful process, and up to 100 ms of hold-back on every change.

### Query Node

A query node answers from memory, with no network call (NFR1, NFR10). It boots from a Feed snapshot and subscribes from its LSN, which any zone's Feed can resume.

Sketch of the copy:

```rust
/// One replica of the counts. A single apply task writes; request tasks read.
pub struct CountCopy {
    /// item -> counts by DC slot, 10,000 per row (NFR3), so a new DC takes a free
    /// slot; write-locked only for a new item.
    rows: RwLock<HashMap<ItemId, Arc<[AtomicU32]>>>,
    dc_slots: ArcSwap<DcDirectory>,       // dc_id -> slot, open, area, bbox
    /// Commit timestamp (µs, primary clock) of the last fully applied transaction.
    watermark_us: AtomicI64,
    applied_lsn: AtomicU64,
}

pub enum Freshness { Fresh, Degraded, Expired }   // lag ≤ 2.5 s, ≤ 59 s, > 59 s

impl CountCopy {
    pub fn apply(&self, txn: CommittedTxn);         // cells, then watermark (Release)
    pub fn query(&self, at: LatLng, items: &[ItemId]) -> Result<Answer, Expired>;
}
```

**Concurrency.** The apply task stores cells with `Relaxed` ordering, then the commit timestamp with `Release`. A query loads the watermark with `Acquire` first, so every cell it reads is at least that new; it may see part of a newer transaction, which FR2 and NFR6 allow. Its 100 × K loads are short, so it runs inline on the Tokio worker.

**The lag rule.** Lag is the node's clock minus the watermark. Past 2.5 s it reports not ready, and a 1 s readiness probe plus 0.5 s for the balancer to act drop it before its true lag passes 5 s (NFR6; Appendix). It still answers, for NFR7's degraded mode: when no node is ready, the balancer routes to all (Open Question 9). Past 59 s it fails queries with `503` (NFR7). Each answer carries the watermark as `as_of`.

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

**Pros:** no network and no lock per query, and NFR7's cutoff is one comparison. **Cons:** up to 4 GB per node, and a custom replica to build.

### Example

DC 7 and DC 9 serve customers A and B; DC 7 is nearer, with 1 milk, and DC 9 has 5. Both order 2 milk, each planning 1 from each DC. A commits first; B's update on DC 7 re-checks `units >= 1`, finds 0, and B replans: 2 from DC 9. Both succeed.

## Alternatives Considered

### Order store

**Chosen:** One PostgreSQL 17 primary with two synchronous standbys across three zones.

- **Distributed SQL, such as CockroachDB.** Pro: a zone loss heals without an external failover manager, and writes scale out. Con: an order across ranges becomes a distributed commit, lengthening the hot row's hold against NFR15's 10 ms, for write scale no estimate needs; the failover manager already covers a zone loss.
- **PostgreSQL sharded by DC.** Pro: writes and hot rows spread across primaries. Con: an order spans DCs (FR6), so orders need cross-shard commits, for write scale no estimate needs.

### Order Transaction

**Chosen:** One server-side call with guarded decrements in key order, retried twice, then locked pessimistically.

- **Lock every candidate row first.** Pro: one plan, no retries. Con: each order locks its items at all K serving DCs, so NFR15 holds per metro, not per DC.
- **A client-side Serializable transaction.** Pro: no PL/pgSQL, and the database finds every conflict. Con: each statement is a round trip under lock, and a hot row becomes a retry storm of serialization failures at NFR15's rate.

### Query path

**Chosen:** A full in-memory copy on every query node, fed from the store's change stream.

- **Query PostgreSQL hot standbys.** Pro: no custom replica, and standbys report replay lag. Con: 35,000,000 count reads a second at peak (Estimates), growing with K.
- **A sharded key-value cache of counts.** Pro: off the shelf, scales out. Con: a query reads 100 × K keys across every shard, so its p99 is the slowest shard's (NFR1), and with no watermark NFR7's cutoff can't be enforced.

### Feed

**Chosen:** One logical slot per zone, relayed to query nodes.

- **A slot per query node.** Pro: no relay hop. Con: each node adds a decoder and a WAL-retaining slot on ordering's primary (NFR9) and copies the tables from it.
- **Hold back with `synchronized_standby_slots`.** Pro: built in, no poll. Con: it waits for every listed slot, so one slow standby stalls every Feed toward the 59 s cutoff (NFR10), and Patroni doesn't maintain the list.

## Failure Modes and Observability

Eight failure modes matter; each names what fails and how it recovers.

- **The primary is down.** Writes return `503` until the manager fences it and promotes a standby, in about 40 s (Failover). Queries fail at 59 s of lag, so a longer failover costs NFR10 too. Slow: orders hit the deadline, and Feed lag grows.
- **A standby is down or slow.** Commits and Feeds proceed on the other (`ANY 1`, hold-back). With both gone or slow, orders are refused or unconfirmed (API; NFR2 over NFR9) and Feeds stall, degrading queries.
- **The failover manager is down or slow.** Losing its consensus store, Patroni demotes the primary unless `failsafe_mode`, assumed on, reaches every member; then it is "The primary is down". A slow one stretches failover toward the 59 s cutoff.
- **A hot count saturates.** Orders queue on its lock and get `503`, seen as lock wait and attempt-3 rate.
- **A Feed is down.** Its nodes resume on another Feed by LSN, or snapshot.
- **A query node lags.** It leaves the balancer at 2.5 s and fails queries at 59 s (Query Node).
- **An order node's directory is stale.** Past 50 s it refuses orders, seen as that node's `503` rate.
- **A count below 0.** The `CHECK` forbids it; nodes still check applied values and alert (NFR12).

Metrics that track:

- p99 latency and `5xx` rate per call (NFR12).
- `copy_lag_seconds` per node and Feed, and retained WAL per slot (NFR12).
- `orders_short_total`, and `orders_refused_total` by cause, `unconfirmed` apart (NFR12, NFR9).
- `place_order_attempts` by attempt, and lock wait per hot count.
- `negative_count_alert` (NFR12, FR12).

## Open Questions

6. **How are service areas measured?** Current design: assumed great-circle radius, planar polygon, no area across the antimeridian, boundary inside.
7. **Are clocks close?** The lag rule and FR14's `checked_at` compare clocks. Current design: assumed within 1 s of the primary's. A larger offset lowers the 2.5 s and 59 s thresholds by the difference.
8. **Does a hot row's lock hold fit 5 ms?** It spans the order's later writes and a cross-zone synchronous commit. Current design: assumed yes (Task 1). If not, a hot count splits into four rows keyed `(dc_id, item_id, stripe)`, a quarter of NFR15's rate each by key hash, still locked in key order and summed to one count for FR14 and the copy (Appendix).
9. **Does the query balancer drop a not-ready node within 1.5 s, and route to every node when none is ready?** NFR6 needs the first; a slower drop lowers the 2.5 s threshold by the excess only with margin over normal lag, about 1.6 s. NFR7's degraded mode needs the second, which Envoy gives with a panic threshold below one node's share, so at most 100 nodes per priority level (it truncates to 1%), and `fail_traffic_on_panic` false. Current design: assumed yes (Task 4). Failing either, readiness tracks only the 59 s cutoff, and past 2.5 s a node returns a retryable `503` unless its Feed's keepalive shows the Feed past 2.5 s too.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order function and hot-row benchmark | `place_order`; benchmark one count at 100 orders/s, and the primary at 1,750 and 17,500 updates/s (FR5, FR6, FR8, FR12, FR13, NFR2, NFR8, NFR15, NFR18). | Task 2 |
| 2 | Order store | Primary, standbys, a manager with Failover's three properties, slots, schema; drills timed against 59 s, one with a standby's disk slowed (NFR2, NFR9, NFR10). | **Failover manager** (external, PostgreSQL has none) |
| 3 | Feed | `pgoutput` consumer, hold-back, heartbeat, checkpoint, switch-point check, ring, `Subscribe`, `Snapshot` (NFR6, NFR7). | Task 2 |
| 4 | Query node | `CountCopy`, lag rule, not-ready removal within 1.5 s, panic routing, availability call, a 35,000 queries/s benchmark at 10 serving DCs (FR1, FR2, FR9, NFR1, NFR5, NFR10, NFR17). | Task 3, Task 5 |
| 5 | DC directory | Geometry, `PUT /v1/dcs`, versioned polling (FR3, NFR11). | Task 2 |
| 6 | Stock calls | `apply_stock_op` for restock, remove and set, and the restock log (FR7, FR10, FR12, FR14). | Task 2 |
| 7 | Order API | Validation, `POST` and `GET /v1/orders`, the 900 ms deadline and cancel, `REFUSED` and `UNCONFIRMED`; success is the call's `ReadyForQuery` with no error, and a "committed locally" warning is `UNCONFIRMED` (FR4, FR11, NFR8). | Task 1, Task 5 |
| 8 | Retention | Drop key rows after 25 h, restock partitions 25 h after their day ends, and order partitions 30 days after their day ends (NFR14, NFR16, FR14). | Task 2 |
| 9 | Metrics and alerts | The metrics and alert above (NFR12). | Task 4, Task 7 |

## Appendix

**The `place_order` contract.**

```sql
-- Returns the order as jsonb. Raises SHORT (detail: short items) or KEY_REUSED.
place_order(p_key text, p_fingerprint bytea, p_lat float8, p_lng float8,
            p_dcs int[],                  -- serving DCs, nearest first (FR3, FR6)
            p_items text[], p_qty int[])  -- distinct items, quantity 1..10 (FR4)
  RETURNS jsonb
```

**The other tables.**

```sql
CREATE TABLE dcs (
  dc_id int PRIMARY KEY, open bool NOT NULL,
  revision bigint NOT NULL,                   -- DC-supplied; a PUT applies only above it
  area jsonb NOT NULL,                        -- {"circle":{lat,lng,m}} or {"polygon":[[lat,lng],...]}
  version bigint NOT NULL UNIQUE);            -- taken from dc_config_version
CREATE TABLE dc_config_version (one bool PRIMARY KEY, v bigint NOT NULL);
CREATE TABLE stock_keys (
  dc_id int, key text, fingerprint bytea, result jsonb, created_at timestamptz,
  PRIMARY KEY (dc_id, key));
CREATE TABLE orders (order_id uuid, created_at timestamptz, lat float8, lng float8, key text)
  PARTITION BY RANGE (created_at);            -- index on order_id in each daily partition
CREATE TABLE restock_lines (dc_id int, item_id text, units int, created_at timestamptz)
  PARTITION BY RANGE (created_at);            -- daily; index (dc_id, item_id, created_at) (FR14)
CREATE TABLE feed_heartbeat (feed text PRIMARY KEY, beat_at timestamptz);
CREATE PUBLICATION feed FOR TABLE counts, dcs, feed_heartbeat;
```

**The lag budget.**

```text
not ready:  5 s (NFR6) - 1 s clock offset - 1 s probe interval - 0.5 s balancer = 2.5 s
cutoff:     60 s (NFR7) - 1 s clock offset = 59 s
normal lag: 0.5 s heartbeat + 0.1 s hold-back poll + 1 s clock offset ahead < 2.5 s
```

**Feed serving.** A ring of the last 5 minutes of commits serves `Subscribe(from_lsn)`; a copy taken between commits serves `Snapshot()` to older subscribers.

**A `dcs` update without `area`.** pgoutput omits an unchanged TOASTed value (`u`), so the Feed keeps the old `area`.

**Hot-count stripes (Open Question 8).** An order fills from the stripe its key hashes to, wrapping, and runs only the updates in key order; a set adjustment locks all four and spreads its result; the Feed sends their sum, so FR14's logs and the copy keep one count.

**Minor rivals.**

- **Fewest DCs per order, for the DC per unit.** Fewer pickups per order, but it is set cover, NP-hard in general, and no requirement asks for it.
- **Most stock first, for the DC per unit.** It spreads depletion, but nothing asks for that, and it sends units from farther DCs.
- **Reserve, then confirm, for orders.** It gives a payment step a hold to confirm, but payments are out of scope.
- **Precomputed sums per map cell, for queries.** 100 reads per query whatever K is, but each count change updates every cell its DC covers, to save work Task 4 expects to fit NFR1.
- **Debezium into Kafka, for the Feed.** Durable, replayable fan-out, but two more clusters on the query path, each an outage for NFR10, and it still holds a slot.
- **Polling counts by an update timestamp, for the Feed.** No replication protocol, but a timestamp is set before commit, so a row committing after a poll with an older stamp is missed (NFR6).

## References

- [PostgreSQL 17: Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), the Read Committed re-check the guarded update relies on.
- [PostgreSQL 17: Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), lock release on savepoint rollback and consistent lock order.
- [PostgreSQL 17: Logical Decoding Concepts](https://www.postgresql.org/docs/17/logicaldecoding-explanation.html), slots, exported snapshots, redelivery and failover slots.
- [PostgreSQL 17: Logical Decoding Output Plugins](https://www.postgresql.org/docs/17/logicaldecoding-output-plugin.html), commit order of decoded transactions.
- [PostgreSQL 17: Logical Replication Message Formats](https://www.postgresql.org/docs/17/protocol-logicalrep-message-formats.html), commit LSN and timestamp, and unchanged TOAST values.
- [PostgreSQL 17: Log-Shipping Standby Servers](https://www.postgresql.org/docs/17/warm-standby.html), synchronous and quorum commit.
- [PostgreSQL 17: Failover](https://www.postgresql.org/docs/17/warm-standby-failover.html), failure detection left to external tools, and fencing.
- [PostgreSQL 17: Streaming Replication Protocol](https://www.postgresql.org/docs/17/protocol-replication.html), `TIMELINE_HISTORY` and timeline switch points.
- [PostgreSQL 17: pg_replication_slots](https://www.postgresql.org/docs/17/view-pg-replication-slots.html), `wal_status` and slot invalidation.
- [PostgreSQL `postgres.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/tcop/postgres.c#L2803-L2810), `statement_timeout` disabled before commit.
- [PostgreSQL `syncrep.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/replication/syncrep.c#L300-L324), a cancelled synchronous wait leaves the commit local.
- [PostgreSQL 17: Monitoring Database Activity](https://www.postgresql.org/docs/17/monitoring-stats.html), `pg_stat_replication`'s `flush_lsn`, `reply_time` and `sync_state`, which the Feed hold-back and phase 0 read.
- [PostgreSQL `slotsync.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/replication/logical/slotsync.c#L654-L662), a standby skips syncing a slot ahead of its WAL.
- [PostgreSQL `slot.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/replication/slot.c#L2706-L2759), `synchronized_standby_slots` waits for every listed slot.
- [Envoy: Panic threshold](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/panic_threshold), routing to every host when too few are healthy (Open Question 9).
- [Envoy: Cluster configuration](https://www.envoyproxy.io/docs/envoy/latest/api-v3/config/cluster/v3/cluster.proto), `healthy_panic_threshold` truncated to 1%, 0% disabling panic, and `fail_traffic_on_panic` (Open Question 9).
- [tokio-postgres `client.rs`](https://github.com/sfackler/rust-postgres/blob/6c161e3226c0ca0f18f665610cbeb09862fe2f4b/tokio-postgres/src/client.rs#L299-L366), `query_one` waits for `ReadyForQuery` (Task 7).
- [Patroni: Replication modes](https://patroni.readthedocs.io/en/latest/replication_modes.html), strict and quorum synchronous modes.
- [Patroni: DCS Failsafe Mode](https://patroni.readthedocs.io/en/latest/dcs_failsafe_mode.html), demotion when the consensus store is lost.
- [Patroni: Dynamic Configuration](https://patroni.readthedocs.io/en/latest/dynamic_configuration.html), `ttl` and `loop_wait` defaults.
- [Follower reads](../../concepts/follower-reads.md), this repository's note on bounded-stale replica reads.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Peak query reads are 35,000,000 counts/s | NFR5 × FR1's 100 items × NFR17's 10 DCs, both assumed | assumed |
| Worst-case copy is 4 GB | NFR3: 100,000 × 10,000 × 4 B | inferred |
| Rows of 10,000 DC slots let a new DC take a free slot without regrowing any row, at 40 KB per stocked item and at most 4 GB | NFR3's 10,000 DCs × 4 B = 40 KB; × 100,000 items = 4 GB, the row above | inferred |
| Query count reads are 20,000 times the order path's count writes | 35,000,000 / 1,750, both assumed | assumed |
| A distributed commit across ranges lengthens a hot row's lock hold | a cross-range commit adds a coordination step before locks release; not measured | inferred |
| A `dcs` update that leaves `area` alone may arrive without it, so the Feed keeps the old value | the pgoutput message-formats row below (`u`) | inferred |
| Peak count updates 1,750/s, worst 17,500/s | NFR4 × NFR18's 5 items, both assumed; NFR4 × FR4's 50 | assumed |
| One primary sustains 17,500 updates/s with synchronous standbys | none yet; Task 1 benchmark | assumed |
| A hot count allows 10 ms per order; 5 ms keeps it half busy | NFR15: 1 s / 100; utilization 100/s × 5 ms = 0.5 | inferred |
| Hot-row lock hold under 5 ms with a cross-zone synchronous commit | none yet; Task 1 benchmark | assumed |
| Order storage 6 GB/day, 186 GB over 31 daily partitions | NFR4 × 600 B (assumed) = 6 GB; × (NFR16's 30 days + 1 partition filling) | assumed |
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
| `synchronized_standby_slots` waits until every listed slot's `restart_lsn` passes the position; it has no `ANY` form, so one slow listed standby stalls every Feed | https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/replication/slot.c#L2706-L2759 (`StandbySlotsHaveCaughtup`) and runtime-config-replication.html, read 11/28/26 | observed |
| `synchronized_standby_slots` is reloadable (`PGC_SIGHUP`) | https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/utils/misc/guc_tables.c#L4719, read 11/28/26 | observed |
| `synchronized_standby_slots` is highly recommended, not required, for failover slots; the requirements are a physical slot, `hot_standby_feedback`, `sync_replication_slots` and `dbname` | logicaldecoding-explanation.html, section 47.2.3, read 11/28/26 | observed |
| Patroni maintains `synchronous_standby_names` and never mentions `synchronized_standby_slots`; `maximum_lag_on_syncnode` defaults to -1, no swap of a lagging synchronous standby | replication_modes.html and dynamic_configuration.html, read 11/28/26; no match for `synchronized_standby_slots` in https://raw.githubusercontent.com/patroni/patroni/master/docs/releases.rst, fetched 11/28/26 | observed |
| A standby skips syncing a failover slot whose confirmed LSN is ahead of its own flushed WAL | https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/replication/logical/slotsync.c#L654-L662, read 11/28/26 | observed |
| `pg_stat_replication` gives each standby's `flush_lsn`, `reply_time` (the standby's send time of its last reply) and `sync_state` (`async`, `potential`, `sync`, `quorum`) | https://www.postgresql.org/docs/17/monitoring-stats.html, pg_stat_replication, read 11/28/26 | observed |
| No promoted standby trails a Feed | a Feed applies only what some `quorum` standby flushed (Feed, Hold-back); promotion takes the highest flushed among the standbys that could have acknowledged (Failover), which includes every `quorum` standby | inferred |
| One slow or stopped standby doesn't hold Feeds back | the hold-back takes the most advanced `quorum` standby, and `ANY 1` keeps the other committing | inferred |
| A standby reports at least every `wal_receiver_status_interval`, and on every write or flush change | runtime-config-replication.html, read 11/28/26 | observed |
| Phase 0's 3 s bound passes any standby reporting every 1 s | 1 s interval + 1 s clock offset (assumed, `reply_time` is the standby's clock) + 1 s margin | assumed |
| Normal measured lag stays under 2.5 s | 0.5 s heartbeat + 0.1 s hold-back poll + a flush of a few ms (assumed) + 1 s clock offset ahead (assumed) = about 1.6 s | assumed |
| pgoutput Commit carries the commit LSN and commit timestamp; Update carries the new tuple; `u` marks an unchanged TOASTed value not sent | https://www.postgresql.org/docs/17/protocol-logicalrep-message-formats.html, read 11/28/26 | observed |
| A transaction acknowledged before a later commit's timestamp has a smaller commit LSN | commit timestamps are taken as the commit record is written, and an acknowledgment follows its own commit record | assumed |
| `max_replication_slots` and `max_wal_senders` default to 10; `max_slot_wal_keep_size` defaults to unlimited | runtime-config-replication.html, read 11/28/26 | observed |
| Synchronous commit waits for the standby to write the commit to durable storage; `ANY n` is quorum commit; commits may never complete if the synchronous standbys are gone | https://www.postgresql.org/docs/17/warm-standby.html, Synchronous Replication, read 11/28/26 | observed |
| PostgreSQL provides no failure detection or failover; a promoted standby needs the old primary fenced | https://www.postgresql.org/docs/17/warm-standby-failover.html, Failover, read 11/28/26 | observed |
| A consistent leader read costs a round trip; a stale local read is about one millisecond | concepts/follower-reads.md:7 | observed |
| Versions taken under `dc_config_version`'s row lock commit in version order | the row lock is held until commit (explicit-locking.html) | inferred |
| LSNs are positions in the primary's one WAL, shared across slots and preserved by promotion | none yet; check in Task 3's failover drill | assumed |
| Envoy disregards health and balances across all hosts below its panic threshold (default 50%) | https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/panic_threshold, Panic threshold, read 11/28/26 | observed |
| `healthy_panic_threshold` defaults to 50%, 0% disables panic mode, and the value is truncated to the nearest 1%; `fail_traffic_on_panic` fails all requests in panic instead | https://www.envoyproxy.io/docs/envoy/latest/api-v3/config/cluster/v3/cluster.proto, Cluster configuration, `CommonLbConfig` and `ZoneAwareLbConfig`, fetched 11/28/26 | observed |
| A panic threshold below one node's share of the fleet panics only with no node ready, which a 1% floor allows up to 100 nodes per priority level, with `fail_traffic_on_panic` false | the two rows above: panic needs the healthy share under the threshold, one ready node's share is at least 1% while there are at most 100, and that flag would fail instead of route | inferred |
| The chosen balancer routes to every node when none is ready | none yet; Task 4 (Open Question 9) | assumed |
| A 10,000-box scan and 100 × K loads fit NFR1 | none yet; Task 4 benchmark | assumed |
| Node clocks stay within 1 s of the primary | none yet; measure clock offset in production | assumed |
| `statement_timeout` is disabled before the commit runs, so it doesn't bound the synchronous wait | https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/tcop/postgres.c#L2803-L2810 (`finish_xact_command`), read 11/28/26 | observed |
| A transaction waits for synchronous replication only if it assigned an xid and wrote WAL, and waits holding its locks | https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/access/transam/xact.c#L1537-L1547, read 11/28/26 | observed |
| A cancel during the synchronous wait ends the wait with a warning that the transaction committed locally; a terminate does the same and ends the session | https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/replication/syncrep.c#L300-L324, read 11/28/26 | observed |
| The duplicate path's touch makes `place_order` wait for a standby | the xact.c row above: an `UPDATE` assigns an xid and writes WAL | inferred |
| A standby that has flushed a WAL position holds every record before it, so flushing the touch implies flushing the first order's commit | WAL is streamed and flushed in LSN order; not read this session | assumed |
| `GET /v1/orders` can only name an ID a `201` or `200` returned | `order_id` is generated inside `place_order` and returned only in those responses (API) | inferred |
| Patroni's strict mode never turns synchronous replication off; non-strict switches the primary to standalone when no standby is available; it won't promote a standby unless certain it has all transactions; quorum mode keeps a node with the latest commit in the set | https://patroni.readthedocs.io/en/latest/replication_modes.html, Replication modes, read 11/28/26 | observed |
| A dropped standby may hold a commit the other lacks until the other flushes past the primary's position at the drop | `ANY 1` acknowledges on either standby (warm-standby.html row above) and WAL order (row above) | assumed |
| Patroni demotes a primary that can't update its leader lock; `failsafe_mode` keeps it while every member answers | https://patroni.readthedocs.io/en/latest/dcs_failsafe_mode.html, DCS Failsafe Mode, read 11/28/26 | observed |
| Patroni defaults: `ttl` 30 s, `loop_wait` 10 s, `retry_timeout` 10 s | https://patroni.readthedocs.io/en/latest/dynamic_configuration.html, Dynamic Configuration, read 11/28/26 | observed |
| A lost primary is replaced in about 40 s | `ttl` 30 s for the leader key to expire + one `loop_wait` 10 s for a standby to act; not measured, Task 2's drill | assumed |
| `TIMELINE_HISTORY` returns a timeline's history file; streaming an old timeline ends at the switch point | https://www.postgresql.org/docs/17/protocol-replication.html, Streaming Replication Protocol, read 11/28/26 | observed |
| A slot past `max_slot_wal_keep_size` loses WAL and shows `wal_status` `lost`; logical replication won't proceed if a slot in `synchronized_standby_slots` is invalidated | https://www.postgresql.org/docs/17/view-pg-replication-slots.html and runtime-config-replication.html, read 11/28/26 | observed |
| The not-ready threshold is 2.5 s | NFR6's 5 s − 1 s clock bound (assumed) − 1 s probe interval − 0.5 s for the balancer to act (assumed) | assumed |
| The query cutoff is 59 s | NFR7's 60 s − 1 s clock bound (assumed) | assumed |
| A balancer removes a not-ready node within one 1 s probe and 0.5 s | none yet; Task 4 measures it (Open Question 9) | assumed |
| A slower removal can lower the not-ready threshold only to normal lag, about 1.6 s | the not-ready threshold must stay above normal measured lag, or every node reads not ready (normal lag row above) | inferred |
| Under the extended protocol, an implicit transaction's `CommandComplete` is sent at Execute and its commit runs at Sync, before `ReadyForQuery` | https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/tcop/postgres.c#L2273-L2316 and #L4985-L4990, read 11/28/26 | observed |
| tokio-postgres `query_one` drains the row stream, which ends only at `ReadyForQuery`; notices, such as a warning, arrive on the `Connection` as `AsyncMessage::Notice`, not as an error | https://github.com/sfackler/rust-postgres/blob/6c161e3226c0ca0f18f665610cbeb09862fe2f4b/tokio-postgres/src/client.rs#L299-L366, query.rs#L347-L358, connection.rs#L112-L114, read 11/28/26 | observed |
| A synced slot that isn't sync-ready stays `RS_TEMPORARY`, and synced temporary slots are cleaned up, so after a promotion a Feed may find no slot | https://github.com/postgres/postgres/blob/359defb5f233eee7491f4e8b5fe76b82169715f2/src/backend/replication/logical/slotsync.c#L18-L35 and #L1814-L1822, read 11/28/26 | observed |
| Four stripes give each 25 orders/s and 40 ms per order | NFR15: 100 / 4 = 25; 1 s / 25 = 40 ms, if each order's start stripe is spread by its key's hash | inferred |
| Running stripe updates in key order keeps the global lock order whatever stripe an order starts at | the updates, not the fill, take the locks (Order Transaction, Why sorted order) | inferred |
| The scoping record has no open questions | design-doc/delivery-service/scoping.md, Open questions table, empty | observed |
| In Read Committed a statement sees data committed before it began, so successive statements in one transaction can see different data; `ON CONFLICT DO NOTHING` may skip a row because of a transaction its snapshot can't see | https://www.postgresql.org/docs/17/transaction-iso.html, Transaction Isolation, Read Committed, read 11/28/26 | observed |
| A set's sums count every restock and order committed on its row before it, and every later one queues behind it | the row above; each restock and order changes the `counts` row in the transaction that logs it, so it either committed before the set's `FOR UPDATE` was granted, and the later sum statements see it, or it waits on that lock (the row below) | inferred |
| `FOR UPDATE` blocks other transactions' `UPDATE` and `FOR UPDATE` of the row until the locking transaction ends, and waits for one that ran either | https://www.postgresql.org/docs/17/explicit-locking.html, Explicit Locking, Row-Level Locks, read 11/28/26 | observed |
| Creating a missing row at 0 first makes a first restock queue behind a set | `ON CONFLICT DO NOTHING` waits on an in-flight insert of the same key (Index Uniqueness Checks row above), and the row then exists for `FOR UPDATE` to lock; a missing row is 0 (FR9) | inferred |
| A set adds back restocks and subtracts orders after `checked_at`, then clamps once | FR14 as amended 11/28/26; FR12 for the clamp | inferred |

## Revision log

- R0: first draft.
- R1: duplicate-key path forces a synchronous commit, new Failover section with the manager's four properties, Feed switch-point backstop and slot cap, lag thresholds 2.5 s and 59 s, order-node deadline with cancel, hot-row striping fallback (Open Question 8), `PUT` revision, Distributed SQL con restated, repetition cut.
- R2: Feed hold-back on the most advanced quorum standby's flush LSN replaces `synchronized_standby_slots` (rival added), manager down to three properties, `place_order` phase 0 and `503 REFUSED` vs `503 UNCONFIRMED`, striping spread by key hash, balancer panic property as Open Question 9, manager failure mode points to the primary's, lag arithmetic and two Feed details moved to the Appendix.
- R3: balancer removal time named in the lag rule, Open Question 9 and Task 4 (NFR6 condition in the Overview), Envoy's 1% truncation and `fail_traffic_on_panic` in Open Question 9, `ReadyForQuery` success rule in Task 7, standby failure mode says refused or unconfirmed, count rows sized to 10,000 DC slots, Feed re-snapshots on a missing slot; Debezium, fewest-DCs and stripe mechanics moved to the Appendix to fit.
- editorial: adopted with corrections: Open Question 8 adds "by key hash" to the quarter-rate claim (R4-1); Open Question 9 says a slower drop lowers the threshold "only with margin over normal lag" and its fallback opens "Failing either" (R4-2); R4-3 deferred for the word budget. Count 4,000 of 4,000.
- A1.1: amended. Requirements: FR8, FR13 and FR14 replaced with the amendment's rows, NFR16 to NFR18 appended. Estimates: K is NFR17's 10 (query reads 35,000,000/s, 20,000 times the writes), order lines cite NFR18, order storage NFR16 (186 GB over 31 daily partitions). API: a committed key returns its order whatever the location, and the location is never compared (FR8, FR13). Data model and storage: access pattern 4 adds restocks; the fingerprint comment says no location. Stock Calls: a restock logs its line to `restock_lines`; a set creates a missing row at 0, locks it, and stores `greatest(n - taken + added, 0)` (FR14). Alternatives Considered: the hot-standby con's read count. Open Questions: 1 to 5 closed (NFR17, NFR18, FR8 and FR13, FR14, NFR16) and removed; 6 to 9 keep their numbers so the body's references stand. Work Breakdown: Task 1 cites NFR18, Task 4 NFR17, Task 6 the restock log, Task 8 restock and order partition retention (NFR16). Appendix: `restock_lines` table; stripes item says "FR14's logs". Evidence: four rows recomputed, five added. Count 3,941 of 4,000.

## Objection responses

### Round 1

- **R1-1 | accepted.** (a) Phase 1's duplicate path now touches the key row, so `place_order` writes WAL and waits for a standby before returning the stored order (xact.c:1537-1547 shows a writing transaction waits; a read-only one doesn't). A standby that flushed the touch holds the earlier commit, since WAL flushes in LSN order. `GET /v1/orders` needs no wait: its ID can only come from a `201` or `200`, both of which waited (API). (b) New Failover section states the manager's properties: the synchronous set never empties (Patroni `synchronous_mode_strict`; its non-strict default goes standalone, replication_modes.html), and promotion goes only to the highest flushed LSN among every standby that could have acknowledged a commit, a dropped standby counting until the other flushes past the drop position, or to none. Added to Task 2 and Failure Modes.
- **R1-2 | accepted.** Both options, one as the rule and one as a backstop. Rule: `synchronized_standby_slots` lists exactly the synchronous set and changes with it, and only set members are promotable, so no promotable standby trails a Feed (Failover). Backstop: on reconnect after a promotion the Feed reads the new timeline's switch point with `TIMELINE_HISTORY` (protocol-replication.html); past it, the Feed re-snapshots, and so must its subscribers past it (Feed, Failover; Task 3).
- **R1-3 | accepted.** Not-ready threshold set to 2.5 s = 5 s − 1 s clock bound − 1 s probe interval − 0.5 s for the balancer to act; the cutoff is 59 s = 60 s − 1 s. The degraded mode is defined as no node ready (Query Node, lag rule; Failure Modes; Open Question 7 says a larger offset lowers both). The heartbeat moves to every 500 ms so normal lag sits well under 2.5 s even with a node clock 1 s ahead.
- **R1-4 | accepted.** `max_slot_wal_keep_size` caps a slot at one hour of Task 1's measured peak WAL, alerting at half; a Feed whose slot is `lost` (view-pg-replication-slots.html) or that has no file drops and recreates its fixed per-zone slot and re-snapshots (Feed, Restart). The manager removes a standby that stops confirming from both lists in 10 s, long before the cap invalidates its physical slot, which would stop logical decoding (Failover).
- **R1-5 | accepted.** Open Question 8 names the trigger (Task 1 measures a hold over 5 ms at 100 orders/s) and plan B: four stripes keyed `(dc_id, item_id, stripe)`, 25 orders/s and 40 ms each, orders taking stripes in key order, a set adjustment locking all four, and the Feed sending their sum so FR14's log and the copy are unchanged. The Hot row estimate points to it.
- **R1-6 | accepted.** The resolved-timestamp half is dropped, as its advocate would tune `min_checkpoint_frequency`. The con now rests on the distributed commit's hold against NFR15, write scale no estimate needs, and the failover manager already covering its zone-loss advantage. The CockroachDB evidence row is removed.
- **R1-7 | accepted.** Failover names Patroni (quorum, strict) as the assumed manager with the four properties it must have. New failure mode: losing its consensus store, Patroni demotes the primary unless `failsafe_mode` (assumed on) reaches every member (dcs_failsafe_mode.html); a slow manager stretches failover toward 59 s. Promotion time with defaults (`ttl` 30 s + `loop_wait` 10 s, dynamic_configuration.html) is about 40 s, labeled assumed until Task 2's drill.
- **R1-8 | accepted.** Verified: `finish_xact_command` calls `disable_statement_timeout()` before `CommitTransactionCommand()` (postgres.c:2803-2810), and the synchronous wait holds locks (xact.c:1543-1547). The order node keeps its own 900 ms deadline; on expiry or a lost connection it sends a cancel, which rolls back execution or ends the synchronous wait with the commit local (syncrep.c:317-324), releasing the locks. That unknown outcome is what R1-1's duplicate path settles (Order Transaction, Timeout; Task 7).
- **R1-9 | accepted.** The Overview's condition now points to Failure Modes, Open Question 8 and Open Question 7 instead of restating them, and the Query Node con is cut; Failure Modes keeps the line. Further cuts: the Feed term row, two minor rivals and the `place_order` signature moved to the Appendix, and tightened prose. Count 3,999 of 4,000.
- **R1-10 | accepted.** `PUT /v1/dcs/{dc_id}` carries a DC-supplied `revision`; one not above the stored revision changes nothing, so a delayed retry can't undo a newer `PUT` (API; `dcs.revision` in the Appendix).

### Round 2

- **R2-1 | accepted.** Fixed by removing the mechanism that had the defect, rather than adding a lag trigger beside it. Patroni doesn't maintain `synchronized_standby_slots` (replication_modes.html, dynamic_configuration.html, and no match in Patroni's releases.rst), and the setting has no `ANY` form: `StandbySlotsHaveCaughtup` requires every listed slot's `restart_lsn` to pass (slot.c:2706-2759). So a hold-back that waits for all standbys can't follow quorum commit whoever edits it. The Feed now holds back on its own: it applies a commit only once some `quorum` standby's `flush_lsn` in `pg_stat_replication`, polled every 100 ms, passes it (Feed, Hold-back). Promotion already takes the highest flushed among the standbys that could have acknowledged (Failover, property 2), and every `quorum` standby is one of them, so no promoted standby trails a Feed. The Feed follows the most advanced standby, so one slow or stopped standby, connected or not, holds no Feed back, and there is no trigger, bound or rejoin rule to flap. `synchronized_standby_slots` stays empty, which the docs allow (logicaldecoding-explanation.html 47.2.3: highly recommended, not required), and a standby skips syncing a failover slot ahead of its own WAL (slotsync.c:654-662). It is now a steel-manned rival under Alternatives, Feed. Also gone: the 10 s Feed stall per down standby, the manager's fourth property, and the hazard that an invalidated physical slot stops all logical decoding. Failure Modes' standby entry now answers slow as well as down; Task 2's drills include a standby with its disk slowed; Task 3 lists the hold-back.
- **R2-2 | accepted.** The API now separates `503 REFUSED`, which takes nothing in that attempt and leaves an earlier unconfirmed attempt open, from `503 UNCONFIRMED` past the deadline. The client settles an unconfirmed order by retrying the key within NFR14 (FR8, FR13); unsettled, its units stay taken until a set adjustment. `orders_refused_total` counts `unconfirmed` apart. The suggested check is adopted as phase 0 of `place_order`, before the key insert: it raises `REFUSED` unless a `quorum` standby's `reply_time` is under 3 s old. Standbys report at least every `wal_receiver_status_interval`, set to 1 s, whatever the WAL traffic (runtime-config-replication.html), so with no traffic the check doesn't refuse forever. The 3 s is 1 s interval + 1 s clock offset, since `reply_time` is the standby's send time (monitoring-stats.html) + 1 s margin. With both standbys gone, unconfirmed orders shrink from the outage's length to that window.
- **R2-3 | accepted.** Open Question 8: an order fills from a stripe its key's hash picks, wrapping, and runs only the updates in key order, so the lock order stays global and the 25 orders/s per stripe has a spread to rest on.
- **R2-4 | accepted.** Open Question 9 names the property: the balancer routes to every node when none is ready. Envoy does this when its panic threshold is set below one node's share of the fleet; at 0% it returns `503` with no healthy upstream, and its default of 50% would route to stale nodes while fresh ones exist (panic_threshold page, read 11/28/26). It is in Task 4, in the Overview's conditions and in Failure Modes. Fallback: readiness tracks only the 59 s cutoff, and past 2.5 s a node returns a retryable `503` unless its Feed's keepalive shows the Feed past 2.5 s too. The R2-1 fix also takes the standby case out of this dependency, as one standby no longer stalls the Feeds. Kubernetes Service behavior was not checked and isn't cited.
- **R2-5 | accepted.** The manager entry now points to "The primary is down".
- **Word budget.** Cuts to fit the fixes: the Terminologies table (FR3 defines a serving DC), the Feed volume estimate (no decision rested on it beyond what the Feed's Pros say), the debug endpoint, the R-tree aside, the `ArcSwap` line (the sketch shows it), the restock line repeated in Open Question 4. Moved to the Appendix: the lag budget arithmetic, the Feed's serving ring, and the `dcs` area note. Count 3,998 of 4,000.

### Round 3

- **R3-1 | accepted.** The lag rule's sentence now names both inputs: "a 1 s readiness probe plus 0.5 s for the balancer to act drop it before its true lag passes 5 s"; the 2.5 s arithmetic stays in the Appendix. Open Question 9 now asks both balancer properties, removal within 1.5 s for NFR6 and panic routing for NFR7, and says what a slower removal costs: the 2.5 s threshold drops by the excess, which works only while it stays above the normal lag of about 1.6 s, since below that every node reads not ready. Task 4 lists "not-ready removal within 1.5 s" beside panic routing, and the Overview's condition now says NFR6 as well as NFR7 rests on the balancer.
- **R3-2 | accepted.** Open Question 9 names the 100-node bound per priority level (the threshold truncates to 1%, so one node's share stays above it only up to 100 nodes) and `fail_traffic_on_panic` left false. Both read on the cluster.proto page this session (`CommonLbConfig.healthy_panic_threshold`: default 50%, "To disable panic mode, set to 0%", truncated to the nearest 1%; `ZoneAwareLbConfig.fail_traffic_on_panic`). The evidence row for the 0% clause now cites that page, and References lists it.
- **R3-3 | accepted.** Task 7: success is the call's `ReadyForQuery` with no error, and a "committed locally" warning is `UNCONFIRMED`. Verified this session: `exec_execute_message` sends `CommandComplete` after the portal runs and commits only for a transaction-control or immediate-commit statement; otherwise the commit runs at `Sync` (postgres.c:2273-2316, 4985-4990). tokio-postgres `query_one` calls `query_opt`, which drains the stream to its end, and the stream ends only at `ReadyForQuery` (client.rs:299-366, query.rs:347-358 at 6c161e3); a warning arrives on the `Connection` as `AsyncMessage::Notice` (connection.rs:112-114), which is why the clause names it.
- **R3-4 | accepted.** Failure Modes, the standby entry: "orders are refused or unconfirmed (API; NFR2 over NFR9)".
- **R3-5 | accepted.** Rows are sized to NFR3's 10,000 DC slots, so a new DC takes a free slot and the write lock is taken only for a new item. The cost is 40 KB per stocked item from its first restock, at most the 4 GB the Estimates already size every node for.
- **R3-6 | accepted.** Feed, Restart: "With no file, or its slot missing or `lost`". Verified: a synced slot that isn't sync-ready stays `RS_TEMPORARY`, and synced temporary slots are cleaned up (slotsync.c:18-35, 1814-1822).
- **Word budget.** Cuts to fit: the Debezium rival and the DC choice group's only rival moved to the Appendix's minor rivals (the nearest-first rule stays in Order Transaction), Open Question 8's stripe mechanics moved to an Appendix item with the body keeping the shape, key-order locking and one summed count, and the query-node failure mode points to the lag rule instead of restating it. Task 9's stale "debug endpoints" became "alert". Count 3,993 of 4,000.

### Round 4 (Unaddressed, answered at adoption)

- **R4-1 | accepted.** Open Question 8's sentence now says the quarter rate comes "by key hash", so the claim names the spread it rests on; the fill-and-wrap mechanics stay in the Appendix's stripes item.
- **R4-2 | accepted.** Open Question 9: a slower drop lowers the 2.5 s threshold "only with margin over normal lag, about 1.6 s", and the fallback now opens "Failing either", so a removal too slow to leave that margin takes the existing fallback (readiness on the 59 s cutoff only, a retryable `503` past 2.5 s unless the Feed is past it too), which needs no balancer timing.
- **R4-3 | deferred.** Restoring the DC choice group means a new Alternatives subsection with its `**Chosen:**` line and the fewest-DCs bullet, about 35 counted words; after the editorial pass and the two edits above the body stands at 4,000 of 4,000, and the adoption pass can't cut sentences no objection names. It doesn't block: the nearest-first rule is stated in Order Transaction (FR6), the rival and its con stand in the Appendix's minor rivals, and only the practice site's one-line winner for that decision is missing. A later amendment or review fix with a word allowance can restore it.
