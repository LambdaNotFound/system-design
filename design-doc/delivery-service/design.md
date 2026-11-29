# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A local delivery service holds inventory across Distribution Centers (DCs), each delivering within its own radius of at most 50 miles. Nothing is live (NFR19): DCs register themselves, counts arrive through restocks, search and checkout will query and order, and fulfillment will read orders by ID.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Copy** | A node's in-memory replica of counts, DCs and item IDs, polled from a standby. |
| **Copy age** | The node's clock minus the primary's commit time of the newest transaction in the copy. |

## Problem Statement

Search asks 35,000 times a second (NFR6) for up to 100 items (FR1), each summed over 25 to 100 covering DCs (NFR7), within 100 ms at p99 (NFR2). Orders are 100 times rarer but take units across up to 50 items and several DCs all or nothing (FR7, FR8), never overselling (NFR1), up to 100 a second on one count (NFR17), 99.99% of the time (NFR11). Answers may lag 30 s (NFR9); orders may not. The forcing question is how to keep one authoritative count that orders change atomically and durably, beside a copy queries read whose age each node can measure.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A customer can query availability with a location, given as latitude and longitude, and a list of up to 100 item IDs. |
| FR2 | For each queried item the catalog holds, the answer gives its available quantity: the sum of its units across every DC that covers the location, 0 when none of them stocks it. |
| FR3 | A DC covers a location when its radius, from 0 to 50 miles, is above 0 and the straight-line distance from the DC's coordinates to the location is at most that radius, boundary included. |
| FR4 | A DC is registered under an ID with its coordinates and radius through a call; the same call can change its radius later but never its coordinates, and a DC is never removed. |
| FR5 | A DC adds units of an item through a restock call, and restocks and successful orders are the only things that change a DC's count. |
| FR6 | A customer can place one order for up to 50 distinct items, each with a quantity of up to 10, for delivery to a location given as latitude and longitude. |
| FR7 | An order succeeds only if every item in it can be filled in full from DCs that cover its location, as the system knows them within NFR13's 1 minute; otherwise it fails, takes no units, and names the items that were short. |
| FR8 | An order may take its units from several of the DCs that FR7 counts as covering its location; the system picks the DC for each unit and records it in the order. |
| FR9 | Units an order takes from a DC leave that DC's count at once for other orders, and leave availability answers within NFR9's bound. |
| FR10 | A DC holds interchangeable units of each item as a count, with no per-unit identity. |
| FR11 | Anyone holding an order's ID can read the order (its items, their units, and the DC each unit comes from) as soon as placing it has returned success. |
| FR12 | A query succeeds for the items the catalog holds and marks each item ID it does not hold as not found. |
| FR13 | A valid query (FR18, FR25) for a location that no DC covers fails with an error saying the area is not served, even when it also names unknown items. |
| FR14 | An order that names an item the catalog does not hold is rejected with an error naming those items, distinct from FR7's shortage, and takes no units. |
| FR15 | This system includes a catalog service that registers an item with a name under an ID the caller picks, renames an existing item, returns an item by its ID, and never removes an item; registering an ID that exists, or renaming one that doesn't, is rejected with an error. |
| FR16 | A restock that names an item the catalog does not hold is rejected as not found and adds no units. |
| FR17 | An order to a location that no DC covers fails with the same area-not-served error as FR13 and takes no units, though FR19 ranks unknown items first for an order. |
| FR18 | A query or an order is rejected as a bad request, taking no units, when its location is not a valid latitude and longitude, a query names more than 100 item IDs, or an order breaks FR6's limits, names no items, names one item twice, or asks for fewer than 1 unit of an item. |
| FR19 | An order gets only the first outcome that applies, in this order: bad request (FR18), its key's earlier success or mismatch (FR22, FR23), unknown items (FR14), area not served (FR17), shortage (FR7), refusal under NFR1 (FR26). |
| FR20 | A restock for a DC that was never registered is rejected as not found and adds no units, while one for a DC whose registration has returned is accepted at once. |
| FR21 | Reading an order by an ID that does not exist returns not found. |
| FR22 | An order carries a key the client picks, and a repeat of a successful order's key with the same items within NFR15's retention returns that order and never creates a second one, whatever valid location the repeat carries, covered or not, and two attempts with one key never both succeed. |
| FR23 | A failed or rejected order leaves its key free, so a repeat makes a fresh attempt at the location it carries; only a successful order's key reused with different items is rejected with an error, and "the same items" means the same item IDs with the same quantities, in any order. |
| FR24 | A restock carries a key the DC picks: a repeat with the same key within NFR15's retention is never applied twice, and one with a different DC, item or quantity is rejected and applies nothing. |
| FR25 | A DC registration whose coordinates are not a valid latitude and longitude or differ from the DC's own, or whose radius is outside 0 to 50 miles, a restock of fewer than 1 unit, and a query with no item IDs or one ID twice are rejected as bad requests and change nothing. |
| FR26 | An order refused under NFR1 gets a retryable error, and a repeat with the same key and items returns the order if it did commit or tries it again if it didn't, never creating a second one. |
| FR27 | A rejected restock leaves its key free, so only an applied restock makes a repeat of its key a no-op. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **No overselling.** Orders together never take more units of an item from a DC than that DC holds, however many run at once, and an order whose units the system can't confirm is refused rather than risked. |
| NFR2 | **Query latency.** An availability query returns within 100 ms at p99, measured at the server from request received to response sent, its catalog check included. |
| NFR3 | **Order latency.** Placing an order completes within 1 second at p99, measured at the server, its catalog check included. |
| NFR4 | **Scale.** The system supports 10,000 DCs and a catalog of 100,000 distinct items, any of which any DC may stock (assumed). |
| NFR5 | **Order volume.** The system handles 10 million orders a day, with a peak of about 350 orders a second, 3 times the average (assumed). |
| NFR6 | **Query volume.** The system handles about 35,000 availability queries a second at peak, from 100 queries per order (assumed). |
| NFR7 | **Serving density.** About 25 DCs cover a location on average and at most 100 cover any one location (assumed), a sizing bound that registration never enforces, so a location past 100 still gets correct answers, if not within NFR2. |
| NFR8 | **Order size.** An order holds 5 distinct items on average (assumed), and FR6's 50 is the limit. |
| NFR9 | **Freshness.** Outside NFR10's degraded mode, an availability answer reflects every restock and order committed more than 30 seconds before the query. |
| NFR10 | **Degraded freshness.** When the data behind availability queries can't be refreshed, queries keep answering from data up to 5 minutes old, and fail past that. |
| NFR11 | **Order uptime.** Ordering is available 99.99% of the time; an order refused under NFR1 counts against it, an order that fails as short under FR7 does not, and where this bar and NFR1 conflict, NFR1 wins. |
| NFR12 | **Query uptime.** Availability queries are answered 99.9% of the time, and a query that fails under NFR10 counts against it. |
| NFR13 | **DC propagation.** A DC's registration or radius change, growing or shrinking, takes effect in orders within 1 minute and in queries within 1 minute, or within 5 minutes in NFR10's degraded mode, so an order placed in that minute may take units from a DC that has just set its radius to 0. |
| NFR14 | **Catalog propagation.** Restocks, queries and orders accept a newly registered item within 1 minute of its registration, and may treat it as not found until then. |
| NFR15 | **Key retention.** An order or restock key is remembered for at least 24 hours after its first use. |
| NFR16 | **Order retention.** An order stays readable by its ID (FR11) for at least 30 days after it is placed. |
| NFR17 | **Hot items.** One item at one DC sustains up to 100 orders a second, each placed or failed as short on its merits, and none refused under NFR1 because of the load. |
| NFR18 | **Operability.** The system reports p99 latency and error rate per call, the lag of the data behind availability queries, and the count of orders that failed as short, and alerts if any DC's count for an item goes below 0, a defect that NFR1 forbids. |
| NFR19 | **Existing state.** Nothing is live today: a DC's first counts arrive through restock calls, and nothing is migrated. |
| NFR20 | **Write-side calls.** Restock, DC registration and catalog register and rename calls each complete within 1 second at p99, measured at the server, and are available 99.9% of the time. |
| NFR21 | **Catalog outage.** While the catalog service is down, queries, orders and restocks keep accepting every item they had accepted before the outage (NFR14), and only new registrations and renames stop. |
| NFR22 | **Reads by ID.** Reading an order by its ID returns within 100 ms at p99 and is available 99.99% of the time, and reading a catalog item by its ID returns within 100 ms at p99 and is available 99.9% of the time. |

### Out of Scope

- Payments: checkout charges; an order takes units.
- Driver routing and delivery: reach arrives as each DC's radius (FR3).
- Search: callers bring item IDs (FR1).
- Removing catalog items: items are never removed (FR15).
- Item prices, images and descriptions: an item is an ID and a name (FR15).
- Cancellations and returns: no call gives units back (FR5).
- Pushing orders to fulfillment: fulfillment reads them by ID (FR11).
- Geocoding: calls take latitude and longitude (FR1, FR6).
- Authentication and security: anyone with an order ID reads it (FR11).
- Disaster recovery: the store survives a zone's loss, not a region's.
- Stock-check adjustments: only restocks and orders write counts (FR5).

## Estimates

NFR4 to NFR8 are assumed, so every result from them is.

- **Query reads.** 35,000 queries/s × 100 items × 25 covering DCs = 87,500,000 count reads/s, 350,000,000/s at NFR7's 100, against 1,750 writes/s (below), so queries read their own node's memory.
- **Copy size.** 100,000 items × 10,000 DCs × 4 bytes = 4 GB at worst (NFR4), so each query node holds the whole copy and no query fans out.
- **Order writes.** 350 orders/s × 5 items (NFR5, NFR8) = 1,750 count updates/s at peak, one DC per item; 17,500/s at FR6's 50. So the store is one PostgreSQL primary, unsharded, if Task 1's benchmark holds the worst case.
- **Hot row budget.** NFR17's 100 orders/s on one count leaves 10 ms per order. A lock hold under 5 ms keeps the row half busy, so an order is one call that locks counts last (Open Question 1).
- **Poll volume.** A 2 s poll re-reads writes since the previous poll's oldest open transaction, under 1 s old: at most 17,500 rows/s × 3 s = 52,500 rows, so nodes poll standbys with no relay.
- **Storage.** 1,000,000,000 count rows × 120 bytes = 120 GB, and 10,000,000 orders/day × 600 bytes × 31 days (NFR16 and the day filling) = 186 GB, row sizes assumed. Both fit one machine, so orders are partitioned only by day, for retention.
- **Downtime budget.** 0.01% of 31,557,600 s = 3,156 s a year (NFR11), one failover waiting for a person, so failover is automatic.

## Proposed Solution

### Overview

This RFC defines a service over one PostgreSQL 17 cluster, a primary with two synchronous standbys under Patroni, that places each order in one transaction on the primary and answers queries from an in-memory copy on each query node, polled from the standbys. Queries never touch the primary; each node measures its copy's age. Four conditions bound this: NFR17 rests on a hot-row benchmark (Open Question 1), NFR2 at 100 covering DCs on a query-node benchmark (Open Question 2), NFR9 and NFR10 on clocks within 1 s of the primary's (Open Question 3), and losing the primary and a standby together stops writes until a standby returns (Failure Modes).

Requests and data take these paths:

*Diagram: write nodes and the catalog service over one primary, which replicates synchronously to two standbys in other zones, Patroni beside them; query and write nodes polling copies from a standby. Label the arrows: `place_order`, synchronous WAL, polls above the last xmin, the heartbeat.*

- **Write node:** Rust; orders, restocks, DCs.
- **Catalog service:** Rust; items.
- **Primary:** PostgreSQL 17, where counts change.
- **Standbys:** the copies' source.
- **Query node:** Rust; the full copy in memory.
- **Patroni:** promotes a standby.

### API

JSON over HTTPS. Only `5xx` counts against NFR11, NFR12, NFR20 and NFR22. No call returns a list. Outcomes are in checking order, FR19's for an order.

- `POST /v1/availability` with `lat`, `lng`, `item_ids` (FR1): `400` (FR18, FR25); `503 STALE` (Query Node); `422 AREA_NOT_SERVED` (FR13); `200` with `as_of` and, per item, `quantity` or `not_found` (FR2, FR12).
- `POST /v1/orders` with `key`, `lat`, `lng`, `items` of `item_id` and `quantity` (FR6): `400` (FR18); `200` with the stored order for a successful key with the same items, or `422 KEY_REUSED` (FR22, FR23); `404 UNKNOWN_ITEMS` (FR14); `422 AREA_NOT_SERVED` (FR17); `409 SHORT` naming the short items (FR7); `503 RETRY` (FR26); `201` with the order. A failure leaves the key free (FR23).
- `GET /v1/orders/{order_id}` reads the primary: `200` with each item's units and DC (FR11), or `404` (FR21).
- `PUT /v1/dcs/{dc_id}` with `lat`, `lng`, `radius_miles` (FR4): `400` for FR25's cases, changed coordinates included; `201` or `200`. A repeat is harmless.
- `POST /v1/dcs/{dc_id}/restocks` with `key`, `item_id`, `units` (FR5): `400` (FR25); `200` with the first result for an applied key with the same DC, item and units, else `422 KEY_REUSED` (FR24); `404 DC_NOT_FOUND` (FR20); `404 ITEM_NOT_FOUND` (FR16); `200`. A rejection leaves the key free (FR27).
- Catalog (FR15): `POST /v1/items` with `item_id`, `name` (`201`, `409 EXISTS`); `PUT /v1/items/{item_id}/name` (`200`, `404`); `GET /v1/items/{item_id}` (`200`, `404`). A register retried after a timeout may get `409`.

### Data model and storage

The access patterns, most frequent first:

1. Sum an item's counts over covering DCs, 3,500,000 items/s, from the copy (NFR6).
2. Check and take up to 50 × K counts atomically (FR7, NFR1).
3. Find an order or restock key (FR22, FR24).
4. Read rows written since a snapshot's oldest open transaction (copies).
5. Read an order or item by ID (FR11, FR15).

Pattern 2 needs multi-row atomicity under row locks, and NFR11 acknowledged commits that survive a zone. PostgreSQL 17 gives both: quorum commit, `ANY 1 (s1, s2)`, waits until a standby has written each commit durably. Sketch of the counts (other tables in the Appendix):

```sql
CREATE TABLE counts (
  dc_no int REFERENCES dcs, item_no int,        -- numbers given at registration
  units bigint NOT NULL CHECK (units >= 0),     -- NFR1: a violating statement aborts
  xid xid8 NOT NULL,                            -- pg_current_xact_id() on every write
  PRIMARY KEY (dc_no, item_no));                -- also the global lock order
CREATE INDEX ON counts (xid);                   -- likewise on dcs and catalog.items
```

A missing row is 0 (FR2); DC and item IDs get `int` numbers at registration. An order key's row holds a fingerprint of the sorted item IDs and quantities, not the location (FR22, FR23). Order IDs are UUIDv7 from the write node, so orders and lines are range-partitioned by `order_id` at day boundaries: a read by ID touches one partition, and the key needs no extra column, as a partitioned table's unique key must include the partition key. Only the catalog service writes its `catalog` schema.

### DC Directory

Both node kinds decide coverage with one Rust module (FR3):

```rust
/// Haversine on a sphere of 3,958.8 statute miles; radius_miles > 0 and
/// distance <= radius_miles, boundary included.
pub fn covers(dc: &Dc, at: LatLng) -> bool;
/// Covering DCs nearest first, ties by dc_no: FR8's fill order.
pub fn covering(dir: &Directory, at: LatLng) -> Vec<DcNo>;
```

`Directory`, fed by the Copy Poller, files each DC under every 1° grid cell its circle's bounding box touches, so a lookup tests one cell; a change rebuilds it aside and swaps it in. A write node whose directory is over 50 s old refuses orders with `503 RETRY`, so DC changes reach orders within 51 s and queries within 21 s (NFR13). A restock checks `dcs` on the primary, so a DC restocks once its `PUT` returns (FR20). A `PUT` inserts, or updates the radius where stored and given coordinates match; no row changed is a `400` (FR25).

### Restocks

A restock is one transaction, `apply_restock` (FR5). It inserts the key row, or on conflict returns the stored result when DC, item and units match, else raises `KEY_REUSED` (FR24). It raises `DC_NOT_FOUND` for a DC missing from `dcs` (FR20) and `ITEM_NOT_FOUND` for an item missing from `catalog.items` (FR16), a table the catalog service's outage leaves readable (NFR21), then upserts the units. A raise rolls back the key row, freeing the key (FR27). A duplicate writes its key row, as an order's does (Durability).

### Order Transaction

The write node validates the request (FR18), maps item IDs to numbers, finds covering DCs (unknown past 50 s), and makes one autocommit call, `place_order` (Appendix). A raise rolls back the key row, so a failed key stays free (FR23).

Phases inside the call:

```text
1. key:     INSERT INTO order_keys ON CONFLICT DO NOTHING; a concurrent same-key
            attempt waits on the unique index (FR22). On conflict: same
            fingerprint, set seen_at and return the stored order (FR22, FR26);
            else raise KEY_REUSED (FR23).
2. faults:  raise UNKNOWN_ITEMS (FR14); RETRY if coverage is unknown;
            AREA_NOT_SERVED if no DC covers (FR17).
3. plan:    read the candidate counts unlocked; fill each item from covering
            DCs nearest first (FR8), or raise SHORT naming the short items (FR7).
4. confirm: raise RETRY unless some quorum standby's reply_time is under 3 s
            old (NFR1, FR26).
5. write:   SAVEPOINT; insert the order and its lines.
6. take:    SELECT the planned counts ORDER BY dc_no, item_no FOR UPDATE. If all
            hold their planned units, UPDATE them with a fresh xid; return the
            order. Else ROLLBACK TO SAVEPOINT, releasing those locks, and go to 3,
            at most twice; the third pass locks every candidate count in the
            same order and plans on locked values.
```

**No overselling.** Each count is locked and checked in the transaction that commits the order; at Read Committed, a lock that waited on another order returns the row as that order committed it (NFR1).

**No deadlock.** Every multi-count lock goes in `(dc_no, item_no)` order, which `FOR UPDATE` follows after `ORDER BY`; a restock locks one count, and its foreign-key `FOR KEY SHARE` doesn't conflict with a radius change's `FOR NO KEY UPDATE`.

**Counts last.** A hot count stays locked from phase 6 through the commit, so the inserts run first, leaving only locks, updates and the commit inside NFR17's 10 ms.

**Durability.** A commit returns once a standby has flushed it; Patroni's quorum mode promotes only a standby certain to hold every acknowledged commit, and strict mode blocks unreplicated writes. Two paths need more:

- A commit whose synchronous wait was cancelled is visible yet may be lost in a promotion (Patroni's docs), and a duplicate's key row may be one. Read-only transactions don't wait for standbys, so the duplicate path writes `seen_at`; a standby that flushed it holds every earlier commit.
- A synchronous wait may never end when standbys fail, so the write node cancels the call at its own 900 ms deadline (NFR3) and returns `503 RETRY`. The order may stand on the primary alone; a same-key retry within NFR15 returns it once a standby holds it, or places it again (FR26). Unsettled, its units stay taken, as NFR1 allows.

**Phase 4.** FR19 ranks a shortage above a refusal, and a rollback needs no standby, so phase 4 follows the plan. It refuses most orders bound for dead standbys before they take units; the rest end at the deadline (Open Question 4).

```mermaid
sequenceDiagram
    participant C as Checkout
    participant W as Write node
    participant P as Primary
    participant S as Standby
    C->>W: POST /v1/orders with key, location and items
    W->>W: validate, item numbers, covering DCs nearest first
    W->>P: SELECT place_order(key, fingerprint, order_id, dcs, items)
    P->>P: key row, plan, standby check, order rows, lock and update counts
    P->>S: WAL up to the commit
    S-->>P: flushed
    P-->>W: order with its lines
    W-->>C: 201 order
```

**Pros:** multi-DC atomicity with no distributed commit, and a hot count locked only for in-database work. **Cons:** write scale ends at one machine, logic lives in PL/pgSQL, and NFR17 rests on cross-zone commit latency.

### Copy Poller

Query nodes copy counts, DCs and item IDs; write nodes copy DCs and item IDs. A shared Rust poller refreshes each every 2 s from a standby, or the primary when none answers, with no state on the server. Each poll:

```text
1. as_of := pg_last_xact_replay_timestamp() (clock_timestamp() on the primary),
   before the snapshot exists.
2. BEGIN REPEATABLE READ READ ONLY; xmin := pg_snapshot_xmin(pg_current_snapshot()).
3. read the rows of counts, dcs, catalog.items, heartbeat with xid >= prev_xmin.
4. store each row's value; publish as_of; prev_xmin := xmin.
```

**Why xmin.** Every xid below a snapshot's xmin is finished, so a row whose visible version's xid is under `prev_xmin` was visible to the previous poll and is in the copy; any other row is read again, harmlessly, as values are absolute and rows never deleted. The finer test, `pg_visible_in_snapshot` against the previous snapshot, fails on a standby, whose `pg_current_snapshot` lists no in-progress xids. xmin holds there: it is the oldest xid the standby counts as running, and it counts every unfinished xid below the newest it has seen.

**Heartbeat.** Every node writes its `heartbeat` row each second, with the primary's `pg_postmaster_start_time()` and `synchronous_commit = local`, so `as_of` advances when nothing else does.

**A new primary.** A poll can store a commit the next primary lacks, from a standby ahead of the promoted one and lost with the primary, or a cancelled local-only commit via the fallback. That row may never change again, so each poller re-reads the `(dc_no, item_no)` pairs it stored in the last 10 minutes when the heartbeat's start time changes, and reloads if it notices later.

**Boot and long transactions.** A node loads every row under one snapshot, then polls from its xmin; `hot_standby_feedback` keeps replay from cancelling a long load, at some bloat on the primary. A 5 s `transaction_timeout` on application roles bounds how far an open transaction holds `prev_xmin` back.

**Pros:** no slot or relay, nothing to fill the primary's disk. **Cons:** polls re-read seconds of writes, count updates also write the `xid` index, and the 10-minute memory costs up to 17,500 rows/s × 600 s × 8 bytes = 84 MB.

### Query Node

A query node answers from its copy without a network call (NFR2, NFR12):

```rust
/// A single apply task writes; request tasks read.
pub struct Copy {
    /// item_no -> counts by dc_no, 16,384 slots each (NFR4 with room),
    /// allocated at an item's first stock.
    rows: ArcSwap<Vec<Option<Arc<[AtomicU32]>>>>,
    items: ArcSwap<HashMap<ItemId, ItemNo>>,
    dcs: ArcSwap<Directory>,
    as_of_us: AtomicI64,   // primary clock
}
pub enum Freshness { Fresh, Behind, Expired }   // age <= 20 s, <= 290 s, > 290 s
```

**Concurrency.** The apply task stores cells `Relaxed`, then `as_of` with `Release`; a query loads `as_of` with `Acquire` first, so every cell it reads is at least that new.

**The freshness rule.** Copy age is about 3 s normally (Appendix).

- Up to 20 s, it answers, reflecting every commit over 21 s old (NFR9).
- Past 20 s, it asks its peers' ages, cached 1 s. If a peer is under 20 s, the data can be refreshed and this node is behind: it returns `503 STALE`, which the caller retries elsewhere, and fails readiness. Otherwise, in degraded mode, it answers (NFR10).
- Past 290 s, it returns `503 STALE` (NFR10).

```mermaid
sequenceDiagram
    participant S as Standby
    participant Q as Query node
    participant R as Search
    Q->>S: replay timestamp, then snapshot xmin and rows at or above the last xmin
    S-->>Q: rows and xmin
    Q->>Q: store cells, then as_of
    R->>Q: POST /v1/availability with location and items
    Q->>Q: age check, covering DCs, sum each item over them
    Q-->>R: quantities and as_of
```

**Pros:** no network or lock per query. **Cons:** up to 4 GB a node, a replica to build, a full load per boot.

### Example

DC 7 and DC 9 cover customers A and B; nearer DC 7 has 1 milk, DC 9 has 5. Both order 2 milk, planning 1 from each. A commits first. B's lock on DC 7 waited and returns 0, so B rolls back to its savepoint, replans 2 from DC 9 and succeeds. A poll later, query nodes show 0 and 2.

## Alternatives Considered

### Order store

**Chosen:** One PostgreSQL 17 primary with two quorum synchronous standbys across three zones, under Patroni in strict mode.

- **Distributed SQL, such as CockroachDB.** Pro: a zone loss heals with no external failover manager, and writes scale out. Con: an order across ranges is a distributed commit with consensus writes, lengthening the hot count's hold against NFR17's 10 ms, for write scale no estimate needs.
- **PostgreSQL sharded by DC.** Pro: writes and hot counts spread over primaries. Con: an order spans DCs (FR8), so it needs a cross-shard atomic commit, for write scale no estimate needs.
- **Asynchronous standbys.** Pro: no commit waits on another zone. Con: a failover loses acknowledged orders, and their units sell again (NFR1).

### Order Transaction

**Chosen:** One server-side call that plans unlocked, locks the planned counts last in key order, replans twice, then locks every candidate.

- **Lock every candidate first.** Pro: one plan, no retries. Con: each order locks its items at all K covering DCs, so NFR17 holds per metro, not per DC.
- **A client-side Serializable transaction.** Pro: no PL/pgSQL, and the database finds every conflict. Con: each statement is a round trip under lock, and a hot count becomes serialization failures at NFR17's rate, each a retry or a refusal NFR17 forbids.

### DC per unit

**Chosen:** Nearest covering DC first, ties by `dc_no`.

- **Fewest DCs per order.** Pro: fewer pickups. Con: set cover, NP-hard, inside a call NFR3 bounds, and nothing asks for it.
- **Most stock first.** Pro: it spreads depletion. Con: nothing asks for it, and units ship from farther.

### Query path

**Chosen:** A full in-memory copy on every query node.

- **Query the standbys.** Pro: no replica to build. Con: 87,500,000 count reads a second (Estimates).
- **A sharded key-value cache.** Pro: off the shelf, and it scales out. Con: a query reads 100 × K keys across every shard, so its p99 is the slowest shard's (NFR2), and without a watermark NFR10's cutoff can't be enforced.

### Copy feed

**Chosen:** Each node polls a standby for the rows at or above its last snapshot's xmin.

- **Logical decoding from the primary.** Pro: an exact, commit-ordered stream with no re-reads. Con: its slot retains WAL on the ordering primary while a consumer is down, and a change sent before a standby holds it can vanish in a failover, so it needs hold-back, which took the archived v1 design four review rounds.
- **Poll by an `updated_at` timestamp.** Pro: plain SQL. Con: the stamp precedes the commit, so a row committing after a poll with an older stamp is missed for good (NFR9).
- **Diff snapshots with `pg_visible_in_snapshot`.** Pro: no re-reads. Con: a standby reports no in-progress xids, so a commit in flight at one poll is skipped by the next.

### Catalog storage

**Chosen:** The catalog's own schema in this cluster, written only by the catalog service.

- **A separate database cluster.** Pro: the catalog fails and scales on its own. Con: a second replicated cluster for 100,000 short rows, while NFR21 rests on the item IDs every node holds.

## Failure Modes and Observability

Eight failure modes matter; each names what fails and how it recovers.

- **The primary is down.** Every call but queries returns `503` until Patroni promotes a standby, about 40 s at default `ttl` and `loop_wait` (Task 2); pollers re-read their last 10 minutes. Slow: orders end `503 RETRY` at the deadline.
- **One standby is down or slow.** Commits and polls use the other (`ANY 1`).
- **Both standbys are down, or the primary and one.** Strict mode blocks commits, so orders end `503 RETRY`, mostly without taking units, until a standby returns (NFR1 over NFR11). Pollers use the primary; with none, queries fail at 290 s.
- **Patroni or its consensus store is down or slow.** Losing the store, Patroni demotes the primary unless `failsafe_mode` (assumed on) reaches every member. Slow: failover takes longer.
- **A hot count saturates.** Orders queue on its lock and end `503 RETRY` at the deadline, which NFR17 forbids (Open Question 1).
- **A node's copy is stale.** A query node past 20 s with a fresher peer returns `503 STALE` and leaves the balancer; a write node past 50 s refuses orders.
- **The catalog service is down.** Registrations and renames fail; other calls use their copies' item IDs (NFR21).
- **A count below 0.** The `CHECK` forbids it; pollers check each value and alert (NFR18).

Metrics that track:

- p99 latency and `5xx` rate per call, `copy_age_seconds` per node, `orders_short_total` and `negative_count_alert` (NFR18).
- `orders_retry_total` by cause, `unconfirmed` apart (NFR11).
- `place_order_passes` by pass, lock wait per count, and rows per poll.

## Open Questions

1. **Does a hot count's lock hold fit 5 ms?** It spans the later locks, the updates and a cross-zone commit. Current design: assumed yes (Task 1). If not, a hot count splits into four rows keyed `(dc_no, item_no, stripe)`; an order starts at the stripe its key hashes to and wraps, locking in key order, and copies sum the stripes.
2. **Does a query node hold 100 ms at 100 covering DCs?** Current design: assumed yes (Task 4). If not, add nodes; they share nothing.
3. **Are node clocks within 1 s of the primary's?** Current design: assumed yes. If not, the 20 s, 50 s and 290 s thresholds drop by the excess.
4. **May an order be refused ahead of FR19's order?** With no standby, a repeat of a successful key looks like a cancelled local-only one; with a directory over 50 s old, area and shortage can't be judged. Current design: assumed NFR1 and NFR13 win, so both get `503 RETRY`. If not, the repeat returns an order a failover may erase, or DC data NFR13 forbids decides the order.
5. **Can two `PUT`s from one DC arrive out of order?** A delayed older radius would overwrite a newer one. Current design: assumed a DC sends one at a time. If not, the call needs a revision, changing FR4 and FR25.
6. **Does NFR14 hold in degraded mode?** Unlike NFR13 it has no exception, yet a query node's item IDs are as old as its copy. Current design: assumed NFR13's exception applies, so a degraded query may mark a new item not found. If not, it must fail instead.
7. **Is "straight-line distance" great-circle distance?** Current design: assumed haversine on a 3,958.8-mile sphere over WGS 84. If not, only `covers` changes.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order function and hot-row benchmark | `place_order`; one count at 100 orders/s, the primary at 17,500 updates/s (FR7, FR8, FR9, FR14, FR17, FR19, FR22, FR23, FR26, NFR1, NFR5, NFR8, NFR17). | Task 2 |
| 2 | Order store | Primary, two standbys, Patroni in quorum strict mode, schema, `transaction_timeout`, a timed failover drill (FR10, NFR1, NFR11). | **Patroni** (external, PostgreSQL detects no failures) |
| 3 | Copy Poller | xmin rule, fallback, heartbeat, re-read, boot; tests that hold a transaction open across standby polls and promote a lagging standby (FR9, NFR9, NFR10, NFR13, NFR14). | Task 2 |
| 4 | Query node | `Copy`, freshness rule, the call, a benchmark at 25 and 100 covering DCs (FR1, FR2, FR12, FR13, FR18, FR25, NFR2, NFR4, NFR6, NFR7, NFR12). | Task 3, Task 5 |
| 5 | DC Directory | `covers`, the grid, `PUT /v1/dcs` (FR3, FR4, FR25, NFR13, NFR20). | Task 2 |
| 6 | Restocks | `apply_restock` and its call (FR5, FR16, FR20, FR24, FR27, NFR20). | Task 2 |
| 7 | Order API | Validation, order calls, the 900 ms deadline and cancel (FR6, FR11, FR18, FR21, NFR3, NFR22). | Task 1, Task 5 |
| 8 | Catalog service | Register, rename, read (FR15, NFR20, NFR21, NFR22). | Task 2 |
| 9 | Retention | Delete keys after 25 h; drop order partitions 31 days after their day (NFR15, NFR16). | Task 2 |
| 10 | Metrics and alerts | The metrics and alert above (NFR18). | Task 4, Task 7 |

## Appendix

**The `place_order` contract.**

```sql
-- Returns the order as jsonb. Raises KEY_REUSED, UNKNOWN_ITEMS, AREA_NOT_SERVED,
-- SHORT (detail: the short item IDs) or RETRY.
place_order(p_key text, p_fingerprint bytea, p_order_id uuid,
            p_lat float8, p_lng float8,
            p_dcs int[],          -- covering DCs nearest first; NULL when unknown
            p_unknown text[],     -- item IDs missing from the write node's copy
            p_items int[], p_qty int[])   -- distinct item numbers, quantity 1 to 10
  RETURNS jsonb
```

**The other tables.**

```sql
CREATE TABLE dcs (
  dc_no int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- the copy's slot
  dc_id text UNIQUE NOT NULL,                   -- the caller's ID (FR4)
  lat float8 NOT NULL, lng float8 NOT NULL,     -- fixed at registration (FR4, FR25)
  radius_miles float8 NOT NULL,                 -- 0 to 50 (FR3)
  xid xid8 NOT NULL);
CREATE TABLE order_keys (key text PRIMARY KEY,
  fingerprint bytea NOT NULL,     -- sha256 of sorted (item_id, quantity), no location
  order_id uuid NOT NULL, created_at timestamptz NOT NULL, seen_at timestamptz);
CREATE TABLE catalog.items (
  item_no int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  item_id text UNIQUE NOT NULL, name text NOT NULL, xid xid8 NOT NULL);
CREATE TABLE orders (order_id uuid PRIMARY KEY, key text, lat float8, lng float8,
  created_at timestamptz) PARTITION BY RANGE (order_id);    -- daily bounds
CREATE TABLE order_lines (order_id uuid, item_no int, dc_no int, units int,
  PRIMARY KEY (order_id, item_no, dc_no)) PARTITION BY RANGE (order_id);
CREATE TABLE restock_keys (key text PRIMARY KEY, dc_no int, item_no int,
  units bigint, created_at timestamptz, seen_at timestamptz);
CREATE TABLE heartbeat (node text PRIMARY KEY, primary_started timestamptz,
  xid xid8 NOT NULL);
```

**The freshness budget.**

```text
NFR9:   20 s threshold + 1 s clock offset = 21 s  <  30 s
NFR10:  290 s cutoff + 1 s clock offset = 291 s   <  300 s
NFR13:  50 s directory limit + 1 s = 51 s (orders); 21 s (queries)  <  60 s
normal: 2 s poll + replication lag + 1 s heartbeat  ~  3 s
```

## References

- [PostgreSQL 17: Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), the Read Committed re-check behind phase 6 and the Repeatable Read snapshot behind each poll.
- [PostgreSQL 17: Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), lock release on savepoint rollback, consistent lock order, and row lock conflicts.
- [PostgreSQL 17: SELECT, The Locking Clause](https://www.postgresql.org/docs/17/sql-select.html), `FOR UPDATE` locking after the sort.
- [PostgreSQL 17: Log-Shipping Standby Servers](https://www.postgresql.org/docs/17/warm-standby.html), synchronous and quorum commit, and why read-only transactions don't wait.
- [PostgreSQL 17: Hot Standby](https://www.postgresql.org/docs/17/hot-standby.html), standby visibility, query conflicts and `hot_standby_feedback`.
- [PostgreSQL 17: System Information Functions](https://www.postgresql.org/docs/17/functions-info.html), `pg_current_xact_id`, `pg_current_snapshot` and snapshot xmin.
- [PostgreSQL 17: System Administration Functions](https://www.postgresql.org/docs/17/functions-admin.html), `pg_last_xact_replay_timestamp`.
- [PostgreSQL 17: Client Connection Defaults](https://www.postgresql.org/docs/17/runtime-config-client.html), `transaction_timeout`.
- [PostgreSQL 17: Table Partitioning](https://www.postgresql.org/docs/17/ddl-partitioning.html), unique keys on partitioned tables.
- [PostgreSQL 17: Monitoring Database Activity](https://www.postgresql.org/docs/17/monitoring-stats.html), `pg_stat_replication`'s `reply_time` and `sync_state`, read by phase 4.
- [PostgreSQL `xid8funcs.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/utils/adt/xid8funcs.c), `pg_current_snapshot` copies only the in-progress array.
- [PostgreSQL `procarray.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/storage/ipc/procarray.c), standby snapshots and known-assigned xids.
- [Patroni: Replication modes](https://patroni.readthedocs.io/en/latest/replication_modes.html), quorum and strict synchronous modes, and lost cancelled commits.
- [Patroni: Dynamic Configuration](https://patroni.readthedocs.io/en/latest/dynamic_configuration.html), `ttl`, `loop_wait` and `failsafe_mode` defaults.
- [RFC 9562: Universally Unique IDentifiers](https://www.rfc-editor.org/rfc/rfc9562.html), the UUIDv7 layout.
- [design-doc/delivery-service/rfc.md at tag `delivery-service-v1`](https://github.com/LambdaNotFound/system-design/blob/9fffb3022d762def84ddef3a8e33aea2351c791c/design-doc/delivery-service/rfc.md), the archived design for the earlier requirements.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Nothing is live; counts arrive through restocks | NFR19 | observed |
| 87,500,000 count reads/s at average density, 350,000,000 at 100 DCs | NFR6 35,000 × FR1 100 × NFR7 25 or 100 | assumed (NFR6, NFR7 assumed) |
| 4 GB worst-case copy | NFR4 100,000 × 10,000 × 4 B | assumed (NFR4 assumed) |
| 1,750 and 17,500 count updates/s at peak | NFR5 350 × NFR8 5, or × FR6 50 | assumed |
| 10 ms per order on a hot count | NFR17: 1 s / 100 | inferred |
| A hot count's lock hold is under 5 ms | none yet; Task 1's benchmark | assumed |
| At most 52,500 rows a poll | 17,500 rows/s × (2 s poll + 1 s transaction) | assumed |
| 120 GB of counts at the worst case | 1,000,000,000 rows × 120 B; the row size is none yet, measure with `pg_total_relation_size` after Task 2 | assumed |
| 186 GB of orders over 31 days | 10,000,000 × 600 B × 31; the row size is none yet | assumed |
| 3,156 s a year of order downtime budget | NFR11: 0.0001 × 31,557,600 s | inferred |
| Quorum commit waits until WAL is replicated to the requested number of listed standbys; `synchronous_commit = on` waits for the standby to write the commit record to durable storage | https://www.postgresql.org/docs/17/warm-standby.html, 26.2.8.1 and 26.2.8.2, read 11/29/26 | observed |
| Read-only transactions and rollbacks don't wait for standbys | warm-standby.html, 26.2.8, read 11/29/26 | observed |
| A synchronous commit may never complete if a synchronous standby crashes | warm-standby.html, 26.2.8.4, read 11/29/26 | observed |
| Read Committed: a writer waits for the concurrent updater, then re-evaluates its WHERE on the updated row | https://www.postgresql.org/docs/17/transaction-iso.html, 13.2.1, read 11/29/26 | observed |
| Repeatable Read takes its snapshot at the first non-transaction-control statement | transaction-iso.html, 13.2.2, read 11/29/26 | observed |
| Locks taken after a savepoint are released when it is rolled back; consistent lock order avoids deadlocks | https://www.postgresql.org/docs/17/explicit-locking.html, 13.3.1 tip and 13.3.4, read 11/29/26 | observed |
| FOR KEY SHARE conflicts only with FOR UPDATE, not FOR NO KEY UPDATE | explicit-locking.html, Table 13.3, read 11/29/26 | observed |
| `SELECT ... ORDER BY ... FOR UPDATE` sorts first, then locks | https://www.postgresql.org/docs/17/sql-select.html, The Locking Clause, read 11/29/26 | observed |
| A unique key on a partitioned table must include the partition key | https://www.postgresql.org/docs/17/ddl-partitioning.html, 5.12.2.3, read 11/29/26 | observed |
| `pg_current_xact_id` assigns an xid; xid8 doesn't wrap; xids below a snapshot's xmin are finished | https://www.postgresql.org/docs/17/functions-info.html, 9.27.8, read 11/29/26 (through a summary; the page fetch was cut off) | observed |
| Hot standby transactions never get an xid; a commit is visible on a standby once its record is replayed | https://www.postgresql.org/docs/17/hot-standby.html, read 11/29/26 | observed |
| `hot_standby_feedback` defaults off and can bloat the primary; `max_standby_streaming_delay` defaults to 30 s | runtime-config-replication.html and hot-standby.html, read 11/29/26 | observed |
| `pg_current_snapshot` copies `xcnt`/`xip` only, with no recovery check | `xid8funcs.c` at b484afd, `pg_current_snapshot`, read 11/29/26 | observed |
| On a standby, GetSnapshotData leaves `xip` empty and puts running xids in `subxip` | `procarray.c` at b484afd, GetSnapshotData recovery branch, read 11/29/26 | observed |
| A standby snapshot's xmin is the oldest known-assigned xid, and every unobserved xid below the newest observed one is added as known-assigned | `procarray.c` at REL_17_STABLE, `KnownAssignedXidsGetAndSetXmin`, `RecordKnownAssignedTransactionIds`, read 11/29/26 | observed |
| No xid that later commits is below a standby snapshot's xmin | Inferred from the two rows above and xmax = latestCompletedXid + 1, which only finished, observed xids advance | inferred; Task 3 tests it |
| `pg_current_snapshot` reads `GetActiveSnapshot()`, which under Repeatable Read is the transaction snapshot the poll's reads use | `xid8funcs.c` at b484afd (observed for the call); the Repeatable Read part from memory of snapmgr.c | assumed; Task 3 tests it |
| A newly promoted primary reports a different `pg_postmaster_start_time()` than the old one | none yet; its postmaster started at its own boot, Task 3's promotion test | assumed |
| `xid8` columns support btree comparison and indexing | none yet; from memory of PostgreSQL 13's xid8 operators | assumed |
| Restocks check items in `catalog.items` on the primary, so a catalog-service outage doesn't block them | NFR21, FR16; design choice | inferred |
| NFR14 has no degraded-mode exception while NFR13 has one | NFR13, NFR14 | observed |
| `pg_last_xact_replay_timestamp` is the primary's commit time of the last replayed transaction | https://www.postgresql.org/docs/17/functions-admin.html, 9.28.4, read 11/29/26 | observed |
| `transaction_timeout` exists, default 0 (off) | https://www.postgresql.org/docs/17/runtime-config-client.html, 19.11.1, read 11/29/26 | observed |
| `pg_stat_replication` has `reply_time` and `sync_state` with value `quorum` | https://www.postgresql.org/docs/17/monitoring-stats.html, 27.2.4, read 11/29/26 | observed |
| Patroni quorum mode promotes only a standby certain to hold all transactions; strict mode blocks writes with no synchronous standby | https://patroni.readthedocs.io/en/latest/replication_modes.html, read 11/29/26 | observed |
| A backend cancelled during the synchronous wait leaves changes visible but unreplicated, lost on promotion | replication_modes.html, read 11/29/26 | observed |
| Patroni defaults: `ttl` 30, `loop_wait` 10, `failsafe_mode` false | https://patroni.readthedocs.io/en/latest/dynamic_configuration.html, read 11/29/26 | observed |
| About 40 s to replace a lost primary | ttl 30 s + loop_wait 10 s, defaults above; none yet, Task 2's drill | assumed |
| Patroni demotes the primary on losing its consensus store unless failsafe mode reaches every member | Patroni DCS Failsafe Mode page, not read this session; from v1's evidence | assumed |
| UUIDv7: 48-bit millisecond timestamp, then 74 random bits (12 + 62) | https://www.rfc-editor.org/rfc/rfc9562.html, 5.7, read 11/29/26 | observed |
| Haversine on a sphere of 3,958.8 miles | Mean Earth radius 6,371.0 km, from memory | assumed |
| A 1° grid cell lookup tests one cell's DCs; the rebuild is cheap | 10,000 DCs (NFR4); none yet, Task 5 | assumed |
| A heartbeat committed with `synchronous_commit = local` doesn't wait for standbys | PostgreSQL synchronous_commit levels, from memory | assumed |
| v1 spent four review rounds on its logical-decoding feed | v1 `review.md` Rounds 1 to 4 (`git show delivery-service-v1:design-doc/delivery-service/review.md`) | observed |
| The 10-minute re-read memory is 84 MB at most | 17,500 rows/s × 600 s × 8 B | assumed |

## Revision log

- R0: first draft.

## Objection responses
