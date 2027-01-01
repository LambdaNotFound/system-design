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

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| 21,000 matches ranked in 0.4 ms; 10,266 searches/s on six cores; 7.1 ms worst widened search; 0.5 ms leaf rebuild; 4.6 GB resident; one-thread build in 17 s; a dense search of a category group, 4,275 matches, in 0.27 ms; an unknown word, which widens to 40 km and matches nothing, 0.94 ms mean and 2.8 ms worst | A 100-line Rust probe, rustc -O, run 12/29/26 on a Core i7-8700B (6 cores, 12 threads), 10 million synthetic businesses; the table is in the Appendix. It leaves out request parsing, live updates and the result rows; the code is not in the repository. This run has the corrected leaf, with the name hash. It is the lower of two runs, 10,266 and 10,360. The first draft's leaf gave 10,600 to 13,000 over four runs, so the machine's own noise is about a fifth | observed (synthetic data) |
| 0.5 GB to find a business by ID | the probe's map of 10 million IDs to positions: 14,680,064 slots × 33 bytes = 484 MB | observed |
| Rebuilding both leaves of every changed business fits the 5 s allowed | 49 changes/s × 5 s × 2 leaves × 0.5 ms = 0.25 s, from the probe's leaf rebuild | inferred |
| 17,400 dense searches/s need 10.2 cores | 17,400 ÷ (10,266 ÷ 6), from NFR1 and the probe | inferred |
| At 1 µs a match the peak needs 348 cores, 22 servers of 16 cores | 17,400 × 20,000 × 1 µs = 348; ÷ 16 = 21.75; the 1 µs is `design_docs/yelp/scoping-interview.md:72` | assumed |
| 49 changes a second at peak, which add little to the primary's reads | NFR1's 35 saves; 10 decisions and 4 owner edits from `design_docs/yelp/scoping-record.md:91` and `:97` | assumed |
| 260,000 rows/s, 87,000 a copy after a zone loss | 10,400 × 25 (business, 20 reviews, about 4 index leaves, assumed); ÷ 3. If the primary hangs, own reviews add 10,400 × 2 ÷ 3 = 7,000 a copy | assumed |
| 2.3 TB a database server | 2 billion × 1 KB = 2 TB. The two review indexes hold 2 billion entries each, of about 44 bytes (two 16-byte IDs) and 52 bytes (those and a time), 12 of them overhead: 2 billion × 2 × 50 ÷ 0.7 full = 0.29 TB. Page fill and overhead are from memory; Task 2 measures both | assumed |
| 20,800 disk reads/s for authors' own reviews | NFR1's 10,400 pages/s, all signed in, × 2: one index leaf and one row. The index levels above the leaves come to about 1 GB (2 billion entries at 130 a page, then 130 pages a page), so they stay in memory | assumed |
| One primary's processors take 10,400 key lookups/s | none yet; Task 2's load test measures it, on a server just promoted too | assumed |
| 100 ms is long enough to wait for the primary | a choice, half of the 200 ms a business page is proposed to take, `design_docs/yelp/scoping-record.md:45`. A hung primary then holds at most 10,400 × 0.1 = 1,040 page requests at once, and 10,400 × 1.1 = 11,440 if every copy asked second hangs too | inferred |
| A read asked a second time gets 1 s, enough for EC2's page once it has gone quiet | 5,000 hidden entries, each a row read from disk at worst, × 100 µs a read (assumed) = 0.5 s, plus about 50 index pages; the limit is twice that. It starts on a cold copy, so it doesn't count on pages the first read warmed. Task 5 measures it | assumed |
| Judging a copy by one-row probes, not by page reads, still catches a hung one | EC2's slow page is slow on a healthy copy, so page timeouts prove nothing about the copy. A copy whose disk hangs but answers a probe from memory stops applying the log, and leaves by the 30 s age rule; until then each read it misses costs 100 ms | inferred |
| An own review that no copy returns either doesn't fail the page | the public part has answered by then, and NFR3 as amended asks only that the author is told | inferred |
| One local SSD holds 3.75 TB and gives about 200,000 page reads/s | i4i.4xlarge has one 3,750 GB disk and does 400,000 random 4 KB reads/s, https://docs.aws.amazon.com/ec2/latest/instancetypes/so.html, read 12/29/26; the rate halved for PostgreSQL's 8 KB pages (assumed) | inferred |
| 1 KB a business and a review | `design_docs/yelp/scoping-record.md:87` and `:93` | assumed |
| `pg_visible_in_snapshot` tells whether a transaction had completed when a snapshot was taken, for top-level transactions; every ID below `xmin` had | https://www.postgresql.org/docs/current/functions-info.html, read 12/29/26 | observed |
| A promoted standby can hand out again the ID of a transaction that aborted, or never confirmed, on the old primary | an abort record isn't flushed, `xact.c:1827-1829`, and replay moves the next ID only past those in the log it has, `xact.c:6118-6121`, https://github.com/postgres/postgres/blob/2ea5dd3ba0d7e7c01a352c0debd18e2d45341a55/src/backend/access/transam/xact.c, read 12/29/26 | inferred |
| Every reused ID is above the highest `changed_xid` a search server has read | a row is readable only once its commit is confirmed, so the promoted standby has that commit, and replaying it moved the next ID past it (the rows above and below) | inferred |
| The feed query misses no committed change, across promotions too | follows from the rows above, since each writer stores its own top-level transaction ID in the row and the row lock orders writers. A Python model of commits, aborts, promotions and polls, 20,000 random runs of 400 steps: this query missed a change in none, the first draft's (previous snapshot only) in 12,337, and in none without promotions. Not run on PostgreSQL, none here: Task 4 tests it | inferred |
| Ranking decisions by version judged, then `decided_at`, meets FR5 in any arrival order | FR5 as amended 12/29/26; all 120 orders of five decisions on two versions end the same, on the newer version's latest | inferred |
| A decision on an older version covers newer text only until that text has its own; the newer text may have been passed with no answer | the user's choice U4, `design_docs/yelp/decisions.md` D2, and FR5 as amended | observed (a decision, not a measurement) |
| An old "hide" that covers newer text always leads to a decision on that text, if the service answers every review sent as hidden | A Python walk of every order of three saves, three old decisions, deletes and reposts included, sends that a decision may interrupt, and answers, run 12/29/26. With no second send, 21 end states leave newer text hidden with nothing pending, the shortest being: v1 and v2 sent and passed, then a late "hide" of v1. With outbox rows keyed by business, author and version, 25 do, since the hide's row is taken for the one being sent and deleted with it. With a new row for each send, none in 194,212 states. The code is not in the repository | inferred |
| The second sends add little load | at most one row a "hide": 10 decisions/s at peak, `design_docs/yelp/scoping-record.md:91`, against NFR1's 35 saves/s; EC2's burst adds at most 5,000 rows | assumed |
| A commit waiting for a standby is still invisible and holds its locks | `xact.c:1543-1547`, https://github.com/postgres/postgres/blob/2ea5dd3ba0d7e7c01a352c0debd18e2d45341a55/src/backend/access/transam/xact.c, read 12/29/26 | observed |
| A primary that restarts marks its waiting commits as committed, though no standby has them. So a crashed primary must rejoin only as a standby, or a search server could keep a change that a later failover drops | https://www.postgresql.org/docs/current/warm-standby.html, read 12/29/26 | observed (the rule is inferred) |
| Copies ignore the hints that let the primary skip dead index entries, so they rescan hidden reviews until vacuum | `genam.c:107-119`, https://github.com/postgres/postgres/blob/2ea5dd3ba0d7e7c01a352c0debd18e2d45341a55/src/backend/access/index/genam.c, read 12/29/26 | observed |
| A commit can wait for any one of several standbys | https://www.postgresql.org/docs/current/warm-standby.html, read 12/29/26 | observed |
| Only a standby that holds every confirmed commit is promoted automatically | https://patroni.github.io/latest/replication_modes.html, read 12/29/26, quorum mode; per-transaction settings can weaken it | observed |
| A 30 s lease is usual, 20 s the least | Patroni's `ttl`, https://patroni.github.io/latest/dynamic_configuration.html, read 12/29/26 | observed |
| 15 s to elect and promote a standby; 5 ms a commit across zones; 15 s for balancers to drop a zone | none yet; Task 2's drill measures them | assumed |
| Three lock servers, one per zone, keep granting the lease after losing any one zone, and grant nothing once two are gone, so the primary then stops and pages and search go on with old data | a cluster of 3 needs 2 to agree and tolerates 1 failure, https://etcd.io/docs/v3.5/faq/, read 12/29/26. When that store is unreachable Patroni demotes the primary, https://patroni.github.io/latest/faq.html, read 12/29/26 | observed (the zone placement is inferred) |
| Losing the lock servers' leader with the primary's zone restarts the lease's countdown, so failover is 48 s, not 45 s; the RFC says 50 s, inside NFR5's minute | a new leader sets every lease back to its full time plus one election timeout, `lessor.go:473-485`, https://github.com/etcd-io/etcd/blob/v3.5.17/server/lease/lessor.go, called from `server.go:2296`, https://github.com/etcd-io/etcd/blob/v3.5.17/server/etcdserver/server.go; the timeout is 1 s by default, https://etcd.io/docs/v3.5/tuning/; writes stop while they elect, https://etcd.io/docs/v3.5/op-guide/failures/; all read 12/29/26. Up to 2 s to elect (assumed) + 30 + 1 + 15 s to promote (assumed) = 48. Task 2's drill loses both together | assumed (the restart is observed) |
| Asking a second copy can't overload the copies | at worst every read is sent twice. After a zone loss with the primary hung too, (87,000 + 7,000 own-review reads) × 2 = 188,000 a copy, under the 200,000 above. With one of the three copies hung and skipped, the other two take (260,000 + 20,800) ÷ 2 = 140,400 each. A lost zone, a skipped copy and every read sent twice together would exceed it, at 280,800 | assumed |
| A starting search server needs no saved index | four of the six servers remain after a zone loss, and one 16-core server carries the peak, so nothing in NFR5 waits for a start. A start reads 10 million × 1 KB = 10 GB and builds in 17 s on one thread (probe). It needs no set read rate: it polls until it is under 30 s old before it takes searches | inferred |
| Search can start while the primary is down, from a copy | the user's choice U6, `design_docs/yelp/decisions.md` D4 | observed (a decision, not a measurement) |
| A copy's snapshot can't seed the feed: it doesn't list the transactions still running, so their later commits would look already seen | in recovery the running IDs go into `subxip` and `xip` stays empty, `procarray.c:2382-2407`, and `pg_current_snapshot` copies only `xip`, `xid8funcs.c:383-397`, both at https://github.com/postgres/postgres/tree/2ea5dd3ba0d7e7c01a352c0debd18e2d45341a55/src/backend, read 12/29/26 | observed (the consequence is inferred) |
| A copy can hold changes that the promoted standby lacks | the primary sends each copy all it has flushed, without waiting for the standby that confirms, `walsender.c:3254-3263`, same commit, read 12/29/26. Those changes were never confirmed, so NFR4 holds | inferred |
| A long read from a copy may be cancelled while the primary still sends changes, and is then retried; with the primary down, nothing arrives to cancel it | https://www.postgresql.org/docs/current/hot-standby.html, read 12/29/26 | observed (the second half is inferred) |
| Loading again from the primary misses nothing; following on from the copy does | A Python model of 20,000 random runs, 11,990 with a promotion: feeding from the copy's snapshot left a wrong row in 3,008 of those, and in 1,220 of the 8,010 without one; rereading from the copy's oldest running ID, in 2,369 and none. A fresh load takes the primary's own snapshot, so the feed rows above cover it. Not run on PostgreSQL: Task 4 tests it. The code is not in the repository | inferred |
| Loading again is affordable | it needs both indexes in memory for a time, 2 × 15 = 30 GB. At worst all six servers load at once, 60 GB; the primary's SSD has 200,000 - 20,800 = 179,200 page reads/s to spare, 1.4 GB/s, so about 43 s. Searches go on from the copy's data meanwhile (NFR5), and own-review reads it slows go to a copy | assumed |
| A copy's data is as old as its last replayed commit, which becomes `as_of` | `pg_last_xact_replay_timestamp`, https://www.postgresql.org/docs/current/functions-admin.html, read 12/29/26, gives the time that commit was made on the primary | observed |
| A server that takes no searches once 30 s old serves none over a minute old, unless all are | 30 + 15 for balancers to act (assumed) = 45 s, under NFR3's 60; at 45 s it would be exactly 60. A healthy server is at most 10 s old | assumed |
| Read copies answer after the primary is gone | none yet; Task 2's drill shows it | assumed |
| Reading rows costs PostgreSQL at least 0.2 µs each: 70 cores at the peak, before distances, words, scoring or a sort | the manual's own example filters 10,000 cached rows in 1.995 ms, https://www.postgresql.org/docs/current/using-explain.html, read 12/29/26, on hardware it doesn't name. 17,400 × 20,000 × 0.2 µs = 69.6. A scan in table order is the cheapest case, and an index scan there takes 0.070 ms for 289 rows, 0.24 µs each. It can't stop early, since an index returns rows by distance, not by score. At 0.24 µs × 20,000 = 5 ms a search it could meet NFR1's 500 ms, so it loses on cost, not on a requirement. An index that carries totals, words and hours itself would skip the row only on pages unchanged since vacuum, https://www.postgresql.org/docs/current/indexes-index-only-scans.html, read 12/29/26, and still visits all 20,000 entries; its cost isn't measured | assumed (the example is observed) |
| Lucene replicas can copy one writer's finished segments; Yelp's engine does, and left out handling of a crashed writer | https://engineeringblog.yelp.com/2021/09/nrtsearch-yelps-fast-scalable-and-cost-effective-search-engine.html, read 12/29/26 | observed |
| Lucene would meet the requirements too; it loses on the extra failover, and would win if matching outgrew FR1's plain words | NFR5 allows old data while updates are stopped, so losing the writer breaks no row. The Search Index has no such role: each server polls the primary itself | inferred |
| An event log confirms a save it may later drop | EC1's check compares `base_version` with the stored version, which only the consumer knows for sure. Two devices saving over version 3 are both confirmed, and the consumer keeps one | inferred |
| Yelp split its index by location, then by business ID, and scoring was its bottleneck | https://engineeringblog.yelp.com/2017/06/moving-yelps-core-business-search-to-elasticsearch.html, read 12/29/26 | observed |
| CockroachDB's bounded-staleness read covers one statement reading one row and keeps serving through a partition; an exact stale read fails once the copy's closed timestamp freezes behind it | `concepts/follower-reads.md:30`, `:38` and `:50` | observed |
| Quadtrees for nearby search | *System Design Interview*, vol. 2, proximity service chapter, from memory | assumed |

## Revision log

- R0: first draft.
- C1: revised to checkpoint 1. Requirements: FR5 as amended (U2). API: after a `409` an app resends only a change the person hasn't since replaced, and asks before overwriting another device's (U1, P1); decisions name the `version` judged and are answered one by one, with 1 s of clock drift allowed (U2, P7); search returns `as_of` and the name and category (P2, P7). Data model: `judged_version`. Search Index: no match past 40 km (P4); a moved business leaves its old leaf, found by ID, in the same swap (P2); the feed also reads every `changed_xid` above the highest it has read, which closes the gap at a promotion (P8). Review Ledger: decisions rank by version judged, then `decided_at` (U2). Pages: a 100 ms limit on the primary, then a copy (P6). Estimates: the disk with its indexes (P3), the primary with authors' own reads (P5), and the probe run again on the corrected leaf, 10.2 cores where the first draft had 8. Also both sequence diagrams, the Overview, Alternatives Considered (the latest decision winning whatever version it judged), Failure Modes, Open Questions 2 to 4, Work Breakdown (Tasks 1, 2 and 4), the Appendix (probe table, index types, feed query) and Evidence. No correction conflicts with a requirement.
- C2: revised to checkpoint 2. Requirements: NFR3 as amended (U5). Review Ledger: an old "hide" that covers newer text writes an outbox row, so that text is sent again, as hidden, for its own decision; an old "show" may briefly reveal it (U4, P9). Data model: the outbox key is now `id` instead of business, author and version, because the walk in Evidence showed that a hide landing mid-send lost its second send under the old key (P9). API: `own_stale` on a business page (U5); author and `version` on the reviews it returns, and a new staff route that reads one review, hidden or not (P11); the two new `400` cases apply to one decision (P10). Pages and the outbox: a copy's answer sets `own_stale`, found or not (U5); the sender reads text and version together and deletes only the row it took (P12). Also both sequence diagrams, Alternatives Considered (an old "hide" sending nothing), Failure Modes, Open Question 4 and Evidence. Moved to the Appendix as minor rivals, for the word budget: the latest decision winning whatever it judged, and authors' own reviews from a copy, unmarked. Cut or tightened for the same budget, with no change of meaning: Problem Statement, Estimates, the Overview and its diagram brief, the PostgreSQL paragraph, the Search Index (the hourly saved index is now only in its diagram and Task 4), Mass hides, Open Question 3, Work Breakdown (Task 4), and the Appendix (one probe row, now in Evidence; the column types regrouped). No correction conflicts with a requirement.
- R1: answered round 1, all six objections accepted. Search Index: a closed business leaves its old leaf and joins no new one, and a reopened one is added back (R1-2); the hourly saved index is gone, and a starting server loads every open business from the primary (R1-6). Data model and storage: three lock servers, one per zone, grant the lease by majority (R1-4), with the lock majority added to Failure Modes and the lock servers to the diagram brief. Pages: every database read gets 100 ms, then one copy is asked, and copies that keep timing out are skipped (R1-3); `503` now means nothing answered, and copy timeouts are a metric. Alternatives Considered: a spatial index on the read copies, and Lucene replicas copying segments in place of Elasticsearch (R1-1); the event-log rival in its strongest form (R1-5). Also the first sequence diagram, Task 4, References and Evidence. Moved to the Appendix as minor rivals, for the word budget: shards by area, the latest client timestamp, and an old "hide" sending nothing. Tightened for the same budget, with no change of meaning: Problem Statement, Estimates (index and disk are one bullet), API, Search Index, Review Ledger, Store, Failure Modes and the Appendix (the unknown-word probe row is now in Evidence). changes confirmed: R1-2, R1-3, R1-6
- C4: revised to checkpoint 4. Search Index: a starting server loads from the primary, else from a read copy, and one that used a copy loads everything again once the primary answers, because following on from a copy's snapshot can miss changes or keep ones the promoted standby lacks (U6); this replaces the last sentence of R1-6's response. It polls until under 30 s old before it takes searches, unless every server is older (P15). Failure Modes: a search server leaves rotation at 30 s, not 45 s, so that a balancer's 15 s still fits in the minute (P16, met by a lower limit, not by the server refusing). Pages: the second read gets 1 s, twice what EC2's 5,000 hidden entries take from disk, and copies are judged by one-row probes, not by slow pages (P13); an own review that nothing returns leaves the page open with `own_stale` set (P14). API: `own_stale` when unread (P14); a save is repeated with the same request after a `503` (P17). Overview and Open Question 2: failover is 50 s, not 45 s, because losing the lock servers' leader restarts the lease, and Task 2's drill loses both (P19). Alternatives Considered: the spatial index loses on cost, and no longer cites NFR1; Evidence covers an index that carries the totals (P18). Also the first sequence diagram, Work Breakdown (Tasks 2, 4 and 5), the Appendix (search starting only from the primary, as a minor rival; the oldest data after a copy start), References and Evidence. P20: R1's list of confirmed choices changed should also have named R1-4, which changed Data model and storage; the entry above is left as written. Tightened for the word budget, with no change of meaning: Problem Statement, Estimates (Primary; its 49 changes a second are in Evidence), the diagram brief, Freshness (the leaf steps are in the diagram), the lock servers' sentence, Last decision, the Lucene rival, Open Questions 1 and 4, and the Appendix. No correction conflicts with a requirement.
- editorial: adopted
- diagram: embedded (Mermaid, from diagrams/architecture.md); 1,500 words of 1,500

## Objection responses

- **R1-1: accepted.** Both rivals are in Alternatives Considered. The spatial index dies on cost: score order needs every match's row, at least 70 cores of row reads at the peak on the copies that serve pages, against 10.2 cores for the index. Lucene replaces the Elasticsearch rival, whose con its segment copying does avoid. It breaks no requirement, so it is rejected on a cost: a single index writer with its own failover, where each search server here polls for itself. Evidence says what would flip that choice.
- **R1-2: accepted.** The feed drops each changed business from its old leaf and adds it to its new one unless it is closed. A reopened one has no old leaf and is added back. Both show within the feed's 10 s (Search Index, Freshness; the first sequence diagram; Task 4 tests it).
- **R1-3: accepted.** A copy gets the primary's limit: 100 ms, queueing included, then one other copy is asked, once. Copies that keep timing out are skipped until a probe succeeds, unless all do. Evidence shows that the second read stays within the SSD's rate, and the one combination that doesn't.
- **R1-4: accepted.** Three lock servers, one per zone, grant the lease by majority, so any one zone can go. If two are lost the primary stops, and search and pages go on with old data (NFR5).
- **R1-5: accepted.** The rival now writes reviews and totals in one transaction, so its totals are exact. What kills it is the version check: the log confirms a save before the check, so a stale save is confirmed and then dropped (NFR4), or the author waits for the consumer and the rival's advantage goes.
- **R1-6: accepted.** Nothing forces the saved index, so it is dropped. One search server carries the peak and four outlive a zone, so a restart can take its time and load from the primary.
