# RFC: Facebook Post Search

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Nothing finds a post by its words.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Term** | A lowercase word or neighboring pair, with two **lists** of posts: newest and most liked first. |
| **Bucket** | Likes rounded down to 0, 1, 2, 4, 8... |
| **Floor** | The place of a list's 10,000th post. |

## Problem Statement

Scanning 3.6 PB per search is hopeless, so posts are filed under their words and pairs. The forcing question is how to keep trillions of entries a minute fresh while people page through them.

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
| EC1 | A search has three or more words: every result contains them as FR4 says, and it finds at least the matches among the 10,000 posts that NFR4 gives for the pair of neighboring words that fewest posts contain, but may miss others, and a search of more than 10 words may be refused, as an exception to FR4 and NFR3 (assumed). |
| EC2 | Everyone searches for the same words at once, up to all 100,000 searches a second: half of those searches are still answered within 500 ms (assumed). |
| EC3 | One post gets 10,000 likes a second: every like is counted, and NFR3's minute holds for that post's likes and for everyone else's (assumed). |
| EC4 | New posts and likes stop reaching the index for up to an hour, for any reason but the loss of a machine or a zone: searches go on with what it has, deleted posts still disappear within NFR3's minute, and every post and like that was held up counts within an hour of the repair, as an exception to FR5, NFR3, NFR4, NFR5 and EC3 (assumed). |
| EC5 | New posts and likes arrive while someone pages through results: for 10 minutes after the first page, it and the later ones, which count as searches too, together show each post that NFR4 or EC1 gave at that moment exactly once, in the order of that moment or FR5's, except that one deleted since is gone within NFR3's minute and one liked since may be missing, as an exception to FR3, FR4, FR5, NFR4 and, except for deletes, NFR3 (assumed). |

### Out of Scope

- Typos, similar meanings, personal results, privacy, other rankings, pictures, video: separate.
- Editing, taking back likes: floors need counts that never fall.
- Results updating on screen: EC5 holds them still.
- A second region, or losing the only one: later.

## Estimates

All are assumed. Writes peak at twice the average; clearing an hour's backlog in an hour doubles that (EC4).

| Per second | Peak | With backlog |
| --- | --- | --- |
| List entries, all offered to Redis | 25M | 50M |
| Cassandra rows, three copies | 125M | 251M |
| Posts read, 20 a search | 2M | 2M |

- **Entries.** 20,000 posts × 199 words and pairs × 2 orders = 8M, plus 85,000 bucket changes (Appendix) × 199 = 17M moves, each also a delete in Cassandra.
- **Cassandra.** 10.6 PB (Appendix) ÷ 4 TB = 2,640 machines; 251M ÷ 100,000 rows/s = 2,510 (both guesses).
- **Redis.** 50M ÷ 250,000 entries/s + 100,000 searches ÷ 1,500 lists/s (measured) = 267 servers.
- **Saved lists.** 100,000 searches/s × 660 s × 80 KB = 5.3 TB a copy, 8 GB/s.

## Proposed Solution

### Overview

This RFC defines two inverted indexes, by time and by likes, holding NFR4's 10,000 posts for every word and pair: all in Cassandra, popular ones also in Redis (LLD2). Each search is matched once and saved for later pages. Posts are checked when shown, so deletes never wait for the index.

*Diagram: the write flow and both search flows below, over three zones: services, stores, Kafka twice, the edge cache.*

Deep dives: Index Lists, where two stores must agree, and Search and Paging, where lists move.

### API

- `POST /posts {request_id, text}`: `201`, `post_id`; `request_id` reserves it first, so a retry returns the same post (FR1).
- `DELETE /posts/{id}`: `204`, even repeated; `403` unless the author's.
- `PUT /posts/{id}/like`: `202`; a repeat changes nothing (FR2).
- `GET /search?q&sort=newest|likes&cursor`: 20 posts, next cursor (FR3, FR4, FR5). `400` unless 1 to 10 words (EC1), `410` once the saved list is gone, `503` after 5 s.

NFR2 is measured at the edge.

### Data model and storage

Access patterns: a post; a like, once; a whole list; 20 saved places.

| Store | Key: contents | Split by | Size | Copies | Role |
| --- | --- | --- | --- | --- | --- |
| CockroachDB `posts` | post_id (time-ordered): author_id, text, deleted, likes, bucket | post_id, hashed | 3.6 PB | 3 | truth |
| `likes` | post_id, person_id | post_id | 1.8 PB | 3 | truth |
| `requests` | author_id, request_id: post_id | author_id | 0.2 PB | 3 | truth |
| Kafka | post_id: likes, changes | post_id | 5 TB a day | 3 | truth until counted |
| Cassandra `by_time`, `by_likes` | term, (bucket,) post_id, highest first: near | term | 3.5 PB | 3 | rebuilt from `posts` |
| Redis | term: both lists, if popular | term | 2.4 TB | 1 | rebuilt from Cassandra |
| Saved lists, other Redis servers | list ID: post IDs | list ID | 5.3 TB | 2 | temporary |

CockroachDB, a SQL database, and Cassandra, sorted within a term, confirm in two of three zones. Cassandra holds every list because Redis replicas can lack confirmed writes (NFR5). The lists are our own (LLD1).

### Posts and Likes

Posts depart from LLD2: they reach the database before Kafka, a durable log, since deletes must work with Kafka stopped (EC4). Likes do enter Kafka first. The Like Counter inserts up to 1,000 (post, person) rows and adds the number of new ones in one transaction (FR2), so a post's 10,000 likes/s are ten (EC3).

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

Index writers file 5 s of changes at a time by term, skipping places below the recorded floor. In Cassandra the bucket is the write's timestamp, so a late or repeated change loses. In Redis the highest bucket wins, and lists keep 10,000.

**Filling Redis.** A term's second search in an hour loads it:

```text
1. Create both lists, marked filling: searches use Cassandra.
2. Read the top 10,000 from Cassandra; merge; mark ready.
```

A change Redis ignored before step 1 is already in Cassandra for step 2.

**Unreachable Redis.** A Redis server answers only under a 10-second lease, renewed from its CockroachDB row. A writer refused for 5 s marks that row, waits out the lease and moves on; the server returns empty.

**Cutting.** A job records each list's floor, then deletes below the one recorded before, so a list being read keeps its 10,000. Floors only rise: counts never fall, and deleted posts keep their places (NFR4).

**Pros:** losing Redis loses nothing. **Cons:** popular lists are written twice.

### Search and Paging

**Finding.** One or two words read one list. Three or more (EC1) read the one with the lowest floor: every match contains every pair, so it holds all that any other holds, the rarest's included. Recorded floors lag, so Search compares again afterwards.

It reads upward: likes only move posts up, so a moving post appears twice, never zero times. The higher place stays.

`near`, one-byte hashes of the two words before and after the pair, settles four words. Longer phrases and repeated pairs need the text.

**Saving (EC5).** Two zones confirm the result before the first page goes out, then keep it 11 minutes: ten, the edge's 10 s, and time to answer. The cursor names the list and the next place.

**Showing.** Posts come from any copy at most 10 s behind, else the leader. Deleted posts and `near`'s chance matches leave a gap.

**Speed.** Estimates (Appendix): 75 ms for a first page from Redis (NFR2); for ten words from Cassandra 0.9 s, or 3.4 s with a dead machine at every step (NFR5).

**Edge.** Results don't depend on who asks, so edge caches keep pages 10 s and merge equal requests (EC2).

**The minute (NFR3).** 30 s to the index (target), 15 s until a cut-off Redis stops, 10 s at the edge: 55 s. Deletes: 20 s.

The first page:

```mermaid
sequenceDiagram
    participant A as App
    participant E as Edge cache
    participant S as Search service
    participant I as Redis, else Cassandra
    participant DB as CockroachDB
    participant L1 as Saved lists, zone 1
    participant L2 as Saved lists, zone 2
    A->>E: GET /search?q
    Note over E: page under 10 s old: answered here
    E->>S: one request for all who wait
    Note over I: Cassandra answers if the term<br/>isn't in Redis, or its lease ended
    alt one or two words
        S->>I: the term's list, 10,000 posts
        I-->>S: post IDs in order
    else ten words, nine pairs
        S->>I: nine floors
        I-->>S: floors. A list with none is complete, so lowest
        S->>I: the list with the lowest floor
        I-->>S: up to 10,000 posts, with near
        opt its floor rose past another's
            S->>I: those lists too, at most eight
            I-->>S: keep the one that is now lowest
        end
        S->>S: compare near
        opt over four words, or a repeated pair
            S->>DB: texts of what is left, at most 10,000
            DB-->>S: texts, false matches are dropped
        end
    end
    S->>S: drop duplicates, the higher place stays
    opt more than one page
    par both zones, before answering
        S->>L1: list ID: post IDs, for 11 minutes
        L1-->>S: saved
    and
        S->>L2: the same
        L2-->>S: saved
    end
    end
    S->>DB: the first 20 posts, unless just read
    DB-->>S: posts, deleted ones and chance matches are dropped
    S-->>E: page, cursor (list ID, place 20)
    E-->>A: page, cursor
```

A later page, the same for one word and ten:

```mermaid
sequenceDiagram
    participant A as App
    participant E as Edge cache
    participant S as Search service
    participant L1 as Saved lists, zone 1
    participant L2 as Saved lists, zone 2
    participant DB as CockroachDB
    A->>E: GET /search?q&cursor
    E->>S: cursor (list ID, place 20)
    S->>L1: places 21 to 40
    alt zone 1 is up
        L1-->>S: 20 post IDs
    else zone 1 was lost since the first page
        Note over S,L1: no answer in 500 ms,<br/>or the list isn't there
        S->>L2: places 21 to 40
        L2-->>S: the same 20 post IDs
    end
    S->>DB: 20 posts, from any copy at most 10 s behind
    DB-->>S: posts, deleted ones and chance matches are dropped
    S-->>E: page, cursor (list ID, place 40)
    E-->>A: page, cursor
```

**Pros:** pages can't move. **Cons:** a first page reads 10,000 entries to show 20, and lists take 10.6 TB of memory.

## Alternatives Considered

### Index Lists

**Chosen:** Every list in Cassandra, popular ones also in Redis.

- **Cassandra alone.** Pro: no filling or leases. Con: LLD2 asks for Redis, and a popular word's searches all read three machines.
- **Split by post, not word.** Pro: one machine can match whole phrases. Con: every search asks every group and waits for the slowest (NFR5).

### Search and Paging

**Chosen:** One match per search, saved in two zones for 11 minutes.

- **A cursor over the live lists.** Pro: nothing stored, and a one-word page reads 20 entries. Con: a like reaches a phrase's lists at different moments, so posts repeat (EC5).
- **Read every pair's list.** Pro: no floors. Con: nine lists and up to 90,000 texts for ten words.

## Failure Modes and Observability

Five modes:

- **A machine or zone is lost.** Two zones go on; other writers take over within the 30 s.
- **A saved list loses both copies.** Its readers get `410`, breaking EC5. Full servers refuse new lists (`503`).
- **A store is slow.** After 500 ms, a call goes to another copy, or from Redis to Cassandra.
- **The feed stops (EC4).** Searches go on, still checking for deletes. The feed resumes in place.
- **All of CockroachDB is down.** Searches fail: nothing else knows of deletes.

Metrics that track:

- Index lag, slow searches, overdue cuts, ended leases, saved-list memory, texts checked.

## Open Questions

1. **How many entries are of rare pairs?** Current design: assumed 30%. Each 10% more adds 3.4 PB.
2. **What is a word?** Current design: assumed Unicode's. Languages without spaces need a splitter.
3. **Is the write peak twice the average?** Current design: assumed. If higher, the feed grows (EC4).
4. **Are a million terms, one copy each, enough in Redis?** Current design: assumed. Otherwise hot terms get more.
5. **How many searches check 10,000 texts?** Current design: assumed under 1%; 1.5% fit (guess). If more, `near` grows.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Index Lists | Writing, filling, leases, cutting (NFR4, NFR5, LLD1, LLD2). | none |
| 2 | Search and Paging | Floors, phrases, saved lists, edge (FR3, FR4, FR5, NFR2, EC1, EC2, EC5). | Task 1 |
| 3 | Posts and Likes | Tables, counter, feed (FR1, FR2, EC3). | none |
| 4 | Load test | Peak, failures (NFR1, NFR3, NFR5, EC4). | Tasks 1, 2, 3 |
| 5 | Old posts | Sorted files: the feed needs 3.8 years (NFR4). | Task 1 |

## Appendix

**Index entries.** Google found 315M pairs at least 40 times in 1.02T words; NFR1's posts hold 353 times more, so about as many fill a list:

```text
full lists    315M × 10,000                       =   3T
rare pairs    3.6T posts × 99 pairs × 30%         = 107T  (share assumed)
Cassandra     110T × 2 orders × 16 B × 3          = 10.6 PB
Redis         1M popular terms × 20,000 × 121 B   = 2.4 TB
CockroachDB   3.6 PB + 36T likes × 50 B + 3.6T requests × 50 B = 5.6 PB
```

Three copies ÷ 10 TB = 1,674 CockroachDB machines. Its tests reach 256 in one cluster, so there are eight.

**Bucket changes.** A post with 1, 2, 4, 8 or 16 likes has changed bucket 1 to 5 times, a curve that flattens. The average, 10 likes, lies a quarter of the way from 8 to 16, so posts average at most 4.25 changes.

**Ten words from Cassandra:**

| Step | Work | ms |
| --- | --- | --- |
| Floors | nine rows | 30 |
| Lowest list | 10,000 entries | 100 (guess) |
| Second look | eight lists, 80,000 entries | 100 (guess) |
| Compare | 90,000 entries | under 1 |
| Texts | 10,000, about 20 from one machine | 600 |
| Save | 80 KB, twice | 10 |

Total 0.84 s; with five waits of 500 ms, 3.34. One word from Redis: list 5, save 10, posts 60.

**Simulations.** 41,375 phrase searches, with likes landing in each list at different moments: 0 posts missed, 0 repeated. A live cursor repeats 133, reading downward misses 107, and no second look misses 36. Filling Redis loses none in 18,900 orders; writing Redis first loses 8,460.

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
| 25M entries/s at the peak, 50M with a backlog; 125M and 251M Cassandra rows/s | Per second on average 3.98M inserts + 8.46M moves = 12.4M entries; rows (3.98M + 2 × 8.46M) × 3 copies = 62.7M, since a move writes one place and deletes one; × 2 and × 4. None is counted as skipped for lying below a floor, so it is an upper bound: most moves in full lists are skipped, by a share that is none yet, measure in Task 4 | assumed |
| 2,640 Cassandra machines by disk, 2,510 by writes | 10.6 PB ÷ 4 TB; 251M ÷ 100,000 rows/s. Both rates are guesses, none yet: load one machine in Task 4. At 50,000 rows/s, writes decide instead, with 5,020. Losing a zone adds no write to the machines left: each zone holds one copy | assumed |
| 2M post reads/s for pages, in both columns | NFR1's 100,000 searches/s × 20; a backlog adds none, because the feed's messages carry the text | inferred |
| Room for 1.5% of searches to check 10,000 texts | 1,674 machines × 10,000 reads/s (guess; `concepts/capacity-numbers.md` has 50,000 for a relational database) = 16.7M - 2M = 14.7M ÷ 10,000 = 1,470 searches/s of 100,000 | assumed |
| 315M pairs seen at least 40 times in 1.02T words | [3] in `scoping.md`, read there as an extract; the page was unreachable this session | assumed |
| 110T entries an order, 10.6 PB | 315M × 10,000 + 3.6T × 99 × 30%; 110T × 2 × 16 B × 3; the 30% and the 16 B (13 bytes of data: ID 8, bucket 1, `near` 4, plus overhead) are none yet, measure on a sample of posts loaded into Cassandra | assumed |
| 121 bytes an entry in a Redis sorted set | Probe: redis-server 7.0.15, 200 sets of 10,000 entries with 12-byte members, `used_memory` growth ÷ entries = 121.1 (`MEMORY USAGE`: 113.1) | observed |
| 2.4 TB for a million popular terms | 1M × 20,000 × 121 B; the million is none yet, measure from search logs | assumed |
| One Redis server adds about 250,000 entries/s through an "add if the list exists" script | Same probe, scripts of 200 entries, 251,244/s and 253,193/s in two runs; shows that Redis can take every entry and drop what it doesn't hold. 50M ÷ 250,000 = 200 | observed |
| One Redis server reads 1,500 whole lists of 10,000 a second, each in 0.6 ms when idle | `redis-benchmark`, redis-server 7.0.15 on the same 4-core machine, `ZRANGE 0 -1 REV`: 1,540/s with 20 clients, p50 0.63 ms with one; one floor 0.09 ms. 100,000 ÷ 1,500 = 67 | observed |
| One Redis server saves 24,800 lists of 80 KB a second and reads 122,500 pages of 20 IDs | Same machine, `SET` with an expiry and `GETRANGE`; a saved list takes 82 KB of memory. 100,000 saves/s need 5 servers' commands a copy, so memory and network set their number | observed |
| 5.6 PB of posts, likes and request IDs, 1,674 machines, eight clusters | NFR1: 3.6T × 1 KB; (10 likes + 1 request ID) × 3.6T × 50 B (assumed); × 3 ÷ CockroachDB's advised 10 TiB a node, and its 256-node test: https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/performance.md#L38, read 01/01/27. The first draft left out the request IDs | assumed |
| 5 TB a day in Kafka | 86,400 s × (10,000 posts × 1 KB + 42,500 bucket changes × 1 KB of text + 100,000 likes × 50 B) = 5.0 TB; a day is kept, against EC4's hour | assumed |
| Filling loses no entry if writers go to Cassandra first and the list is created before the read | Exhaustive simulation: 3 two-step writes against a 4-step load, 18,900 interleavings: 0 lost; controls: Redis first 8,460, read before create 3,060 | observed |
| A search over several lists misses nothing it owes and repeats nothing, on any page | Simulation `sim2.py`, 150 seeds for each order, phrases of 3 to 5 words, lists of 60, each like landing in each list after its own delay of 1 to 9 ticks, lists read over two ticks while they change, cuts running: 41,375 searches, 285,154 posts owed (in the rarest pair's top 60 whichever recent likes count), 0 missed, 0 repeated, 0 false | observed |
| The simulation can fail | Same run. Round 0's cursor over the live lists: 133 repeated, 272 missed. No second look: 36 missed. Reading downward: 107 missed. Duplicates kept: 421 repeated. First pair's list instead of the lowest floor: 66,019 missed | observed |
| `near` never drops a true match | Simulation, 30 seeds each of 3, 4 and 6 words: 0 lost; without the mark for repeated pairs 814, 95 and 3 lost | observed |
| Reading upward meets a moving post at least once | The new place is written before the old one is deleted, and it lies above: if the old place was read, the post was met; if not, the new place is still ahead | inferred |
| Floors only rise | Counts never fall (out of scope: taking back a like), and NFR4 lets a deleted post keep its place | inferred |
| The list with the lowest floor holds every match that any other pair's list holds | A match contains every pair. If it lies at or above floor r, and floor j is at or below floor r, it lies above floor j, and list j holds every post with pair j above floor j. So EC1's matches in the rarest pair's 10,000 are in list j, and come first in its order | inferred |
| A stale floor can't hide a match | Floors only rise, so a recorded floor is a lower bound. Once the list read has its true floor at or below every other recorded one, it is lowest; any list with a lower recorded floor is read in the second look, in parallel | inferred |
| Deleted places don't slow a list read too far | A deleted place leaves a marker, kept ten days by default (`concepts/cassandra.md`). At 4.25 moves a post, 10,000 posts carry at most about 42,500 if all were recent, under the 100,000 at which Cassandra fails a read: https://github.com/apache/cassandra/blob/22adc0f21c319a5dcea7b0e57b2b6f9f7014c355/conf/cassandra.yaml#L1842, read 01/01/27. 4.25 is an average, so one list can have more | inferred |
| A higher score wins, and integer scores up to 2^53 are exact | Redis `ZADD` page under References, lines 22 and 31, read 01/01/27 | observed |
| A Redis replica can lack confirmed writes | Redis replication page under References, lines 22 to 33, read 01/01/27 | observed |
| Two of three zones on write and read always overlap; the newest timestamp wins; copies go to different racks | Cassandra Dynamo page under References, lines 37 to 43, 198 to 203, 363 to 371, read 01/01/27 | observed |
| A writer can choose a row's timestamp, delete a range, and change one partition's rows in isolation | Cassandra Data Manipulation page under References, lines 360 to 394 and the `BATCH` section, read 01/01/27 | observed |
| The change feed may repeat messages, in any order, but sends each version of a row at least once | CockroachDB Changefeed Messages under References, lines 49 and 130, read 01/01/27 | observed |
| The feed can filter on a row's previous state | CockroachDB CDC Queries under References, lines 46 and 165 to 181, read 01/01/27 | observed |
| One-row reads with a bound on staleness go on without the leader | CockroachDB Follower Reads under References, lines 95 to 114, read 01/01/27 | observed |
| Kafka confirms a like once two copies in two zones hold it | `concepts/kafka.md:14` | observed |
| Edge caches merge equal requests | `concepts/content-delivery-networks.md:25` and `concepts/cache-stampedes.md:14` | observed |
| A database read takes 5 to 30 ms from disk | `concepts/capacity-numbers.md:21` | observed |
| A 10,000-entry read from Cassandra takes 100 ms, and eight in parallel the same | none yet; a guess, measure in Task 4. Past 500 ms another copy is asked | assumed |
| Ten words take 0.84 s, and 3.34 s with a dead machine at every step (NFR5's 5 s) | Floors 30 + list 100 + second look 100 + texts 600 + save 10. Texts: 10,000 over 1,674 machines is 6 each, and about 17 on the fullest by chance; 20 × 30 ms, one after another; 10 MB is 8 ms at 10 Gbit/s. Comparing 90,000 entries took 0.05 ms and scanning 10,000 near-miss texts 2.8 ms (`scan.c`). Five calls in a row × 500 ms | assumed |
| 75 ms for a first page from Redis (NFR2's 500 ms) | List 5 (0.6 measured, plus network), save 10 (under 1 measured, plus 1 to 2 between zones), posts two rounds × 30 | assumed |
| 30 s from a commit to the index | none yet; a target: 5 s of batching twice for likes, the feed's delay, and up to 10 s for another writer to take over; measure in Task 4 | assumed |
| 5.3 TB a copy, 10.6 TB in two zones, 8 GB/s of writes a copy for saved lists | NFR1's peak of 100,000/s × 660 s × 10,000 IDs × 8 B, if every search is a first page, distinct and full. The first draft's 480 TB was wrong by a thousand: at the average rate it is 480 GB. Expired lists wait for Redis's clean-up, up to a quarter of the keys (Redis `EXPIRE` page, https://github.com/redis/redis-doc/blob/1044224477fceacc5af56a636b0a7495d19e533c/commands/expire.md#how-redis-expires-keys, read 01/01/27), so plan a third more | inferred |
| 11 minutes cover EC5's ten | Save, then up to 5 s to answer, 10 s at the edge, 600 s, 5 s for the last page = 620 s, under 660 | inferred |
| Saved-list servers refuse new lists when full, if nothing may be evicted | Redis eviction page, https://github.com/redis/redis-doc/blob/1044224477fceacc5af56a636b0a7495d19e533c/docs/reference/eviction/index.md, line 49, read 01/01/27 | observed |
| Two rivals for counting likes lost | A Redis counter a post: fastest, but a retried like counts twice (FR2). Straight to the database: counted at once, but 10,000 transactions/s queue for one row (EC3) | inferred |
| 3.8 years to load old posts through the feed | 3.6T ÷ (40,000 - 10,000)/s = 120M s | assumed |
| Hello Interview's solution | LLD2 and `scoping.md`'s Evidence; the page was unreachable this session | assumed |

## Revision log

- R0: first draft.
- C1: revised to the staff engineer's correction. A, B, C: the live cursor is gone; the first page matches once, keeps the higher place of a post met twice, and saves the IDs in two zones for 11 minutes before it answers (Overview, API, Data model, Search and Paging with two new diagrams, Alternatives, Failure Modes, Work Breakdown). The 15-minute late cutting is gone; a cut now waits one run of its job, because a list being read must keep its 10,000 (Index Lists). D: the nine lists' 90,000 texts are replaced by one list, the one with the lowest floor, so at most 10,000 texts, 0.84 s or 3.34 s with a dead machine at every step (Search and Paging, Appendix). B's two lists therefore never meet in one result; within a list the higher place stays. E: rates and Cassandra's count by disk and by writes (Estimates, Appendix). F: one table of stores replaces the schema sketch (Data model). G: the reason for every list in Cassandra is stated there. H: the departure from LLD2's order is stated (Posts and Likes). I: EC1 copied from the amendment. Also: request IDs are now counted in CockroachDB's size, Open Question 5 is new, a slow store is left after 500 ms instead of 1 s, and the two rivals for counting likes moved from the Appendix to Evidence for space. The rival that counts places from the top is dropped, also for space. No conflict with a requirement.

## Objection responses

None yet.
