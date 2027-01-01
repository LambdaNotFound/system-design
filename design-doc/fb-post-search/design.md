# RFC: Facebook Post Search

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Nothing finds a post by its words, so one gone from the feed is lost.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Term** | A lowercase word or pair of neighbors, with two **lists** of posts: newest and most liked first. |
| **Bucket** | Likes rounded down to 0, 1, 2, 4, 8... |
| **Floor** | A list's 10,000th place. |

## Problem Statement

Scanning 3.6 PB per search is hopeless, so each post is filed under all its words and pairs. The forcing question is how to keep trillions of entries under a minute old while people page through them.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person can create a post of text, and delete their own. |
| FR2 | A person can like a post, which counts once however often they do it (assumed). |
| FR3 | A person can search for a word, in any letter case, and page through the posts that contain it. |
| FR4 | A person can search for several words, in any letter case, and page through the posts that contain them next to each other and in that order. |
| FR5 | A person can have results newest first, by the time a post was created, or most liked first, where a post may come before one with more likes only if that one has less than twice as many, by counts at most NFR3's minute old. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold with 1 billion people, 3.6 trillion posts of 100 words and 1 KB on average, and, on average, 10,000 new posts, 100,000 likes and 10,000 searches a second, with searches peaking at 100,000 (assumed). |
| NFR2 | **Speed.** Half of all searches are answered within 500 ms. |
| NFR3 | **Freshness.** Within 1 minute a new post is found, a deleted post is gone from results, and a like counts toward FR5's order. |
| NFR4 | **Reach.** As an exception to FR3, FR4 and NFR3, a search for one word, or for two (assumed), finds, out of all posts ever made, only the 10,000 newest that match when sorted by time and only the 10,000 most liked that match when sorted by likes, where a post may be left out for one with more than half its likes, and the place of a deleted post may stay empty. |
| NFR5 | **Availability.** 99.99% of searches in a month get, within 5 seconds, every result the other rows promise (assumed), with the time in which a machine or a zone is lost counted in, and that loss undoes no confirmed post, like or delete. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A search has three or more words: every result contains them as FR4 says, and it finds at least the matches among the 10,000 posts that NFR4 gives for the pair of neighboring words that fewest posts contain, but may miss others, as an exception to FR4 and NFR3 (assumed). |
| EC2 | Everyone searches for the same words at once, up to all 100,000 searches a second: half of those searches are still answered within 500 ms (assumed). |
| EC3 | One post gets 10,000 likes a second: every like is counted, and NFR3's minute holds for that post's likes and for everyone else's (assumed). |
| EC4 | New posts and likes stop reaching the index for up to an hour, for any reason but the loss of a machine or a zone: searches go on with what it has, deleted posts still disappear within NFR3's minute, and every post and like that was held up counts within an hour of the repair, as an exception to FR5, NFR3, NFR4, NFR5 and EC3 (assumed). |
| EC5 | New posts and likes arrive while someone pages through results: for 10 minutes after the first page, it and the later ones, which count as searches too, together show each post that NFR4 or EC1 gave at that moment exactly once, in the order of that moment or FR5's, except that one deleted since is gone within NFR3's minute and one liked since may be missing, as an exception to FR3, FR4, FR5, NFR4 and, except for deletes, NFR3 (assumed). |

### Out of Scope

- Typos, similar meanings, personal results, privacy, other rankings, pictures, video: separate projects.
- Editing posts, taking back likes: floors need counts that never fall.
- Results updating on screen: EC5 holds them still.
- A second region, or losing the only one: later.

## Estimates

All rest on assumed inputs.

- **Peak writes.** Twice average: 20,000 posts, 200,000 likes/s. Clearing an hour's backlog in an hour (EC4) needs double.
- **Index writes.** 100 words + 99 pairs = 199 terms, in two orders: 10,000 × 398 = 4M entries/s. A post changes bucket at most 4.25 times (Appendix): 42,500 × 199 = 8.5M moves/s. So writers batch by term and skip moves below the floor.
- **Index size.** 110T entries (Appendix) × 2 orders × 16 B × 3 copies = 10.6 PB: SSD, not memory.
- **Redis.** 1M popular terms × 20,000 entries × 121 B = 2.4 TB. Without it, SSDs serve 100,000 searches/s × 160 KB = 16 GB/s.

## Proposed Solution

### Overview

This RFC defines two inverted indexes, by time and by likes, holding NFR4's 10,000 posts for every word and pair. Cassandra keeps every list on SSD; Redis also holds popular ones, live (LLD2). Each result is checked against its post, so deletes never wait for the index.

*Diagram: Post service to CockroachDB; Like service, Kafka, Like Counter, CockroachDB; change feed, Kafka, index writers, Cassandra, then Redis. Edge cache, Search, Redis or Cassandra, CockroachDB. Three zones.*

Deep dives: Index Lists, where two stores must agree, and Search and Paging, where lists move.

### API

- `POST /posts {request_id, text}`: `201`, `post_id`; `request_id` reserves the ID first, so a retry returns the same post (FR1).
- `DELETE /posts/{id}`: `204`, even repeated; `403` unless the author's.
- `PUT /posts/{id}/like`: `202`; a repeat changes nothing (FR2).
- `GET /search?q&sort=newest|likes&cursor`: 20 posts, next cursor (FR3, FR4, FR5). `400` unless 1 to 10 words, `410` for a cursor over 11 minutes old, `503` after 5 s.

NFR2 is measured at the edge, request in to last byte out.

### Data model and storage

Access patterns: read a post; add a like once; read a list down from any place.

```text
CockroachDB  posts     post_id (time-ordered, hashed): author_id, text,
                       deleted, likes, bucket
             likes     post_id, person_id
             requests  author_id, request_id: post_id
Cassandra    by_time   term | post_id, newest first: near
             by_likes  term | bucket, post_id, highest first: near
Redis        both, as sorted sets, for popular terms
```

CockroachDB, a SQL database, commits rows together, in two of three zones (NFR5); eight clusters split the posts (Appendix). Cassandra spreads terms over machines, entries sorted; two of three zones confirm every write and read. The lists are our own (LLD1).

### Posts and Likes

The database's change feed sends committed posts to Kafka, a durable log. Likes enter Kafka first, confirmed once two zones hold them. In one transaction, the Like Counter inserts up to 1,000 new (post, person) rows and adds their number, so a resent like adds nothing (FR2). 10,000 likes/s on one post are ten transactions, beside other posts' (EC3).

```mermaid
sequenceDiagram
    participant A as App
    participant L as Like service
    participant K as Kafka
    participant C as Like Counter
    participant DB as CockroachDB
    participant W as Index writer
    participant S as Cassandra
    participant R as Redis
    A->>DB: new post, or delete, through the Post service
    DB-->>A: 201 or 204, held in two zones
    A->>L: PUT like
    L->>K: like (post, person)
    K-->>L: held in two zones
    L-->>A: 202
    K->>C: up to 1,000 likes of one post
    C->>DB: one transaction: insert new rows, add their number, set bucket
    DB->>K: change feed: new post, or bucket changed
    K->>W: 5 s of changes, grouped by term
    W->>S: insert at the new place, delete the old one
    S-->>W: two of three zones
    W->>R: same entries, kept only where the list exists
    W->>K: done up to here
```

### Index Lists

Index writers file posts by term; a bucket change moves by-likes entries (FR5):

```text
1. Group 5 s of changes by term; skip places below the recorded floor.
2. Cassandra: insert the new place, delete the old. The bucket is the write's
   timestamp, so a late or repeated change loses to a higher one.
3. Redis: add to lists that exist; highest bucket wins; keep 10,000.
4. Mark the batch done in Kafka.
```

**Filling Redis.** A term's second search in an hour loads it, evicting the longest unsearched:

```text
1. Create both lists, marked filling: searches use Cassandra.
2. Read the top 10,000 from Cassandra; merge; mark ready.
```

A change that Redis ignored before step 1 was already in Cassandra, where step 2 reads it; later ones go straight in.

**Unreachable Redis.** A Redis server answers only under a 10-second lease, renewed from its CockroachDB row. A writer refused for 5 s marks that row, waits out the lease and moves on; the server empties itself before answering again. It has no replica, which could lack confirmed writes: Cassandra answers meanwhile (NFR5).

**Cutting.** A job records floors and deletes what lies below the one from 15 minutes earlier: every few minutes for fast lists, weekly for others. Floors only rise: counts never fall, and deleted posts keep their places (NFR4).

**Pros:** losing Redis loses nothing. **Cons:** popular lists are written twice.

### Search and Paging

**Finding.** One or two words read one list. Three or more (EC1) read every pair's, since the rarest is unknown, or just one under 10,000, which is complete.

`near` saves fetching 10,000 texts: one-byte hashes of the two words before and the two after the pair. It settles up to four words but for chance matches; longer phrases and repeated pairs are checked against the text.

**Showing.** Posts come from any copy at most 10 s behind, despite a lost zone; one missing there is read from the leader. Deleted ones leave a gap. Two rounds of reads at 5 to 30 ms fit NFR2.

**Paging (EC5).** The cursor holds the last place shown and each list's floor at the first page. The next page reads between them, from Cassandra if the first did or Redis no longer reaches the floor. New posts land above; liked ones only move up, so none repeats. Late cutting keeps the rest.

**Edge.** Results are the same for everyone, so edge caches keep pages for 10 s and merge equal requests: each site asks once per 10 s (EC2).

**The minute (NFR3).** 30 s to the index (target), 15 s until a cut-off Redis stops, 10 s at the edge: 55 s. Deletes: 10 + 10 = 20 s.

```mermaid
sequenceDiagram
    participant A as App
    participant E as Edge cache
    participant S as Search service
    participant R as Redis
    participant C as Cassandra
    participant DB as CockroachDB
    A->>E: GET /search
    alt page under 10 s old
        E-->>A: page
    else
        E->>S: one request for all who wait
        S->>R: next places after the cursor, and the floor
        opt no list, no lease, floor out of reach,<br/>or the first page came from Cassandra
            S->>C: same read, two of three zones
        end
        S->>S: compare near, for three or more words
        S->>DB: posts, from any copy at most 10 s behind
        S->>S: drop deleted posts and false matches
        S-->>E: page, cursor
        E-->>A: page, cursor
    end
```

**Pros:** nothing stored per search. **Cons:** each page of a phrase filters its lists again.

## Alternatives Considered

### Index Lists

**Chosen:** Every list in Cassandra, popular ones also live in Redis.

- **Cassandra alone.** Pro: no filling or leases, and it carries the peak. Con: LLD2 asks for Redis, and a popular pair sits in many phrases, each rereading 10,000 rows on the same three machines.
- **Split by post, not word.** Pro: one machine can match whole phrases. Con: every search asks every group and waits for the slowest (NFR5).

### Search and Paging

**Chosen:** A cursor over lists that are cut 15 minutes late.

- **Save each result list.** Pro: pages never move. Con: 10,000 searches/s × 600 s × 80 KB = 480 TB.
- **Count places from the top.** Pro: simplest. Con: a word in every post moves 10,000 places a second, so pages repeat (EC5).

## Failure Modes and Observability

Four modes matter:

- **A machine or zone is lost.** Two zones go on; other writers take over within the 30 s target.
- **A store is slow.** After 1 s, a call goes elsewhere: from Redis to Cassandra, else to another copy.
- **The feed stops (EC4).** Searches go on, still checking for deletes. The feed resumes in place and catches up in an hour.
- **All of CockroachDB is down.** Searches fail: nothing else knows of deletes.

Metrics that track:

- Index lag, alerting at 30 s; searches over 500 ms and 5 s; cache hits; overdue cuts; ended leases.

## Open Questions

1. **How many entries are of rare pairs?** Current design: assumed 30%; each 10% more adds 3.4 PB.
2. **What is a word?** Current design: assumed Unicode's boundaries. Languages without spaces need a splitter.
3. **Is the write peak twice the average?** Current design: assumed. If higher, the feed grows (EC4).
4. **Do a million terms, one copy each, suffice in Redis?** Current design: assumed. If not, hot pairs get copies.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Index Lists | Writing, filling, leases, cutting (NFR4, NFR5, LLD1, LLD2). | none |
| 2 | Search and Paging | Phrases, cursor, edge (FR3, FR4, FR5, NFR2, EC1, EC2, EC5). | Task 1 |
| 3 | Posts and Likes | Tables, counter, feed (FR1, FR2, EC3). | none |
| 4 | Load test | Peak, lost zone, stopped feed (NFR1, NFR3, NFR5, EC4). | Tasks 1, 2, 3 |
| 5 | Old posts | Loaded as sorted files; the feed would take 3.8 years (NFR4). | Task 1 |

## Appendix

**Index entries.** Google found 315M pairs at least 40 times in 1.02T words. NFR1's posts hold 360T, 353 times more, so about as many pairs pass 14,000 and fill a list:

```text
full lists   315M × 10,000                     =   3T
rare pairs   3.6T posts × 99 pairs × 30%       = 107T  (share assumed)
```

**Posts and likes.** 3.6 PB + 36T likes × 50 B = 5.4 PB, × 3 copies ÷ 10 TB = 1,620 machines. CockroachDB reports tests up to 256 in one cluster, so there are eight.

**Bucket changes.** A post with 1, 2, 4, 8 or 16 likes has changed bucket 1, 2, 3, 4 or 5 times, a curve that flattens. An average of 10 likes lies a quarter of the way from 8 to 16, so the average post changes at most 4.25 times, however likes are spread.

**Simulations**, each with a case that must fail:

| Checked | As designed | Changed |
| --- | --- | --- |
| Filling: 18,900 orders of three changes and a load | 0 lose an entry | 8,460 do if Redis is written first |
| Paging by likes: 7,900 readers, 60-post lists | 0 missed, 0 repeated | 42,292 missed if cut at once |
| Phrases of 3 words: matches lost | 0 | 814 if repeated pairs aren't marked |

**Rivals for counting likes:**

- A Redis counter per post: fastest, but a retried like counts twice (FR2).
- Straight to the database: confirmed and counted at once, but 10,000 transactions/s queue for one row (EC3).

## References

- [FB Post Search](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-post-search), Hello Interview, the starting point (LLD2).
- [Inverted index](../../concepts/inverted-index.md), [Redis](../../concepts/redis.md), [Cassandra](../../concepts/cassandra.md), [Kafka](../../concepts/kafka.md), [Pagination](../../concepts/pagination.md) and [Follower reads](../../concepts/follower-reads.md), the concept notes behind the parts.
- [All Our N-gram are Belong to You](https://www.research.google/blog/all-our-n-gram-are-belong-to-you/), Google's pair counts behind the index size.
- [Redis: ZADD](https://github.com/redis/redis-doc/blob/1044224477fceacc5af56a636b0a7495d19e533c/commands/zadd.md), keeping the higher score, and ties.
- [Redis: Replication](https://github.com/redis/redis-doc/blob/1044224477fceacc5af56a636b0a7495d19e533c/docs/management/replication.md), why a replica may lack confirmed writes.
- [Cassandra: Dynamo](https://github.com/apache/cassandra/blob/22adc0f21c319a5dcea7b0e57b2b6f9f7014c355/doc/modules/cassandra/pages/architecture/dynamo.adoc), overlapping quorums, copies per zone, newest timestamp wins.
- [Cassandra: Data Manipulation](https://github.com/apache/cassandra/blob/22adc0f21c319a5dcea7b0e57b2b6f9f7014c355/doc/modules/cassandra/pages/developing/cql/dml.adoc), chosen timestamps, range deletes, one-partition batches.
- [CockroachDB: Follower Reads](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/follower-reads.md), reads with a bound on staleness that outlive the leader.
- [CockroachDB: Changefeed Messages](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/changefeed-messages.md), repeated messages, and order for one row.
- [CockroachDB: CDC Queries](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/cdc-queries.md), a feed that sees a row's previous bucket.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Every post is filed under 199 terms in two orders, 4M entries/s on average | NFR1: 10,000 posts/s × (100 words + 99 pairs) × 2; repeated words make it fewer | inferred |
| At most 4.25 bucket changes a post, 8.5M moves/s | NFR1's 100,000 likes ÷ 10,000 posts = 10 likes a post; the line through (8, 4) and (16, 5) at 10 is 4.25, and an average can't lie above that concave bound; 42,500 × 199 | inferred |
| The write peak is twice the average, and the feed is built for twice the peak | The factor is assumed (none yet: measure the daily curve); doubling follows from EC4: an hour's backlog plus live traffic within an hour | assumed |
| 315M pairs seen at least 40 times in 1.02T words | [3] in `scoping.md`, read there as an extract; the page was unreachable this session | assumed |
| 110T entries an order, 10.6 PB | 315M × 10,000 + 3.6T × 99 × 30%; 110T × 2 × 16 B × 3; the 30% and the 16 B (13 bytes of data: ID 8, bucket 1, `near` 4, plus overhead) are none yet, measure on a sample of posts loaded into Cassandra | assumed |
| 121 bytes an entry in a Redis sorted set | Probe: redis-server 7.0.15, 200 sets of 10,000 entries with 12-byte members, `used_memory` growth ÷ entries = 121.1 (`MEMORY USAGE`: 113.1) | observed |
| 2.4 TB for a million popular terms | 1M × 20,000 × 121 B; the million is none yet, measure from search logs | assumed |
| One Redis server adds about 250,000 entries/s through an "add if the list exists" script | Same probe, scripts of 200 entries, 251,244/s; shows that Redis can take every entry and drop what it doesn't hold | observed |
| 5.4 PB of posts and likes, 1,620 machines, eight clusters | NFR1: 3.6T × 1 KB; 10 likes × 3.6T × 50 B (assumed); ÷ CockroachDB's advised 10 TiB a node, and its 256-node test: https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/performance.md#L38, read 01/01/27 | assumed |
| Filling loses no entry if writers go to Cassandra first and the list is created before the read | Exhaustive simulation: 3 two-step writes against a 4-step load, 18,900 interleavings: 0 lost; controls: Redis first 8,460, read before create 3,060 | observed |
| Paging misses and repeats nothing when cuts use a floor 15 minutes old | Simulation, 150 seeds, lists of 60: by time 0 and 0 over 7,875 readers, by likes 0 and 0 over 7,927; controls: cut at once 322,257 and 42,292 missed; counting from the top 444,863 and 45,149 missed, 160,416 and 27,161 repeated. Skipping moves below the recorded floor never changed the top of a list | observed |
| `near` never drops a true match | Simulation, 30 seeds each of 3, 4 and 6 words: 0 lost; without the mark for repeated pairs 814, 95 and 3 lost | observed |
| A search that began on Cassandra must stay there | Redis is written after Cassandra, so a move could show a post at its new place, then at its old one | inferred |
| Floors only rise | Counts never fall (out of scope: taking back a like), and NFR4 lets a deleted post keep its place | inferred |
| Reading every pair's list covers the rarest pair's 10,000; a list under 10,000 holds every match | EC1, NFR4 | inferred |
| A higher score wins, and integer scores up to 2^53 are exact | Redis `ZADD` page under References, lines 22 and 31, read 01/01/27 | observed |
| A Redis replica can lack confirmed writes | Redis replication page under References, lines 22 to 33, read 01/01/27 | observed |
| Two of three zones on write and read always overlap; the newest timestamp wins; copies go to different racks | Cassandra Dynamo page under References, lines 37 to 43, 198 to 203, 363 to 371, read 01/01/27 | observed |
| A writer can choose a row's timestamp, delete a range, and change one partition's rows in isolation | Cassandra Data Manipulation page under References, lines 360 to 394 and the `BATCH` section, read 01/01/27 | observed |
| The change feed may repeat messages, in any order, but sends each version of a row at least once | CockroachDB Changefeed Messages under References, lines 49 and 130, read 01/01/27 | observed |
| The feed can filter on a row's previous state | CockroachDB CDC Queries under References, lines 46 and 165 to 181, read 01/01/27 | observed |
| One-row reads with a bound on staleness go on without the leader | CockroachDB Follower Reads under References, lines 95 to 114, read 01/01/27 | observed |
| Kafka confirms a like once two copies in two zones hold it | `concepts/kafka.md:14` | observed |
| Edge caches merge equal requests | `concepts/content-delivery-networks.md:25` and `concepts/cache-stampedes.md:14` | observed |
| A database read takes 5 to 30 ms from disk | `concepts/capacity-numbers.md:21`; a 10,000-row read from Cassandra is none yet, measure in Task 4 | assumed |
| 30 s from a commit to the index | none yet; a target: 5 s of batching twice for likes, the feed's delay, and up to 10 s for another writer to take over; measure in Task 4 | assumed |
| 480 TB to save each result list | NFR1, EC5: 10,000/s × 600 s × 10,000 IDs × 8 B, if every search is distinct and every list full | inferred |
| 3.8 years to load old posts through the feed | 3.6T ÷ (40,000 - 10,000)/s = 120M s | assumed |
| Hello Interview's solution | LLD2 and `scoping.md`'s Evidence; the page was unreachable this session | assumed |

## Revision log

- R0: first draft.

## Objection responses

None yet.
