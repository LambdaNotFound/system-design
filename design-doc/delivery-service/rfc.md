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

