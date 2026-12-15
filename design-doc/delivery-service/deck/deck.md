---
title: Delivery Service
source: design-doc/delivery-service/rfc.md
slides: 13
author: "@LambdaNotFound"
date: 12/14/26
---

# Delivery Service

One fenced PostgreSQL primary takes every order; query nodes answer from copies that know their age

---

## The order store can't serve the reads, so whatever does must prove its age

- **FR2:** all or nothing across DCs
- **NFR1:** never oversell; refuse what can't be confirmed
- **NFR5:** a success survives one zone's loss
- **NFR2:** 100 ms at p99, missing nothing older than 30 s
- **EC3:** past 30 s old, queries fail

Notes: Problem Statement, and the rows FR2, NFR1, NFR5, NFR2 and EC3, shortened. The forcing question: how to keep authoritative counts that orders change atomically, beside query copies that know how far behind they are. Queries outnumber orders 100 to 1 (NFR4: about 35,000 queries a second against about 350 orders a second at peak). NFR1's refusal is a third outcome beside FR2's two, with an error distinct from a shortage.

---

## Writes fit one primary; reads need local copies

| Estimate | At peak | So |
| --- | --- | --- |
| Count writes | 1,750 cell updates/s (5 items, assumed) | one primary owns every cell |
| Query reads | 87,500,000 cell reads/s (25 DCs, assumed) | queries read local copies |
| Copy size | 4.1 GB; 8.6 GB at the slot limits | every query node holds it all |
| Store size | 100 GB of counts, 90 GB of orders | one primary holds both |
| Hot cell | 2.5 ms a lock (assumed): 400 orders/s | striping waits for Task 1 |

Notes: Estimates. Writes: 350 orders/s × 5 items (assumed), 17,500/s at 50 items, plus restocks. Reads: 35,000 queries/s × 100 items × 25 covering DCs (assumed). Copy: 100,000 items × 10,240 DC slots × 4 bytes. Hot cell: a round trip plus the commit, 0.5 + 2 ms (assumed), so 400 orders/s, above NFR4's 350 for all cells; one statement per cell would hold it 28 ms, 35 orders/s (Appendix). Coverage is a scan: 350,000,000 distance tests/s, a few multiply-adds each.

---

## Orders write one primary; relays feed the copies

```mermaid
flowchart LR
  O[Order servers ×N] -->|SQL| H[HAProxy ×N]
  H <-->|:5432| P
  H -->|pgoutput| R[Relays ×2]
  H -.->|GET /primary| T[Patroni + etcd]
  subgraph Z[Three zones]
    P[(Primary, zone A)] -->|quorum WAL| SB[(Standbys B, C)]
    T
  end
  R -->|commit order| Q[Query nodes ×N]
  S([Search, checkout]) -->|POST /v1/availability| Q
```

Dashed: HAProxy asks Patroni which node leads

Notes: Overview, and its architecture block, redrawn to the deck's rules; the callers of the order servers (checkout, DCs and fulfillment, over HTTPS) are left off to keep it readable. HAProxy runs on every order server and relay host and checks Patroni's GET /primary on port 8008, so writers and relays reach only the leader; Patroni and etcd run in each zone. A commit waits for either of the two standbys in other zones (NFR5). Relays read logical decoding (pgoutput) and forward commits in order; query nodes in every zone hold an in-memory copy and answer POST /v1/availability (FR1).

---

## An order takes every cell in one transaction

```mermaid
sequenceDiagram
  participant C as Checkout
  participant O as Order server
  participant P as Primary
  participant S as Standbys B and C
  C->>O: POST /v1/orders with key, location, items
  O->>P: key row, one SELECT of candidate cells
  O->>P: guarded decrements in key order, one batch
  alt a cell missed
    O->>P: ROLLBACK TO SAVEPOINT, replan, at most 3 plans
  end
  O->>P: COMMIT
  P->>S: WAL up to the commit
  S-->>P: flushed, by either standby
  O-->>C: 201 order
```

Notes: Order Transaction, steps 1 to 4, and its sequence diagram with the replan added. One Read Committed transaction. Step 2 plans nearest first from one SELECT; step 3 is one pipelined round trip of guarded decrements in key order, then the order rows. A miss rolls back to the savepoint and replans, at most 3 plans. A third miss, or the 900 ms deadline before COMMIT, rolls back, key included, and answers 503 REFUSED (NFR1). A true shortage stores the short items on the key row, commits, and answers 409 SHORT.

---

## Orders answer only from committed, flushed rows

- **Guard:** `units >= n`, rechecked on the newest committed row (NFR1)
- **No deadlock:** cells lock in one global order
- **`COMMIT`:** never canceled; ending its standby wait commits unreplicated
- **Durable answers:** a stored row counts once a quorum standby flushed it (NFR5)

Notes: Order Transaction: No overselling, True shortages, A sent COMMIT is never canceled, Durable answers only. The guard is optimistic concurrency on the business rule, so a concurrent sale forces a replan only when it leaves the cell short, with the CHECK behind it. SHORT comes only from one SELECT's committed state (FR2), and a rolled-back savepoint releases its locks. statement_timeout stays 0. A repeated key, or a reread after a dropped connection, answers only once a quorum standby's flush_lsn passes pg_current_wal_lsn() read with it; otherwise 504 IN_DOUBT at the deadline (EC1, NFR5).

---

## A copy's age is the last heartbeat it applied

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
  alt watermark older than 29 s
    Q-->>S: 503 STALE
  else fresh
    Q-->>S: units and as_of
  end
```

Notes: Feed, and its sequence diagram with the stale branch added. A commit acknowledged before heartbeat H's commit time T wrote its record before H's, so it decodes first: a copy that applied H holds every commit acknowledged before T, its watermark. Query Node: apply stores cells Relaxed, then the watermark Release; query loads it Acquire first. The 29 s threshold leaves 1 s for clock skew (EC3, Open Question 3). DC changes ride the same feed (EC2).

---

## A relay forwards only what survives a promotion

- **Flush check:** forward once a quorum standby's `flush_lsn` passes it
- **Positions:** (timeline, LSN), since a new timeline reuses unflushed LSNs
- **Resume:** confirm the slot at the last forwarded LSN; survivors resend
- **Two relays:** a node switches after its last position

Notes: Feed: Durable changes only, Positions, Two relays; Appendix: Timeline rules. Review 1 found that a bare LSN let a copy apply a transaction that never survived, or skip one that did. The flush poll runs every 100 ms on the timeline the relay decodes; a mismatch drops unforwarded transactions and reconnects. A relay or copy whose last position lies on a parent timeline past its switch LSN reloads from a snapshot. A node switches relays from the relay's 10-minute memory. Past the 100 GB slot cap, a dead relay loses its slot, not the primary's disk.

---

## Each failover fails queries for about 9 s, plus two unknowns

```mermaid
timeline
  + 20 s : leader key expires
  + 5 s : a standby's next loop
  + promotion : not yet measured
  + 10 s : C follows B, joins its quorum
  + 1 s : HAProxy marks B up
  + re-decoding : at most 5 s of WAL
  + 1.1 s : heartbeat and flush poll
```

37.1 s plus promotion and re-decoding, against `STALE` at about 28 s (EC3)

Notes: Appendix: Query outage per failover, measured from A's last leader-key renewal; and Failure Modes. Promotion time and decoding speed have no measurement yet, and C joining B's quorum in two loops is assumed. Re-decoding is at most 5 s of WAL, 17.5 MB at 3.5 MB/s, because a relay confirms its slot at its last forwarded LSN. Task 6's drills pass when copy age is under 29 s again within this outage.

---

## Rivals lose on hot cells, 2PC, reads or age proof

| Rival | Why it loses |
| --- | --- |
| CockroachDB | a hot cell waits through a second consensus round |
| PostgreSQL sharded by DC | FR2's multi-DC orders need two-phase commit |
| Lock every candidate cell | locks an item at about 25 DCs, serializing a metro |
| Read replicas | 87,500,000 cell reads/s |
| Polling `updated_at` | skips rows for good; proves no age (EC3) |
| Greedy set cover | piles lock traffic on the largest DCs |

Notes: Alternatives Considered, one row per rival in the body. Their pros: CockroachDB deletes the relays, the watchdog and the failover window; sharding scales writes out; locking first plans once and never refuses under load; replicas and polling need nothing built or no slots; set cover means fewer pickups. CockroachDB's parallel commits commit a multi-range order in one consensus round, but a transaction queued on a hot cell waits while the holder's record is STAGING, longer than one standby flush. The chosen options: one PostgreSQL 17 primary with two Patroni quorum standbys in strict mode; plan unlocked, take with guarded decrements, replan at most twice; a full in-memory copy per node; logical decoding through two relays; a linear chord test, nearest first. The Appendix lists six minor rivals.

---

## Failures refuse or go stale; none miscounts

| Failure | Orders | Queries |
| --- | --- | --- |
| Primary or its zone | `REFUSED` or `IN_DOUBT` until promotion | `STALE` about 9 s, plus promotion and re-decoding |
| Patroni on A freezes | as above: the watchdog reboots A at 15 s (VM pauses unverified) | as above |
| A standby or its zone | commits wait on the other | unaffected |
| Both standbys | blocked | fail at 29 s |
| Both relays | unaffected | fail at 29 s |
| A hot cell | queue on its lock, 2.5 ms each | unaffected |

Notes: Failure Modes and Observability, six of its eight rows, by what each takes down. Recovery: the standby holding every acknowledged commit is promoted; A rejoins by pg_rewind or a 190 GB reclone; nodes switch relays; a hot cell stripes if Task 1 needs it. Promotion within about 25 s plus promotion is assumed until Task 6 drills it (NFR5). The watchdog fires 5 s before the leader key expires, so A acknowledges nothing once a standby is promoted (NFR1, NFR5). After a failover the cluster has one standby left; losing it before A rejoins blocks writes and heartbeats. Metrics alert below two streaming standbys. Not shown: a lagging query node fails readiness at 29 s; a write past a copy's limits is refused by a CHECK.

---

## Five risks stand, each with a trigger

| Risk | Current design | Trigger |
| --- | --- | --- |
| Hot cell (Q1) | one primary carries peak (assumed) | Task 1's benchmark misses NFR3 |
| Clock skew (Q3) | within 1 s, by NTP (assumed) | NTP offset passes 1 s |
| Failover outage | about 9 s plus promotion, re-decoding | Task 6's drills run longer |
| Watchdog | `required`; VM pauses unverified | pauses past `ttl`, or no device |
| Key life (Q2) | 24 hours (assumed); a `504` needs a retry | a caller drops a `504` |

Notes: Q1 to Q3 are the RFC's Open Questions 1 to 3, here with the residual risks from review.md (round 3, and Review 1's checks). Hot cell: if one primary can't carry it, a hot cell splits into rows keyed (dc_id, item_id, stripe). Clock skew: if not within 1 s, the threshold drops by the skew. Watchdog: with required, a host whose watchdog device can't activate never leads. Key life: orders are kept 30 days (assumed), and shorter keys let a late retry order twice; 504 IN_DOUBT may have taken units and resolves only by a same-key retry.

---

## Approve one primary; build its store first

- **Decide:** one PostgreSQL 17 primary, two quorum standbys, copies fed by logical decoding
- **First:** Task 6, the store: Patroni cluster, watchdog, HAProxy, failover drills
- **Then:** Task 1 (orders, hot-cell benchmark), Task 2 (relay)
- **Meanwhile:** Task 4, coverage, needs nothing

Notes: Work Breakdown. Task 6 depends on Patroni 4.1.4+ and etcd across three zones, and Tasks 1, 2, 5 and 7 depend on it. Task 3 needs Tasks 2 and 4; Task 8 needs Tasks 1 and 3. The decision asked of the room: the single primary, assumed to carry peak writes until Task 1's benchmark (Open Question 1).

---

## Backup: every write's doubt has its own answer

| Call | Takes | Answers |
| --- | --- | --- |
| `POST /v1/availability` | location, 1 to 100 `item_ids` | `200` with `as_of`; `503 STALE` |
| `POST /v1/orders` | `key`, location, 1 to 50 items | `201`; `409 SHORT`; `503 REFUSED` |
| `GET /v1/orders/{order_id}` | | location and lines; `404` |
| `PUT /v1/dcs/{dc_id}` | location, `radius_miles` 0 to 50 | `201` or `200`; `409 COORDINATES_FIXED` |
| `POST /v1/dcs/{dc_id}/restocks` | `key`, `item_id`, `units` | `200`; `404`; `422 COUNT_LIMIT` |

Notes: API. Keyed writes are idempotent (EC1): the same key and body return the first result, another body 422 KEY_REUSED. Writes may answer 504 IN_DOUBT, outcome unknown. 503 REFUSED and 504 carry a Retry-After jittered over 1 to 10 s.

---

## Backup: the oversell guard is also a CHECK

```sql
CREATE TABLE dcs (dc_id text PRIMARY KEY, lat float8, lng float8,
  radius_miles float8 CHECK (radius_miles BETWEEN 0 AND 50),
  slot int UNIQUE CHECK (slot < 16384));
CREATE TABLE items (item_id text PRIMARY KEY,
  slot int UNIQUE CHECK (slot < 131072));
CREATE TABLE counts (dc_id text REFERENCES dcs, item_id text REFERENCES items,
  units bigint NOT NULL CHECK (units BETWEEN 0 AND 4294967295), -- NFR1
  PRIMARY KEY (dc_id, item_id));   -- also the global lock order
```

Notes: Data model and storage. A missing row is 0. Copies index cells by slot, so a CHECK refuses any write that would overflow them.

---

## Backup: the cluster settings fence a frozen primary

```text
patroni  ttl 20, loop_wait 5, retry_timeout 5     # 5 + 2 × 5 = 15 ≤ 20
         watchdog: mode required, safety_margin 5
           # reboot 20 − 5 = 15 s after a renewal
         use_pg_rewind; wal_log_hints on; max_slot_wal_keep_size 100GB
haproxy  one on each order server and relay host, so it fails with its host
         option httpchk GET /primary              # 200 only on the leader
         default-server inter 1s fall 2 rise 1 on-marked-down shutdown-sessions
         server a <A>:5432 check port 8008
           # likewise b, c; check Patroni's REST port
```

Notes: Appendix: Cluster settings. The watchdog fires 15 s after a renewal, before the leader key can expire at 20 s; shutdown-sessions cuts pooled sessions to a node marked down.

---

## Backup: lock-free cells behind one watermark

```rust
pub struct Copy {
    dcs: ArcSwap<Vec<DcEntry>>,        // swapped whole on a DC change
    item_slots: DashMap<ItemId, u32>,  // slots from `items`
    cells: Box<[ItemCells]>,           // 131,072 item slots
    watermark_us: AtomicI64,
    applied: Mutex<Pos>,
}
impl Copy {
    fn apply(&self, txn: &DecodedTxn); // skips lsn <= applied.lsn
    fn on_timeline(&self, history: &[Pos]) -> Result<(), Reload>;
    fn query(&self, at: LatLng, items: &[ItemId], now_us: i64)
        -> Result<Vec<u64>, Stale>;
}
pub struct Pos { timeline: u32, lsn: u64 }
```

Notes: Appendix: The copy, with its comments trimmed. Per item, 16 blocks of 1,024 AtomicU32 cells for 16,384 DC slots. The apply thread alone calls apply; applied also serves snapshots of this copy. on_timeline takes each (parent, switch LSN) and answers Reload when the copy lies past a switch.
