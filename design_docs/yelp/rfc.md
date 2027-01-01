# RFC: Yelp

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People picking a place need nearby businesses, ranked and reviewed. Nothing runs today.

## Problem Statement

Searches rank up to 20,000 matches by changing ratings, and must outlive the write database. The forcing question is how to rank from copies while every rating equals a recount.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can search around a point, optionally filtering by category or category group, by open now, and by words that must all (except filler such as "best") appear somewhere in the name, category or description, and gets the matches within 2 km (assumed), best first, in an order that doesn't depend on who asks. |
| FR2 | A person can open a business and read its details, its rating (the plain average of the reviews everyone can see), the number of those reviews, and the reviews themselves, newest first. |
| FR3 | A person can save one review of a business, 1 to 5 stars with optional text, which counts without waiting for approval, is replaced if they save again, and can be deleted. |
| FR4 | A verified owner can add their business, change its details, close it and reopen it, and a closed business keeps its page but leaves search and takes no new reviews, as an exception to FR3. |
| FR5 | Every saved review is sent to the review-checking service, which, like a moderator, can hide it from everyone but its author or show it again, and the last decision made counts, except that a decision about an older version of the text never overrides one about a newer version. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Speed at scale.** At a peak of 17,400 searches, 10,400 business pages and 35 review saves a second (assumed), over 10 million businesses and 2 billion reviews, 99% of searches return within 500 ms at the server, and so do 99% of those with 20,000 matches in range and 99% of those that EC3 widens (assumed). |
| NFR2 | **Ranking.** A 4.6 from 2,000 reviews at 500 m ranks above a 5.0 from one review at 500 m, a 3.0 from 2,000 at 100 m and, where EC3 reaches that far, a 4.7 from 2,000 at 20 km, and with all else equal a name that is exactly the words searched ranks higher (assumed). |
| NFR3 | **Freshness.** Search and business pages show everything as it stood at some moment in the last minute, except that authors see their own review at once, or are told that it may be out of date, and each rating and review count equals a recount at that moment. |
| NFR4 | **Durability.** Once the system confirms a change to a review or a business, that change survives the loss of any one machine or zone. |
| NFR5 | **Availability.** If a zone is lost at peak, every call works again within 1 minute, with search back inside NFR1, and after that, or whenever saves or updates stop, search and business pages go on with old data until updates catch up, as an exception to NFR3 (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A retried request arrives late: it never undoes a newer change, and never creates a second review or a second business. |
| EC2 | One business draws 1,000 page views a second and then has 5,000 of its reviews hidden at once: its page still opens, and its rating still meets NFR3 (assumed). |
| EC3 | Fewer than 100 matches lie within 2 km: the search takes in the nearest 100, up to 40 km away, as an exception to FR1 (assumed). |
| EC4 | An author replaces a hidden review, or deletes it and posts again: it stays hidden until the review-checking service or a moderator shows it again, as an exception to FR3. |

### Out of Scope

- Personal recommendations, searching review text (FR1), detecting fake reviews (FR5).
- Place names to coordinates, accounts, sign-in, proof of ownership: callers bring them.
- Maps, photos, ads, bookings, messaging, owners' replies, votes, saved lists, check-ins, typing suggestions, merging duplicates, legal erasure, region loss.

## Estimates

- **Ranking.** 17,400 searches/s ÷ 10,266 on six cores (synthetic probe, dense) × 6 = 10.2 cores: one 16-core server; six cover failures.
- **Size.** 10 million × 1 KB (assumed) + 5.1 GB lookups (probe) = 15 GB: every server holds the country. 2 billion reviews × 1.14 KB with indexes (assumed) = 2.3 TB: one SSD, unsharded.
- **Copies.** 10,400 pages/s × 25 rows ÷ three copies after a zone loss = 87,000/s, under an SSD's 200,000 (assumed): six database servers.
- **Primary.** 10,400 own-review lookups/s × 2 disk reads = 20,800/s, a tenth of its SSD (assumed): one suffices.

## Proposed Solution

### Overview

This RFC defines one PostgreSQL primary for changes and authors' own reviews; other reads use in-memory indexes and database copies, seconds behind. NFR5's minute assumes a 50-second failover (Open Question 2).

Data paths:

```mermaid
flowchart TB
  apps(["Apps"]):::external
  checker["Review-checking<br/>service"]:::external

  subgraph region [Region, zones A B C]
    search("Search servers ×6<br/>in every zone<br/>whole country in memory")
    pages("Page servers<br/>in every zone")
    writes("Write servers<br/>in every zone")
    locks("Lock servers ×3<br/>one per zone")
    primary[("PostgreSQL primary<br/>zone A")]:::leader
    copies[("Read copies ×5<br/>zones A, B and C")]:::store
  end

  apps -->|GET /search| search
  apps -->|"GET /businesses/{id}"| pages
  apps -->|reviews, owner changes| writes
  checker <-->|"decisions in,<br/>reviews out"| writes
  pages -->|"business,<br/>20 reviews"| copies
  pages -->|"own<br/>review"| primary
  search -.->|"poll,<br/>every 5 s"| primary
  search -.->|"start, if<br/>no primary"| copies
  writes ==>|every change| primary
  locks -.->|30 s lease| primary
  primary -->|log| copies

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers; **green:** databases; **gray:** external.
- **Thick arrow:** changes; **dashed:** background.
- **Thick outline:** primary, any zone.

Deep dives: Search Index (speed), Review Ledger (exact totals).

### API

Writes carry a `request_id` and the `base_version` last seen, 0 for none. Repeating the latest request returns its result, so the app repeats a save after a `503`; otherwise a stale version gets `409` and the current record. The app drops a change the person has replaced (EC1), else resends it, asking first unless replacing its own earlier change.

- `GET /search?lat&lng&category&open_now&q&cursor` (FR1): 20 of the best 200: name, category, rating, count, distance; `as_of`; how far it looked. `category` may be a staff-kept group.
- `GET /businesses/{id}?cursor` (FR2): details, rating, count, 20 reviews by latest save, each with author and `version`; the caller's own, marked if hidden; `own_stale` if possibly outdated or unread.
- `GET /businesses/{id}/reviews/{author}` (FR5): for staff, even hidden, with `version`.
- `PUT`, `DELETE /businesses/{id}/reviews/me` (FR3).
- `PUT /businesses/{id}` (FR4): details and `closed`; `403` unless the owner. The app picks the ID, so a retried add finds its row (EC1).
- `POST /decisions` (FR5): up to 500 of business, author, `version` judged, `hidden`, `decided_at`, a result each: `400` for an unwritten `version` or a `decided_at` over 1 s ahead.

Errors: `400`, `404`, `503` if nothing answers.

### Data model and storage

Access patterns: change a review and totals, list newest visible reviews, find changed businesses:

```text
businesses  key: id. version, request_id (owner's changes only), star_sum,
            star_count, changed_xid (last writing transaction; indexed)
reviews     key: business_id, author_id. stars, text, saved_at,
            version, request_id, deleted, hidden, judged_version, decided_at
            index: business_id, saved_at, author_id, if not deleted or hidden
outbox      key: id. business_id, author_id
```

PostgreSQL, a relational database, commits all three together once another zone has the log; only a standby holding every confirmed commit is promoted (NFR4). Three lock servers, one per zone, grant the primary's 30-second lease by majority (NFR5). Unable to renew, the primary stops; crashed, it rejoins as a standby.

### Search Index

Each server ranks from an immutable quadtree, a map split in four until leaves hold at most 500 businesses, listed by term:

```text
1. Terms: category or group; words without fillers, case, accents or plurals.
2. Pop the nearest node. Inner: push children. Leaf: intersect the terms' lists;
   check posted hours in local time.
3. Stop when the next node is past 40 km, or past 2 km with 100 matches nearer.
4. Keep all within 2 km; if under 100, the nearest 100 within 40 km (EC3).
5. Return the best 200, ties by ID, scored
   (37+star_sum)/(10+star_count) - 0.1*km, +0.2 if the name is exactly the words
```

Ten imaginary 3.7-star reviews offset thin evidence. NFR2's reference scores 4.55, rivals 3.77, 2.99 and 2.70.

**Freshness.** Every 5 s, in one snapshot, a server reads businesses whose `changed_xid` its last snapshot couldn't see (late commits) or exceeds all it has read (IDs reused after a promotion). One root swap applies them: a search sees one moment, at most 10 s old (NFR3), and each open business once, moved or reopened (FR4).

**Starting.** A server loads from the primary, else from a read copy (NFR5), then again once the primary answers: a copy can hold changes the promoted standby lacks (NFR3).

**Pros:** 7.1 ms worst probed (NFR1). **Cons:** hand-built word matching.

```mermaid
sequenceDiagram
    participant A as App
    participant S as Search server
    participant P as Page server
    participant C as Read copy
    participant DB as Primary
    alt starting, primary answers
        S->>DB: every open business
        DB-->>S: rows, one snapshot
        Note over S,DB: then poll, taking searches once under 30 s old,<br/>or at once if every server is older
    else starting, primary doesn't answer
        S->>C: every open business
        C-->>S: rows, as old as the copy
        Note over S,DB: same age rule, and once the primary answers,<br/>load every open business from it, swap, then poll
    end
    loop every 5 s
        S->>DB: businesses changed since my last snapshot
        DB-->>S: whole rows, totals included
        S->>S: find each by ID, drop it from its old leaf,<br/>add it to its new one unless closed,<br/>swap the root once
    end
    A->>S: GET /search
    S->>S: walk outward, score, keep 200
    S-->>A: 20 results and as_of
    A->>P: GET /businesses/{id}
    opt first page not cached in the last 5 s
        P->>C: business and 20 reviews, one snapshot
        C-->>P: rows
        Note over P,C: no answer in 100 ms: ask one other copy, for up to 1 s
    end
    opt signed in
        P->>DB: this author's review
        DB-->>P: review, hidden or not
        Note over P,DB: no answer in 100 ms: ask a read copy, set own_stale,<br/>and open the page even if it doesn't answer
    end
    P-->>A: page
```

### Review Ledger

Every change locks its business row and moves its totals in one transaction, so every snapshot equals a recount (NFR3):

```text
visible(r) = (stars, 1), or (0, 0) if deleted or hidden

save:   1. Lock business; read review (absent: version 0, not hidden).
        2. Same request_id: return it. Version not base_version: 409 (EC1).
        3. Closed, no undeleted review: 409 CLOSED (FR4).
        4. Write stars, text, saved_at, version+1; keep the decision (EC4).
        5. Totals += visible(new) - visible(old); outbox row; commit.
delete: 1, 2; clear stars, text; set deleted, version+1; keep the decision
        (EC4); totals; commit.
decide: 1; skip unless (judged_version, decided_at) is newer; store the
        decision; totals; outbox row if this hides a later version; commit.
```

**Last decision.** Version judged outranks `decided_at`, so old text's decisions never override newer text's (FR5). They cover newer text until it has its own: an old "show" may briefly reveal it; an old "hide" resends it, as hidden (Open Question 4).

5,000 hides at 5 ms a commit (assumed) take 25 s, so up to 500 per business commit together (EC2).

**Pros:** no repair job. **Cons:** 200 commits/s per business.

```mermaid
sequenceDiagram
    participant A as Author's app
    participant W as Write server
    participant DB as Primary
    participant Z as Standby, other zone
    participant K as Review-checking service
    A->>W: PUT review, request_id, base_version
    W->>DB: lock business, read review
    W->>DB: write review, totals, outbox row
    W->>DB: commit
    DB->>Z: log
    Z-->>DB: flushed
    DB-->>W: committed
    W-->>A: 200, version
    W->>DB: take outbox rows, read each review as it stands, skip deleted ones
    W->>K: text, version, hidden or not
    K-->>W: received
    W->>DB: delete the rows taken
    K->>W: POST /decisions, each naming the version judged
    W->>DB: lock business, store newer decisions, move totals,<br/>outbox row if an old hide covers newer text, commit
    W-->>K: a result for each
```

### Pages and the outbox

Page servers read a business and its reviews in one snapshot (NFR3), from a copy under 30 s behind unless none is, and cache first pages for 5 s (EC2). A read unanswered in 100 ms, queueing included, goes once to another copy, for up to 1 s: rescanning 5,000 just-hidden entries from disk takes 0.5 s (assumed). Own reviews from copies carry `own_stale`, found or not (NFR3). Copies are skipped for failed one-row probes, not slow pages, unless all fail (NFR5).

A sender reads an outbox row's review, text and version together, sends until accepted (FR5), then deletes only that row, so a hide landing mid-send keeps its own.

## Alternatives Considered

### Search Index

**Chosen:** The whole country in each server's memory.

- **A spatial index on the read copies.** Pro: no new servers. Con: fetching every match's row, 0.2 µs each, takes 70 cores at peak, before scoring.
- **Lucene, Elasticsearch's library, replicas copying finished segments.** Pro: mature word matching. Con: its single index writer needs its own failover.

### Review Ledger

**Chosen:** Totals moved in the review's own transaction.

- **An event log, its consumer writing review and totals together.** Pro: saves never wait on a lock. Con: it confirms saves before checking versions, then drops stale ones (NFR4), or authors wait anyway.

### Store

**Chosen:** PostgreSQL, one primary, copies in three zones.

- **CockroachDB, SQL replicated by majority vote.** Pro: fails over in seconds. Con: once the cluster stops, stale reads cover single rows, not page lists (NFR5).

## Failure Modes and Observability

Three modes matter:

- **A zone is lost.** Balancers drop its servers in 15 s (assumed); writes may await a promotion.
- **The primary or lock majority is slow or down.** Copies age; just-hidden reviews stay public (NFR5).
- **A search server stalls or starts.** Over 30 s old, it gets no searches, unless all are.

Metrics that track:

- p99 latency, dense and widened apart; errors.
- Copy age, alerting at 30 s; copy timeouts; oldest outbox row; recount mismatches.

## Open Questions

1. **Does real data rank as fast?** Current design: assumed. At 1 µs a match, 348 cores.
2. **Does failover finish in 50 s?** Current design: assumed. If not, the lease shrinks.
3. **Are deciders' clocks within a second?** Current design: assumed. If not, close decisions misorder (FR5).
4. **Will the review-checking service answer every review sent as hidden?** Current design: assumed. If not, clean replacements stay hidden (FR3, EC4).

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Search Index | Quadtree, score (FR1, NFR1, NFR2, EC3). | none |
| 2 | Store | Schema, failover drill losing a lock leader, load test (NFR4, NFR5). | none |
| 3 | Review Ledger | Saves, decisions, outbox (FR3, FR5, EC1, EC2, EC4). | Task 2, **review-checking service** (external, API) |
| 4 | Index feed | Polling, both starts, closing, promotion test (FR4, NFR3, NFR5). | Tasks 1, 2 |
| 5 | Pages, owners | Cache, read limits, owner changes (FR2, FR4, EC2). | Task 3 |

## Appendix

**Index probe.** 20 metros of 450,000 businesses and 1 million rural ones, 27 terms each, one thread, Core i7-8700B:

| Search | Matches | Checked | Mean ms | Max ms |
| --- | --- | --- | --- | --- |
| Location only, dense | 21,301 | 27,750 | 0.41 | 2.1 |
| Open now at 04:00, widens | 87 | 450,639 | 3.19 | 7.1 |

**Index types.**

```rust
struct Index { root: Arc<Node>, as_of: Snapshot }
enum Node { Inner([Arc<Node>; 4]), Leaf(Leaf) }
struct Leaf {  // over 500 only at one spot
    lat: Vec<f32>, lng: Vec<f32>, hours: Vec<Hours>,
    score_base: Vec<f32>,
    name_hash: Vec<u64>,
    row: Vec<Arc<Business>>,
    by_term: HashMap<Term, Vec<u16>>,
}
struct Feed {
    filed_at: HashMap<Uuid, (f32, f32)>,
    last: Snapshot, high: Xid8,
}
```

**Feed query** since snapshot `$last`; `$high`, the highest `changed_xid` read:

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT pg_current_snapshot();
SELECT * FROM businesses WHERE changed_xid > $high
  OR (changed_xid >= pg_snapshot_xmin($last)
      AND NOT pg_visible_in_snapshot(changed_xid, $last));
```

**Column types.** `UUID`: IDs, `owner_id`. `BIGINT`: `star_sum`. `XID8`: `changed_xid`. `TIMESTAMPTZ`: times. `TEXT`: `name, category, description, address, time_zone`. `FLOAT8`: `lat, lng`. `JSONB`: `hours`. `BOOL`: `closed`.

**Minor rivals.**

- Latest decision wins: deciders send no version, but a slow "show" unhides newer text (FR5).
- Search shards by area: smaller machines, but mealtimes load one city's.
- Latest client timestamp wins: no `409`, but a slow phone clock drops newer edits (EC1).
- An old "hide" sends nothing: fewer sends, but passed newer text stays hidden (FR3).
- Unmarked own reviews from copies: simpler, but a save vanishes unexplained (NFR3).
- Search starts only from the primary: one source, but no restarts without it (NFR5).

**Oldest data.** Search: 5 s polling + 5 s applying (assumed). Pages: 30 s behind + 5 s cached. Copy starts: its last commit.

## References

- [PostgreSQL: System Information Functions](https://www.postgresql.org/docs/current/functions-info.html), the snapshot functions the feed query uses.
- [PostgreSQL: Log-Shipping Standby Servers](https://www.postgresql.org/docs/current/warm-standby.html), commits that wait for a standby.
- [PostgreSQL: Hot Standby](https://www.postgresql.org/docs/current/hot-standby.html), reading from a copy.
- [Patroni: Replication modes](https://patroni.github.io/latest/replication_modes.html), promoting only a standby that holds every confirmed commit.
- [PostgreSQL: Using EXPLAIN](https://www.postgresql.org/docs/current/using-explain.html), the time to read a row, behind the spatial index rival.
- [etcd: Frequently Asked Questions](https://etcd.io/docs/v3.5/faq/), a majority of three outliving the loss of one.
- [Nrtsearch](https://engineeringblog.yelp.com/2021/09/nrtsearch-yelps-fast-scalable-and-cost-effective-search-engine.html), Lucene replicas that copy one writer's segments.
- [Moving Yelp's Core Business Search to Elasticsearch](https://engineeringblog.yelp.com/2017/06/moving-yelps-core-business-search-to-elasticsearch.html), sharding by area, and scoring as the bottleneck.
- [Amazon EC2: Storage optimized instances](https://docs.aws.amazon.com/ec2/latest/instancetypes/so.html), SSD read rates.
- [Follower reads](../../concepts/follower-reads.md) and [Deadlock handling](../../concepts/deadlock-handling.md), the concept notes behind the CockroachDB rival and the lock order.
- *System Design Interview*, vol. 2, the proximity service chapter, quadtrees for nearby search.

