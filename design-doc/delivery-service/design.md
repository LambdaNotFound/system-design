# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A local delivery service keeps inventory in Distribution Centers (DCs), each serving the area within its radius of at most 50 miles. Search and checkout query availability and place orders, DCs register and restock, and fulfillment reads orders. Nothing runs today.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Cell** | The count of one item at one DC (LLD1). |
| **Copy** | A query node's in-memory image of every cell and DC. |
| **Watermark** | Commit time of the newest transaction a copy applied. |
| **Feed** | Committed changes, in commit order, relayed to query nodes. |

## Problem Statement

Queries outnumber orders 100 to 1, each summing up to 100 items over every covering DC within 100 ms (NFR4, FR1, NFR2). Orders take units from several DCs all or nothing, never oversell, and survive a zone's loss (FR2, NFR1, NFR5). The store orders need can't serve the reads, and EC3 makes whatever serves them prove its age. The forcing question is how to keep authoritative counts that orders change atomically, beside query copies that know how far behind they are.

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

- Payments, search, geocoding, routing and delivery: callers bring item IDs and coordinates.
- The item catalog, which owns item IDs: an unknown ID counts 0 and is short in an order.
- Cancellations, returns and stock-check adjustments: only orders and restocks change a cell.
- Pushing orders to fulfillment, which reads them (FR5).
- Authentication, security and disaster recovery (NFR5 stops at one zone).

## Estimates

Assumed inputs make their results assumed.

- **Count writes.** 350 orders/s × 5 items an order (assumed) = 1,750 cell updates/s at peak, 17,500/s if every order held 50, plus restocks at an unknown rate. So one unsharded primary owns every cell (Open Question 1).
- **Query reads.** 35,000 queries/s × 100 items × 25 covering DCs (assumed) = 87,500,000 cell reads/s. So queries read a local copy, never the store.
- **Copy size.** 100,000 items × 10,240 DC slots × 4 bytes = 4.1 GB. So each query node holds everything, unsharded.
- **Coverage.** 35,000 queries/s × 10,000 DCs = 350,000,000 distance tests/s fleet-wide, a few multiply-adds each. So a linear scan.
- **Orders.** 10,000,000/day × 300 bytes (assumed) = 3 GB/day, 90 GB over 30 days (assumed). So orders share the primary.

## Proposed Solution

### Overview

This RFC defines a delivery service with one PostgreSQL 17 primary, with a synchronous standby in another zone, that places each order in one transaction (NFR1, NFR5), and query nodes that answer from in-memory copies fed in commit order by its logical decoding. Queries fail once their copy is 29 seconds old (EC3), which keeps NFR2's 30 seconds only while node clocks stay within 1 second of the primary's (Open Question 3). That one primary carries peak writes within NFR3 is assumed until benchmarked (Open Question 1).

*Diagram: zones A, B, C. Order servers and DC calls write to the primary (A); sync WAL to a standby (B), async to a replica (C); Patroni and etcd in each. Two relays read logical slots on the primary and push the feed to query nodes in every zone, with a dashed "snapshot" arrow to a booting node.*

Then: API, data model, Order Transaction, Feed, Query Node, Coverage.

### API

JSON over HTTPS. Writes are idempotent (EC1); no call returns a list.

- `POST /v1/availability`, `lat`, `lng`, 1 to 100 distinct `item_ids` (FR1): `200` with `as_of` (the watermark) and each item's `units`; `400`; `503 STALE` (EC3).
- `POST /v1/orders`, a client `key`, `lat`, `lng`, 1 to 50 distinct `items` of 1 to 10 `units` (FR2): `201` with the order; `409 SHORT` naming items; `503 REFUSED`, nothing taken (NFR1); `504 IN_DOUBT`, outcome unknown. The key repeated with the same body returns the first `201` or `409` (EC1); with another, `422 KEY_REUSED`.
- `GET /v1/orders/{order_id}` (FR5): the location and each line's `item_id`, `dc_id`, `units`; or `404`.
- `PUT /v1/dcs/{dc_id}`, `lat`, `lng`, `radius_miles` 0 to 50 (FR4): `201` or `200`; `409 COORDINATES_FIXED`.
- `POST /v1/dcs/{dc_id}/restocks`, a DC `key`, `item_id`, `units` ≥ 1 (FR3): `200`, or the first result for a repeated key (EC1); `404` for an unknown DC; `422 COUNT_LIMIT` past 4,294,967,295 units, the copy's `u32`.

### Data model and storage

Access patterns, most frequent first: sum cells over covering DCs (the copy, never the store); check and take up to 50 items' cells atomically (FR2, NFR1); find a key (EC1); stream committed changes in commit order (NFR2, EC2); read an order (FR5). PostgreSQL has all three things these need: multi-row transactions with row locks, a commit-ordered change stream, and synchronous replication. Core tables (the rest in the Appendix):

```sql
CREATE TABLE dcs    (dc_id text PRIMARY KEY, lat float8, lng float8,
                     radius_miles float8 CHECK (radius_miles BETWEEN 0 AND 50));
CREATE TABLE counts (dc_id text REFERENCES dcs, item_id text,
                     units bigint NOT NULL CHECK (units BETWEEN 0 AND 4294967295), -- NFR1
                     PRIMARY KEY (dc_id, item_id));   -- also the global lock order
```

A missing row is 0. Keys live 24 hours, orders 30 days (Open Question 2). The publication carries `counts`, `dcs` and `heartbeat`.

### Order Transaction

An order server takes covering DCs, nearest first, from its directory: `dcs` and the primary's `now()`, reread every 5 s, refusing orders once 29 s old (EC2). Then one Read Committed transaction:

```text
1. key:   INSERT INTO order_keys ON CONFLICT DO NOTHING; a conflict waits for a
          same-key attempt, then returns its stored result (EC1) or KEY_REUSED.
2. plan:  one SELECT of every candidate cell. Fill each item nearest first; if one
          can't be filled, store the short items on the key row, commit, SHORT.
3. take:  SAVEPOINT; per planned cell, in (dc_id, item_id) order:
          UPDATE counts SET units = units - n WHERE <cell> AND units >= n.
          All matched: insert the order and lines, commit, 201.
          One missed: ROLLBACK TO SAVEPOINT, back to 2; at most 3 plans.
4. stop:  a third miss, or the 900 ms deadline before COMMIT: roll back, key
          included, REFUSED (NFR1).
```

**No overselling.** Each `UPDATE` rechecks `units >= n` on the newest committed row after waiting out any concurrent writer, with the `CHECK` behind it (NFR1). This is the business-rule form of [optimistic concurrency](../../concepts/optimistic-concurrency-control.md): a concurrent sale forces a replan only when it leaves the cell short.

**True shortages.** `SHORT` comes only from one `SELECT`, which sees one committed state (FR2).

**No deadlock.** Cells lock in one global order, and a rolled-back savepoint releases its locks.

**Unknown outcomes.** If the connection drops after `COMMIT`, the server rereads the key row until the deadline, then answers `504 IN_DOUBT`; a keyed retry learns the outcome (EC1).

```mermaid
sequenceDiagram
    participant C as Checkout
    participant O as Order server
    participant P as Primary
    participant S as Sync standby
    C->>O: POST /v1/orders with key, location, items
    O->>O: validate, covering DCs nearest first
    O->>P: key row, select candidates, guarded decrements, order rows
    O->>P: COMMIT
    P->>S: WAL up to the commit
    S-->>P: flushed
    P-->>O: committed
    O-->>C: 201 order
```

**Pros:** all or nothing across DCs without distributed commit; contention costs a replan only near zero stock. **Cons:** writes end at one machine, a cell's lock spans a cross-zone flush, and a third miss refuses a fillable order.

### Feed

Copies must apply changes in commit order and know their age (NFR2, EC3). Logical decoding emits whole transactions in commit order, with commit LSN and timestamp, so relays read it instead of polling.

- **Heartbeat.** Each relay updates `heartbeat` every second. A commit acknowledged before heartbeat H's commit time T wrote its record before T, and H after, so H decodes later: a copy that applied H holds every commit acknowledged before T, its watermark.
- **Durable changes only.** Decoding can emit a commit before the standby flushes it, so a relay forwards a transaction only once a synchronous standby's `flush_lsn` in `pg_stat_replication`, polled every 100 ms, passes its end LSN.
- **Duplicates.** Slot positions persist at checkpoints and Patroni's replica slots may lag, so a transaction may arrive twice. Relays and copies skip commit LSNs at or below their last; after promotion, LSNs continue above every forwarded one.
- **Two relays,** each with its own Patroni permanent slot and the same LSNs, so a node switches by resuming after its last LSN. Each buffers 10 minutes of transactions and confirms only older LSNs to its slot.
- **Snapshots.** A relay keeps a copy and streams it, with its LSN, to a booting node or relay; with no peer, it recreates its slot with an exported snapshot and reads the tables.

```mermaid
sequenceDiagram
    participant P as Primary
    participant R as Relay
    participant Q as Query node
    participant S as Search
    R->>P: UPDATE heartbeat, every second
    P-->>R: decoded transactions, commit order
    R->>P: sync standby flush_lsn, every 100 ms
    R->>Q: transactions at or below that LSN
    Q->>Q: apply cells and DCs, then the watermark
    S->>Q: POST /v1/availability
    Q->>Q: age check, covering DCs, sums
    Q-->>S: units and as_of
```

**Pros:** commit order and the age proof come from the database. **Cons:** custom relay code, 100 ms more lag, and a relay cold start reads every table on the primary.

### Query Node

A query node answers from its copy with no network call (NFR2). One apply thread writes; request threads read:

```rust
pub struct Copy {
    dcs: ArcSwap<Vec<DcEntry>>,        // swapped whole on a DC change
    item_slots: DashMap<ItemId, u32>,  // slots in arrival order
    cells: Box<[ItemCells]>,           // per item slot: blocks of 1,024 AtomicU32
    watermark_us: AtomicI64,
    applied_lsn: AtomicU64,
}
impl Copy {
    fn apply(&self, txn: &DecodedTxn); // apply thread only; skips lsn <= applied_lsn
    fn query(&self, at: LatLng, items: &[ItemId], now_us: i64) -> Result<Vec<u64>, Stale>;
}
```

**Concurrency.** `apply` stores cells `Relaxed`, then the watermark `Release`; `query` loads it `Acquire` first, so every transaction up to it is visible, and perhaps part of a newer one, which NFR2 allows.

**The freshness rule.** A query fails `503 STALE` once the node's clock minus the watermark passes 29 s, leaving 1 s for skew (EC3); readiness uses the same rule. DC changes ride the feed, so queries see them within that bound (EC2).

**Pros:** no lock or network call per query. **Cons:** 4.1 GB a node, idle until its snapshot arrives.

### Coverage

Order servers and query nodes share one module. Each DC stores its unit vector on a 3,958.8-mile sphere and `(2 sin(r / 2R))²`, the squared chord of an arc of its radius. A location is covered when the radius is above 0 and the squared distance between unit vectors is at most that bound (FR1, FR4). The chord grows with the arc, so this is an exact great-circle test with no case for poles or the antimeridian. Read as a chord instead, "straight-line" would move the edge 21 inches at 50 miles.

**Pros:** a branch-free scan. **Cons:** every lookup scans every DC.

### Example

A customer 10 miles from DC A and 30 from B orders 3 milk. Step 2 reads A 2, B 5 and plans A 2, B 1. Another order takes A's last 2 first, so A's update misses; the savepoint rolls back, step 2 rereads, plans B 3, and commits. About a second later, queries show A 0, B 2.

## Alternatives Considered

### Order store

**Chosen:** One PostgreSQL 17 primary, with a Patroni synchronous standby in strict mode, across three zones.

- **Distributed SQL such as CockroachDB.** Pro: zone survival and resolved-timestamp changefeeds, EC3's watermark, come built in. Con: an order spans many ranges, so a hot cell's lock spans distributed-commit rounds, for write scale the Estimates don't need.
- **PostgreSQL sharded by DC.** Pro: writes scale out. Con: FR2 fills one order from several DCs, so all or nothing needs two-phase commit.

### Order Transaction

**Chosen:** Plan unlocked, take with guarded decrements in key order, replan at most twice.

- **Lock every candidate cell first.** Pro: one plan, no refusal under load. Con: an order locks each item at about 25 covering DCs to take from one or two, so a popular item serializes across a metro.
- **Version checks.** Pro: the textbook form. Con: any concurrent sale fails the check even with stock left, so busy cells turn into refusals (NFR1).
- **Serializable isolation.** Pro: no hand-written guard. Con: contention aborts transactions, refusing orders that could have filled.

### Query path

**Chosen:** A full in-memory copy on every query node.

- **Read replicas.** Pro: nothing to build. Con: 87,500,000 cell reads/s (Estimates).
- **A cache sharded by item.** Pro: smaller nodes. Con: up to 100 network lookups a query, and every shard still needs the feed and a watermark.

### Feed

**Chosen:** Logical decoding through two relays, with heartbeats and a standby flush check.

- **Polling by sequence or `updated_at`.** Pro: no slots. Con: transactions commit out of sequence order, so a poll can skip a row for good, and nothing proves the age (EC3).
- **Debezium into Kafka.** Pro: off-the-shelf replay for many consumers. Con: two more clustered systems with their own zone failures, still needing the heartbeat and flush check.

### Coverage and fill

**Chosen:** A linear chord test, filling each item nearest first.

- **A grid or geospatial index.** Pro: tests only nearby DCs. Con: pole and antimeridian rules, to save a cheap scan.
- **Fewest DCs per order.** Pro: fewer pickups. Con: set cover is NP-hard, within NFR3's second.

## Failure Modes and Observability

Six failure modes matter, each with its recovery.

- **The primary or its zone is lost.** Writes fail `503` until Patroni promotes the standby, which holds every acknowledged commit (NFR5); queries answer until copies pass 29 s (EC3).
- **The synchronous standby is lost.** Strict mode blocks commits until Patroni makes zone C's replica synchronous; orders end `REFUSED` meanwhile (NFR1).
- **The primary is slow.** Orders end `REFUSED` or `IN_DOUBT` at the deadline; a keyed retry is safe (EC1).
- **A relay is down.** Nodes switch relays; with both down, queries fail at 29 s (EC3).
- **A query node falls behind.** Readiness fails at 29 s until it catches up.
- **A hot cell.** Orders queue on its row lock, one cross-zone commit each (Open Question 1).

Metrics that track:

- p99 latency and errors per call; orders by outcome and plans.
- `copy_age_seconds` per node, relay lag, retained WAL per slot.
- Lock waits on `counts`, NTP offset per node, any `CHECK` violation on `counts`.

## Open Questions

1. **Does one primary carry peak writes and a hot cell within NFR3?** The restock rate is unknown. Current design: assumed yes, until Task 1's benchmark. If not, a hot cell splits into rows keyed `(dc_id, item_id, stripe)`.
2. **How long are orders and keys kept?** Current design: assumed 30 days and 24 hours. Longer grows the 90 GB; shorter keys let a late retry order twice.
3. **Are node clocks within 1 s of the primary's?** Current design: assumed yes, by NTP. If not, the threshold drops by the measured skew.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order Transaction | Key, plan, guarded take, refusal; hot-cell benchmark (FR2, NFR1, NFR3, EC1). | Task 6 |
| 2 | Relay | Decoding, heartbeat, flush check, snapshots (NFR2, EC2, EC3). | Task 6 |
| 3 | Query Node | `Copy`, apply, freshness rule, the call (FR1, NFR2, NFR4, EC3). | Task 2, Task 4 |
| 4 | Coverage | Chord test checked against haversine; nearest-first fill (FR1, FR2, FR4). | none |
| 5 | DC and restock calls | DC calls, keyed restocks, the order directory (FR3, FR4, EC1, EC2). | Task 6 |
| 6 | Store | Patroni cluster, schema; failover drills under load (NFR5). | **Patroni and etcd** (external, three zones) |
| 7 | Order reads | `GET /v1/orders`, key and order cleanup (FR5). | Task 6 |
| 8 | Metrics | The metrics above. | Task 1, Task 3 |

## Appendix

**Order and key tables.**

```sql
CREATE TABLE orders (order_id uuid PRIMARY KEY, lat float8, lng float8, created_at timestamptz);
CREATE TABLE order_lines (order_id uuid REFERENCES orders, item_id text, dc_id text,
                          units int, PRIMARY KEY (order_id, item_id, dc_id));
CREATE TABLE order_keys (key text PRIMARY KEY, fingerprint bytea, order_id uuid,
                         short_items text[], created_at timestamptz);
CREATE TABLE restock_keys (key text PRIMARY KEY, fingerprint bytea, result jsonb,
                           created_at timestamptz);
CREATE TABLE heartbeat (id int PRIMARY KEY, at timestamptz);  -- one row
```

**Cell layout.** 16 blocks of 1,024 cells per item, 16,384 DC slots, each block allocated on first write and never freed, so readers need no lock:

```rust
struct ItemCells { blocks: [OnceLock<Box<[AtomicU32; 1024]>>; 16] }
pub struct DcEntry { dc_id: DcId, unit: [f64; 3], max_chord2: Option<f64> } // None: radius 0
```

## References

- [PostgreSQL 17: Logical Decoding Concepts](https://www.postgresql.org/docs/17/logicaldecoding-explanation.html), slots, failover slots, exported snapshots and resent changes.
- [PostgreSQL 17: Logical Decoding Output Plugins](https://www.postgresql.org/docs/17/logicaldecoding-output-plugin.html), commit-order decoding.
- [PostgreSQL 17: Logical Replication Message Formats](https://www.postgresql.org/docs/17/protocol-logicalrep-message-formats.html), the commit LSN and timestamp the feed uses.
- [PostgreSQL 17: Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), the Read Committed recheck the guarded decrement relies on.
- [PostgreSQL 17: Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), savepoint lock release and lock ordering.
- [PostgreSQL 17: Write Ahead Log](https://www.postgresql.org/docs/17/runtime-config-wal.html), what a synchronous commit waits for.
- [Patroni: Replication modes](https://patroni.readthedocs.io/en/latest/replication_modes.html), synchronous and strict modes.
- [Patroni: Dynamic configuration](https://patroni.readthedocs.io/en/latest/dynamic_configuration.html), permanent logical slots.
- [Optimistic concurrency control](../../concepts/optimistic-concurrency-control.md), the concept note on guarded decrements.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The brief is signed off with all required sections and an `Out of scope:` line; its scoping record has no open questions | `design-doc/delivery-service/requirement.md:3`, `:11`; `design-doc/delivery-service/scoping.md`, Open questions (empty) | observed |
| Nothing is live; first counts arrive by restock; callers are search, checkout, DCs and fulfillment | `design-doc/delivery-service/scoping.md`, Coverage rows Existing state and Blast radius | observed |
| v2's hard parts were its query path, hot row and propagation, which this brief cut | `design-doc/delivery-service/scoping.md`, Evidence rows 6 and 8 | observed |
| A logical slot decodes concurrent transactions in commit order | PostgreSQL 17 Logical Decoding Output Plugins, https://www.postgresql.org/docs/17/logicaldecoding-output-plugin.html, read 12/12/26 | observed |
| pgoutput's Begin and Commit messages carry the commit LSN, end LSN and commit timestamp | PostgreSQL 17 Logical Replication Message Formats, https://www.postgresql.org/docs/17/protocol-logicalrep-message-formats.html, read 12/12/26 | observed |
| A slot's position persists only at checkpoints, so changes may be sent again after a crash | PostgreSQL 17 Logical Decoding Concepts, https://www.postgresql.org/docs/17/logicaldecoding-explanation.html, read 12/12/26 | observed |
| Creating a slot exports a snapshot consistent with the slot's start | same page, read 12/12/26 | observed |
| Logical decoding can send changes before physical standbys confirm them; `synchronized_standby_slots` exists to stop that, and stalls if a listed slot is missing or invalidated | PostgreSQL 17 Replication settings, https://www.postgresql.org/docs/17/runtime-config-replication.html, read 12/12/26 | observed |
| The relay's own flush check is chosen over `synchronized_standby_slots` because Patroni changes which standby is synchronous | inferred from the row above and Patroni's synchronous mode | inferred |
| `synchronous_commit = on` waits for a synchronous standby to flush the commit record | PostgreSQL 17 Write Ahead Log, https://www.postgresql.org/docs/17/runtime-config-wal.html, read 12/12/26 | observed |
| `pg_stat_replication` shows each standby's `flush_lsn` and `sync_state` | PostgreSQL 17 Monitoring Statistics, https://www.postgresql.org/docs/17/monitoring-stats.html, read 12/12/26 | observed |
| Patroni promotes a standby only if it is certain it holds all transactions; strict mode blocks writes with no synchronous standby | Patroni Replication modes, https://patroni.readthedocs.io/en/latest/replication_modes.html, read 12/12/26 | observed |
| Patroni copies permanent logical slots to replicas and advances them every `loop_wait`; a replica's slot may lag, so messages may arrive twice after failover | Patroni Dynamic configuration, https://patroni.readthedocs.io/en/latest/dynamic_configuration.html, read 12/12/26 | observed |
| At Read Committed, an `UPDATE` waits for a concurrent writer, then rechecks `WHERE` on the newest version; a `SELECT` sees one snapshot from its start | PostgreSQL 17 Transaction Isolation, https://www.postgresql.org/docs/17/transaction-iso.html, read 12/12/26 | observed |
| Locks taken after a savepoint are released when it is rolled back to; consistent lock order prevents deadlocks | PostgreSQL 17 Explicit Locking, https://www.postgresql.org/docs/17/explicit-locking.html, read 12/12/26 | observed |
| The commit timestamp is taken before the commit record is inserted, then flushed and waited on by the synchronous standby | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/access/transam/xact.c#L1421 (timestamp passed into `XactLogCommitRecord`), `#L1481` (`XLogFlush`), `#L1536` (`SyncRepWaitForLSN`), tag REL_17_0, read 12/12/26 | observed |
| A heartbeat applied at T covers every commit acknowledged before T | inferred from the row above and commit-order decoding: an acknowledged commit's record precedes T, and the heartbeat's record follows it | inferred |
| 1,750 cell updates/s at peak, 17,500 if every order is full | NFR4: 350 × 5 (5 items an order assumed) and 350 × 50 | assumed |
| 87,500,000 cell reads/s | NFR4: 35,000 × 100 × 25 (25 covering DCs assumed) | assumed |
| 4.1 GB copy | NFR4: 100,000 × 10,240 × 4 B | inferred |
| 350,000,000 distance tests/s, cheap enough to scan | NFR4: 35,000 × 10,000; per-test cost none yet, measure in Task 4 | assumed |
| 3 GB/day, 90 GB for 30 days of orders | NFR4: 10,000,000 × 300 B (row size assumed) × 30 days (assumed) | assumed |
| One primary carries peak writes and a hot cell within NFR3 | none yet; Task 1's benchmark | assumed |
| Arc and chord differ by 21 inches at 50 miles | arc − chord = Rθ − 2R sin(θ/2), θ = 50 / 3,958.8: 3.32e-4 miles = 21.1 in, computed with python3 | inferred |
| Node clocks within 1 s of the primary's | none yet; NTP offset metric | assumed |

## Revision log

- R0: first draft.

## Objection responses
