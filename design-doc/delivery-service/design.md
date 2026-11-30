# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A local delivery service holds inventory across Distribution Centers (DCs), each delivering within its own radius of at most 50 miles. Nothing is live (NFR19): DCs will register and restock, search and checkout will query and order, and fulfillment will read orders by ID.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Copy** | A node's in-memory counts, DCs or item IDs, polled from PostgreSQL. |
| **Heartbeat** | A node's row, updated every second with the primary's time. |
| **Copy age** | The node's clock minus the copy's `as_of`, the newest heartbeat time it has polled. |
| **Amended** | Changed by either of the requirement doc's 11/29/26 amendments. |

## Problem Statement

Search asks 35,000 times a second (NFR6) for up to 100 items (FR1), each summed over 25 to 100 covering DCs (NFR7), within 100 ms at p99 (NFR2). Orders are 100 times rarer but take up to 50 items from several DCs all or nothing (FR7, FR8), never overselling (NFR1), up to 100 a second on one count (NFR17), at 99.99% uptime (NFR11). Only answers may lag, by 30 s (NFR9). The forcing question is how to keep authoritative counts that orders change atomically and durably, beside copies whose age each node can measure.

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

- Payments: checkout charges.
- Driver routing and delivery: reach arrives as each DC's radius (FR3).
- Search: callers bring item IDs (FR1).
- Removing catalog items: FR15 forbids it.
- Item prices, images and descriptions: an item is an ID and a name (FR15).
- Cancellations and returns: no call gives units back (FR5).
- Pushing orders to fulfillment: fulfillment reads them by ID (FR11).
- Geocoding: calls take latitude and longitude (FR1, FR6).
- Authentication and security: anyone with an order ID reads it (FR11).
- Disaster recovery: the store survives a zone's loss, not a region's, nor the permanent loss of the only up-to-date disk while the other is out of sync, which NFR1 doesn't cover (Amendment 11/29/26, second).
- Stock-check adjustments: only restocks and orders write counts (FR5).
- Load tests at NFR5's and NFR6's volumes, at NFR7's 100 covering DCs, and at 17,500 count updates/s (Amendment 11/29/26): NFR2 to NFR8 still bind the design, untested at those volumes. NFR17's benchmark stays in scope (Task 1).
- Node clocks over 1 s from the database's (Amendment 11/29/26): NFR9, NFR10 and NFR13 hold only within 1 s.

## Estimates

NFR4 to NFR8 are assumed, so every result from them is.

- **Query reads.** 35,000 queries/s × 100 items × 25 covering DCs = 87,500,000 count reads/s, 350,000,000/s at 100 DCs, against 1,750 writes/s, so queries read local memory.
- **Copy size.** 100,000 items × 10,240 cells (NFR4's 10,000 DCs, in blocks of 1,024) × 8 bytes = 8.2 GB at worst, so each query node holds it all in 16 GB and no query fans out.
- **Query nodes.** At 100 DCs, a probe's coverage lookup and 100 sums took 120 µs on one 3.2 GHz core. With 500 µs for HTTP and JSON (assumed), 35,000 queries/s × 620 µs = 22 cores, or six 8-core nodes at under 50% CPU. Three more cover losing a zone, so there are 9, three per zone.
- **Count writes.** Orders make 350/s × 5 items (NFR5, NFR8) = 1,750 count updates/s at peak, one DC per item; 17,500/s at FR6's 50. The brief gives no restock rate, so this assumes at most 5,000/s: above one per order line (1,750/s), and 1,000,000,000 first counts take 2.3 days (NFR19). The store is one unsharded primary, assumed enough for 22,500/s but untested (Out of Scope).
- **Hot row budget.** NFR17's 100 orders/s on one count leaves 10 ms per order. A hold under 5 ms keeps the row half busy, leaving room for waits on a second hot count, so an order is one call that locks counts last. Each update leaves a dead row version, which can't be removed while an older snapshot is open. A lock holder passes these twice, in its update's lookup and its key check: at 1 µs each (assumed), a 5 s snapshot costs 500 × 2 × 1 µs = 1 ms, and a 1,000 s one 200 ms. So no snapshot on the primary outlives 5 s.
- **Poll volume.** A 2 s poll also re-reads back to the last poll's oldest open transaction or newest heartbeat, assumed under 1 s: at most 22,500 rows/s × 3 s = 67,500 rows. Nine nodes read 303,750 rows/s: 9 MB/s at 30 bytes and 0.3 core at 1 µs (both assumed), so polls need no relay, and the primary can take them all.
- **Loading.** 1,000,000,000 rows × 1 µs (assumed) = 1,000 s, doubled for pauses (Copy Poller) to 2,000 s. Losing the whole fleet costs that once, of NFR12's 31,558 s a year. So a deploy loads each new node before it stops an old one.
- **Storage.** 1,000,000,000 count rows × 120 bytes = 120 GB; 10,000,000 orders/day × 600 bytes × 31 days (NFR16, plus today) = 186 GB; and 5,000 restock keys/s × 90,000 s × 100 bytes = 45 GB. Row sizes are assumed. So orders are partitioned only by day, for retention.
- **Downtime budget.** 0.01% of 31,557,600 s = 3,156 s a year (NFR11). The Appendix's assumed year of failovers, node faults and releases uses 2,552 s. Its one blocked failover takes 1,800 s, and a second would break the budget, so failover is automatic and Task 2 drills what blocks it.

## Proposed Solution

### Overview

This RFC defines a service over managed PostgreSQL 17, Cloud SQL Enterprise Plus with high availability (HA), that places each order in one transaction on the primary, whose commits reach disks in two zones, and answers queries from an in-memory copy on each query node, polled from two read replicas, or the primary if neither is current. Five conditions bound this: NFR17 rests on a benchmark (Open Question 1); NFR11 rests on an assumed event budget, and an unhealthy standby, maintenance or a backup blocks failover (Estimates); when most query nodes can't refresh, the rest may answer with older data than NFR9 allows (Open Question 2); NFR2 to NFR8's volumes are untested, and node clocks must be within 1 s of the primary's (Out of Scope); and while one disk is out of sync, commits rest on the other, whose permanent loss is out of scope.

Data takes these paths:

*Diagram: write nodes and the catalog service over one Cloud SQL primary, its disk mirrored to a standby's zone; two read replicas; query nodes polling a replica (dashed: the primary), write nodes the primary. Label the arrows: `place_order`, synchronous disk writes, asynchronous WAL, polls, heartbeats, the query nodes' `as_of` checks.*

- **Write node:** orders, restocks, DCs (Rust), at least one per zone.
- **Catalog service:** items (Rust).
- **Primary:** where counts change.
- **Standby:** takes over on the mirrored disk.
- **Read replicas:** the query nodes' usual source.
- **Query node:** the full copy (Rust).

### API

JSON over HTTPS. Only `5xx` counts against NFR11, NFR12, NFR20 and NFR22. No call returns a list. Outcomes are in checking order, FR19's for an order, though `503 RETRY` comes earlier when the store can't answer, and can in amended FR19's two cases (Durability, DC Directory).

- `POST /v1/availability` with `lat`, `lng`, `item_ids` (FR1): `400` (FR18, FR25); `503 STALE` (Query Node); `422 AREA_NOT_SERVED` (FR13); `200` with `as_of` and, per item, `quantity` or `not_found` (FR2, FR12).
- `POST /v1/orders` with `key`, `lat`, `lng`, `items` of `item_id` and `quantity` (FR6): `400` (FR18); `200` with the stored order for a successful key with the same items, or `422 KEY_REUSED` (FR22, FR23); `404 UNKNOWN_ITEMS` (FR14); `422 AREA_NOT_SERVED` (FR17); `409 SHORT` naming the short items (FR7); `503 RETRY` (FR26); `201` with the order. A failure leaves the key free (FR23).
- `GET /v1/orders/{order_id}` reads the primary: `200` with each item's units and DC (FR11), or `404` (FR21).
- `PUT /v1/dcs/{dc_id}` with `lat`, `lng`, `radius_miles` and an integer `revision`, always required (amended FR4): `400` for FR25's cases, changed coordinates included; `409 STALE_REVISION` below the stored revision; at it, an unchanged `200` for the same radius, else `409 REVISION_REUSED`; otherwise `201` or `200`. A retry is harmless.
- `POST /v1/dcs/{dc_id}/restocks` with `key`, `item_id`, `units` (FR5): `400` (FR25, or `units` over 2^63 - 1, the `bigint` limit); `200` with the first result for an applied key with the same DC, item and units, else `422 KEY_REUSED` (FR24); `404 DC_NOT_FOUND` (FR20); `404 ITEM_NOT_FOUND` (FR16); `400` if the count would pass that limit; `200`. A rejection leaves the key free (FR27).
- Catalog (FR15): `POST /v1/items` with `item_id`, `name` (`201`, `409 EXISTS`); `PUT /v1/items/{item_id}/name` (`200`, `404`); `GET /v1/items/{item_id}` (`200`, `404`). A register retried after a timeout may get `409`.

### Data model and storage

The access patterns, most frequent first:

1. Sum an item's counts over covering DCs, 3,500,000 items/s, from the copy (NFR6).
2. Check and take up to 50 × K counts atomically (FR7, NFR1).
3. Find an order or restock key (FR22, FR24).
4. Read recently written rows (copies).
5. Read an order or item by ID (FR11, FR15).

Pattern 2 needs multi-row atomicity under row locks, and NFR1 acknowledged commits that survive a failover. Cloud SQL's PostgreSQL gives both: with HA, no session sees a commit until disks in two zones hold it (Durability has the exception), so order code needs no check that what it reads will survive a failover. The counts (other tables in the Appendix):

```sql
CREATE TABLE counts (
  dc_no int REFERENCES dcs, item_no int,
  units bigint NOT NULL CHECK (units >= 0),     -- NFR1
  xid xid8 NOT NULL,                            -- pg_current_xact_id() on every write
  PRIMARY KEY (dc_no, item_no));                -- also the global lock order
CREATE INDEX ON counts (xid);                   -- likewise on dcs and catalog.items
```

A missing row is 0 (FR2); DC and item IDs get `int` numbers at registration. An order key's fingerprint leaves out the location (FR22, FR23). Order IDs are UUIDv7 from the write node, so orders and lines are range-partitioned daily by `order_id`: a read by ID touches one partition, and unique keys hold the partition key, as PostgreSQL requires.

**Partitions.** An hourly job on the write nodes, one at a time under an advisory lock, keeps 14 days of partitions ready. It creates each as its own table and attaches it, and later detaches it `CONCURRENTLY` before dropping it. Both take only `SHARE UPDATE EXCLUSIVE` on the parent, which blocks no insert or read (NFR3, NFR11; Appendix).

### DC Directory

Both node kinds use one Rust module (Appendix) for coverage, by haversine on a 3,958.8-mile sphere (amended FR3), and for FR8's fill order, nearest first. The Copy Poller feeds its `Directory`; a change rebuilds it aside and swaps it in. A lookup scans every DC's unit vector, keeps those whose dot product with the location's is at least cos(radius / 3,958.8) - 10^-12, and lets haversine decide. Poles and the antimeridian need no special case: the probe matched haversine alone at 20,000,000 points near circle edges, theirs included, and took 24 µs a lookup. On a write node whose directory is over 50 s old, orders get `503 RETRY` at the area check (amended FR19), so DC changes reach orders within 56 s and queries within 21 s, unless degraded (NFR13, Appendix).

**Revisions.** A `PUT` locks the DC's row `FOR NO KEY UPDATE`, then picks API's outcome and updates it (amended FR4, FR25). If there is none, it inserts with `ON CONFLICT DO NOTHING` and starts over on a conflict. An upsert would use up a `dc_no` on every call; here only a lost race to register does. Numbers stop at 2,147,483,647, when registrations fail.

**Pros:** no spatial index or edge cases. **Cons:** each lookup reads all 10,000 DCs, and both node kinds must deploy the same module.

### Catalog Service

The catalog service owns items (FR15), and only it writes the `catalog` schema. Registration reads the ID first, then inserts as a `PUT` does, so a repeat gets `409` without using an `item_no`. Orders and restocks accept the item once its commit returns, and queries at a later poll (NFR14); none calls the service (NFR21).

**Pros:** no second item store to keep in step. **Cons:** `place_order` and `apply_restock` read `catalog.items`, so a change to its key columns must suit both, and an outage of this cluster stops the catalog too.

### Restocks

A restock is one transaction, `apply_restock` (FR5). It inserts the key row, or on conflict returns the stored result when DC, item and units match, else raises `KEY_REUSED` (FR24). It raises `DC_NOT_FOUND` for a DC missing from the primary's `dcs` (FR20) and `ITEM_NOT_FOUND` for an item missing from `catalog.items` (FR16), then upserts the units.

**Pros:** a new DC or item works at once, and a retry adds nothing. **Cons:** each call adds one item and waits for a two-zone commit, so a full first load takes days, and it can make orders wait for a hot count.

### Order Transaction

The write node validates the request (FR18), finds covering DCs (unknown past 50 s), and makes one autocommit call, `place_order` (Appendix). A raise rolls back the key row, freeing the key (FR23). As in restocks, items are checked on the primary: amended NFR14 excepts only queries.

Its phases:

```text
1. key:     INSERT INTO order_keys ON CONFLICT DO NOTHING; a concurrent same-key
            attempt waits on the unique index (FR22). On conflict: same
            fingerprint, return the stored order (FR22, FR26); else raise
            KEY_REUSED (FR23). If cleanup just deleted the row, insert again.
2. faults:  map item IDs through catalog.items, or raise UNKNOWN_ITEMS (FR14);
            RETRY if coverage is unknown; AREA_NOT_SERVED if no DC covers (FR17).
3. plan:    read all candidate counts in one unlocked SELECT; fill each item from
            covering DCs nearest first (FR8), or raise SHORT (FR7).
4. take:    in an exception block, insert the order and its lines, then SELECT the
            planned counts ORDER BY dc_no, item_no FOR UPDATE. If all hold their
            planned units, UPDATE them with a fresh xid; return the order. Else
            raise: the block undoes its work, freeing the locks. Go to 3, twice.
5. last:    in a new block, lock every candidate count in the same order and plan
            on the locked values. If they fill the order, insert and UPDATE as in
            4. Else read all candidates in a new unlocked SELECT: raise SHORT if
            they fall short too; else undo the block and repeat 5.
```

**Optimistic planning.** Phase 4 checks that each count still has enough, not that it's unchanged ([optimistic concurrency control](../../concepts/optimistic-concurrency-control.md)). Phase 5 keeps a large order from retrying forever.

**True shortages.** `FOR UPDATE` returns waited-for rows as last committed but misses rows inserted since it began, so its result may match no real state. `SHORT` comes only from an unlocked `SELECT`, whose snapshot is one committed state, new rows included; in phase 5 the locked counts can't change under it. Phase 5 repeats only when a row inserted since the locks began would help. The repeat locks that row too, and rows are never deleted, so it ends within 50 × K rows or at the deadline. No lock outlives its block, which keeps the lock order.

**Exception blocks.** PL/pgSQL has no savepoints, but an error leaving a block with a handler undoes its writes and frees its locks. `pg_current_xact_id()` stays the top-level xid inside it, as the poll rule needs.

**No overselling.** An order locks and checks each count it takes from; at Read Committed, a lock that waited returns the row as last committed (NFR1).

**No deadlock.** Orders lock counts in `(dc_no, item_no)` order, which `FOR UPDATE` follows after `ORDER BY`. A restock locks one, and its foreign-key `FOR KEY SHARE` doesn't conflict with a radius change's `FOR NO KEY UPDATE`.

**Counts last.** A hot count stays locked through the commit, so phase 4 inserts first, outside NFR17's 10 ms.

**Durability.** NFR9's 30 s covers what shoppers see, not confirmed orders. If the primary dies with the only copy of Alice's order for the last milk, the next one sells that milk to Bob (NFR1). So a commit waits for both zones' disks, and a failover starts from the standby zone's.

- **Repeats.** With `synchronous_commit` left `on`, others see a commit only once it's flushed, so a repeat returns any order it sees at once (FR22).
- **Unknown outcomes.** At its own 900 ms deadline (NFR3), the write node cancels the call, returns `503 RETRY` and drops the connection. A stalled flush ignores that, so the order may still commit and keep its units. A same-key retry within NFR15 waits on the key row, then returns the order or tries again (FR26); until the outcome is known, it gets `503 RETRY` (amended FR22).
- **Stuck connections.** Each call class has its own database role, whose `CONNECTION LIMIT` counts the server's connections, abandoned ones included: 400 for orders, 900 in all of 1,000 (Appendix). Past it, orders get `503 RETRY` at once, while order reads (NFR22), polls and heartbeats keep theirs.
- **One disk out of sync.** By Compute Engine's docs, which Task 2 must confirm for Cloud SQL, writes continue on the healthy disk. If its zone fails too, they stop, not restart from older data (NFR1). Only that disk's permanent loss loses orders (Out of Scope).

```mermaid
sequenceDiagram
    participant C as Checkout
    participant W as Write node
    participant P as Primary
    participant D as Disks in two zones
    C->>W: POST /v1/orders with key, location and items
    W->>W: validate, covering DCs nearest first
    W->>P: SELECT place_order(key, fingerprint, order_id, dcs, item IDs)
    P->>P: key row, item check, plan, order rows, lock and update counts
    P->>D: flush WAL up to the commit
    D-->>P: stored in both zones
    P-->>W: order with its lines
    W-->>C: 201 order
```

**Pros:** multi-DC atomicity without distributed commit, and no client round trip under a hot lock. **Cons:** write scale ends at one machine, logic lives in PL/pgSQL, and NFR17 rests on two-zone commit latency.

### Copy Poller

A shared Rust poller refreshes each copy every 2 s. Write nodes copy only DCs, from the primary, so replica lag never stops orders (NFR11). Query nodes copy counts, DCs and item IDs from the replica with the newer heartbeat, or from the primary if neither replica's is under 10 s old. So they go degraded only when no server they can reach is current (NFR10). Each poll:

```text
1. BEGIN REPEATABLE READ READ ONLY; xmin := pg_snapshot_xmin(pg_current_snapshot());
   read the newest heartbeat's time and xid. Skip if its time is before as_of.
2. read the copied tables' rows with xid >= prev_xmin.
3. store each row's value; publish as_of := the heartbeat's time;
   prev_xmin := min(xmin, heartbeat xid).
```

**Why xmin.** Transactions don't commit in xid order, so a poll above the highest xid seen can miss one (Appendix). Every xid below a snapshot's xmin is finished, so a row whose visible version's xid is under `prev_xmin` was visible to the previous poll and is in the copy; any other row is read again, harmlessly, as values are absolute and rows never deleted. If a new source's snapshot is older, polling from its xmin next repairs any row set back. On a replica, xmin is the oldest xid counted as running, and every unfinished xid below the newest seen is counted.

**Heartbeat.** Each node updates its `heartbeat` row every second, setting it to the primary's clock before the commit. A commit acknowledged by that time is earlier in the WAL, so any server's snapshot that shows the heartbeat shows that commit too. It also proves that the server could still commit: once a failover stops the old primary writing to its disk, no heartbeat commits there, so `as_of` stops for any poller still connected (NFR9, NFR13; Task 2).

**Failover.** No copy holds a commit that a failover loses: replicas get only flushed WAL, and the primary shows only flushed commits. But after a crash, PostgreSQL can reuse an xid unless a higher one committed durably. Uncapped, a poll of the primary could move `prev_xmin` past that xid and miss its reuse. A visible heartbeat is flushed, so its xid caps `prev_xmin` safely.

**Short snapshots.** A 5 s `transaction_timeout` on every role limits how long a snapshot keeps dead versions on the primary (Estimates), and how far a transaction holds `prev_xmin` back. A stalled flush escapes it, but holds up every later commit too, so few versions die meanwhile. `hot_standby_feedback` stays off, so no replica, even a stalled one, holds back that cleanup. A poll over 50,000 xids behind catches up in smaller snapshots (Appendix).

**Loading.** A starting node reads each table from one replica by `ctid` range, 4,096 blocks per snapshot, and polls that replica before and after each chunk (Appendix). A row unchanged since the first poll is still in its block when read. Any later change, even one that moves a row to a block already read, has an xid at or above the previous poll's xmin when a poll first sees it, so that poll reads it. Rows must move only by updates, so nothing rewrites these tables (`VACUUM FULL`). The poll after the last chunk makes the node ready.

**Replay conflicts.** Replay waits for a replica read that needs removed versions, a pinned page or a table whose exclusive lock it's replaying. `max_standby_streaming_delay`, set to 5 s, bounds that wait, then the read is cancelled and runs again. Loads pause while their replica's heartbeat is over 5 s old, so replay catches up. They never read the primary.

**Pros:** no slot, relay or timing assumption, and no replica slows a hot row. **Cons:** re-reads, an `xid` index write per count update, replay that waits for reads, and rules to test on Cloud SQL (Task 3).

### Query Node

A query node answers from its copy without a network call (NFR2, NFR12). It gives each DC and item its own slot as it loads them, so gaps in `dc_no` and `item_no` cost nothing. A stocked item's array holds one 8-byte cell per DC slot, for the whole `bigint` range, in blocks of 1,024 (Appendix). Every 1,024 DCs past NFR4's 10,000 add 0.8 GB, and `copy_bytes` alerts at 80% of memory.

**Concurrency.** One apply task writes: it stores cells `Relaxed`, swaps in any longer arrays, then stores `as_of` with `Release`. A query loads `as_of` with `Acquire` first, so every cell it reads is at least that new.

**The freshness rule.** Copy age is normally 3 s plus replication lag (Appendix). Each second, off the request path, a node asks every other node in the fleet's DNS record, ready or not, for its `as_of`, with a 500 ms timeout. An answer counts for 3 s; a loading node's has no `as_of`. With `n` = 9 configured nodes, itself included, its state is:

```text
Fresh:     copy age up to 20 s. Answers (NFR9).
Behind:    20 to 290 s, and fewer than 5 nodes answered (itself included), or at
           least 5 have an as_of 5 s or more newer. 503 STALE, not ready.
Degraded:  20 to 290 s otherwise. Answers (NFR10), and may miss a new item (NFR14).
Expired:   over 290 s, or loading. 503 STALE, not ready (NFR10).
```

A request checks its copy's age itself; past 20 s, a state over 3 s old counts as Behind. Each case keeps:

| Case | State | Keeps |
| --- | --- | --- |
| Only a minority can't refresh, whether or not it reaches its peers | Behind, so at least 5 nodes stay ready, at 55% CPU | NFR9 |
| Shared lag crosses 20 s, either way | no node is 5 s newer (polls differ by 3 s): Fresh or Degraded | NFR9 to age 29 s, then NFR10; NFR12 |
| Only a minority can refresh | the rest are Degraded, so it doesn't take the full load | NFR12; NFR9 by Open Question 2 |
| Refreshing resumes | once 5 are newer, the rest are Behind until their next poll | NFR9 |
| Under 5 nodes reach each other | Behind past 20 s | NFR9, not NFR12 |

```mermaid
sequenceDiagram
    participant S as Read replica, or the primary
    participant Q as Query node
    participant P as Other query nodes
    participant R as Search
    Q->>S: snapshot xmin, newest heartbeat and rows at or above prev_xmin
    S-->>Q: rows, xmin, heartbeat time and xid
    Q->>Q: store cells, then as_of, and set prev_xmin
    Q->>P: each second, GET as_of
    P-->>Q: as_of
    Q->>Q: set Fresh, Behind, Degraded or Expired
    R->>Q: POST /v1/availability with location and items
    Q->>Q: age and state check, covering DCs, sum each item over them
    Q-->>R: quantities and as_of
```

**Pros:** no lock or network call per query. **Cons:** each node holds up to 8.2 GB, takes up to 2,000 s to load it, and polls; and NFR9 needs a majority of nodes to reach each other.

### Example

DC 7 and DC 9 cover customers A and B; nearer DC 7 has 1 milk, DC 9 has 5. Both order 2, planning 1 from each. A commits first; B's lock on DC 7 returns 0, so B takes 2 from DC 9. A poll later, query nodes show 0 and 2.

## Alternatives Considered

### Order store

**Chosen:** Managed PostgreSQL 17: one Cloud SQL Enterprise Plus primary with HA across two zones, and two read replicas.

No provider's SLA bounds NFR11's seconds of refused orders, so these compare mechanisms. Commit latency under a hot lock is unmeasured for all.

- **RDS Multi-AZ DB cluster.** Pro: the strongest rival. Failover is usually under 35 s, against about 60 s. Either reader can take over, where one unhealthy standby, maintenance or a backup blocks Cloud SQL's. With no reader left, orders stop rather than rest on one copy (NFR1). Con: it uses the engine's own replication, and PostgreSQL's shows a commit whose wait was cancelled or cut off before any reader has it. So each repeat, shortage verdict and writer poll would first need its own replicated write (NFR1, FR7, FR22). Faster failovers save about 100 s of NFR11's 3,156 s a year, and perhaps the 1,800 s blocked one; the assumed year fits without either (Appendix). If Task 1 or 2 shows that Cloud SQL misses NFR17 or NFR11, test this store next.
- **Patroni with two synchronous standbys.** Pro: it runs anywhere, and strict mode stops writes with no standby left. Con: it shows cancelled waits too, and the team runs failover and its consensus store, whose loss can demote the primary (NFR11).
- **Aurora PostgreSQL.** Pro: three-zone storage, and failover often under 30 s. Con: its readers share storage, so community source can't back the xmin rule, and a wrong rule loses updates (NFR9).
- **Sharded writes: CockroachDB, or PostgreSQL by DC.** Pro: writes scale out, and CockroachDB heals a zone loss itself. Con: an order spans DCs (FR8), so a distributed commit holds hot counts longer against NFR17's 10 ms, for scale no estimate needs.
- **Asynchronous failover replicas.** Pro: no commit waits on another zone. Con: Alice's milk sells twice (Durability).

### Order Transaction

**Chosen:** One server-side call that plans unlocked, locks the planned counts last in key order, tries that twice, then locks every candidate.

- **Version checks.** Pro: no lock until the write, and any change is caught, which suits rare conflicts. Con: with 1,000 units, one sale fails another's check with 999 left. At NFR17's rate and a 5 ms window, a sale takes 2 attempts, where a lock takes 1 and a 2.5 ms wait (Appendix). Both cap at one sale per window.
- **Lock every candidate first.** Pro: one plan, no retries. Con: each order locks its items at all K covering DCs, so NFR17 holds per metro, not per DC.
- **A client-side Serializable transaction.** Pro: no PL/pgSQL, and the database finds every conflict. Con: each statement is a round trip, and a hot count at NFR17's rate fails serialization, forcing retries or refusals.

### DC per unit

**Chosen:** Nearest covering DC first, ties by `dc_no`.

- **Fewest DCs per order.** Pro: fewer pickups. Con: set cover is NP-hard, inside a call NFR3 bounds.

### DC lookup

**Chosen:** A filtered scan of every DC.

- **A 1° grid.** Pro: a lookup tests only nearby DCs. Con: it needs wrapping rules at the poles and antimeridian (FR3), and saves at most 24 µs of a 620 µs query.

### Query path

**Chosen:** A full in-memory copy on every query node.

- **Query the replicas.** Pro: no copy to build. Con: 87,500,000 count reads a second (Estimates).
- **A key-value cache sharded by area.** Pro: nearby DCs share shards, so most queries read one or a few, and no node loads everything. After each shard's updates, the feed writes "complete up to T", and a query uses its oldest T (NFR10). Con: 8.2 GB fits a node, and the cache still needs the copy feed, plus failover, monitoring and, unless shards do the sums, 7 Gbit/s at peak (Appendix). It wins if the data outgrows a node, or too many nodes poll or reload.

### Freshness rule

**Chosen:** A state from most nodes' copy ages, set off the request path.

- **Each node decides alone.** Pro: no peer calls. Con: a node cut off from the database serves data up to 290 s old while the rest are fresh (NFR9).
- **Refuse whenever any peer is fresher.** Pro: keeps NFR9 in every case. Con: if one node can refresh, it gets the whole load (NFR12).

### Copy feed

**Chosen:** Polling for rows at or above the last snapshot's xmin, capped at a heartbeat's xid, with loads in short snapshots.

- **Load in one snapshot.** Pro: no chunk rule. Con: a 1,000 s snapshot makes replay wait or cancel it. `hot_standby_feedback` stops cleanup conflicts but keeps 100,000 dead versions of a hot row: 200 ms per lock (NFR17, Estimates).
- **Poll by `updated_at` with a 15 s overlap.** Pro: easier to explain, and it fits NFR9, as re-reads add work, not necessarily delay. Con: a poll re-reads up to 22,500 × (2 + 15) = 382,500 rows, 114,750 at average order size, and silently loses any change not visible within the overlap (NFR9). `transaction_timeout` doesn't rule that out: commit stalls, failover clock changes and polls of the primary would each need proof.
- **Logical decoding from the primary.** Pro: an exact, commit-ordered stream with no re-reads. Con: a slot retains the primary's WAL while its consumer is down, and each node needs one, or a relay with its own failover.

### Catalog storage

**Chosen:** The catalog's own schema in this cluster.

- **A separate cluster, and an item copy here.** Pro: the catalog survives this cluster's outages, and orders and restocks read only the copy, so they never need the other. Con: NFR14 gives orders no exception, and a feed that stalls for a minute breaks it, so a registration must write both clusters before it returns. It then needs both up (NFR20) and a repair for crashes between writes, plus a second HA cluster, for 100,000 short rows.

## Failure Modes and Observability

Nine failure modes matter, each with its recovery.

- **The primary or its zone is down.** Every call but queries returns `503` until Cloud SQL fails over, about 60 s; nodes then reconnect. Maintenance, a backup or an unhealthy standby blocks that, at NFR11's cost.
- **The primary's disk stalls or slows.** Orders end `503 RETRY` at the deadline. Commits stuck in the flush fill their role's connections, 400 orders in about 1.1 s at peak, so later orders fail at once and only cached order reads still answer (Stuck connections). Heartbeats stall too, so directories expire at 50 s and queries go degraded.
- **The standby's zone is down.** Orders continue on one disk (Durability), without failover until Cloud SQL repairs the standby. `available_for_failover` shows that; whether it shows an out-of-sync disk is a gap (Task 2).
- **A read replica is down or slow.** Polls use the other, then the primary. With both gone, new nodes can't load.
- **Query nodes are lost or cut off.** The freshness rule decides who answers. A new node takes up to 2,000 s to load.
- **A hot count saturates.** Queued orders end `503 RETRY`, which NFR17 forbids (Open Question 1). An old snapshot on the primary can cause it, so one over 10 s alerts.
- **Order partitions run out.** Every order would fail (NFR11). An alert fires when under 7 days remain.
- **The catalog service is down.** Registrations, renames and item reads fail; the rest don't call it (NFR21).
- **A count below 0.** The `CHECK` forbids it; pollers check each value and alert (NFR18).

Metrics that track:

- p99 latency and `5xx` rate per call, `copy_age_seconds` and state per node, `orders_short_total` and `negative_count_alert` (NFR18).
- `orders_retry_total` by cause, `connections_in_use` by role, `available_for_failover`, `partition_days_ahead` (NFR11).
- `place_order_passes`, lock wait per count, `oldest_snapshot_seconds`, `copy_bytes`, replica reads cancelled, and rows per poll.

## Open Questions

1. **Does a hot count's lock hold fit 5 ms?** It spans the later locks, the updates, up to 1 ms of dead versions and a two-zone commit. An order with two hot items also holds the first while it waits for the second; that took a simulated 8 ms to about 10 ms, too long (Appendix). Current design: assumed yes. Task 1 passes if, for an hour, the mean hold after the last lock stays under 5 ms and load causes no `503 RETRY`. If it fails, a hot count splits into four rows keyed `(dc_no, item_no, stripe)`; an order picks stripes from its key's hash onward but locks in key order, and copies sum them.
2. **When only a minority of query nodes can refresh, does NFR10 apply to the rest?** Current design: assumed yes, so they answer with data up to 290 s old. If not, they refuse, and the few that can refresh take all the load (NFR12).

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order function and hot-row benchmark | `place_order`, with a test that inserts a count while phase 5 waits; Open Question 1's hour at 100 orders/s on one count, alone and with 25% and 50% two-hot-item orders, while 9 pollers read the primary and a 5 s snapshot is always open there (FR7, FR8, FR9, FR14, FR17, FR19, FR22, FR23, FR26, NFR1, NFR5, NFR8, NFR17). | Task 2 |
| 2 | Order store | Cloud SQL, two replicas in different zones, schema, roles, flags; timed failovers, also during a backup, with a stalled disk, and with the old primary cut off but still polled (FR10, NFR1, NFR11). | **Google Cloud** (external, runs Cloud SQL) |
| 3 | Copy Poller | xmin rule and cap, heartbeat, loading; tests of open transactions, replica switches, cancelled reads and xid reuse after a crash; a timed 1,000,000,000-row load (FR9, NFR9, NFR10, NFR13, NFR14). | Task 2 |
| 4 | Query node | `Copy`, the freshness rule with each of its cases, the call (FR1, FR2, FR12, FR13, FR18, FR25, NFR2, NFR4, NFR6, NFR7, NFR12). | Task 3, Task 5 |
| 5 | DC Directory | `covers` and the scan, tested against haversine alone; `PUT /v1/dcs` and revisions (FR3, FR4, FR25, NFR13, NFR20). | Task 2 |
| 6 | Restocks | `apply_restock` and its call (FR5, FR16, FR20, FR24, FR27, NFR19, NFR20). | Task 2 |
| 7 | Order API | Validation, order calls, the 900 ms deadline (FR6, FR11, FR18, FR21, NFR3, NFR22). | Task 1, Task 5 |
| 8 | Catalog service | Register, rename, read (FR15, NFR20, NFR21, NFR22). | Task 2 |
| 9 | Partitions and retention | Create partitions 14 days ahead, drop them 31 days after their day; delete keys after 25 h (NFR11, NFR15, NFR16). | Task 2 |
| 10 | Metrics and alerts | The metrics and alerts above (NFR18). | Task 4, Task 7, Task 9 |

## Appendix

**The `place_order` contract.**

```sql
-- Returns the order as jsonb. Raises KEY_REUSED, UNKNOWN_ITEMS, AREA_NOT_SERVED,
-- SHORT (detail: the short item IDs) or RETRY.
place_order(p_key text, p_fingerprint bytea, p_order_id uuid,
            p_lat float8, p_lng float8,
            p_dcs int[],          -- covering DCs nearest first; NULL when unknown
            p_item_ids text[], p_qty int[])   -- distinct item IDs, quantity 1 to 10
  RETURNS jsonb
```

**The coverage module.**

```rust
/// Haversine on a sphere of 3,958.8 statute miles; radius_miles > 0 and
/// distance <= radius_miles, boundary included.
pub fn covers(dc: &Dc, at: LatLng) -> bool;
/// Covering DCs nearest first, ties by dc_no: FR8's fill order.
pub fn covering(dir: &Directory, at: LatLng) -> Vec<DcNo>;
```

**The other tables.**

```sql
CREATE TABLE dcs (
  dc_no int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- the copy's slot
  dc_id text UNIQUE NOT NULL,                   -- the caller's ID (FR4)
  lat float8 NOT NULL, lng float8 NOT NULL,     -- fixed at registration (FR4, FR25)
  radius_miles float8 NOT NULL,                 -- 0 to 50 (FR3)
  revision bigint NOT NULL,                     -- only ever rises (amended FR4)
  xid xid8 NOT NULL);
CREATE TABLE order_keys (key text PRIMARY KEY,
  fingerprint bytea NOT NULL,     -- sha256 of sorted (item_id, quantity), no location
  order_id uuid NOT NULL, created_at timestamptz NOT NULL);
CREATE TABLE catalog.items (
  item_no int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  item_id text UNIQUE NOT NULL, name text NOT NULL, xid xid8 NOT NULL);
CREATE TABLE orders (order_id uuid PRIMARY KEY, key text, lat float8, lng float8,
  created_at timestamptz) PARTITION BY RANGE (order_id);    -- daily bounds
CREATE TABLE order_lines (order_id uuid, item_no int, dc_no int, units int,
  PRIMARY KEY (order_id, item_no, dc_no)) PARTITION BY RANGE (order_id);
CREATE TABLE restock_keys (key text PRIMARY KEY, dc_no int, item_no int,
  units bigint, created_at timestamptz);
CREATE TABLE heartbeat (node text PRIMARY KEY, xid xid8 NOT NULL);
```

**The freshness budget.**

```text
NFR9:   20 s threshold + 1 s clock offset = 21 s  <  30 s
NFR10:  290 s cutoff + 1 s clock offset = 291 s   <  300 s
NFR13:  50 s directory limit + 1 s = 51 s (orders); 21 s (queries)  <  60 s
normal: 2 s poll + 1 s heartbeat + replication lag  =  3 s + replication lag
```

**A commit that a highest-xid poll misses**, if poll 2 asks only for xids above 101; with poll 1's xmin of 100, it asks for xids of 100 and above and rereads eggs harmlessly.

| Time | What happens |
| --- | --- |
| 0 s | Order 100 changes milk from 5 to 3 but hasn't committed. |
| 1 s | Order 101 changes eggs and commits. |
| 2 s | Poll 1 sees the new eggs and still 5 milk; its highest xid is 101, its xmin 100. |
| 3 s | Order 100 commits. |
| 4 s | Poll 2 must find the milk change. |

**One hot count at 100 orders/s**, for random arrivals, with the read-to-commit window equal to the lock hold; illustrative, not benchmarks. With `r` = 100/s and window `W`, attempts are `1 / (1 - rW)` and the mean lock wait is `rW × W / (2 × (1 - rW))`.

| Window | Version-check attempts per sale | Mean lock wait |
| --- | --- | --- |
| 5 ms | 2 | 2.5 ms |
| 8 ms | 5 | 16 ms |
| 10 ms or more | can't keep up | can't keep up |

**Two hot counts at 100 orders/s each**, simulated with random arrivals and fixed holds, taking the same count first; the table gives the first count's mean hold, which includes the wait for the second.

| Hold after the last lock | 0% of each count's orders take both | 25% | 50% | 75% | 100% |
| --- | --- | --- | --- | --- | --- |
| 5 ms | 5.0 ms | 5.5 ms | 5.6 ms | 5.4 ms | 5.0 ms |
| 8 ms | 8.0 ms | 10.0 ms, can't keep up | 10.1 ms, can't keep up | 9.3 ms | 8.0 ms |

**Why each part is there:**

| Part | Reason | Forced or chosen |
| --- | --- | --- |
| Synchronous two-zone commits | Confirmed orders survive a failover (NFR1). | forced |
| Automatic failover | A wait for a person could spend NFR11's year of downtime. | forced |
| Cloud SQL | It runs the failover, with a 99.99% SLA. | chosen over Patroni and AWS |
| Writes on one disk while the other is out of sync | Orders continue if one zone fails (NFR11). | set by Cloud SQL's disks (Open Question 2) |
| Two read replicas | If one fails, query nodes still poll off the primary (NFR12). | chosen |
| Polling every 2 s | NFR9 allows answers to lag 30 s. | chosen |
| xmin | It needs no timing assumption. | chosen over the 15 s overlap |

**Minor rivals and their arithmetic:**

- **Most stock first, as the DC per unit.** It spreads depletion, but units ship from farther, and no requirement asks for it.
- **Cache traffic, if shards don't do the sums.** 35,000 queries/s × 100 items × 25 DCs × 10 bytes (assumed) = 875 MB/s = 7 Gbit/s.
- **Cache keys scattered over 50 shards.** If each is independently slow 1% of the time, 1 - 0.99^50 = 39% of queries that touch all 50 meet a slow one.
- **Polling by `updated_at` with no overlap.** It misses a row that commits after a poll with an older stamp.
- **Snapshot diffs with `pg_visible_in_snapshot`.** A standby lists no in-progress xids, so they can miss a commit in flight at the previous poll.

## References

- [PostgreSQL 17: Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), the Read Committed re-check behind phase 5 and the Repeatable Read snapshot behind each poll.
- [PostgreSQL 17: Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), lock release on savepoint rollback, consistent lock order, and row lock conflicts.
- [PostgreSQL 17: SELECT, The Locking Clause](https://www.postgresql.org/docs/17/sql-select.html), `FOR UPDATE` locking after the sort.
- [PostgreSQL 17: INSERT](https://www.postgresql.org/docs/17/sql-insert.html), the row lock an upsert takes even when its condition fails.
- [PostgreSQL 17: Asynchronous Commit](https://www.postgresql.org/docs/17/wal-async-commit.html), the flush a synchronous commit waits for, and that a session can change the mode.
- [PostgreSQL 17: Write Ahead Log settings](https://www.postgresql.org/docs/17/runtime-config-wal.html), what `synchronous_commit` waits for when no standby is synchronous.
- [PostgreSQL 17: Log-Shipping Standby Servers](https://www.postgresql.org/docs/17/warm-standby.html), synchronous and quorum commit, for the Patroni alternative.
- [PostgreSQL 17: Hot Standby](https://www.postgresql.org/docs/17/hot-standby.html), standby visibility, query conflicts and `hot_standby_feedback`.
- [PostgreSQL 17: System Information Functions](https://www.postgresql.org/docs/17/functions-info.html), `pg_current_xact_id`, `pg_current_snapshot` and snapshot xmin.
- [PostgreSQL 17: System Administration Functions](https://www.postgresql.org/docs/17/functions-admin.html), `pg_last_xact_replay_timestamp`.
- [PostgreSQL 17: Client Connection Defaults](https://www.postgresql.org/docs/17/runtime-config-client.html), `transaction_timeout`.
- [PostgreSQL 17: Table Partitioning](https://www.postgresql.org/docs/17/ddl-partitioning.html), unique keys on partitioned tables.
- [PostgreSQL `xid8funcs.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/utils/adt/xid8funcs.c), `pg_current_snapshot` copies only the in-progress array.
- [PostgreSQL `procarray.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/storage/ipc/procarray.c), standby snapshots and known-assigned xids.
- [PostgreSQL `xact.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/access/transam/xact.c), a commit's flush, then its visibility, with interrupts held.
- [PostgreSQL `walsender.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/replication/walsender.c), a primary sends only flushed WAL.
- [pgsql-hackers: Is txid_status() actually safe?](https://www.postgresql.org/message-id/CAMsr%2BYHPZetkB0OeBsBu76%2BKm%3DMb4SEbP1%3D-jJ6fF9MGSYn8mw%40mail.gmail.com), xid reuse after a crash, behind the heartbeat cap.
- [Cloud SQL: About high availability](https://docs.cloud.google.com/sql/docs/postgres/high-availability), two-zone commits, failover time and the conditions that block it.
- [Cloud SQL: Editions](https://docs.cloud.google.com/sql/docs/postgres/editions-intro), Enterprise Plus's SLA, maintenance and PostgreSQL versions.
- [Cloud SQL: Replication lag](https://docs.cloud.google.com/sql/docs/postgres/replication/replication-lag), streaming replication and the replay timestamp.
- [Cloud SQL: About replication](https://docs.cloud.google.com/sql/docs/postgres/replication), asynchronous read replicas.
- [Cloud SQL: Database flags](https://docs.cloud.google.com/sql/docs/postgres/flags), the `hot_standby_feedback` flag.
- [Cloud SQL: Metrics](https://docs.cloud.google.com/sql/docs/postgres/admin-api/metrics), `available_for_failover`.
- [Compute Engine: About synchronous disk replication](https://docs.cloud.google.com/compute/docs/disks/about-regional-persistent-disk), replica states and a second zone's failure.
- [Compute Engine: Manage failures for regional disks](https://docs.cloud.google.com/compute/docs/disks/repd-failover), writes and possible loss while one zone's disk is out of sync.
- [Patroni: Replication modes](https://patroni.readthedocs.io/en/latest/replication_modes.html) and [DCS Failsafe Mode](https://patroni.readthedocs.io/en/latest/dcs_failsafe_mode.html), strict mode, lost cancelled commits and demotion, for that alternative.
- [Amazon RDS: Multi-AZ DB clusters](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/multi-az-db-clusters-concepts.html), [their failover](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/multi-az-db-clusters-concepts-failover.html) and [the RDS SLA](https://aws.amazon.com/rds/sla/), for that alternative.
- [Amazon Aurora: High availability](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.AuroraHighAvailability.html), [PostgreSQL replication](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/AuroraPostgreSQL.Replication.html) and [the Aurora SLA](https://aws.amazon.com/rds/aurora/sla/), for that alternative.
- [Optimistic concurrency control](../../concepts/optimistic-concurrency-control.md), this repository's concept note behind the version-check comparison.
- [RFC 9562: Universally Unique IDentifiers](https://www.rfc-editor.org/rfc/rfc9562.html), the UUIDv7 layout.
- [design-doc/delivery-service/rfc.md at tag `delivery-service-v1`](https://github.com/LambdaNotFound/system-design/blob/9fffb3022d762def84ddef3a8e33aea2351c791c/design-doc/delivery-service/rfc.md), the archived design for the earlier requirements, whose feed used logical decoding.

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
| At most 52,500 rows a poll | 17,500 rows/s × (2 s poll + 1 s for the oldest open transaction or newest heartbeat, whichever is older) | assumed |
| 120 GB of counts at the worst case | 1,000,000,000 rows × 120 B; the row size is none yet, measure with `pg_total_relation_size` after Task 2 | assumed |
| 186 GB of orders over 31 days | 10,000,000 × 600 B × 31; the row size is none yet | assumed |
| 3,156 s a year of order downtime budget, 52 failovers of 60 s | NFR11: 0.0001 × 31,557,600 s = 3,155.76 s; / 60 s (the Cloud SQL failover row below) = 52.6 | inferred |
| A waiting person can spend the year's order downtime at once | 3,156 s is about 53 minutes; the response time is none yet | assumed |
| Load tests at those volumes and node clocks over 1 s off are out of scope; NFR17's benchmark includes two-hot-item orders; great-circle distance by haversine on 3,958.8 miles; DC revisions; two early `503 RETRY` cases; NFR14's degraded exception for queries only | `requirement.md`, Amendment 11/29/26 | observed |
| At 100 orders/s on one count, 2 attempts or a 2.5 ms wait at 5 ms; 5 attempts or 16 ms at 8 ms; neither keeps up at 10 ms | NFR17; `concepts/optimistic-concurrency-control.md`, "The cost on a hot key": attempts 1/(1 - rW) and first-come wait rW²/(2(1 - rW)), recomputed this session; random arrivals and equal fixed windows are assumptions | assumed |
| Two-hot-item orders lift the first count's mean hold from 8 ms to 10.0 or 10.1 ms at a 25% or 50% share, so it can't keep up, and from 5 ms to at most 5.6 ms | Python simulation run this session: two FIFO locks always taken in the same order, 100 orders/s each with Poisson arrivals over 1,500 s, fixed 5 or 8 ms hold after the last lock, 0/25/50/75/100% of each count's orders taking both, 5 seeds; output, lowest to highest mean hold in ms: 5.00, 5.45-5.46, 5.57-5.58, 5.40-5.41, 5.00 and 8.00, 9.98-10.06, 10.04-10.09, 9.29-9.33, 8.00; at 8 ms the 25% and 50% queues still held 6 to 13 s of work when arrivals stopped, the others 0.1 s or less; arrivals and holds are assumptions | assumed |
| 7 Gbit/s from a cache at peak | NFR6 35,000 × (FR1 100 × NFR7 25) counts × 10 B × 8; 10 B is none yet | assumed |
| 39% of 50-shard queries meet a slow shard | 1 - 0.99^50 = 0.395, if each shard is independently slow 1% of the time | assumed |
| A 15 s overlap poll re-reads up to 297,500 rows, 29,750 at average order size | 17,500 or 1,750 rows/s × (2 s + 15 s), from the order-write rows above | assumed |
| Quorum commit waits until WAL is replicated to the requested number of listed standbys; `synchronous_commit = on` waits for the standby to write the commit record to durable storage | https://www.postgresql.org/docs/17/warm-standby.html, 26.2.8.1 and 26.2.8.2, read 11/29/26 | observed |
| Read-only transactions and rollbacks don't wait for standbys, so under Patroni a repeat needs its own write (the alternative) | warm-standby.html, 26.2.8, read 11/29/26 | observed |
| Cloud SQL HA replicates all writes to disks in both zones before a transaction is reported as committed; failover makes the instance unavailable for about 60 s and needs the standby and secondary zone healthy and the primary in a normal state (not stopped, in maintenance or in a long operation such as a backup); an unresponsive standby blocks failover until it is repaired; connections to the primary and the replicas close; replicas outside the outage zone stay in their zone | Cloud SQL "About high availability", https://docs.cloud.google.com/sql/docs/postgres/high-availability, read 11/29/26 (page-fetch quotes, the long paragraphs summarized) | observed |
| A failover starts PostgreSQL from the standby zone's copy of the same disk, so its history continues as after a crash | Follows from the two-zone disk row above; Cloud SQL's recovery steps were not read, Task 2's drill checks it | inferred |
| While one zone's disk is out of sync, a write is acknowledged once one replica has it, and data written then is lost if the outage of that healthy replica is permanent | Compute Engine "Manage failures for regional disks", https://docs.cloud.google.com/compute/docs/disks/repd-failover, read 11/29/26 (page-fetch quotes) | observed |
| An outage of the healthy replica's zone while the other is out of sync makes the disk unavailable | Compute Engine "About synchronous disk replication", https://docs.cloud.google.com/compute/docs/disks/about-regional-persistent-disk, read 11/29/26 | observed |
| Cloud SQL's HA disks behave as those Compute Engine pages say, and its failover never attaches an out-of-sync copy | Cloud SQL's page names regional persistent disks; that they behave the same is none yet, confirm with Google and in Task 2 | assumed |
| Enterprise Plus: 99.99% SLA including maintenance, under 1 s of maintenance downtime, PostgreSQL 12 to 18 | Cloud SQL "Editions", https://docs.cloud.google.com/sql/docs/postgres/editions-intro, read 11/29/26; https://cloud.google.com/sql/sla excludes maintenance downtime only for Enterprise and pays credits, so it doesn't guarantee NFR11 | observed |
| The store's 99.99% SLA alone uses all of NFR11's budget | 99.99% (Editions) = NFR11's 99.99%, before write-node failures | inferred |
| Cloud SQL read replicas use PostgreSQL streaming replication, and their lag metric uses `pg_last_xact_replay_timestamp()` | Cloud SQL "Replication lag", https://docs.cloud.google.com/sql/docs/postgres/replication/replication-lag, read 11/29/26 | observed |
| Cloud SQL read replicas are asynchronous | Cloud SQL "About replication", https://docs.cloud.google.com/sql/docs/postgres/replication, read 11/29/26 | observed |
| Cloud SQL's engine follows community source for snapshots, commits and WAL sending | It uses PostgreSQL streaming replication (above); its build is closed, so Task 3 tests the xmin rule, the cap and the replay timestamp there | assumed |
| `hot_standby_feedback` is a Cloud SQL flag, default off | Cloud SQL "Database flags", https://docs.cloud.google.com/sql/docs/postgres/flags, read 11/29/26 | observed |
| `transaction_timeout` can be set per role on Cloud SQL, and `synchronous_commit` stays at its default `on` | Neither was found in the part of the flags page read; both are user-settable in PostgreSQL's docs, per-role use is none yet, checked in Task 2 | assumed |
| `available_for_failover` is above 0 when failover is available; sampled every 60 s and up to 165 s late | Cloud SQL "Metrics", https://docs.cloud.google.com/sql/docs/postgres/admin-api/metrics, read 11/29/26 | observed |
| With no synchronous standby, every `synchronous_commit` mode but `off` waits for the local flush; a session can change the mode | https://www.postgresql.org/docs/17/runtime-config-wal.html and https://www.postgresql.org/docs/17/wal-async-commit.html, read 11/29/26 | observed |
| A commit is flushed (`XLogFlush`) before it becomes visible (`ProcArrayEndTransaction`), and interrupts are held across both | `xact.c` at b484afd, `RecordTransactionCommit` and `CommitTransaction`, read 11/29/26 (page-fetch quotes and call order) | observed |
| A cancel or `transaction_timeout` can't end a commit waiting on its flush | Held interrupts (row above); how each is processed is from memory | assumed |
| A primary sends replicas only WAL it has flushed, so they never apply WAL a crash loses | `walsender.c` at b484afd, `XLogSendPhysical`, read 11/29/26 | observed |
| No copy holds a commit that a failover loses | The flush order, WAL sending and two-zone disk rows above; losing the only up-to-date disk for good is the exception (Open Question 2) | inferred |
| After a crash, PostgreSQL can reuse an xid unless a transaction with a higher xid committed durably | pgsql-hackers, Craig Ringer, 05/05/21, https://www.postgresql.org/message-id/CAMsr%2BYHPZetkB0OeBsBu76%2BKm%3DMb4SEbP1%3D-jJ6fF9MGSYn8mw%40mail.gmail.com, read 11/29/26 | observed |
| Every xid below a visible heartbeat's xid is safe from reuse, so the cap is safe | The flush-order and xid-reuse rows above; Task 3 tests it | inferred |
| A switch of servers never leaves a value older than `as_of`, and the next poll repairs any row set back | `as_of` never goes back, and each snapshot holds every commit acknowledged before its `as_of`; a transaction missing from the new snapshot has an xid at or above that snapshot's xmin, so the next poll reads its row | inferred; Task 3 tests it |
| `ON CONFLICT DO UPDATE` locks the conflicting row even when its condition is false, and a skipped row isn't returned | https://www.postgresql.org/docs/17/sql-insert.html, read 11/29/26 | observed |
| An order or restock finds an item registered 1 minute earlier, even when every copy is old | `catalog.items` is read on the primary; FR14, FR16, amended NFR14 | inferred |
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
| `xid8` columns support btree comparison and indexing | none yet; from memory of PostgreSQL 13's xid8 operators | assumed |
| Orders and restocks check items in `catalog.items` on the primary, so a catalog-service outage doesn't block them | NFR21, FR14, FR16; design choice | inferred |
| `pg_last_xact_replay_timestamp` is the primary's commit time of the last replayed transaction | https://www.postgresql.org/docs/17/functions-admin.html, 9.28.4, read 11/29/26 | observed |
| `transaction_timeout` exists, default 0 (off) | https://www.postgresql.org/docs/17/runtime-config-client.html, 19.11.1, read 11/29/26 | observed |
| Patroni quorum mode promotes only a standby certain to hold all transactions; strict mode blocks writes with no synchronous standby | https://patroni.readthedocs.io/en/latest/replication_modes.html, read 11/29/26 | observed |
| A backend cancelled during the synchronous wait leaves changes visible but unreplicated, lost on promotion | replication_modes.html, read 11/29/26 | observed |
| Patroni demotes the primary when it can't update the leader lock, unless failsafe mode reaches every known member | https://patroni.readthedocs.io/en/latest/dcs_failsafe_mode.html, read 11/29/26 | observed |
| RDS Multi-AZ DB cluster: writer and two readable readers in three zones; at least one reader must acknowledge a change for it to commit; RDS fails over to the reader with the most recent change record, typically in under 35 s | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/multi-az-db-clusters-concepts.html and https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/multi-az-db-clusters-concepts-failover.html, read 11/29/26 | observed |
| RDS's Multi-AZ SLA is 99.95%, 5 times NFR11's downtime | https://aws.amazon.com/rds/sla/, read 11/29/26; 0.05% / 0.01% = 5 | observed |
| Aurora stores data across three zones; its PostgreSQL readers share the writer's volume; failover typically takes under 60 s, often under 30 s | https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.StorageReliability.html, https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.AuroraHighAvailability.html and https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/AuroraPostgreSQL.Replication.html, read 11/29/26 | observed |
| Aurora's Multi-AZ SLA is 99.99% | https://aws.amazon.com/rds/aurora/sla/, read 11/29/26 | observed |
| The community-source argument for the xmin rule doesn't cover Aurora readers | It rests on replayed WAL (the `procarray.c` rows above), and Aurora readers share a volume instead; their snapshots were not tested | inferred |
| UUIDv7: 48-bit millisecond timestamp, then 74 random bits (12 + 62) | https://www.rfc-editor.org/rfc/rfc9562.html, 5.7, read 11/29/26 | observed |
| A 1° grid cell lookup tests one cell's DCs; the rebuild is cheap | 10,000 DCs (NFR4); none yet, Task 5 | assumed |
| A logical slot retains WAL while its consumer is down | From memory of PostgreSQL's replication slots | assumed |

## Revision log

- R0: first draft.
- C1: revised for D1 and Amendment 11/29/26. Order store (Terminologies, Estimates, Overview, Data model and storage, Order Transaction, Copy Poller, Query Node, Alternatives, Failure Modes and Observability, Work Breakdown, Appendix): Patroni moves to Alternatives; the store is Cloud SQL Enterprise Plus with HA and two read replicas, whose commits reach disks in two zones. The primary has no synchronous standby to wait for, so the standby check, `seen_at` and the post-failover reread are gone. Write nodes poll DCs from the primary, so replica lag can't stop orders; a copy's `as_of` never goes back; and a heartbeat's xid caps `prev_xmin`, because PostgreSQL can reuse an unflushed xid after a crash and R0's primary fallback could miss that reuse. Amendment (Out of Scope, Estimates, API, DC Directory, Restocks, Order Transaction, Query Node, Work Breakdown, Appendix): load tests and clocks over 1 s off are out, and the hot-row benchmark includes two-hot-item orders; haversine is fixed; `PUT` carries a revision; both early `503 RETRY` cases are stated; only queries may mark a new item not found when degraded, so `place_order` now takes item IDs and checks them on the primary (R0 used the write node's copy). Discussion: the two-hot-item arithmetic, version checks, the area-sharded cache, the 15 s overlap poll (replacing plain `updated_at` polling) and asynchronous replicas are in Alternatives or the Appendix; Order Transaction has the Alice and Bob case and links the optimistic concurrency note; the Appendix has the xmin timeline, the hot-count tables and why each part is there. Space (Background, Problem Statement, Example, Alternatives, Open Questions): wording tightened; the CockroachDB and sharded PostgreSQL bullets merged; most stock first, snapshot diffs and plain `updated_at` polling, and the coverage sketch, moved to the Appendix. Open Questions: R0's 2 to 7 are closed; 1 covers two hot items; 2 (losing the healthy disk) and 3 (Google Cloud) are new. Evidence and References follow. Possible conflict: managed PostgreSQL against NFR1, if losing the only up-to-date disk for good doesn't count as disaster recovery (Open Question 2).

## Objection responses
