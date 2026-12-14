# RFC: Delivery Service

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A local delivery service keeps inventory in Distribution Centers (DCs), each serving the area within its radius of at most 50 miles. Search and checkout query availability and place orders; DCs register and restock; fulfillment reads orders. Nothing runs today.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Cell** | The count of one item at one DC (LLD1). |
| **Copy** | A query node's in-memory image of every cell and DC. |
| **Watermark** | Commit time of the newest transaction a copy applied. |

## Problem Statement

Queries outnumber orders 100 to 1, each summing up to 100 items over every covering DC within 100 ms (NFR4, FR1, NFR2). Orders take units from several DCs all or nothing, never oversell, and survive a zone's loss (FR2, NFR1, NFR5). The order store can't serve the reads; EC3 makes whatever does prove its age. The forcing question is how to keep authoritative counts that orders change atomically, beside query copies that know how far behind they are.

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
- The item catalog: an unknown ID counts 0.
- Cancellations, returns and stock-check adjustments: only orders and restocks change cells.
- Pushing orders to fulfillment, which reads them (FR5).
- Authentication, security and disaster recovery (NFR5 stops at one zone).

## Estimates

- **Count writes.** 350 orders/s × 5 items (assumed) = 1,750 cell updates/s at peak, 17,500/s at 50 items, plus restocks. So one primary owns every cell.
- **Hot cell.** Step 3's batch holds a cell for a round trip plus the commit: 0.5 + 2 ms (assumed) = 2.5 ms, so 400 orders/s, above NFR4's 350 for all cells (one statement per cell: Appendix). So striping waits for Task 1's benchmark (Open Question 1).
- **Query reads.** 35,000 queries/s × 100 items × 25 covering DCs (assumed) = 87,500,000 cell reads/s. So queries read local copies.
- **Copy size.** 100,000 items × 10,240 DC slots × 4 bytes = 4.1 GB; at the slot limits, 131,072 × 16,384 × 4 bytes = 8.6 GB. So every query node holds it all.
- **Store size.** Counts: 10,000 × 100,000 = 10^9 rows at most × 100 bytes (assumed) = 100 GB. Orders: 10,000,000/day × 300 bytes × 30 days (assumed) = 90 GB. So one primary holds both, and relays boot from a peer.
- **Coverage.** 35,000 queries/s × 10,000 DCs = 350,000,000 distance tests/s, a few multiply-adds each. So a scan.

## Proposed Solution

### Overview

This RFC defines a delivery service with one PostgreSQL 17 primary, whose commits wait for either of two standbys in other zones, placing each order in one transaction (NFR1, NFR5), and query nodes answering from in-memory copies fed in commit order by logical decoding. Queries fail once their copy is 29 seconds old (EC3), fleet-wide during failovers; NFR2 holds only while node clocks stay within 1 second of the primary's (Open Question 3). A watchdog fences a frozen primary (NFR1, NFR5), and one primary carrying peak writes within NFR3 is assumed (Open Question 1).

Writes and changes take these paths:

```mermaid
flowchart TB
  writers(["Checkout, DCs, fulfillment"]):::external
  searchers(["Search, checkout"]):::external

  subgraph region [Region]
    orders("Order servers ×N")
    haproxy{{"HAProxy ×N, one per host<br/>checks GET /primary :8008"}}:::control
    relays("Relays ×2<br/>1 s heartbeat, flush check")
    qn("Query nodes ×N<br/>in every zone<br/>in-memory copy")
    subgraph cluster [Patroni cluster]
    subgraph zone_a [Zone A]
      primary[("Primary<br/>PG 17")]:::store
      pat_a("Patroni + etcd"):::control
    end
    subgraph zone_b [Zone B]
      standby_b[("Standby B<br/>PG 17")]:::store
      pat_b("Patroni + etcd"):::control
    end
    subgraph zone_c [Zone C]
      standby_c[("Standby C<br/>PG 17")]:::store
      pat_c("Patroni + etcd"):::control
    end
    end
  end

  writers -->|HTTPS| orders
  orders -->|SQL| haproxy
  haproxy <-->|":5432"| primary
  haproxy -->|pgoutput| relays
  primary -->|quorum WAL| standby_b
  primary -->|quorum WAL| standby_c
  relays -->|commits in order| qn
  searchers -->|POST /v1/availability| qn
  primary ~~~ pat_a
  standby_b ~~~ pat_b
  standby_c ~~~ pat_c

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef control fill:#ede9fe,stroke:#7c3aed,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style cluster fill:#ffffff,stroke:#cbd5e1,color:#475569
  style zone_a fill:#f8fafc,stroke:#94a3b8,color:#475569
  style zone_b fill:#f8fafc,stroke:#94a3b8,color:#475569
  style zone_c fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- **Colors:** blue services, green PostgreSQL, purple failover control, gray callers.
- **Two-way `:5432`:** SQL to the primary, `pgoutput` back.
- **One box for many:** query nodes in every zone.

### API

JSON over HTTPS, no lists. Keyed writes are idempotent (EC1): the same key and body return the first result, another body `422 KEY_REUSED`. Writes may answer `504 IN_DOUBT`, outcome unknown. `503 REFUSED` and `504` carry a `Retry-After` jittered over 1 to 10 s.

- `POST /v1/availability`, `lat`, `lng`, 1 to 100 distinct `item_ids` (FR1): `200` with `as_of`, the watermark, and each item's `units`; `400`; `503 STALE` (EC3).
- `POST /v1/orders`, `key`, `lat`, `lng`, 1 to 50 distinct `items` of 1 to 10 `units` (FR2): `201` with the order; `409 SHORT` naming items; `503 REFUSED`, nothing taken (NFR1).
- `GET /v1/orders/{order_id}` (FR5): location and lines (`item_id`, `dc_id`, `units`); `404`.
- `PUT /v1/dcs/{dc_id}`, `lat`, `lng`, `radius_miles` 0 to 50 (FR4): `201` or `200`; `409 COORDINATES_FIXED`; `422 DC_LIMIT` past 16,384 DCs.
- `POST /v1/dcs/{dc_id}/restocks`, `key`, `item_id`, `units` ≥ 1 (FR3): `200`; `404`, unknown DC; `422 COUNT_LIMIT` past a `u32`; `422 ITEM_LIMIT` past 131,072 items.

### Data model and storage

Access patterns, most frequent first: sum cells over covering DCs (the copy); take up to 50 items' cells atomically (FR2, NFR1); find a key (EC1); stream changes in commit order (NFR2, EC2); read an order (FR5). PostgreSQL has multi-row transactions with row locks, a commit-ordered change stream and synchronous replication. Core tables:

```sql
CREATE TABLE dcs    (dc_id text PRIMARY KEY, lat float8, lng float8,
                     radius_miles float8 CHECK (radius_miles BETWEEN 0 AND 50),
                     slot int UNIQUE CHECK (slot < 16384));
CREATE TABLE items  (item_id text PRIMARY KEY,
                     slot int UNIQUE CHECK (slot < 131072));
CREATE TABLE counts (dc_id text REFERENCES dcs, item_id text REFERENCES items,
                     units bigint NOT NULL CHECK (units BETWEEN 0 AND 4294967295), -- NFR1
                     PRIMARY KEY (dc_id, item_id));   -- also the global lock order
```

A missing row is 0. Copies index cells by slot, so a `CHECK` refuses any write that would overflow them. Sequence slots are drawn only on a lookup miss; gaps from aborted or raced draws count against the limit.

### Order Transaction

An order server takes covering DCs, nearest first, from its directory (`dcs` and the primary's `now()`, reread every 5 s), refusing orders once it is 29 s old (EC2). Then one Read Committed transaction:

```text
1. key:   INSERT INTO order_keys ON CONFLICT DO NOTHING; a conflict waits for the
          same-key attempt (perhaps past COMMIT), then returns its stored result
          (EC1) or KEY_REUSED; IN_DOUBT at the deadline.
2. plan:  one SELECT of every candidate cell; fill each item nearest first. If one
          can't fill, store the short items on the key row, commit, SHORT.
3. take:  SAVEPOINT; one pipelined round trip: per planned cell, in key order,
          UPDATE counts SET units = units - n WHERE <cell> AND units >= n,
          then the order rows. All matched: commit, 201. One missed:
          ROLLBACK TO SAVEPOINT, back to 2; at most 3 plans.
4. stop:  a third miss, or the 900 ms deadline before COMMIT: cancel, roll back,
          key included, REFUSED (NFR1). After COMMIT: IN_DOUBT, backend waiting.
```

**No overselling.** Each `UPDATE` rechecks `units >= n` on the newest committed row after any concurrent writer ends, the `CHECK` behind it (NFR1): [optimistic concurrency](../../concepts/optimistic-concurrency-control.md) on the business rule, so a concurrent sale forces a replan only when it leaves the cell short.

**True shortages, no deadlock.** `SHORT` comes only from one `SELECT`'s committed state (FR2). Cells lock in one global order; a rolled-back savepoint releases its locks.

**A sent `COMMIT` is never canceled.** Ending a standby wait early commits locally, unreplicated, so nothing cancels it and `statement_timeout` stays 0.

**Durable answers only.** A stored row (a repeated key, a reread after a dropped connection) may be unreplicated, so the server answers from it only once a quorum standby's `flush_lsn` passes `pg_current_wal_lsn()` read with it; otherwise `504 IN_DOUBT` at the deadline (EC1, NFR5). Restocks key as in step 1 and, like DC changes, follow both rules.

```mermaid
sequenceDiagram
    participant C as Checkout
    participant O as Order server
    participant P as Primary
    participant S as Standbys B and C
    C->>O: POST /v1/orders with key, location, items
    O->>O: validate, covering DCs nearest first
    O->>P: key row, select candidates
    O->>P: one batch of guarded decrements and order rows
    O->>P: COMMIT
    P->>S: WAL up to the commit
    S-->>P: flushed, by either standby
    P-->>O: committed
    O-->>C: 201 order
```

**Pros:** all or nothing across DCs without distributed commit; contention costs a replan only near zero stock. **Cons:** one machine takes every write and a cell's lock spans a cross-zone flush; a third miss refuses a fillable order.

### Feed

Copies need changes in commit order and their own age (NFR2, EC3). Logical decoding emits whole transactions in commit order, with commit LSN and timestamp.

- **Heartbeat.** Each relay updates `heartbeat` every second. A commit acknowledged before heartbeat H's commit time T wrote its record before H's, so decodes first: a copy that applied H holds every commit acknowledged before T, its watermark.
- **Durable changes only.** Decoding can emit a commit before any standby flushes it, so a relay forwards a transaction once a quorum standby's `flush_lsn`, polled every 100 ms on the timeline it decodes, passes its end LSN.
- **Positions** are (timeline, LSN), since a promotion's timeline reuses unflushed LSNs (Appendix). A relay confirms its slot at its last forwarded LSN and drops the rest on reconnecting; the slot resends survivors, and relays and copies skip positions at or below their last.
- **Two relays,** each with its own Patroni permanent slot and the same LSNs, so a node switches by resuming after its last position from the relay's 10-minute memory.
- **Snapshots.** A relay streams its copy and position to a booting node or relay; a peerless relay recreates its slot with an exported snapshot and reads the tables.
- **Bounded retention.** Past the 100 GB slot cap (Appendix), a dead relay loses its slot, not the primary's disk; Patroni recreates it; the relay reloads at or past its start.

```mermaid
sequenceDiagram
    participant P as Primary
    participant R as Relay
    participant Q as Query node
    participant S as Search
    R->>P: UPDATE heartbeat, every second
    P-->>R: decoded transactions, commit order
    R->>P: quorum standbys' flush_lsn, every 100 ms
    R->>Q: transactions at or below that LSN
    Q->>Q: apply cells and DCs, then the watermark
    S->>Q: POST /v1/availability
    Q->>Q: age check, covering DCs, sums
    Q-->>S: units and as_of
```

**Pros:** the database supplies commit order and the age proof. **Cons:** custom relay code and 100 ms more lag; peerless relays read every table.

### Query Node

A query node answers from its copy (Appendix, NFR2). One apply thread writes; request threads read.

**Concurrency.** Cell blocks are `OnceLock`s, set once and never freed. `apply` stores cells `Relaxed`, then the watermark `Release`; `query` loads it `Acquire` first, so every transaction up to it is visible, perhaps with part of a newer one, which NFR2 allows.

**The freshness rule.** A query fails `503 STALE` once the node's clock minus the watermark passes 29 s, leaving 1 s for skew (EC3), as does readiness. DC changes ride the feed, within that bound (EC2).

**Pros:** no network call per query; cells read lock-free. **Cons:** 8.6 GB a node, idle until a snapshot arrives.

### Coverage

Order servers and query nodes share it. A location is covered when the DC's radius is above 0 and their unit vectors' squared distance is within the squared chord of the radius's arc (FR1, FR4; Appendix), which grows with the arc, so the test is exact, with no pole or antimeridian case.

**Pros:** a branch-free scan. **Cons:** each lookup scans every DC.

### Example

A customer 10 miles from DC A and 30 from B orders 3 milk. Step 2 reads A 2, B 5 and plans A 2, B 1. A rival order takes A's 2 first, so A's update misses; the replan takes B 3. About a second later, queries show A 0, B 2.

## Alternatives Considered

### Order store

**Chosen:** One PostgreSQL 17 primary, with two Patroni quorum standbys in strict mode, across three zones.

- **Distributed SQL such as CockroachDB.** Pro: built-in zone survival, resolved-timestamp changefeeds, and parallel commits that commit a multi-range order in one consensus round, deleting the relays, the watchdog and the failover window. Con: a transaction queued on a hot cell waits while the holder's record is `STAGING`, through a second consensus round, so the named risk holds longer than one standby flush.
- **PostgreSQL sharded by DC.** Pro: writes scale out. Con: FR2 fills orders from several DCs, so all or nothing needs two-phase commit.

### Order Transaction

**Chosen:** Plan unlocked, take with guarded decrements in key order, replan at most twice.

- **Lock every candidate cell first.** Pro: one plan, no refusal under load. Con: an order locks each item at about 25 DCs to take from one or two, serializing a popular item across a metro.

### Query path

**Chosen:** A full in-memory copy on every query node.

- **Read replicas.** Pro: nothing to build. Con: 87,500,000 cell reads/s (Estimates).

### Feed

**Chosen:** Logical decoding through two relays, with heartbeats and a standby flush check.

- **Polling by sequence or `updated_at`.** Pro: no slots. Con: transactions commit out of sequence order, so a poll can skip a row for good, and nothing proves age (EC3).

### Coverage and fill

**Chosen:** A linear chord test, filling each item nearest first.

- **Fewest DCs per order, by greedy set cover.** Pro: fewer pickups and locked cells, in microseconds. Con: it steers orders to the largest DCs, piling lock traffic on their popular cells, for a pickup count no requirement sets.

## Failure Modes and Observability

Eight failure modes matter, each with its recovery.

- **The primary or its zone is lost.** The standby holding every acknowledged commit is promoted within about 25 s plus promotion, assumed until Task 6 drills it (NFR5). Orders end `REFUSED` or `IN_DOUBT`; nodes are `STALE` from about 28 s for about 9 s plus promotion and re-decoding (Appendix, EC3).
- **Patroni on the primary freezes.** A required watchdog reboots A 15 s after its last leader-key renewal, 5 s before the key expires, so A acknowledges nothing once a standby is promoted (NFR1, NFR5); hypervisor pauses are an unverified gap.
- **A standby or its zone is lost.** Commits wait on the other. Losing both, or the last before A rejoins by `pg_rewind` or a 190 GB reclone, blocks writes and heartbeats, so queries fail at 29 s (EC3).
- **The primary is slow.** Orders end `REFUSED` or `IN_DOUBT`; keyed retries are safe (EC1).
- **A relay is down.** Nodes switch relays; with both down, queries fail at 29 s (EC3).
- **A query node lags.** Readiness fails at 29 s.
- **A write past a copy's limits.** `CHECK`s refuse it; one slipping through stops every copy at one LSN, so failed applies alert.
- **A hot cell.** Orders queue on its row lock, 2.5 ms each (Open Question 1).

Metrics that track:

- p99 latency and errors per call; orders by outcome and plan count.
- `copy_age_seconds` per node, failed applies, relay lag, retained WAL per slot, streaming standbys, alerting below two.
- Lock waits on `counts`, NTP offset per node, `CHECK` violations.

## Open Questions

1. **Does one primary carry peak writes and a hot cell within NFR3?** Restock rate and hot-cell latencies are unknown. Current design: assumed yes, until Task 1's benchmark. If not, a hot cell splits into rows keyed `(dc_id, item_id, stripe)`.
2. **How long are orders and keys kept?** Current design: assumed 30 days and 24 hours. Shorter keys let a late retry order twice.
3. **Are node clocks within 1 s of the primary's?** Current design: assumed yes, by NTP. If not, the threshold drops by the skew.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Order Transaction | Plan, batched take, refusal, durable answers; hot-cell benchmark (FR2, NFR1, NFR3, EC1). | Task 6 |
| 2 | Relay | Decoding, heartbeat, flush check, (timeline, LSN) positions, snapshots (NFR2, EC2, EC3). | Task 6 |
| 3 | Query Node | `Copy`, freshness rule (FR1, NFR2, NFR4, EC3). | Task 2, Task 4 |
| 4 | Coverage | Chord test against haversine; nearest-first fill (FR1, FR2, FR4). | none |
| 5 | DC and restock calls | Slots, keyed restocks, directory (FR3, FR4, EC1, EC2). | Task 6 |
| 6 | Store | Patroni quorum cluster, watchdog, HAProxy, schema, failover drills (NFR1, NFR5). | **Patroni 4.1.4+, etcd** (external, three zones) |
| 7 | Order reads | `GET /v1/orders`, cleanup (FR5). | Task 6 |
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

**Minor rivals,** one line each.

- **Strict synchronous mode, one standby.** Pro: promotion needs only that standby. Con: losing it blocks commits for up to Patroni's `ttl`, refusing every order.
- **Serializable isolation.** Pro: no hand-written guard. Con: contention aborts transactions, refusing orders that could have filled.
- **Debezium into Kafka.** Pro: off-the-shelf replay. Con: two more clustered systems with their own zone failures, still needing the heartbeat and flush check.
- **Version checks.** Pro: the textbook form. Con: any concurrent sale fails the check, even with stock left, so busy cells refuse (NFR1).
- **A cache sharded by item.** Pro: smaller nodes. Con: up to 100 network lookups a query, each shard still fed.
- **A grid or geospatial index.** Pro: tests only nearby DCs. Con: pole and antimeridian rules, to save a cheap scan.

**One statement per cell,** behind step 3's batch: a cell would stay locked (50 + 2) × 0.5 + 2 = 28 ms, 35 orders/s.

**Retained WAL,** behind the 100 GB slot cap: 350 orders/s × 10 KB (assumed) = 3.5 MB/s, so the cap lasts about 8 hours of relay outage.

**Cluster settings,** behind Failure Modes:

```text
patroni   ttl 20, loop_wait 5, retry_timeout 5          # 5 + 2 × 5 = 15 ≤ 20
          watchdog: mode required, safety_margin 5      # reboot 20 − 5 = 15 s after a renewal
          use_pg_rewind; wal_log_hints on; max_slot_wal_keep_size 100GB
haproxy   one on each order server and relay host, so it fails with its host
          option httpchk GET /primary                   # 200 only on the leader
          default-server inter 1s fall 2 rise 1 on-marked-down shutdown-sessions
          server a <A>:5432 check port 8008             # likewise b, c; check Patroni's REST port
```

**Query outage per failover,** from A's last leader-key renewal: 20 s to the key's expiry + 5 s to a standby's next loop + promotion (none yet) + 10 s for C to follow B and join its quorum (two loops, assumed) + 1 s for HAProxy to mark B up + re-decoding at most 5 s of WAL, 5 s × 3.5 MB/s = 17.5 MB (speed none yet) + 1.1 s for a heartbeat and flush poll = 37.1 s plus promotion and re-decoding, against `STALE` at about 28 s: about 9 s plus those two.

**Timeline rules,** behind Positions:

```text
stream       IDENTIFY_SYSTEM gives its timeline; decoding resumes after the slot's confirmed LSN
flush poll   pg_walfile_name(pg_current_wal_lsn()) names the polled node's timeline, and errors
             on a standby; a mismatch with the stream's drops unforwarded transactions, reconnects
new timeline TIMELINE_HISTORY lists each (parent timeline, switch LSN); a relay or copy whose last
             position lies on a parent, past that parent's switch, reloads from a snapshot
```

**Failover drills,** in Task 6 once Tasks 1 and 3 run: kill A, and `kill -STOP` its Patroni, under load. Each passes when A acknowledges nothing after promotion; restocked minus ordered units equal units on hand; copy age is under 29 s again within the query outage above.

**Publication,** behind Feed: `counts`, `dcs`, `items` and `heartbeat`.

**The chord test,** behind Coverage: each DC stores its unit vector on a 3,958.8-mile sphere and `(2 sin(r / 2R))²`, the squared chord of its radius's arc.

**The copy.** Per item, 16 blocks of 1,024 cells for 16,384 DC slots:

```rust
pub struct Copy {
    dcs: ArcSwap<Vec<DcEntry>>,        // swapped whole on a DC change
    item_slots: DashMap<ItemId, u32>,  // slots from `items`
    cells: Box<[ItemCells]>,           // 131,072 item slots: blocks of 1,024 AtomicU32
    watermark_us: AtomicI64,
    applied: Mutex<Pos>,               // apply thread, and snapshots of this copy
}
impl Copy {
    fn apply(&self, txn: &DecodedTxn); // apply thread only; skips lsn <= applied.lsn
    fn on_timeline(&self, history: &[Pos]) -> Result<(), Reload>; // Pos: parent, switch LSN
    fn query(&self, at: LatLng, items: &[ItemId], now_us: i64) -> Result<Vec<u64>, Stale>;
}

pub struct Pos { timeline: u32, lsn: u64 }

struct ItemCells { blocks: [OnceLock<Box<[AtomicU32; 1024]>>; 16] }
pub struct DcEntry { dc_id: DcId, slot: u16, unit: [f64; 3], max_chord2: Option<f64> } // None: radius 0
```

## References

- [PostgreSQL 17: Logical Decoding Concepts](https://www.postgresql.org/docs/17/logicaldecoding-explanation.html), slots, failover slots, exported snapshots and resent changes.
- [PostgreSQL 17: Logical Decoding Output Plugins](https://www.postgresql.org/docs/17/logicaldecoding-output-plugin.html), commit-order decoding.
- [PostgreSQL 17: Logical Replication Message Formats](https://www.postgresql.org/docs/17/protocol-logicalrep-message-formats.html), the commit LSN and timestamp the feed uses.
- [PostgreSQL 17: Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), the Read Committed recheck the guarded decrement relies on.
- [PostgreSQL 17: Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), savepoint lock release and lock ordering.
- [PostgreSQL 17: Write Ahead Log](https://www.postgresql.org/docs/17/runtime-config-wal.html), what a synchronous commit waits for.
- [PostgreSQL 17: Replication](https://www.postgresql.org/docs/17/runtime-config-replication.html), `ANY` quorum commit and `max_slot_wal_keep_size`.
- [PostgreSQL REL_17_0: syncrep.c](https://github.com/postgres/postgres/blob/REL_17_0/src/backend/replication/syncrep.c#L257-L300), why a sent `COMMIT` is never canceled.
- [Patroni: Replication modes](https://patroni.readthedocs.io/en/latest/replication_modes.html), quorum and strict modes, and the standby-loss window.
- [Patroni: Dynamic configuration](https://patroni.readthedocs.io/en/latest/dynamic_configuration.html), `ttl`, `loop_wait`, `retry_timeout` and permanent logical slots.
- [Patroni: Release notes](https://patroni.readthedocs.io/en/latest/releases.html), quorum mode in 4.0.0 and lost-slot recreation in 4.1.4.
- [Patroni: Watchdog support](https://patroni.readthedocs.io/en/latest/watchdog.html), the fence on a frozen primary.
- [Patroni: YAML Configuration Settings](https://patroni.readthedocs.io/en/latest/yaml_configuration.html), watchdog modes, `safety_margin` and `use_pg_rewind`.
- [Patroni: REST API](https://patroni.readthedocs.io/en/latest/rest_api.html), the `/primary` health check.
- [HAProxy 2.8: Configuration Manual](https://github.com/haproxy/haproxy/blob/v2.8.0/doc/configuration.txt), `on-marked-down shutdown-sessions`.
- [PostgreSQL 17: Continuous Archiving, Timelines](https://www.postgresql.org/docs/17/continuous-archiving.html), why LSNs repeat across a promotion.
- [PostgreSQL 17: Streaming Replication Protocol](https://www.postgresql.org/docs/17/protocol-replication.html), `IDENTIFY_SYSTEM`, `TIMELINE_HISTORY` and where logical streaming resumes.
- [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), parallel commits and waiting on `STAGING` records, for the rejected rival.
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
| 4.1 GB copy at NFR4, 8.6 GB at the slot limits | NFR4: 100,000 × 10,240 × 4 B; limits: 131,072 × 16,384 × 4 B = 8,589,934,592 B, computed with python3 | inferred |
| 350,000,000 distance tests/s, cheap enough to scan | NFR4: 35,000 × 10,000; per-test cost none yet, measure in Task 4 | assumed |
| 90 GB for 30 days of orders | NFR4: 10,000,000 × 300 B (row size assumed) × 30 days (assumed) | assumed |
| 100 GB of `counts` at most | NFR4: 10,000 × 100,000 = 10^9 rows × 100 B (row plus index entry assumed) | assumed |
| One primary carries peak writes and a hot cell within NFR3 | none yet; Task 1's benchmark | assumed |
| Node clocks within 1 s of the primary's | none yet; NTP offset metric | assumed |
| A commit waiting for the standby has marked clog and still holds its locks | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/access/transam/xact.c#L1531-L1536, read 12/12/26 | observed |
| A terminate (`ProcDiePending`), a cancel (`QueryCancelPending`) or postmaster death ends the standby wait with the transaction committed locally and possibly unreplicated | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/replication/syncrep.c#L257-L300, read 12/12/26 | observed |
| `statement_timeout` ends the wait: its handler sends SIGINT, a query cancel | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/utils/init/postinit.c#L1374-L1390 (`StatementTimeoutHandler`), with syncrep.c L274 above, read 12/12/26 | inferred |
| `client_connection_check_interval` does not end the wait: its check runs only in `ProcessInterrupts`, which returns at once while interrupts are held, as they are during commit | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/tcop/postgres.c#L3271-L3275 and `#L3320-L3346`; syncrep.c asserts `InterruptHoldoffCount > 0`; read 12/12/26 | inferred |
| A row visible on the primary has its commit record flushed locally, so `pg_current_wal_lsn()` read with it is at or past that record, and a standby's `flush_lsn` past it proves the row durable | xact.c REL_17_0 L1481 (`XLogFlush`) before L1487 (`TransactionIdCommitTree`); `pg_current_wal_lsn` is the write location, at or past the flush location | inferred |
| `ANY num_sync (...)` makes a commit wait for any `num_sync` listed, streaming standbys | PostgreSQL 17 Replication settings, https://www.postgresql.org/docs/17/runtime-config-replication.html, read 12/12/26 | observed |
| `max_slot_wal_keep_size` defaults to -1, unlimited retention; past the limit a slot's WAL may be removed | same page, read 12/12/26 | observed |
| Patroni quorum mode exists from 4.0.0; 4.1.4 drops slots with `wal_status=lost` and recreates them | Patroni Release notes, https://patroni.readthedocs.io/en/latest/releases.html, read 12/12/26 | observed |
| Patroni quorum mode adds eligible standbys as synchronous and compares LSNs across quorum members before promoting, so no acknowledged commit is lost | Patroni Replication modes, read 12/12/26 | observed |
| In strict synchronous mode a crashed standby blocks commits until Patroni's next loop: worst `ttl`, average `loop_wait`/2 | Patroni Replication modes, read 12/12/26 | observed |
| `ttl` defaults to 30 (minimum 20), `loop_wait` to 10, `retry_timeout` to 10, and they must satisfy `loop_wait + 2 × retry_timeout <= ttl` | Patroni Dynamic configuration, read 12/12/26 | observed |
| 20, 5 and 5 satisfy that rule | 5 + 2 × 5 = 15 ≤ 20 | inferred |
| A lost primary's standby is promoted within about 25 s plus promotion | the leader key expires within `ttl` (20 s) of the last renewal and a standby acts at its next loop (5 s); promotion and re-attaching the other standby: none yet, Task 6's drills | assumed |
| Queries go `STALE` fleet-wide after about 28 s without heartbeats | a copy is about 1.1 s behind at the last heartbeat (1 s heartbeat + 100 ms flush poll, apply time assumed), and fails at 29 s | inferred |
| A cell stays locked 2.5 ms per order with step 3 batched, 28 ms unbatched | round trip 0.5 ms and commit with a cross-zone flush 2 ms: none yet, Task 1's benchmark; 1 / 2.5 ms = 400/s; (50 + 2) × 0.5 + 2 = 28 ms | assumed |
| 100 GB slot cap lasts about 8 hours | 350 orders/s × 10 KB of WAL (assumed) = 3.5 MB/s; 100 GB / 3.5 MB/s = 28,571 s, computed with python3 | assumed |
| CockroachDB parallel commits take one consensus round; an operation finding a `STAGING` record waits while its coordinator heartbeats; contended workloads are expected to profit less | CockroachDB Transaction Layer, https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer, read 12/12/26 | observed |
| So a hot cell in CockroachDB stays held through a second consensus round, longer than one standby flush | the row above; the docs don't say exactly which event releases a queued transaction | inferred |
| Greedy set cover favors the DCs covering the most items, concentrating lock traffic on their cells | the greedy rule picks the set covering the most uncovered elements first | inferred |
| An `INSERT ... ON CONFLICT` that finds a same-key row from an in-progress transaction waits on that transaction (`XactLockTableWait`), then rechecks | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/executor/execIndexing.c#L823-L848, read 12/12/26 | observed |
| A committing backend leaves the procarray and releases its locks only after `RecordTransactionCommit`, which holds the standby wait, returns | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/access/transam/xact.c#L2315 (`RecordTransactionCommit`), `#L2339` (`ProcArrayEndTransaction`), `#L2383` (`RESOURCE_RELEASE_LOCKS`), read 12/12/26 | observed |
| So a same-key retry waits while the first attempt sits past `COMMIT`, and at its deadline can't know whether that attempt took units: `IN_DOUBT`, never `REFUSED` | the two rows above; `REFUSED` is true only for a transaction that rolls back its own key row | inferred |
| `nextval` is not reclaimed when its transaction aborts, and `INSERT ... ON CONFLICT` computes the new tuple, `nextval` included, before detecting a conflict | PostgreSQL 17 Sequence Manipulation Functions, https://www.postgresql.org/docs/17/functions-sequence.html, read 12/12/26 | observed |
| `ExecConstraints` runs before the speculative-insertion conflict check, so a `CHECK` on a drawn slot fails even for a row that would conflict | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/executor/nodeModifyTable.c#L1004 and `#L1040-L1044`, read 12/12/26 | observed |
| So slots are drawn only on a lookup miss, and the limit counts DCs or items plus aborted or raced draws | the two rows above | inferred |
| A stopped or stalled Patroni (crash, OOM, kill, high load, a hypervisor pause) can leave PostgreSQL running as primary; by default the watchdog expires 5 s before the TTL; with `required`, a node whose watchdog can't be activated refuses to become leader | Patroni Watchdog support, https://patroni.readthedocs.io/en/latest/watchdog.html, read 12/14/26 | observed |
| Watchdog modes are `off`, `automatic` (used if available, else ignored) and `required`; `safety_margin` is the seconds between the watchdog triggering and the leader key expiring; `use_pg_rewind` needs data checksums or `wal_log_hints` | Patroni YAML Configuration Settings, https://patroni.readthedocs.io/en/latest/yaml_configuration.html, read 12/14/26 | observed |
| A frozen Patroni's A reboots 15 s after its last leader-key renewal, before the key can expire at 20 s, so no standby is promoted while A can still acknowledge | `ttl` 20 − `safety_margin` 5 = 15 < 20, from the two rows above; a standby acts only on an expired key | inferred |
| A hypervisor pause of A, or a hung kernel, may defer the watchdog | Patroni Watchdog support names a paused VM among the causes; whether its timer fires before A runs again: none yet, Task 6's `kill -STOP` drill covers only a frozen process | assumed |
| `GET /primary` returns 200 only when the node runs as primary with the leader lock | Patroni REST API, https://patroni.readthedocs.io/en/latest/rest_api.html, read 12/14/26 | observed |
| `on-marked-down shutdown-sessions` terminates every connection to a server when it is marked down; `fall` and `rise` count consecutive failed and passed checks, `inter` spaces them | https://github.com/haproxy/haproxy/blob/v2.8.0/doc/configuration.txt (`fall`, `inter`, `on-marked-down`, `rise`), read 12/14/26 | observed |
| Patroni's own HAProxy example health-checks its REST API with `on-marked-down shutdown-sessions`; each `server` line sends traffic to PostgreSQL's port and the check to Patroni's REST port (`127.0.0.1:5432 ... check port 8008`) | https://github.com/patroni/patroni/blob/bc5d3dbece141ca1521d07757520b0ce900957ef/haproxy.cfg, read 12/14/26 | observed |
| A new timeline's ID is part of its WAL segment names, so it doesn't overwrite earlier timelines' WAL | PostgreSQL 17 Continuous Archiving, 25.3.6 Timelines, https://www.postgresql.org/docs/17/continuous-archiving.html, read 12/14/26 | observed |
| So LSNs repeat across a promotion: the old primary's unflushed tail and the new timeline's first commits occupy the same LSN range | segment names are timeline ID plus an LSN-derived segment number (row above); the page doesn't say it outright | inferred |
| A timeline history file lists each parent timeline and the switchpoint LSN where it ended | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/access/transam/timeline.c#L13-L18, read 12/14/26 | observed |
| `IDENTIFY_SYSTEM` returns the current timeline; `TIMELINE_HISTORY` returns a timeline's history file; logical `START_REPLICATION` starts at the requested LSN or the slot's `confirmed_flush_lsn`, whichever is greater | PostgreSQL 17 Streaming Replication Protocol, https://www.postgresql.org/docs/17/protocol-replication.html, read 12/14/26 | observed |
| `pg_walfile_name` builds its name from the WAL insertion timeline and errors during recovery, so a flush poll that calls it learns the polled node's timeline or fails on a standby | https://github.com/postgres/postgres/blob/REL_17_0/src/backend/access/transam/xlogfuncs.c#L437-L451, read 12/14/26 | observed |
| A relay that confirms only forwarded LSNs and drops unforwarded transactions on reconnecting forwards nothing from a superseded history and skips no survivor | forwarded transactions passed a quorum standby's flush, so the promoted standby holds them at or below its switch point; every new-timeline commit lies past it; survivors past the confirmed LSN are resent (protocol row above) | inferred |
| After promotion a relay re-decodes at most about 5 s of WAL, 17.5 MB, instead of 10 minutes' 2.1 GB | Patroni advances replica slots every `loop_wait` (5 s, row above) × 3.5 MB/s of WAL (assumed); decode speed none yet, Task 6 | assumed |
| Queries are `STALE` for about 9 s plus promotion and re-decoding per failover | 20 + 5 + 10 + 1 + 1.1 = 37.1 s, minus `STALE` at about 28 s (Appendix); C's two loops to join B's quorum, promotion and decode speed none yet, Task 6 | assumed |

## Revision log

- R0: first draft.
- R1: answered R1-1 to R1-9, all accepted. Overview (quorum standbys, fleet-wide STALE in a long failover), Estimates (hot cell, copy at the limits, store size), API (`504 IN_DOUBT` for every write, `DC_LIMIT`, `ITEM_LIMIT`), Data model (`items` table, `slot` columns), Order Transaction (one pipelined batch, the after-`COMMIT` rule, durable answers), Feed (quorum flush check, bounded retention), Query Node (sketch moved to the Appendix), Alternatives (CockroachDB, greedy set cover, strict mode moved to the Appendix with Serializable and Debezium), Failure Modes (Patroni timings, standby loss, limits), Work Breakdown, Appendix, References, Evidence. Trimmed throughout to stay within 2,500 words: 2,499. changes confirmed: R1-2, R1-3, R1-4, R1-5
- R2: answered R2-1 to R2-3, all accepted. API (repeated-key rule in the opening line for all keyed writes, so restocks gain `422 KEY_REUSED`), Order Transaction (step 1 ends `IN_DOUBT` at the deadline while waiting on a same-key attempt; restocks key as in step 1), Data model (slots drawn only on a lookup miss, gaps count against the limit; SQL comments and the retention sentence, kept in Open Question 2, cut), Query Node (`OnceLock` blocks in Concurrency; Pros says cells read lock-free), Appendix (copy lead-in), Evidence (six rows). Trimmed Overview, Feed, Failure Modes and the `COMMIT` rule to stay within budget: 2,500. changes confirmed: R2-1, R2-2
- editorial: adopted; R3-1 (Unaddressed nit) deferred, no edit: its qualifier does not fit the 2,500-word body without cutting a load-bearing word in step 1 or 4. Word count 2,500.
- V1.1: answered V1-1 to V1-5, all accepted. Overview (watchdog fence, "fleet-wide during failovers", HAProxy in the diagram line), API (`Retry-After` on `503 REFUSED` and `504`), Feed (flush poll on the decoded timeline; Positions replaces Duplicates; Two relays and Snapshots say position), Alternatives (CockroachDB's pro also deletes the watchdog), Failure Modes (eight modes: primary row with the outage and Patroni timings moved to the Appendix; new frozen-Patroni row; standby row with heartbeats and the one-standby state; relay row's slot sentence cut, Feed keeps it; streaming standbys metric), Work Breakdown (Tasks 2 and 6), Appendix (cluster settings, query outage, timeline rules, failover drills, `Copy` position and `on_timeline`), References (six), Evidence (fifteen rows). To stay within 2,500, moved verbatim or near it to the Appendix: Data model's publication sentence, Coverage's chord formula, and the Version checks, sharded cache and grid index rivals; Bounded retention reworded. Word count 2,500. changes confirmed: V1-1, V1-2, V1-5
- V1.2: answered V1.1-1, accepted. Appendix (cluster settings: a `server` line with `check port 8008`), Evidence (Patroni's HAProxy example row states the PostgreSQL and REST port split). Body unchanged. Word count 2,500.
- diagram: embedded (Mermaid, from diagrams/architecture.md). Overview only: the `*Diagram:` line is replaced by a one-sentence lead-in, the file's `mermaid` block verbatim, and a three-bullet legend (colors, the two-way `:5432` arrow, the single query-node box). Word count 2,499 of 2,500.

## Objection responses

### Round 1

- **R1-1 | accepted.** The order server never cancels a sent `COMMIT`: before `COMMIT` the deadline cancels and rolls back (`REFUSED`, nothing taken, true since nothing committed); after it, the deadline answers `504 IN_DOUBT` and the backend keeps waiting (Order Transaction step 4 and "A sent `COMMIT` is never canceled"). `statement_timeout` stays 0, since its handler raises a query cancel (postinit.c REL_17_0 L1374) and a cancel in the wait commits locally (syncrep.c L274-281). Failure Modes no longer claims `REFUSED` for orders past `COMMIT`. One detail of the objection does not hold on the code: `client_connection_check_interval` is checked only in `ProcessInterrupts`, which returns at once while interrupts are held (postgres.c L3274), as they are in `SyncRepWaitForLSN`; so it is not part of the rule.
- **R1-2 | accepted.** "Durable answers only": any answer read back from a stored row (a repeated key in step 1, or a reread after a dropped connection) is given only once a quorum standby's `flush_lsn` passes `pg_current_wal_lsn()` read with the row, the relays' rule; otherwise `504 IN_DOUBT` at the deadline. Restocks and DC changes follow both rules and return `504 IN_DOUBT` (API). Changes the step 1 request flow.
- **R1-3 | accepted.** Capacities stated and enforced at the write: `dcs.slot` < 16,384 and a new `items` table with `slot` < 131,072, each from a sequence and checked in the writing transaction, so `PUT /v1/dcs` returns `422 DC_LIMIT` and a restock of a new item past the limit `422 ITEM_LIMIT`. Copies index cells by these store-assigned slots, so every copy agrees. Copy size at the limits is 8.6 GB (Estimates). New Failure Mode: a write past a copy's limits, with failed applies as a metric. Changes the data model (an entity and a column).
- **R1-4 | accepted.** Step 3 now sends its guarded `UPDATE`s, one per cell in key order, and the order rows as one pipelined batch, one round trip. Estimates derive the hold: 0.5 ms round trip + 2 ms commit (both assumed) = 2.5 ms, 400 orders/s per cell, above NFR4's 350 for the whole system; one statement per cell would hold 28 ms, 35 orders/s (Appendix). So striping stays a contingency behind Task 1's benchmark. Changes the wire shape of step 3.
- **R1-5 | accepted.** Two changes. Replication moves to Patroni's quorum mode (4.0+), `ANY 1` of the standbys in B and C with strict mode, so losing one standby no longer blocks commits; strict single-standby mode moves to the Appendix's minor rivals with its `ttl` window as the con. Patroni runs `ttl` 20, `loop_wait` 5, `retry_timeout` 5 (rule 15 ≤ 20): a lost primary is replaced within about 25 s plus promotion, assumed until Task 6's drills, and a heartbeat gap past about 28 s makes every node `STALE`; the Overview now says so. No setting guarantees a failover inside 28 s, so the design states the window instead. Changes the replication setup and the order flow's flush step.
- **R1-6 | accepted.** Feed "Bounded retention": `max_slot_wal_keep_size` = 100 GB, about 8 hours of relay outage at 350 orders/s × 10 KB of WAL (assumed, Appendix). A lost slot is dropped and recreated by Patroni 4.1.4+ (release notes), and the relay reloads from a peer's copy at or past the new slot's start, or an exported snapshot. Failure Modes names the slot loss.
- **R1-7 | accepted.** The CockroachDB bullet now carries the steel-manned pro (parallel commits in one consensus round, deleting the relays and failover window) and a sourced con: a transaction finding the holder's record `STAGING` waits while it is heartbeated, through a second consensus round, and the docs expect contended workloads to profit less from parallel commits (CockroachDB Transaction Layer, read 12/12/26), so the hot cell, the named risk, would be held longer than one standby flush. The docs don't name the exact release event, so that is inferred (Evidence).
- **R1-8 | accepted.** Restated as greedy set cover, microseconds on 50 items: its real costs are steering orders to the largest DCs, piling lock traffic on their popular cells, for a pickup count no requirement sets.
- **R1-9 | accepted.** Estimates "Store size": 10^9 rows × 100 B (assumed) = 100 GB for `counts`, beside 90 GB of orders, so one primary holds both and relays boot from a peer, not the tables.

### Round 2

- **R2-1 | accepted.** Confirmed on the code: the retry's `ON CONFLICT` waits on the first attempt's transaction (execIndexing.c REL_17_0 L847, `XactLockTableWait`), whose lock is released only after `RecordTransactionCommit`, standby wait included, returns (xact.c L2315, L2339, L2383). Step 1 now ends `IN_DOUBT` at the deadline while waiting on a same-key attempt, which may sit past its `COMMIT`; step 4's `REFUSED` applies only after step 1, when this attempt holds the key row it rolls back. Restocks key as in step 1 (Durable answers only), and a restock has no `REFUSED`, so its deadline answer is `504 IN_DOUBT`. To pay for the words, the repeated-key rule moved into the API's opening line for all keyed writes, which also gives restocks `422 KEY_REUSED` for a reused key with another body (the `restock_keys.fingerprint` column already implied it).
- **R2-2 | accepted.** Confirmed: the PostgreSQL 17 sequence docs say `INSERT ... ON CONFLICT` computes the tuple, `nextval` included, before detecting a conflict, and `nextval` is never reclaimed; nodeModifyTable.c REL_17_0 L1004 runs `ExecConstraints` before the conflict check at L1040. Data model now says slots are drawn only on a lookup miss, and that gaps from aborted or raced draws count against the limit. Headroom against NFR4 is 6,384 DC slots and 31,072 item slots; a gap needs a first write that aborts or races another first write of the same DC or item, so the limit counts calls only in that case.
- **R2-3 | accepted.** Query Node's Concurrency paragraph opens with the clause: cell blocks are `OnceLock`s, set once and never freed; the Appendix lead-in no longer repeats it. While there, the Pros line now says "cells read lock-free" instead of "no lock per query", since the Appendix's `item_slots: DashMap` takes a shard read lock on lookup.

### Round 3 (Unaddressed)

- **R3-1 | deferred.** The qualifier costs at least two words in step 4 ("key held," or "in 2-3,"), and the body is at 2,500 of 2,500. A net-zero edit inside steps 1 and 4 would have to drop "key included" (which keeps `REFUSED` from being stored and committed on the key row like `SHORT`), "cancel" (needed to stop an in-flight pipelined statement) or the 900 ms figure (stated nowhere else in the body), each load-bearing. It doesn't block the design: step 1 already ends a same-key wait `IN_DOUBT` at the deadline, the specific rule ahead of step 4's general one, and "key included" ties `REFUSED` to this attempt's own key row; R2-1's response above states the scope. To close it, an implementer or a later amendment adds "after step 1," to step 4 with two words cut elsewhere.

### Review 1

- **V1-1 | accepted.** Not rebuttable: Patroni's Watchdog page says a stopped or stalled Patroni can leave PostgreSQL running as primary, and the design's only guard was A demoting itself. The fence is now `watchdog.mode: required` with `safety_margin` 5: the watchdog fires 15 s after A's last leader-key renewal, before the key can expire at 20 s, so A is down before any standby is promoted, and a host with no watchdog refuses leadership (Failure Modes, Appendix cluster settings). Routing only finds the leader: HAProxy on each order server and relay host checks Patroni's `/primary` every second and drops a failed node's sessions (`on-marked-down shutdown-sessions`). The remaining gap, a hypervisor pause or hung kernel deferring the watchdog, is named in Failure Modes and Evidence as unverified. Task 6 drills `kill -STOP` of A's Patroni under load, passing when A acknowledges nothing after promotion and the units balance.
- **V1-2 | accepted.** Positions are (timeline, LSN). The flush poll calls `pg_walfile_name(pg_current_wal_lsn())`, which carries the polled node's timeline and errors on a standby (xlogfuncs.c REL_17_0 L437-451), and a mismatch with the stream's timeline (`IDENTIFY_SYSTEM`) drops unforwarded transactions and reconnects. A relay confirms its slot only at its last forwarded LSN and drops every unforwarded transaction on reconnecting; logical streaming resumes at the slot's `confirmed_flush_lsn`, so survivors are resent and nothing from A's dead tail is. Forwarded transactions passed a quorum standby's flush, so they lie at or below the promoted standby's switch point and every new-timeline commit lies past it: skipping at or below the last forwarded position is right again, and the bare-LSN "grow across promotion" sentence is gone. A relay or copy whose last position lies past a parent timeline's switch point (`TIMELINE_HISTORY`, timeline.c L13-18) reloads from a snapshot; with V1-1's fence that is a detector, not the main mechanism. `Copy` carries `applied: Mutex<Pos>` and `on_timeline`.
- **V1-3 | accepted.** Each relay now confirms its slot at its last forwarded LSN and keeps the 10 minutes only in memory, so after promotion it re-decodes at most Patroni's replica-slot lag, about 5 s of WAL (17.5 MB at the assumed 3.5 MB/s), not 2.1 GB. The query outage per failover, term by term (Appendix): 20 s key expiry + 5 s to a standby's loop + promotion + 10 s for C to join B's quorum (two loops, assumed) + 1 s for HAProxy + re-decoding + 1.1 s for a heartbeat and flush poll = 37.1 s plus promotion and re-decoding, against `STALE` at about 28 s: about 9 s plus those two, assumed until Task 6. Task 6's drills pass only when copy age is under 29 s again within that outage. A restarted relay loses its memory, so a node behind it resumes from the peer relay or a snapshot, as before.
- **V1-4 | accepted.** The standby row now says losing both standbys blocks heartbeats as well as writes, so queries fail at 29 s (EC3), and that after a failover the last standby is the only one until A rejoins by `pg_rewind` (`use_pg_rewind`, `wal_log_hints` on) or a 190 GB reclone (Estimates' 100 + 90 GB). Streaming standbys is a metric, alerting below two. The reclone's duration is not estimated: no copy bandwidth is cited, and nothing in the design depends on it beyond the alert.
- **V1-5 | accepted.** `503 REFUSED` and `504 IN_DOUBT` carry a `Retry-After` jittered over 1 to 10 s. The burst is spread, not capped: about 37 s of orders at NFR4's 350/s is about 13,000 retries over 9 s, roughly 1,400/s for those seconds, above a hot cell's 400/s (Estimates). Orders past that end `REFUSED` again at 900 ms with a new `Retry-After`, taking no units (NFR1), so the cost is a second refusal for some customers, not overselling.

### Review 1 check 1

- **V1.1-1 | accepted.** Confirmed on the cited source: Patroni's haproxy.cfg at bc5d3db puts `check port 8008` (8009 for its second local node) on each `server` line, so the check reaches the REST API while traffic goes to PostgreSQL's port. Without it, `option httpchk` probes port 5432, every server fails, and no writer reaches the leader. The Appendix's cluster settings sketch gains `server a <A>:5432 check port 8008`, with b and c alike; the Evidence row for Patroni's example now states the port split. No body words change.
