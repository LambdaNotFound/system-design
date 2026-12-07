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
| **Heartbeat** | A node's row, set every second to the primary's time. |
| **Copy age** | The node's clock minus the copy's `as_of`, the newest heartbeat time polled. |

## Problem Statement

Search asks 35,000 times a second (NFR6) for up to 100 items (FR1), each summed over 25 to 100 DCs (NFR7), within 100 ms (NFR2). Orders are 100 times rarer but take up to 50 items from several DCs all or nothing (FR7, FR8), never overselling (NFR1), 100 a second on one count (NFR17), at 99.99% uptime (NFR11). Answers may lag 30 s (NFR9). The forcing question is how to keep authoritative counts that orders change atomically and durably, beside copies whose age each node can measure.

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

- Payments, search, geocoding, and item prices, images and descriptions: callers bring item IDs and coordinates (FR1, FR6, FR15).
- Driver routing and delivery: reach is each DC's radius (FR3).
- Removing catalog items: FR15 forbids it.
- Cancellations, returns and stock-check adjustments: only restocks and orders change counts (FR5).
- Pushing orders to fulfillment: it reads them by ID (FR11).
- Authentication and security: anyone with an order ID reads it (FR11).
- Disaster recovery: the store survives a zone's loss, not a region's, nor losing for good the only up-to-date disk while the other is out of sync (Amendment 11/29/26, second).
- Load tests at NFR5's to NFR7's volumes and 17,500 count updates/s (Amendment 11/29/26): NFR2 to NFR8 bind, untested; NFR17's benchmark stays (Task 1).
- Node clocks over 1 s from the database's (Amendment 11/29/26): NFR9, NFR10 and NFR13 hold only within 1 s.

## Estimates

NFR4 to NFR8 are assumed, so every result from them is.

- **Query reads.** 35,000 queries/s × 100 items × 25 DCs = 87,500,000 count reads/s, 350,000,000 at 100 DCs, so queries read local memory.
- **Copy size.** 100,000 items × 10,240 cells (10,000 DCs in blocks of 1,024) × 8 bytes = 8.2 GB, so a 16 GB node holds it all.
- **Query nodes.** A probe's lookup and 100 sums over 100 DCs took 51 µs on one 3.2 GHz core. With 500 µs of HTTP and JSON (assumed), 35,000/s × 551 µs = 19.3 cores: six 8-core nodes at 40%, plus three to lose a zone.
- **Count writes.** 350 orders/s × 5 items (NFR5, NFR8) = 1,750 updates/s, 17,500 at FR6's 50, plus an assumed 5,000 restocks/s, which load the first 1,000,000,000 counts in 2.3 days (NFR19). One primary is assumed enough.
- **Hot row.** NFR17 leaves 10 ms per order on one count, and a hold under 5 ms leaves room to wait for a second, so counts are locked last. A lock holder steps twice over each dead version an open snapshot keeps, at 1 µs each (assumed): 1 ms at 5 s, 200 ms at 1,000 s, so no primary snapshot outlives 5 s.
- **Polls.** A poll re-reads back to the oldest open transaction: 22,500 rows/s × (2 + 5) s = 157,500 rows at most, or 708,750 rows/s for nine nodes, 0.7 core at 1 µs a row (assumed), so polls need no relay, even from the primary.
- **Downtime.** 0.01% of 31,557,600 s = 3,156 s a year (NFR11). The Appendix's assumed year spends 2,552 s, 1,800 of it on one blocked failover, so failover is automatic and Task 2 drills what blocks it.

## Proposed Solution

### Overview

This RFC defines a service over Cloud SQL for PostgreSQL 17, Enterprise Plus with high availability (HA), that places each order in one transaction on the primary, whose commits reach disks in two zones, and answers queries from an in-memory copy on each query node, polled from the more current of two read replicas or, failing both, the primary. Five conditions bound this: NFR17 rests on a benchmark (Open Question 1); NFR11 on an assumed event budget, and an unhealthy standby, maintenance or a backup blocks failover (Estimates); when most query nodes can't refresh, the rest may answer older than NFR9 allows (Open Question 2); NFR2 to NFR8's volumes are untested, and node clocks must be within 1 s of the primary's (Out of Scope); and while one disk is out of sync, commits rest on the other.

Data takes these paths:

*Diagram: write nodes and the catalog service over one Cloud SQL primary, its disk mirrored to a standby's zone; two read replicas; query nodes polling a replica (dashed: the primary). Label the arrows: `place_order`, synchronous disk writes, asynchronous WAL, polls, heartbeats, `as_of` checks between query nodes.*

- **Write node:** orders, restocks, DCs, at least one per zone.
- **Catalog service:** items.
- **Primary:** where counts change.
- **Standby:** takes over on the mirrored disk.
- **Read replicas:** the query nodes' usual source.
- **Query node:** the full copy.

### API

JSON over HTTPS. Only `5xx` counts against NFR11, NFR12, NFR20 and NFR22, and no call returns a list. The Appendix lists each call's outcomes in checking order (FR19).

- `POST /v1/availability` with `lat`, `lng`, `item_ids` (FR1): `as_of` and each item's `quantity` or `not_found` (FR2, FR12).
- `POST /v1/orders` with a client's `key`, `lat`, `lng`, and `items` of `item_id` and `quantity` (FR6): `201` with the order. A repeat of a successful key with the same items gets `200` with that order (FR22), and a failure leaves the key free (FR23).
- `GET /v1/orders/{order_id}` reads the primary: each item's units and DC (FR11), or `404` (FR21).
- `PUT /v1/dcs/{dc_id}` with `lat`, `lng`, `radius_miles` and an integer `revision`, always required (amended FR4). A retry is harmless.
- `POST /v1/dcs/{dc_id}/restocks` with a DC's `key`, `item_id`, `units` (FR5). A repeat of an applied key gets its first result (FR24), and a rejection leaves the key free (FR27).
- Catalog (FR15): `POST /v1/items` with `item_id` and `name`, `PUT /v1/items/{item_id}/name`, `GET /v1/items/{item_id}`. A register retried after a timeout may get `409 EXISTS`.

### Data model and storage

The access patterns, most frequent first:

1. Sum an item's counts over covering DCs, 3,500,000 items/s (NFR6).
2. Check and take up to 50 × K counts atomically (FR7, NFR1).
3. Find an order or restock key (FR22, FR24).
4. Read recently written rows (copies).
5. Read an order or item by ID (FR11, FR15).

Pattern 2 needs row locks and commits that survive failover (NFR1): with Cloud SQL HA, none is seen before disks in two zones hold it. The counts (other tables in the Appendix):

```sql
CREATE TABLE counts (
  dc_no int REFERENCES dcs, item_no int,
  units bigint NOT NULL CHECK (units >= 0),     -- NFR1
  xid xid8 NOT NULL,                            -- pg_current_xact_id() on every write
  PRIMARY KEY (dc_no, item_no));                -- also the global lock order
CREATE INDEX ON counts (xid);                   -- likewise on dcs and catalog.items
```

A missing row is 0 (FR2); DC and item IDs get `int` numbers at registration. An order key's fingerprint leaves out the location (FR22, FR23). Order IDs are UUIDv7, so orders and lines are range-partitioned daily by `order_id` for retention (NFR16), and a read by ID touches one partition. An hourly job keeps 14 days of partitions ready (Appendix).

### DC Directory

Both node kinds use one Rust module (Appendix) for coverage, by haversine on a 3,958.8-mile sphere (amended FR3), and FR8's fill order, nearest first. A lookup scans every DC through a unit-vector dot-product filter, then haversine, so poles and the antimeridian need no special case (Appendix). Orders retry past 50 s of directory age, by the primary's clock (amended FR19, Order Transaction), so DC changes reach orders within 51 s and queries within 21 s (NFR13, Appendix).

**Revisions.** A `PUT` locks the DC's row `FOR NO KEY UPDATE` and applies the API's outcome (amended FR4, FR25); with no row, it inserts `ON CONFLICT DO NOTHING` and retries a lost race, the only case that uses up a `dc_no`. Past 2,147,483,647, registrations fail.

**Pros:** no spatial index or edge cases. **Cons:** each lookup reads all 10,000 DCs, and both node kinds deploy the same module.

### Catalog Service

The catalog service alone writes items, in the `catalog` schema (FR15). Registration reads the ID before inserting, so a repeat gets `409` without using an `item_no`. Orders and restocks accept an item once its commit returns, queries at a later poll (NFR14); none calls the service (NFR21).

**Pros:** no second item store to keep in step. **Cons:** `place_order` and `apply_restock` depend on `catalog.items`, and this cluster's outage stops the catalog too.

### Restocks

A restock is one transaction, `apply_restock` (FR5): the key row or its stored result, else `KEY_REUSED` (FR24); `DC_NOT_FOUND` (FR20) or `ITEM_NOT_FOUND` (FR16), checked on the primary; then an upsert of the units.

**Pros:** a new DC or item works at once, and a retry adds nothing. **Cons:** one two-zone commit per item, so a first load takes days, and a restock can make orders wait on a hot count.

### Order Transaction

The write node validates the request (FR18), finds covering DCs and its directory's `as_of`, and makes one autocommit call, `place_order` (Appendix). A raise rolls back the key row, freeing the key (FR23). `place_order` checks items on the primary, since amended NFR14 excepts only queries. Its phases:

```text
1. key:    INSERT INTO order_keys ON CONFLICT DO NOTHING, so a same-key attempt
           waits (FR22). On conflict, same fingerprint: return the stored order
           (FR22, FR26); else raise KEY_REUSED (FR23). Row just cleaned up: retry.
2. faults: UNKNOWN_ITEMS via catalog.items (FR14); RETRY if coverage is unknown
           or its as_of is over 50 s before clock_timestamp(), here and before
           any SHORT; AREA_NOT_SERVED if no DC covers (FR17).
3. plan:   one unlocked SELECT of all candidate counts; fill items nearest first
           (FR8), or raise SHORT (FR7).
4. take:   in an exception block, insert the order and lines, then lock the
           planned counts ORDER BY dc_no, item_no FOR UPDATE. If all still hold
           enough, UPDATE them with a fresh xid and return. Else raise, undoing
           the block and its locks. Back to 3, twice.
5. last:   in a new block, lock every candidate in that order and plan on the
           locked values; fill as in 4. If short, a new unlocked SELECT of all
           candidates: SHORT if short there too, else undo and repeat 5.
```

- **True shortages.** `FOR UPDATE` sees only rows committed when it began, but returns waited-for rows as last committed, so it may match no real state. `SHORT` comes only from an unlocked `SELECT`, one committed state, under which phase 5's locked counts can't change. Phase 5 repeats only for a newly inserted row, which it then locks; rows are never deleted, so it ends within 50 × K rows.
- **No overselling.** Phase 4 checks that each locked count, as last committed, still has enough, not that it's unchanged (NFR1; [optimistic concurrency control](../../concepts/optimistic-concurrency-control.md)).
- **No deadlock.** Counts are locked in `(dc_no, item_no)` order, which `FOR UPDATE` follows after `ORDER BY`, and an error frees a block's locks with its writes, under the same top-level xid.

**Durability.** A commit waits for both zones' disks, where a failover starts; else a primary dying with Alice's order for the last milk would sell it to Bob too (NFR1).

- **Repeats.** With `synchronous_commit` `on`, a commit is seen only once flushed, so a repeat returns any order it sees (FR22).
- **Unknown outcomes.** At 900 ms (NFR3), the write node cancels the call, returns `503 RETRY` and drops the connection, though a stalled flush may still commit the order. A same-key retry waits on the key row, then returns the order or tries again (FR26), getting `503 RETRY` until the outcome is known (amended FR22).

```mermaid
sequenceDiagram
    participant C as Checkout
    participant W as Write node
    participant P as Primary
    participant D as Disks in two zones
    C->>W: POST /v1/orders with key, location and items
    W->>W: validate, covering DCs nearest first
    W->>P: SELECT place_order(key, fingerprint, order_id, dcs and their as_of, item IDs)
    P->>P: key row, item check, plan, order rows, lock and update counts
    P->>D: flush WAL up to the commit
    D-->>P: stored in both zones
    P-->>W: order with its lines
    W-->>C: 201 order
```

**Pros:** multi-DC atomicity without distributed commit, and no client round trip under a hot lock. **Cons:** write scale ends at one machine, logic lives in PL/pgSQL, and NFR17 rests on two-zone commit latency.

### Copy Poller

A shared poller refreshes each copy every 2 s. Write nodes copy only DCs, from the primary, all in their first poll, so replica lag never stops orders (NFR11). Query nodes copy counts, DCs and item IDs from the replica with the newer heartbeat, or the primary if neither's is under 10 s old, so they degrade only when no server they reach is current (NFR10). Each poll:

```text
1. BEGIN REPEATABLE READ READ ONLY; xmin := pg_snapshot_xmin(pg_current_snapshot());
   read the newest heartbeat's time and xid. Skip if its time is before as_of.
2. read the copied tables' rows with xid >= prev_xmin.
3. store each row's value; publish as_of := the heartbeat's time;
   prev_xmin := min(xmin, heartbeat xid).
```

**Why xmin.** Transactions don't commit in xid order, so a poll above the highest xid seen can miss one (Appendix). Every xid below a snapshot's xmin is finished, so a row whose visible version's xid is under `prev_xmin` is already in the copy; any other is reread harmlessly, as values are absolute and rows never deleted. A new source with an older snapshot repairs any row it sets back at the next poll.

**Heartbeat.** A commit acknowledged before a heartbeat's time is earlier in the WAL, so a snapshot showing the heartbeat shows the commit. Once failover cuts the old primary off its disk, no heartbeat commits there, so `as_of` stops for pollers still connected (NFR9, NFR13; Task 2).

**Failover.** Replicas get only flushed WAL, and the primary shows only flushed commits, so no copy holds a commit a failover loses. After a crash, PostgreSQL can reuse an xid below every durable commit's; a visible heartbeat is durable, so capping `prev_xmin` at its xid keeps polls from skipping a reused one.

**Short snapshots.** A 5 s `transaction_timeout` on every role bounds snapshots on the primary (Estimates). With `hot_standby_feedback` off, replicas hold back no cleanup; replay cancels a conflicting replica read once replay falls 5 s behind receipt (`max_standby_streaming_delay`), and it reruns.

**Loading.** A starting query node reads each table from a replica in `ctid` ranges, one per storing poll, in its snapshot, polls running back to back (Appendix). A row unchanged since the first poll is still in its block when read. A newer version was invisible to that snapshot, so its xid is at least the poll's xmin, which caps `prev_xmin`, and later polls read it, on any replica. Nothing may rewrite these tables (`VACUUM FULL`).

**Pros:** no slot, relay or timing assumption, and no replica slows a hot row. **Cons:** re-reads, an `xid` index write per count update, cancelled replica reads, and rules to test on Cloud SQL (Task 3).

### Query Node

A query node answers from its copy without a network call (NFR2, NFR12). DCs and items get slots as they load, so gaps in `dc_no` and `item_no` cost nothing, and a stocked item holds an 8-byte cell per DC slot, the whole `bigint` range (Appendix); `copy_bytes` alerts at 80% of memory.

**Concurrency.** One apply task stores cells `Relaxed`, swaps in any longer arrays, then stores `as_of` with `Release`; a query loads `as_of` with `Acquire` first, so every cell it reads is at least that new.

**The freshness rule.** Up to a copy age of 20 s, a node answers (NFR9); past 290 s, or while loading, it refuses with `503 STALE` (NFR10). In between, it answers degraded (NFR10) unless under 5 of the 9 nodes answered its last `as_of` check, made each second off the request path, or 5 were at least 5 s newer; then it refuses. So a node cut off alone refuses, and a fleet lagging together answers (Appendix).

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

**Pros:** no lock or network call per query. **Cons:** each node holds up to 8.2 GB, loads it in about 2,870 s, and polls, and NFR9 needs most nodes to reach each other.

## Alternatives Considered

### Order store

**Chosen:** Managed PostgreSQL 17: one Cloud SQL Enterprise Plus primary with HA across two zones, and two read replicas.

No SLA bounds NFR11's refused seconds, so these compare mechanisms; none has a measured commit latency under a hot lock.

- **RDS Multi-AZ DB cluster.** Pro: failover takes under 35 s, against about 60 s, and either reader can take over where an unhealthy standby, maintenance or a backup blocks Cloud SQL's; with no reader left, orders stop (NFR1). Con: its engine replication shows a commit whose wait was cancelled before any reader has it, so each repeat, shortage verdict and writer poll would need a replicated write first (NFR1, FR7, FR22). Its speed saves about 100 s the assumed year doesn't need (Appendix); it is next if Task 1 or 2 fails.
- **Patroni with two synchronous standbys.** Pro: it runs anywhere, and strict mode stops writes with no standby left. Con: it shows cancelled waits too, and its consensus store's loss can demote the primary (NFR11).
- **Sharded writes: CockroachDB, or PostgreSQL by DC.** Pro: writes scale out. Con: orders span DCs (FR8), so a distributed commit holds hot counts longer against NFR17's 10 ms.

### Order Transaction

**Chosen:** One server-side call that plans unlocked, locks the planned counts last in key order, tries that twice, then locks every candidate.

- **Version checks.** Pro: no lock until the write. Con: one sale fails another's check with 999 units left; at NFR17's rate and a 5 ms window, a sale takes 2 attempts, against 1 and a 2.5 ms wait (Appendix).
- **Lock every candidate first.** Pro: one plan, no retries. Con: an order locks its items at all K covering DCs, so NFR17 holds per metro, not per DC.

### DC lookup and fill

**Chosen:** A filtered scan of every DC, filled nearest first, ties by `dc_no`.

- **Fewest DCs per order.** Pro: fewer pickups. Con: set cover is NP-hard, inside a call NFR3 bounds.
- **A 1° grid.** Pro: a lookup tests only nearby DCs. Con: wrapping rules at the poles and the antimeridian (FR3), to save at most 17 µs of a 551 µs query.

### Query path

**Chosen:** A full in-memory copy on every query node.

- **Query the replicas.** Pro: no copy to build. Con: 87,500,000 count reads a second (Estimates).
- **A key-value cache sharded by area.** Pro: most queries read few shards, no node loads everything, and per-shard "complete up to T" markers date a query (NFR10). Con: 8.2 GB fits a node, and the cache still needs the copy feed, its own failover and, unless shards sum, 7 Gbit/s (Appendix).

### Freshness rule

**Chosen:** A state from most nodes' copy ages, set off the request path.

- **Each node decides alone.** Pro: no peer calls. Con: a node cut off from the database serves data up to 290 s old while the rest are fresh (NFR9).
- **Refuse whenever any peer is fresher.** Pro: NFR9 always. Con: if one node can refresh, it takes the whole load (NFR12).

### Copy feed

**Chosen:** Polling rows from the last snapshot's xmin, capped at a heartbeat's xid.

- **Poll by `updated_at` with a 15 s overlap.** Pro: easier to explain, and re-reads add work, not delay. Con: up to 382,500 rows a poll, and a change not visible within the overlap is lost silently, which commit stalls and failover clock changes can each cause (NFR9).
- **Logical decoding from the primary.** Pro: an exact, commit-ordered stream. Con: a slot retains the primary's WAL while its consumer is down, and each node needs one, or a relay with its own failover.

### Catalog storage

**Chosen:** The catalog's own schema in this cluster.

- **A separate cluster, and an item copy here.** Pro: the catalog survives this cluster's outages. Con: NFR14 gives orders no exception, so an item feed must land within 1 minute and registration must refuse while it lags, needing both clusters and the feed up (NFR20), for 100,000 short rows.

## Failure Modes and Observability

Nine failure modes matter, each with its recovery.

- **The primary or its zone is down.** Non-query calls get `503` until failover, about 60 s, unless something blocks it (NFR11).
- **The primary's disk stalls.** Orders end `503 RETRY` at the deadline, and at once after stuck backends fill the order role's 400 connections, in about 1.1 s; other roles keep theirs (Appendix). Directories expire at 50 s, and queries go degraded.
- **The standby's zone is down.** Orders continue on one disk, and stop, not restart from older data, if its zone fails too (NFR1; Task 2); whether `available_for_failover` shows that state is a gap.
- **A read replica is down or slow.** Polls use the other, then the primary; with both gone, new query nodes can't load.
- **Query nodes are lost or cut off.** The freshness rule decides who answers; a node loads in about 2,870 s, so deploys load first.
- **A hot count saturates.** Queued orders end `503 RETRY`, which NFR17 forbids (Open Question 1); an old primary snapshot, one cause, alerts at 10 s.
- **Order partitions run out.** Every order would fail (NFR11), so an alert fires under 7 days ahead.
- **The catalog service is down.** Only its own calls fail (NFR21).
- **A count below 0.** The `CHECK` forbids it; pollers check each value and alert (NFR18).

Metrics that track:

- p99 latency and `5xx` rate per call, `copy_age_seconds` and state per node, `orders_short_total` and `negative_count_alert` (NFR18).
- `orders_retry_total` by cause, `connections_in_use` by role, `available_for_failover`, `partition_days_ahead`, `partitions_overdue` (NFR11).
- `place_order_passes`, lock waits, `oldest_snapshot_seconds`, `copy_bytes`, cancelled replica reads, rows per poll, `poll_xid_gap`.

## Open Questions

1. **Does a hot count's lock hold fit 5 ms?** It spans later locks, updates, up to 1 ms of dead versions and a two-zone commit; two hot items in one order took a simulated 8 ms hold to about 10 ms (Appendix). Current design: assumed yes; Task 1 passes if, for an hour, the mean hold after the last lock stays under 5 ms and load causes no `503 RETRY`. If not, a hot count splits into four rows keyed `(dc_no, item_no, stripe)`.
2. **When only a minority of query nodes can refresh, does NFR10 apply to the rest?** Current design: assumed yes, so they answer with data up to 290 s old. If not, they refuse, and the few that can refresh take the load (NFR12).

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order function and hot-row benchmark | `place_order`, tested with a count inserted while phase 5 waits; Open Question 1's benchmark (Appendix) (FR7, FR8, FR9, FR14, FR17, FR19, FR22, FR23, FR26, NFR1, NFR5, NFR8, NFR17). | Task 2 |
| 2 | Order store | Cloud SQL, schema, roles, flags; failovers timed plain, in a backup, on a stalled disk, and with the old primary cut off but polled (FR10, NFR1, NFR11). | **Google Cloud** (external, runs Cloud SQL) |
| 3 | Copy Poller | Polls, heartbeat and loading, tested with open transactions, replica switches mid-load too, cancelled reads, xid reuse and a full load timed under writes (Appendix) (FR9, NFR9, NFR10, NFR13, NFR14). | Task 2 |
| 4 | Query node | `Copy`, the freshness rule's cases, the call (FR1, FR2, FR12, FR13, FR18, FR25, NFR2, NFR4, NFR6, NFR7, NFR12). | Task 3, Task 5 |
| 5 | DC Directory | The scan, tested against haversine; `PUT /v1/dcs` (FR3, FR4, FR25, NFR13, NFR20). | Task 2 |
| 6 | Restocks | `apply_restock` and its call (FR5, FR16, FR20, FR24, FR27, NFR19, NFR20). | Task 2 |
| 7 | Order API | Validation, order calls, the 900 ms deadline (FR6, FR11, FR18, FR21, NFR3, NFR22). | Task 1, Task 5 |
| 8 | Catalog service | Register, rename, read (FR15, NFR20, NFR21, NFR22). | Task 2 |
| 9 | Partitions and retention | Partitions 14 days ahead, dropped after 31 days; keys deleted after 25 h (NFR11, NFR15, NFR16). | Task 2 |
| 10 | Metrics and alerts | The metrics and alerts above (NFR18). | Task 4, Task 7, Task 9 |

## Appendix

**Each call's outcomes, in checking order.** FR19's order for an order; `503 RETRY` comes first when the store can't answer, and in amended FR19's two cases (Durability, DC Directory).

- `POST /v1/availability`: `400` (FR18, FR25); `503 STALE` (Query Node); `422 AREA_NOT_SERVED` (FR13); `200` with `as_of` and, per item, `quantity` or `not_found` (FR2, FR12).
- `POST /v1/orders`: `400` (FR18); `200` with the stored order for a successful key with the same items, or `422 KEY_REUSED` (FR22, FR23); `404 UNKNOWN_ITEMS` (FR14); `422 AREA_NOT_SERVED` (FR17); `409 SHORT` naming the short items (FR7); `503 RETRY` (FR26); `201` with the order.
- `GET /v1/orders/{order_id}`: `200` with each item's units and DC (FR11), or `404` (FR21).
- `PUT /v1/dcs/{dc_id}`: `400` for FR25's cases, changed coordinates included; `409 STALE_REVISION` below the stored revision; at it, an unchanged `200` for the same radius, else `409 REVISION_REUSED`; otherwise `201` or `200` (amended FR4).
- `POST /v1/dcs/{dc_id}/restocks`: `400` (FR25, or `units` past 2^63 - 1, the `bigint` limit); `200` with the first result for an applied key with the same DC, item and units, else `422 KEY_REUSED` (FR24); `404 DC_NOT_FOUND` (FR20); `404 ITEM_NOT_FOUND` (FR16); `400` if the count would pass 2^63 - 1; `200`.
- Catalog (FR15): `POST /v1/items` (`201`, `409 EXISTS`); `PUT /v1/items/{item_id}/name` (`200`, `404`); `GET /v1/items/{item_id}` (`200`, `404`).

**The `place_order` contract.**

```sql
-- Returns the order as jsonb. Raises KEY_REUSED, UNKNOWN_ITEMS, AREA_NOT_SERVED,
-- SHORT (detail: the short item IDs) or RETRY.
place_order(p_key text, p_fingerprint bytea, p_order_id uuid,
            p_lat float8, p_lng float8,
            p_dcs int[],          -- covering DCs nearest first; NULL when unknown
            p_dcs_as_of timestamptz,  -- the directory's as_of, the primary's clock
            p_item_ids text[], p_qty int[])   -- distinct item IDs, quantity 1 to 10
  RETURNS jsonb
```

**The coverage module.** The probe (one 3.2 GHz core, 10,000 DCs, a quarter near each pole and a quarter at the antimeridian, a tenth with radii under 0.01 miles) put 20,000,000 points within a billionth of a radius of circle edges; haversine covered 10,002,055 of them and the filter dropped none. With 100 DCs covering a location, a lookup took 17 µs, and with 100 sums over an 8.2 GB copy, 51 µs.

```rust
/// Haversine on a sphere of 3,958.8 statute miles; radius_miles > 0 and
/// distance <= radius_miles, boundary included.
pub fn covers(dc: &Dc, at: LatLng) -> bool;
/// Every DC whose unit vector's dot product with `at`'s is at least
/// cos(radius / 3,958.8) - 1e-12 and that `covers` `at`, nearest first,
/// ties by dc_no: FR8's fill order.
pub fn covering(dir: &Directory, at: LatLng) -> Vec<DcNo>;
```

**The copy.**

```rust
/// One apply task writes; requests read.
pub struct Copy {
    dcs: ArcSwap<Directory>,                      // each DC with its slot, in load order
    items: ArcSwap<HashMap<ItemId, ItemSlot>>,    // slots in load order, so gaps cost nothing
    /// item slot -> one cell per DC slot, grown in blocks of 1,024; None until stocked
    rows: ArcSwap<Vec<Option<Arc<[AtomicI64]>>>>,
    as_of_us: AtomicI64,                          // newest heartbeat time polled
}
pub enum Freshness { Fresh, Behind, Degraded, Expired }
// A sum of up to 100 bigint cells is taken in i128, so it can't overflow.
```

**The freshness states.** A node asks every other node in the fleet's DNS record, ready or not, for its `as_of` each second with a 500 ms timeout; an answer counts for 3 s, and a loading node has none. With 9 configured nodes:

```text
Fresh:     copy age up to 20 s. Answers (NFR9).
Behind:    20 to 290 s, and fewer than 5 nodes answered (itself included), or at
           least 5 have an as_of 5 s or more newer. 503 STALE, not ready.
Degraded:  20 to 290 s otherwise. Answers (NFR10), and may miss a new item (NFR14).
Expired:   over 290 s, or loading. 503 STALE, not ready (NFR10).
```

A request checks its copy's age itself; past 20 s, a state over 3 s old counts as Behind.

| Case | State | Keeps |
| --- | --- | --- |
| Only a minority can't refresh, whether or not it reaches its peers | Behind, so at least 5 nodes stay ready, at 19.3 / 40 = 48% CPU | NFR9 |
| Shared lag crosses 20 s, either way | no node is 5 s newer (polls differ by up to 3 s): Fresh or Degraded | NFR9 to age 29 s, then NFR10; NFR12 |
| Only a minority can refresh | the rest are Degraded, so it doesn't take the full load | NFR12; NFR9 by Open Question 2 |
| Refreshing resumes | once 5 are newer, the rest are Behind until their next poll | NFR9 |
| Under 5 nodes reach each other | Behind past 20 s | NFR9, not NFR12 |

**Loading and catch-up.** A write node doesn't load in ranges: its first poll, on the primary, reads every DC, as its `prev_xmin` starts at 0, about 10,000 rows in one snapshot that the 5 s `transaction_timeout` bounds. A query node's first poll reads no rows by xid. Each poll that stores then reads the next 4,096-block `ctid` range in its own snapshot, before it commits; a skipped poll reads none. Until the last range, polls run back to back, not every 2 s. Query nodes' loads read only replicas, from whichever the poller chose, and pause while neither heartbeat is under 5 s old; a range cancelled by replay reruns with its poll. The node is ready at the poll after the last range.

```text
range:   4,096 blocks × 8,192 B = 33,554,432 B; at the Storage row's 120 B a
         count row (assumed, above the heap's own share), 120 GB / 33,554,432 B
         = 3,577 ranges of 279,620 rows
poll:    t = 279,620 range rows + 22,500 rows/s × (t + 5 s) changed rows, at
         1 µs a row (assumed): t = 0.401 s
reading: 3,577 × 0.401 s = 1,435 s
pauses:  × 2 (assumed) = 2,870 s. Cleanup records from the primary (a hot row's
         page is pruned often, assumed) conflict with loading snapshots, and
         replay waits on each; the waits add up toward the 5 s delay, counted
         from WAL receipt, so loads then pause on the 5 s heartbeat rule or
         have ranges cancelled and rerun
load:    2,870 s; a fleet that lost every copy refuses queries that long,
         9.1% of NFR12's 31,558 s a year; a deploy that replaces 9 nodes one
         at a time takes 7.2 h
test:    Task 3 times a full load against replicas replaying the Estimates'
         22,500 rows/s with one count updated 100 times a second (NFR17), and
         records replica lag, load pauses and cancelled ranges; a longer load
         raises the fleet-loss share of NFR12 in proportion
9 at once: 9 × 33,554,432 B / 0.401 s = 753 MB/s from two replicas (unmeasured);
         loads pause while neither heartbeat is under 5 s old, before query
         nodes turn to the primary at 10 s
```

A query node's poll whose heartbeat xid is over 200,000 past `prev_xmin` reads only rows with xid below `prev_xmin` + 200,000, sets `prev_xmin` to the least of its xmin, that bound and the heartbeat xid, and publishes no `as_of` until a poll reads through the heartbeat. A write node's polls take no bound, the first included: each reads at most the 10,000 DC rows (NFR4) whatever the gap, so each reads through the heartbeat and publishes `as_of`. `poll_xid_gap`, the heartbeat xid minus `prev_xmin`, alerts at 100,000.

```text
xids/s:  350 orders × 2 to 4 (the key insert, plus a subxid per exception block
         that writes) + 5,000 restocks + about 15 heartbeats = 5,715 to 6,415
gap:     × 7 s (2 s poll + 5 s transaction_timeout) = 40,005 to 44,905 xids
bound:   200,000 / 44,905 = 4.5 times the gap; one catch-up poll reads at most
         200,000 × 22,500 rows/s / 5,715 xids/s = 787,402 rows, 0.8 s at 1 µs
```

**The other tables.**

```sql
CREATE TABLE dcs (
  dc_no int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- the copy maps it to a slot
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
  units bigint, created_at timestamptz NOT NULL);
CREATE INDEX ON order_keys (created_at);        -- key cleanup after 25 h (NFR15)
CREATE INDEX ON restock_keys (created_at);
CREATE TABLE heartbeat (node text PRIMARY KEY,
  at timestamptz NOT NULL,                      -- the primary's clock_timestamp()
  xid xid8 NOT NULL);                           -- pg_current_xact_id() of the write
```

**Partitions.** One write node at a time, under an advisory lock, runs this hourly for `orders` and `order_lines`:

```text
if a partition p is pending detach (an interrupted run; at most one can be):
  ALTER TABLE parent DETACH PARTITION p FINALIZE; DROP TABLE p
for each of the next 14 days without a partition:
  CREATE TABLE p (LIKE parent INCLUDING ALL), with a CHECK of its UUIDv7 bounds
  ALTER TABLE parent ATTACH PARTITION p FOR VALUES FROM (..) TO (..)
      -- SHARE UPDATE EXCLUSIVE on the parent; ACCESS EXCLUSIVE only on empty p
for each partition whose day ended 31 days ago (NFR16):
  ALTER TABLE parent DETACH PARTITION p CONCURRENTLY   -- outside a transaction
      -- SHARE UPDATE EXCLUSIVE on the parent; no default partition exists
  DROP TABLE p                                          -- no longer a partition
partition_days_ahead := days ready; alert under 7
partitions_overdue := partitions whose day ended over 32 days ago; alert above 0
-- the job's role keeps the 5 s transaction_timeout; a detach it cuts off is
-- finished by the next run's FINALIZE
```

**Roles and connection limits.** `max_connections` is 1,000, Cloud SQL's default at 120 GB of memory or more; the rest is left for administration.

| Role | `CONNECTION LIMIT` | Used by |
| --- | --- | --- |
| `orders` | 400 | `place_order` |
| `order_reads` | 200 | `GET /v1/orders` |
| `writes` | 150 | restocks, DCs, the partition job |
| `catalog` | 50 | the catalog service |
| `pollers` | 100 | polls of the primary and heartbeats, one connection each per node, which waits rather than reconnects |

Every role sets `transaction_timeout` to 5 s.

**The freshness budget.**

```text
NFR9:   20 s threshold + 1 s clock offset = 21 s  <  30 s
NFR10:  290 s cutoff + 1 s clock offset = 291 s   <  300 s
NFR13:  orders: 50 s directory age, by the primary's clock at the area check
        and before any SHORT (amended FR19), + 1 s clock offset = 51 s < 60 s;
        queries: 21 s, or 291 s degraded
normal: 2 s poll + 1 s heartbeat + replication lag  =  3 s + replication lag
```

**NFR11's assumed year.** Every count and duration is assumed; Task 2 measures the failover times.

| Event | A year | Each | Orders refused | Seconds |
| --- | --- | --- | --- | --- |
| Failover | 4 | 60 s | all | 240 |
| Failover blocked by an unhealthy standby, maintenance or a backup, until repaired | 1 | 1,800 s | all | 1,800 |
| Maintenance | 12 | 1 s | all | 12 |
| Primary disk stall | 2 | 60 s | all | 120 |
| Write node fault, until the load balancer drops it | 12 | 30 s | a third | 120 |
| Write node restart in a release | 156 | 5 s | a third | 260 |
| Total | | | | 2,552 of 3,156 |

RDS's faster failovers would save 4 × (60 - 35) = 100 s of it.

**Storage.** 1,000,000,000 counts × 120 bytes = 120 GB; 10,000,000 orders/day × 600 bytes × 31 days (NFR16, plus today) = 186 GB; 5,000 restock keys/s × 90,000 s × 100 bytes = 45 GB. Row sizes are assumed.

**Example.** DC 7 (1 milk, nearer) and DC 9 (5 milk) cover A and B, who each order 2, planning 1 from each. A commits first; B's lock on DC 7 returns 0, so B replans and takes 2 from DC 9. A poll later, query nodes show 0 and 2.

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

**Open Question 1's benchmark.** An hour at 100 orders/s on one count, alone and with 25% and 50% of orders also taking a second hot count, while 9 pollers read the primary and a 5 s snapshot stays open there. It passes if the mean hold after the last lock stays under 5 ms and load causes no `503 RETRY`.

**Why each part is there:**

| Part | Reason | Forced or chosen |
| --- | --- | --- |
| Synchronous two-zone commits | Confirmed orders survive a failover (NFR1). | forced |
| Automatic failover | A wait for a person could spend NFR11's year of downtime. | forced |
| Cloud SQL | It runs the failover; chosen on mechanisms, not its SLA. | chosen over Patroni and AWS |
| Writes on one disk while the other is out of sync | Orders continue if one zone fails (NFR11); losing that disk for good is out of scope. | set by Cloud SQL's disks |
| Two read replicas | If one fails or lags, query nodes poll the other before the primary (NFR12). | chosen |
| Polling every 2 s | NFR9 allows answers to lag 30 s. | chosen |
| xmin | It needs no timing assumption. | chosen over the 15 s overlap |
| Heartbeats | They date the copy and cap `prev_xmin` (NFR9, NFR13). | forced by xid reuse and failover |
| Peer `as_of` checks | A node cut off alone must refuse (NFR9). | chosen |

**Minor rivals and their arithmetic:**

- **Most stock first, as the DC per unit.** It spreads depletion, but units ship from farther, and no requirement asks for it.
- **Aurora PostgreSQL.** Three-zone storage and failover often under 30 s, but its readers share storage, so community source can't back the xmin rule, and a wrong rule loses updates (NFR9).
- **Asynchronous failover replicas.** No commit waits on another zone, but Alice's milk sells twice (Durability).
- **A client-side Serializable transaction.** No PL/pgSQL, but a round trip per statement, and a hot count at NFR17's rate fails serialization, forcing retries or refusals.
- **Loading in one snapshot.** No range rule, but replay cancels a 1,000 s snapshot, unless `hot_standby_feedback` keeps 100,000 dead versions of a hot row, 200 ms per lock (NFR17).
- **Cache traffic, if shards don't do the sums.** 35,000 queries/s × 100 items × 25 DCs × 10 bytes (assumed) = 875 MB/s = 7 Gbit/s.
- **Cache keys scattered over 50 shards.** If each is independently slow 1% of the time, 1 - 0.99^50 = 39% of queries that touch all 50 meet a slow one.
- **Polling by `updated_at` with no overlap.** It misses a row that commits after a poll with an older stamp; with a 15 s overlap, 22,500 × (2 + 15) = 382,500 rows a poll.
- **Snapshot diffs with `pg_visible_in_snapshot`.** A standby lists no in-progress xids, so they can miss a commit in flight at the previous poll.

## References

- [PostgreSQL 17: Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), the Read Committed re-check behind phase 5 and the Repeatable Read snapshot behind each poll.
- [PostgreSQL 17: Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), lock release on subtransaction rollback, consistent lock order, and row lock conflicts.
- [PostgreSQL 17: SELECT, The Locking Clause](https://www.postgresql.org/docs/17/sql-select.html), `FOR UPDATE` locking after the sort.
- [PostgreSQL 17: INSERT](https://www.postgresql.org/docs/17/sql-insert.html), the row lock an upsert takes even when its condition fails.
- [PostgreSQL 17: Asynchronous Commit](https://www.postgresql.org/docs/17/wal-async-commit.html), the flush a synchronous commit waits for, and that a session can change the mode.
- [PostgreSQL 17: Write Ahead Log settings](https://www.postgresql.org/docs/17/runtime-config-wal.html), what `synchronous_commit` waits for when no standby is synchronous.
- [PostgreSQL 17: Log-Shipping Standby Servers](https://www.postgresql.org/docs/17/warm-standby.html), synchronous and quorum commit, for the Patroni alternative.
- [PostgreSQL 17: Hot Standby](https://www.postgresql.org/docs/17/hot-standby.html), standby visibility, query conflicts and `hot_standby_feedback`.
- [PostgreSQL 17: System Information Functions](https://www.postgresql.org/docs/17/functions-info.html), `pg_current_xact_id`, `pg_current_snapshot` and snapshot xmin.
- [PostgreSQL 17: Client Connection Defaults](https://www.postgresql.org/docs/17/runtime-config-client.html), `transaction_timeout`.
- [PostgreSQL 17: Table Partitioning](https://www.postgresql.org/docs/17/ddl-partitioning.html), unique keys on partitioned tables.
- [PostgreSQL 17: ALTER TABLE](https://www.postgresql.org/docs/17/sql-altertable.html), the locks `ATTACH PARTITION` and `DETACH PARTITION CONCURRENTLY` take.
- [PostgreSQL 17: Sequence Manipulation Functions](https://www.postgresql.org/docs/17/functions-sequence.html), an upsert's `nextval` before its conflict check.
- [PostgreSQL 17: Transaction Management in PL/pgSQL](https://www.postgresql.org/docs/17/plpgsql-transactions.html), exception blocks instead of savepoints.
- [PostgreSQL 17: CREATE ROLE](https://www.postgresql.org/docs/17/sql-createrole.html), `CONNECTION LIMIT`.
- [PostgreSQL `xid8funcs.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/utils/adt/xid8funcs.c), `pg_current_snapshot` copies only the in-progress array.
- [PostgreSQL `procarray.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/storage/ipc/procarray.c), standby snapshots and known-assigned xids.
- [PostgreSQL `xact.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/access/transam/xact.c), a commit's flush, then its visibility, with interrupts held.
- [PostgreSQL `walsender.c` at REL_17_STABLE](https://github.com/postgres/postgres/blob/b484afd928a086611e25c1d04d594d00bcc4624f/src/backend/replication/walsender.c), a primary sends only flushed WAL.
- [pgsql-hackers: Is txid_status() actually safe?](https://www.postgresql.org/message-id/CAMsr%2BYHPZetkB0OeBsBu76%2BKm%3DMb4SEbP1%3D-jJ6fF9MGSYn8mw%40mail.gmail.com), xid reuse after a crash, behind the heartbeat cap.
- [Cloud SQL: About high availability](https://docs.cloud.google.com/sql/docs/postgres/high-availability), two-zone commits, failover time and the conditions that block it.
- [Cloud SQL: Editions](https://docs.cloud.google.com/sql/docs/postgres/editions-intro), Enterprise Plus's SLA, maintenance and PostgreSQL versions.
- [Cloud SQL SLA](https://cloud.google.com/sql/sla), what it counts as downtime, which NFR11 doesn't follow.
- [Cloud SQL: Replication lag](https://docs.cloud.google.com/sql/docs/postgres/replication/replication-lag), streaming replication and the replay timestamp.
- [Cloud SQL: About replication](https://docs.cloud.google.com/sql/docs/postgres/replication), asynchronous read replicas.
- [Cloud SQL: Database flags](https://docs.cloud.google.com/sql/docs/postgres/flags), `hot_standby_feedback`, `max_standby_streaming_delay` and `max_connections`.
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
| 8.2 GB copy at worst | NFR4 100,000 items × 10,240 cells (10 blocks of 1,024 for 10,000 DCs) × 8 B = 8,192,000,000 B | assumed (NFR4 assumed) |
| 1,750 and 17,500 order count updates/s at peak, plus 5,000 restocks/s, 22,500/s in all; 1,000,000,000 first counts in 2.3 days | NFR5 350 × NFR8 5, or × FR6 50; the restock rate is none yet, the brief gives none; 1,000,000,000 / 5,000 = 200,000 s = 2.3 days | assumed |
| 10 ms per order on a hot count | NFR17: 1 s / 100 | inferred |
| A hot count's lock hold is under 5 ms | none yet; Task 1's benchmark | assumed |
| At most 157,500 rows a poll, 708,750 rows/s for nine nodes, 21 MB/s and 0.7 core | 22,500 rows/s (orders and restocks, rows below) × (2 s poll + 5 s `transaction_timeout`, the oldest a transaction holding `prev_xmin` back can be); × 9 / 2 s = 708,750; × 30 B, × 1 µs; row size and per-row cost are none yet, Task 3 measures them | assumed |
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
| Cloud SQL's SLA counts Downtime only when all valid requests fail, in whole consecutive minutes, and its sole remedy is financial credits, so it bounds neither NFR11's refused seconds nor partial failures | Cloud SQL SLA, https://cloud.google.com/sql/sla, read 12/06/26 | observed |
| Cloud SQL read replicas use PostgreSQL streaming replication, and their lag metric uses `pg_last_xact_replay_timestamp()` | Cloud SQL "Replication lag", https://docs.cloud.google.com/sql/docs/postgres/replication/replication-lag, read 11/29/26 | observed |
| Cloud SQL read replicas are asynchronous | Cloud SQL "About replication", https://docs.cloud.google.com/sql/docs/postgres/replication, read 11/29/26 | observed |
| Cloud SQL's engine follows community source for snapshots, commits and WAL sending | It uses PostgreSQL streaming replication (above); its build is closed, so Task 3 tests the xmin rule, the cap and the replay timestamp there | assumed |
| `hot_standby_feedback` is a Cloud SQL flag, default off | Cloud SQL "Database flags", https://docs.cloud.google.com/sql/docs/postgres/flags, read 11/29/26 | observed |
| `transaction_timeout` and `synchronous_commit` can be set per role on Cloud SQL with `ALTER ROLE ... SET`, and `synchronous_commit` stays `on` | Neither is in Cloud SQL's supported-flags list (read 12/06/26, which says unlisted flags are unsupported); the page shows `ALTER USER ... SET` for another setting; per-role use is none yet, Task 2 checks it | assumed |
| `available_for_failover` is above 0 when failover is available; sampled every 60 s and up to 165 s late | Cloud SQL "Metrics", https://docs.cloud.google.com/sql/docs/postgres/admin-api/metrics, read 11/29/26 | observed |
| With no synchronous standby, every `synchronous_commit` mode but `off` waits for the local flush; a session can change the mode | https://www.postgresql.org/docs/17/runtime-config-wal.html and https://www.postgresql.org/docs/17/wal-async-commit.html, read 11/29/26 | observed |
| A commit is flushed (`XLogFlush`) before it becomes visible (`ProcArrayEndTransaction`), and interrupts are held across both | `xact.c` at b484afd, `RecordTransactionCommit` and `CommitTransaction`, read 11/29/26 (page-fetch quotes and call order) | observed |
| A cancel or `transaction_timeout` can't end a commit waiting on its flush | Held interrupts (row above); how each is processed is from memory | assumed |
| A primary sends replicas only WAL it has flushed, so they never apply WAL a crash loses | `walsender.c` at b484afd, `XLogSendPhysical`, read 11/29/26 | observed |
| No copy holds a commit that a failover loses | The flush order, WAL sending and two-zone disk rows above; losing the only up-to-date disk for good is the exception (Out of Scope, Amendment 11/29/26, second) | inferred |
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
| `transaction_timeout` exists, default 0 (off) | https://www.postgresql.org/docs/17/runtime-config-client.html, 19.11.1, read 11/29/26 | observed |
| Patroni quorum mode promotes only a standby certain to hold all transactions; strict mode blocks writes with no synchronous standby | https://patroni.readthedocs.io/en/latest/replication_modes.html, read 11/29/26 | observed |
| A backend cancelled during the synchronous wait leaves changes visible but unreplicated, lost on promotion | replication_modes.html, read 11/29/26 | observed |
| Patroni demotes the primary when it can't update the leader lock, unless failsafe mode reaches every known member | https://patroni.readthedocs.io/en/latest/dcs_failsafe_mode.html, read 11/29/26 | observed |
| RDS Multi-AZ DB cluster: writer and two readable readers in three zones; at least one reader must acknowledge a change for it to commit; RDS fails over to the reader with the most recent change record, typically in under 35 s | https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/multi-az-db-clusters-concepts.html and https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/multi-az-db-clusters-concepts-failover.html, read 11/29/26 | observed |
| RDS Multi-AZ DB cluster shows a commit whose wait was cancelled before any reader has it, so repeats, shortage verdicts and writer polls would need a replicated write first | The AWS page says RDS "replicates data from the writer DB instance to both of the reader DB instances using the DB engine's native replication capabilities" and uses "semisynchronous replication, which requires acknowledgment from at least one reader DB instance in order for a change to be committed" (https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/multi-az-db-clusters-concepts.html, read 12/06/26); PostgreSQL's native synchronous wait leaves a cancelled commit visible (the Patroni row above); that RDS adds nothing to stop it is not stated there | inferred |
| RDS's Multi-AZ SLA is 99.95%, 5 times NFR11's downtime | https://aws.amazon.com/rds/sla/, read 11/29/26; 0.05% / 0.01% = 5 | observed |
| Aurora stores data across three zones; its PostgreSQL readers share the writer's volume; failover typically takes under 60 s, often under 30 s | https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.StorageReliability.html, https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.AuroraHighAvailability.html and https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/AuroraPostgreSQL.Replication.html, read 11/29/26 | observed |
| Aurora's Multi-AZ SLA is 99.99% | https://aws.amazon.com/rds/aurora/sla/, read 11/29/26 | observed |
| The community-source argument for the xmin rule doesn't cover Aurora readers | It rests on replayed WAL (the `procarray.c` rows above), and Aurora readers share a volume instead; their snapshots were not tested | inferred |
| UUIDv7: 48-bit millisecond timestamp, then 74 random bits (12 + 62) | https://www.rfc-editor.org/rfc/rfc9562.html, 5.7, read 11/29/26 | observed |
| A logical slot retains WAL while its consumer is down | From memory of PostgreSQL's replication slots | assumed |
| The filtered scan drops no point haversine covers, poles and the antimeridian included; a lookup over 10,000 DCs with 100 covering takes 17 µs, and with 100 sums over an 8.2 GB copy 51 µs | A Rust probe run 12/06/26 on an Intel i7-8700B at 3.2 GHz, `cargo build --release`: "edge points: 20000000, inside by haversine: 10002055, missed by prefilter: 0"; "covering per query: 100, lookup + 100 sums: 51.1 us, lookup alone: 17.2 us"; 8,198,336,512 bytes resident. The probe is outside the repository; one machine, one run | observed |
| 19.3 cores and 9 query nodes | 35,000 (NFR6) × (51 µs probe + 500 µs HTTP and JSON) = 19.3 cores; 6 × 8 = 48 cores at 40%; with 5 nodes, 19.3 / 40 = 48%. The 500 µs is none yet, measure in Task 4 | assumed |
| A 5 s snapshot costs a hot-row lock holder 1 ms, a 1,000 s one 200 ms | NFR17 100 updates/s × 5 s = 500 dead versions × 2 passes × 1 µs; × 1,000 s = 100,000 × 2 × 1 µs; the 1 µs per version and the two passes (the update's lookup and the key check) are none yet, Task 1 measures them | assumed |
| A query node loads in about 2,870 s, and nine at once read 753 MB/s from two replicas while reading | Polls run back to back while loading, one 4,096-block range each: 120 GB (Storage row, 120 B a row, assumed) / 33,554,432 B = 3,577 ranges of 279,620 rows; a poll reads its range plus 22,500 rows/s (Estimates) × (t + 5 s) changed rows at 1 µs a row (assumed), so t = 0.401 s; 3,577 × 0.401 = 1,435 s of reading; × 2 for pauses and rerun ranges (assumed, review R4-2) = 2,870 s, 9.1% of NFR12's 0.001 × 31,557,600 = 31,558 s; 9 × 2,870 s = 25,830 s = 7.2 h; 9 × 33,554,432 B / 0.401 s = 753 MB/s; replica read throughput, the prune rate and the pause share are none yet, Task 3 times a full load against replicas replaying the Estimates' writes with a hot row | assumed |
| A write node loads its directory in one primary snapshot of about 10 ms, so replica lag never blocks its start | Its first poll reads every DC row (`prev_xmin` starts at 0): 10,000 rows (NFR4) × 1 µs (assumed), inside the 5 s `transaction_timeout`; the catch-up bound applies only to query nodes, so this poll publishes `as_of` (review R4-1: with the bound, a write node started after one day would wait about 1.5 h) | assumed |
| 45 GB of restock keys | 5,000/s (assumed above) × 90,000 s (25 h, NFR15 plus an hour) × 100 B | assumed |
| NFR11's assumed year uses 2,552 s, 1,800 of them on one blocked failover; RDS's faster failover saves 100 s | Appendix table: 240 + 1,800 + 12 + 120 + 120 + 260 = 2,552; 4 × (60 - 35) = 100. Every count and duration is none yet; the 60 s and 35 s come from the Cloud SQL and RDS rows | assumed |
| An `INSERT ... ON CONFLICT` makes its `nextval` calls before detecting the conflict, so an upsert uses up a number on every call | https://www.postgresql.org/docs/17/functions-sequence.html, Caution, read 12/06/26 | observed |
| Only a lost race to register uses up a `dc_no` or `item_no` | The row above; a `PUT` or registration inserts only after reading no row | inferred |
| PL/pgSQL doesn't support savepoints; a block with exception handlers forms a subtransaction | https://www.postgresql.org/docs/17/plpgsql-transactions.html, read 12/06/26 | observed |
| `pg_current_xact_id()` returns the top-level transaction's xid, also inside a subtransaction | `xid8funcs.c` at b484afd: `PG_RETURN_FULLTRANSACTIONID(GetTopFullTransactionId())`, read 12/06/26 | observed |
| `UPDATE` and `SELECT FOR UPDATE` find only rows committed as of the command's start, and lock and return a waited-for row's updated version | https://www.postgresql.org/docs/17/transaction-iso.html, 13.2.1, read 12/06/26 | observed |
| Every `SHORT` is true of one committed state, and phase 5 ends | `SHORT` comes from a plain `SELECT`'s statement snapshot; under phase 5's locks the locked rows can't change; a repeat needs a candidate row absent from the last locked set, and rows are never deleted, so at most 50 × K repeats | inferred |
| An interrupted `DETACH ... CONCURRENTLY` is completed by `DETACH ... FINALIZE`; at most one partition of a table can be pending detach; its second transaction waits for all transactions using the parent | https://www.postgresql.org/docs/17/sql-altertable.html, read 12/06/26 | observed |
| A pending detach blocks only another detach of the same parent ("already pending detach") and any `ALTER TABLE` on that partition but `FINALIZE`, not `ATTACH PARTITION` on the parent; the wait runs in a new transaction after the active snapshot is popped | `tablecmds.c` at b484afd, `MarkInheritDetached`, `ATPrepCmd` and `ATExecDetachPartition`, read 12/06/26 | observed |
| `ATTACH PARTITION` takes `SHARE UPDATE EXCLUSIVE` on the parent and `ACCESS EXCLUSIVE` on the attached table; `DETACH PARTITION CONCURRENTLY` takes `SHARE UPDATE EXCLUSIVE` on parent and partition, then `ACCESS EXCLUSIVE` on the partition only; it can't run in a transaction block or with a default partition | https://www.postgresql.org/docs/17/sql-altertable.html, read 12/06/26 | observed |
| `CONNECTION LIMIT` caps a role's concurrent normal connections, approximately, and never for superusers | https://www.postgresql.org/docs/17/sql-createrole.html, read 12/06/26 | observed |
| A backend stuck in a commit flush still counts against its role's limit after the client drops it | It stays a normal connection until it exits (row above), and the flush holds interrupts (the `xact.c` row) | inferred |
| Cloud SQL supports `max_standby_streaming_delay` (no restart) and `hot_standby_feedback` (default off), and defaults `max_connections` to 1,000 at 120 GB of memory or more | https://docs.cloud.google.com/sql/docs/postgres/flags, read 12/06/26 (the table of defaults came through garbled and was read as a mapping) | observed |
| `transaction_timeout` ends a session that stays in a transaction too long, single-statement transactions included | https://www.postgresql.org/docs/17/runtime-config-client.html, read 12/06/26 | observed |
| Replay conflicts with a standby query come from replayed `ACCESS EXCLUSIVE` locks, cleanup records whose rows a snapshot can see, and cleanup of a page a query is reading; past `max_standby_streaming_delay`, measured from the WAL's receipt, the query is cancelled; `hot_standby_feedback` prevents only cleanup conflicts | https://www.postgresql.org/docs/17/hot-standby.html, read 12/06/26 | observed |
| A commit acknowledged before a heartbeat's time is visible to any snapshot that shows the heartbeat | The acknowledged commit was flushed and made visible before the heartbeat took its time (the `xact.c` row); replicas replay in WAL order | inferred |
| Once failover cuts the old primary off its disk, it commits no more heartbeats | Compute Engine's force-attach page says the old VM can't write the disk; Cloud SQL's fencing was not read, so Task 2 tests a cut-off old primary that is still polled | assumed |
| A load in `ctid` ranges misses no row, across a replica switch too | Each range is read in the snapshot of a poll that stores, which sets `prev_xmin` at or below that snapshot's xmin; a row unchanged since the first poll stays in its block, as only updates move rows and nothing rewrites the tables; any newer version was invisible to the snapshot that read the range, so its xid is at or above that xmin, and later polls read it as in the poll-switch row above. A range read in its own snapshot after a skipped poll could store an old version with no poll lowering `prev_xmin` (review R2-1), which this rule excludes | inferred; Task 3 tests a mid-load switch |
| PostgreSQL 14 and later scan a `ctid` range without reading the whole table | From memory of TID range scans; none yet, Task 3 checks the plan | assumed |
| The catch-up rule misses no row | Rows at or above the bound are read by a later poll, as `prev_xmin` never passes the bound; `as_of` waits until a poll reads through the heartbeat | inferred |
| A write node needs no catch-up bound | Its copy is the `dcs` table, at most 10,000 rows (NFR4), each with one visible version, so a poll by xid reads at most 10,000 rows whatever the gap; rare radius changes leave few dead versions (assumed) | inferred |
| Replay waits on each standby snapshot a cleanup record conflicts with, and the waits use up `max_standby_streaming_delay` counted from WAL receipt, after which conflicting queries are cancelled | https://www.postgresql.org/docs/17/hot-standby.html, read 12/06/26: "the grace period allowed to any one query on the standby is never more than the delay parameter, and could be considerably less if the standby has already fallen behind as a result of waiting for previous queries" | observed |
| The steady-state gap from `prev_xmin` to the heartbeat xid is at most 44,905 xids at peak, so a 200,000 bound leaves 4.5 times that, and one catch-up poll reads at most 787,402 rows | NFR5 350 orders/s × 2 to 4 xids (the top-level xid from the key insert, plus one subxid per exception block that writes, phase 4 tried up to three times and phase 5 after; 4 is an assumed typical worst, not the bound) + 5,000 restocks/s (assumed, Estimates) × 1 + about 15 heartbeats/s (assumed node count) = 5,715 to 6,415 xids/s; × 7 s (2 s poll + 5 s `transaction_timeout`) = 40,005 to 44,905; rows: 200,000 × 22,500 rows/s / 5,715 xids/s; `poll_xid_gap` shows the real gap | assumed |
| A subtransaction that writes gets its own xid from the shared counter | From memory of PostgreSQL's subtransaction xid assignment | assumed |
| The freshness states keep NFR9 when a minority can't refresh, keep NFR12 when a minority can, and never flap | Appendix table, from the state rules: polls 2 s apart plus a 1 s heartbeat put nodes within 3 s, under the 5 s margin | inferred; Task 4 tests each case |
| NFR13 holds for orders at 51 s | Amended FR19 measures DC data age when an order reaches the area or shortage check; `place_order` compares the directory's `as_of`, a heartbeat time from the primary's clock, with the primary's `clock_timestamp()` at that check and before any `SHORT`, and retries past 50 s; + 1 s clock offset (Amendment 11/29/26). Time after the check, a stalled flush included, is outside the measure, so no timeout is needed in the budget | inferred |
| A sum of up to 100 `bigint` cells fits an `i128` | 100 × (2^63 - 1) < 2^70 | inferred |

## Revision log

- R0: first draft.
- C1: revised for D1 and Amendment 11/29/26. Order store (Terminologies, Estimates, Overview, Data model and storage, Order Transaction, Copy Poller, Query Node, Alternatives, Failure Modes and Observability, Work Breakdown, Appendix): Patroni moves to Alternatives; the store is Cloud SQL Enterprise Plus with HA and two read replicas, whose commits reach disks in two zones. The primary has no synchronous standby to wait for, so the standby check, `seen_at` and the post-failover reread are gone. Write nodes poll DCs from the primary, so replica lag can't stop orders; a copy's `as_of` never goes back; and a heartbeat's xid caps `prev_xmin`, because PostgreSQL can reuse an unflushed xid after a crash and R0's primary fallback could miss that reuse. Amendment (Out of Scope, Estimates, API, DC Directory, Restocks, Order Transaction, Query Node, Work Breakdown, Appendix): load tests and clocks over 1 s off are out, and the hot-row benchmark includes two-hot-item orders; haversine is fixed; `PUT` carries a revision; both early `503 RETRY` cases are stated; only queries may mark a new item not found when degraded, so `place_order` now takes item IDs and checks them on the primary (R0 used the write node's copy). Discussion: the two-hot-item arithmetic, version checks, the area-sharded cache, the 15 s overlap poll (replacing plain `updated_at` polling) and asynchronous replicas are in Alternatives or the Appendix; Order Transaction has the Alice and Bob case and links the optimistic concurrency note; the Appendix has the xmin timeline, the hot-count tables and why each part is there. Space (Background, Problem Statement, Example, Alternatives, Open Questions): wording tightened; the CockroachDB and sharded PostgreSQL bullets merged; most stock first, snapshot diffs and plain `updated_at` polling, and the coverage sketch, moved to the Appendix. Open Questions: R0's 2 to 7 are closed; 1 covers two hot items; 2 (losing the healthy disk) and 3 (Google Cloud) are new. Evidence and References follow. Possible conflict: managed PostgreSQL against NFR1, if losing the only up-to-date disk for good doesn't count as disaster recovery (Open Question 2).
- R1: answered all 21 objections, each accepted (Objection responses). Sections edited: Terminologies, Problem Statement, Out of Scope, Estimates, Overview, API, Data model and storage, DC Directory, Catalog Service (new), Restocks, Order Transaction, Copy Poller, Query Node, Alternatives Considered (Order store, Order Transaction, DC lookup and fill, Query path, Freshness rule (new), Copy feed, Catalog storage), Failure Modes and Observability, Open Questions, Work Breakdown, Appendix, References, Evidence. To fit 4,000 words, consult material moved to the Appendix: each call's outcome list, the freshness states and their case table, loading pacing and catch-up, partition steps, roles and connection limits, the NFR11 event year, storage arithmetic, the Example, the Open Question 1 benchmark, and the Aurora, asynchronous-replica, client-side Serializable and one-snapshot-load rivals. This session reran the coverage probe: 51 µs for a lookup and 100 sums over an 8.2 GB copy and 17 µs for the lookup alone, replacing the paused draft's unrecorded 120 µs and 24 µs, so the node count rests on 19.3 cores. changes confirmed: R1-3, R1-4, R1-5, R1-7, R1-10, R1-13, R1-20
- R2: answered all 6 objections, each accepted (Objection responses). Sections edited: DC Directory, Order Transaction (phase 2, the sequence diagram), Copy Poller (Loading), Alternatives Considered (Order store, Catalog storage), Failure Modes and Observability (metrics), Work Breakdown (Task 3), Appendix (the `place_order` contract, loading and catch-up, partitions, the freshness budget), Evidence. Body trimmed to fit: DC Directory's filter sentence (its bound stays in the Appendix's `covering` doc), the Durability lead-in, Why xmin, the RDS bullet. changes confirmed: R2-1, R2-2
- R3: answered both objections, each accepted (Objection responses). Sections edited: Copy Poller (the write node's first poll, Loading), Query Node (Cons), Failure Modes and Observability (read replica, query nodes), Appendix (loading and catch-up, with the load arithmetic), Evidence (the load row replaced, a write-node load row added).
- R4: answered both objections, each accepted (Objection responses). Sections edited: Copy Poller (Short snapshots, Loading, trimmed), Query Node (Cons), Alternatives Considered (Order store, RDS bullet, trimmed), Failure Modes and Observability (query nodes), Work Breakdown (Task 3), Appendix (loading and catch-up: write nodes exempt from the catch-up bound, the load arithmetic with a × 2 pause allowance and Task 3's test), Evidence (load and write-node rows revised, two rows added).
- editorial: adopted with corrections: Failure Modes and Observability (the primary or its zone is down): the rewrite's "Calls other than queries" put the RFC at 4,001 words, over the 4,000 budget, so it reads "Non-query calls", same meaning, 3,999 words.

## Objection responses

### Round 1

- **R1-1** accepted. `PUT /v1/dcs` locks the DC's row and inserts `ON CONFLICT DO NOTHING` only when none exists, and catalog registration reads before inserting, so only a lost registration race uses up a number (DC Directory, Catalog Service; Evidence: the `nextval` row). The copy no longer depends on dense numbers: query nodes give DCs and items slots in load order (Query Node, Appendix: the copy). At 2,147,483,647, registrations fail.
- **R1-2** accepted. The copy is sized as drawn, 8-byte cells in blocks of 1,024: 100,000 × 10,240 × 8 B = 8.2 GB, carried to Estimates, Query Node and the sharded-cache rival; a 16 GB node still holds it, and `copy_bytes` alerts at 80% of memory.
- **R1-3** accepted. A load no longer holds one snapshot: it reads one replica in `ctid` ranges, a short snapshot each, polling between ranges, with `hot_standby_feedback` off, so no replica holds back cleanup on the primary; a 5 s `transaction_timeout` on every role bounds every primary snapshot. Estimates give the dead-version cost (1 ms at 5 s, 200 ms at 1,000 s, per-version cost assumed) and the load time (2,000 s, assumed, timed in Task 3), and deploys load a new node before stopping an old one. Task 1's benchmark runs with 9 pollers on the primary and a 5 s snapshot open, and passes on a mean hold under 5 ms with no `503 RETRY` (Appendix).
- **R1-4** accepted. Query nodes poll the replica with the newer heartbeat, and the primary when neither replica's heartbeat is under 10 s old, so they degrade only when no server they reach is current. Nine nodes' worst-case polls, 708,750 rows/s and 0.7 core (assumed per-row cost), fit the primary (Estimates).
- **R1-5** accepted. The peer check is now a rule set off the request path, with peers from the fleet's DNS record, a 500 ms timeout, answers valid for 3 s, and four states; a node with fewer than 5 of 9 answering, or 5 at least 5 s newer, refuses. The Appendix table gives each case and which of NFR9 and NFR12 it keeps: (1) a node cut off alone refuses; (2) polls within 3 s can't flap across the 5 s margin; (3) when only a minority can refresh, the rest answer degraded rather than send it the load, under Open Question 2; (4) requests read only local state.
- **R1-6** accepted. The SLA no longer carries NFR11: Cloud SQL's SLA counts only whole minutes in which all requests fail and pays credits (Evidence). Estimates and the Appendix build an assumed year from events, write nodes included: 2,552 of 3,156 s, 1,800 of it on one blocked failover. The store rivals are compared on mechanisms, RDS's cluster first: its faster failover and readers that can each take over are its strongest case; it loses because engine replication shows a commit whose wait was cancelled, so repeats, shortage verdicts and writer polls would each need a replicated write, while its speed saves about 100 s the year doesn't need. It is tested next if Task 1 or 2 fails.
- **R1-7** accepted. `SHORT` now comes only from an unlocked `SELECT`'s single snapshot. Phase 5 locks every candidate, plans on the locked values, and if short reads all candidates in a new statement; it raises `SHORT` only if that state is short too, and otherwise undoes the block and repeats, locking the new row. Rows are never deleted, so it ends within 50 × K repeats, and no lock outlives its block. Task 1 tests a count inserted while phase 5 waits.
- **R1-8** accepted. An hourly job on one write node, under an advisory lock, keeps 14 days of partitions ready; it creates each as its own table and attaches it, and detaches old ones `CONCURRENTLY` before dropping them, so the parent takes only `SHARE UPDATE EXCLUSIVE` (Evidence: ALTER TABLE). `partition_days_ahead` alerts under 7 days. Data model, Failure Modes, Work Breakdown Task 9 and the Appendix carry it.
- **R1-9** accepted. Each call class has its own role with a `CONNECTION LIMIT` that counts stuck backends: 400 for orders, 900 in all of 1,000; past it, orders fail `503 RETRY` at once while order reads, polls and heartbeats keep their connections (Failure Modes, Appendix). `connections_in_use` by role is a metric.
- **R1-10** accepted. One range from the API through the copy: a restock with `units`, or a count it would make, past 2^63 - 1 gets `400`, cells are 8-byte `AtomicI64`, and sums are taken in `i128` (Appendix). R1-2's size uses 8 bytes.
- **R1-11** accepted. Estimates derive the node count: a probe's 51 µs plus an assumed 500 µs of HTTP and JSON gives 19.3 cores, six 8-core nodes at 40% plus three to lose a zone, 9 in all. Poll volume is multiplied by 9 for the replicas and for the primary fallback: 708,750 rows/s at worst, which needs no relay.
- **R1-12** accepted. The design assumes at most 5,000 restocks/s, above one per order line, and carries it into count writes (22,500/s), poll volume and restock-key storage (45 GB); the first 1,000,000,000 counts take 2.3 days at that rate. The rate is marked assumed, since the brief gives none.
- **R1-13** accepted. `as_of` on any server is now the newest heartbeat's time, the primary's clock written in a committed row, not `clock_timestamp()`: a server cut off from its disk commits no heartbeat, so `as_of` stops for a poller still connected to it. The fencing this relies on is labeled assumed, and Task 2 tests a cut-off old primary that is still polled.
- **R1-14** accepted. The claim is narrowed: `hot_standby_feedback` stays off and is not relied on; replay conflicts (exclusive locks, cleanup records, pages in use) cancel a replica read after `max_standby_streaming_delay`, set to 5 s, and the read reruns. A load pauses while its replica's heartbeat is over 5 s old and restarts on the other replica if its own fails (Copy Poller, Appendix).
- **R1-15** accepted. Phases 4 and 5 use exception blocks, which form subtransactions; the evidence rows cite the PL/pgSQL page, and `pg_current_xact_id()` returns the top-level xid inside them (`xid8funcs.c`).
- **R1-16** accepted. The grid is gone. A lookup scans every DC, filters by the dot product of unit vectors against cos(radius / 3,958.8) - 10^-12 and lets haversine decide, so wrapping and poles need no rule; a probe of 20,000,000 points near circle edges, poles and the antimeridian included, found no point the filter dropped, and a lookup took 17 µs. The grid is now the rival, killed because it needs wrapping rules to save at most 17 µs of a 551 µs query.
- **R1-17** accepted. Out of Scope cites the second amendment for losing the only up-to-date disk, the Overview and Evidence no longer point to an open question for it, D2 closes the provider question, and the former Open Questions 2 and 3 are gone; Open Question 2 is now the minority-refresh question. The Terminologies row for "Amended" was dropped; "amended FR19" and the like name their rows directly.
- **R1-18** accepted. DC Directory and Restocks have Pros and Cons, and a Catalog Service subsection says what it owns, how registration avoids using up numbers, and the cost of `place_order` and `apply_restock` reading `catalog.items`.
- **R1-19** accepted. The rival is now its strong form, a separate cluster with an item copy here. Its real cost: NFR14 gives orders no exception, so a registration must write both clusters before it returns, needing both up for NFR20 and a repair for crashes between the writes.
- **R1-20** accepted. `order_keys` and `restock_keys` have an index on `created_at` (Appendix), and phase 1 inserts again when cleanup deleted the row it conflicted with.
- **R1-21** accepted. Polls no longer read `pg_last_xact_replay_timestamp()`: the source is chosen by heartbeat, which a replica's snapshot always shows once any heartbeat has replayed.

### Round 2

- **R2-1** accepted. A load no longer reads a range in its own snapshot: each range is read inside a poll that stores, in that poll's snapshot, after its step 3, and a skipped poll reads no range. That poll sets `prev_xmin` to at most its snapshot's xmin, so any version newer than what the range stored has an xid the next polls read, whichever replica they use; the load continues on whichever replica the poller chose, rather than restarting (Copy Poller: Loading; Appendix: loading and catch-up; Evidence). Task 3 tests a replica switch mid-load. New material checked: a range lengthens its poll's replica snapshot by one 4,096-block read, and a replay cancel reruns the poll with its range.
- **R2-2** accepted, by the first remedy made exact. Amended FR19 measures DC data age when an order reaches the area or shortage check, so the budget drops the 5 s `transaction_timeout`. Because phase 1 can itself wait (a same-key lock, or WAL insertion in a disk stall) between the write node's check and the area check, the age is now compared inside `place_order`: the write node passes its directory's `as_of`, a heartbeat time from the primary's clock, and phase 2 raises `RETRY` when it is over 50 s before `clock_timestamp()`, there and again before any `SHORT`. NFR13 for orders is 50 s + 1 s clock offset = 51 s (DC Directory, Order Transaction, Appendix: contract and budget, Evidence). This moves a step of the order flow from the write node to the primary and adds a parameter.
- **R2-3** accepted. The Appendix derives the xid rate: 350 orders/s × 2 to 4 xids + 5,000 restocks/s + about 15 heartbeats/s = 5,715 to 6,415 xids/s; over the 7 s window the steady gap is 40,005 to 44,905. The 50,000 bound left 11% to 25%, so it rises to 200,000, 4.5 times the worst gap; one catch-up poll then reads at most 787,402 rows, 0.8 s at the assumed 1 µs a row, under the 5 s replay delay. `poll_xid_gap` is a metric and alerts at 100,000 (Failure Modes, Appendix, Evidence, assumed). At 4.5 times the assumed xid rate, nodes would sit in catch-up and age into Behind, which the alert shows first.
- **R2-4** accepted, the `FINALIZE` branch. Every run first finishes a partition left pending detach with `DETACH PARTITION ... FINALIZE` and drops it; the job's role keeps the 5 s `transaction_timeout`, since exempting it would let a blocked statement hold a snapshot on the primary. `tablecmds.c` shows a pending detach blocks only further detaches, not `ATTACH`, so orders keep their partitions meanwhile; `partitions_overdue` alerts above 0 (Appendix: partitions, Failure Modes metrics, Evidence).
- **R2-5** accepted. The rival's con now names an asynchronous item feed that must land within 1 minute and a registration that refuses while it lags, so NFR20 still needs both clusters and the feed up; the crash-repair point is dropped (Alternatives: Catalog storage).
- **R2-6** accepted. A new Evidence row, labeled inferred, cites the AWS Multi-AZ DB cluster page, read this session ("the DB engine's native replication capabilities", semisynchronous with one reader's acknowledgment), and the Patroni cancelled-commit row.

### Round 3

- **R3-1** accepted, by the first remedy. While a query node loads, its polls run back to back rather than every 2 s, one 4,096-block range each. At the Storage row's assumed 120 B a count row, 120 GB is 3,577 ranges of 279,620 rows; a poll reads its range plus up to 22,500 rows/s × (t + 5 s) changed rows at the assumed 1 µs a row, so t = 0.401 s and a load takes 3,577 × 0.401 = 1,435 s, replacing the 2,000 s that no longer followed from the rule. The result is carried to Query Node's Cons, Failure Modes and Evidence, and the Appendix shows the arithmetic with what it costs: a fleet that lost every copy refuses queries for 1,435 s, 4.5% of NFR12's 31,558 s a year, and a deploy of 9 nodes one at a time takes 3.6 h. New material checked: a loading poll's replica snapshot lasts about 0.4 s, far under the 5 s replay delay, so replay cancels don't make reruns loop; back-to-back polls touch only replicas, which hold back no cleanup on the primary, so the hot row is unaffected; nine nodes loading at once read about 753 MB/s from two replicas, unmeasured, and if that slows replay, loads pause while neither heartbeat is under 5 s old, before serving nodes would turn to the primary at 10 s, so a reload storm slows itself rather than spreading to the primary. Task 3's timed full load measures the per-row cost and throughput.
- **R3-2** accepted, by the remedy given. A write node doesn't load in ranges: its first poll on the primary reads every DC row, as its `prev_xmin` starts at 0, about 10,000 rows in one snapshot that the 5 s `transaction_timeout` already bounds, so neither replica's lag nor loss can stop a write node starting (Copy Poller, Appendix: loading and catch-up, Evidence). Only query nodes' loads read replicas, and Failure Modes now says that losing both replicas stops new query nodes loading, not write nodes. New material checked: the one snapshot holds a hot row's dead versions for about 10 ms, inside the 5 s the Estimates budget, and it is one poll on the `pollers` role's connection; when the primary is down, a write node can't start, but orders are refused then anyway.

### Round 4

- **R4-1** accepted, by the remedy given. The catch-up bound now applies to query nodes only, and the Appendix says so where the rule is stated: a write node's poll, its first included, reads at most the 10,000 DC rows (NFR4) whatever its gap, so it reads through the heartbeat and publishes `as_of` at once. The R3-2 text stands as written, and the write-node Evidence row now holds; a new row says why the bound isn't needed there. New material checked: the exemption also covers a write node that reconnects after a long cut-off from the primary, which would otherwise have withheld `as_of` for one catch-up poll per 188,570 xids of gap; its poll still reads only DC rows, which change rarely, so the xid index scan meets few dead versions (assumed). Query nodes keep the bound, and a query node's first poll reads no rows by xid, so it never starts in catch-up.
- **R4-2** accepted, by the first remedy. The load time keeps its 1,435 s of reading and adds a × 2 allowance for pauses and rerun ranges, marked assumed: 2,870 s, 9.1% of NFR12's 31,558 s a year for a fleet that lost every copy, and 7.2 h for a deploy of 9 nodes one at a time (Appendix: loading and catch-up, with the mechanism; Query Node Cons; Failure Modes; Evidence). My round 3 claim that 0.4 s snapshots sit "far under the 5 s replay delay" treated the delay as a per-query limit; hot-standby.html says it counts from WAL receipt and shrinks after earlier waits, so the Copy Poller's Short snapshots sentence now says replay cancels a read once it falls 5 s behind receipt (Evidence row added, observed). Task 3's timed full load now runs against replicas replaying the Estimates' 22,500 rows/s with one count updated 100 times a second, and records replica lag, load pauses and cancelled ranges; a measured load past 2,870 s raises the fleet-loss share of NFR12 in proportion. No new mechanism was added: a resume threshold below 5 s would guarantee each run phase several ranges before a cancel, but a replica that normally lags past it would stop every load, a worse failure than a slow one.
