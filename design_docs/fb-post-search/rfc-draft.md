# RFC: Facebook Post Search

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People read posts in their feed. Nothing finds an older one by its words.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Term** | A lowercase word or neighboring pair, with two **lists** of posts: newest and most liked first. |
| **Bucket** | Likes rounded down to 0, 1, 2, 4, 8... |
| **Floor** | The place of a list's 10,000th post. |

## Problem Statement

Scanning 3.6 PB per search is hopeless. The forcing question is how to keep trillions of index entries fresh to the minute while people page through them.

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
- Results updating on screen: EC5.
- A second region, or losing the only one: later.

## Estimates

All assumed. Writes peak at twice the average; an hour's backlog doubles that (EC4).

| Per second | Peak | With backlog |
| --- | --- | --- |
| List entries | 25M | 50M |
| Cassandra rows, three copies | 125M | 251M |
| Posts read | 2M | 2M |

- **Entries.** 20,000 posts × 199 words and pairs × 2 orders = 8M, plus 85,000 bucket changes (Appendix) × 199 = 17M moves, two Cassandra rows each. An upper bound: floors skip some moves.
- **Machines.** Cassandra 2,640, CockroachDB 1,674, Redis 500.
- **Saved lists.** 100,000/s × 660 s × 80 KB = 5.3 TB a copy; 14 TB for two, expired lists included.

## Proposed Solution

### Overview

This RFC defines two inverted indexes, by time and by likes, holding NFR4's 10,000 posts for every word and pair: all in Cassandra, popular ones also in Redis (LLD2). Each search is matched once and saved. Posts are checked when shown, so deletes never wait for the index.

Two flows share the stores:

```mermaid
flowchart TB
  app(["App"]):::external
  edge("Edge cache<br/>pages for 10 s"):::external

  subgraph region [One region, three zones]
    search("Search service")
    posts("Post service")
    likes("Like service")
    k1[/"Kafka<br/>likes"/]:::store
    counter("Like Counter")
    saved[("Saved lists, Redis<br/>two zones, 11 minutes")]:::store
    db[("CockroachDB<br/>posts and likes, the truth")]:::store
    k2[/"Kafka<br/>changes"/]:::store
    writer("Index writers")
    redis[("Redis<br/>popular lists, two zones")]:::store
    cass[("Cassandra<br/>every list")]:::store
  end

  app -->|search| edge
  edge --> search
  app ==>|post, delete| posts
  app ==>|like| likes
  likes ==> k1
  k1 ==> counter
  counter ==>|new likes,<br/>their number| db
  posts ==>|post or delete| db
  db ==>|change feed| k2
  k2 ==> writer
  writer ==>|new place| cass
  writer ==>|if the list<br/>is there| redis
  search -->|1: one list| redis
  search -.->|1: if Redis<br/>lacks it| cass
  search -->|2: save,<br/>then read| saved
  search -->|3: check 20<br/>posts| db

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers. **Green:** stores. **Gray:** outside.
- **Thick:** writes. **Thin:** searches. **Dashed:** fallback.

Deep dives: Index Lists, where two stores must agree, and Search and Paging, where lists move.

### API

- `POST /posts {request_id, text}`: `201`, `post_id`; a retry returns the same post (FR1).
- `DELETE /posts/{id}`: `204`, even repeated; `403` unless the author's.
- `PUT /posts/{id}/like`: `202`; a repeat changes nothing (FR2). `503` while Kafka is stopped.
- `GET /search?q&sort=newest|likes&cursor`: 20 posts, next cursor, `partial` if some can't be read (FR3, FR4, FR5). `400` unless 1 to 10 words (EC1), `410` once the saved list is gone, `503` after 5 s or over a limit.

### Data model and storage

Access patterns: a post; a like, once; a whole list; 20 saved places.

| Store | Key: contents | Split by | Size | Copies | Role |
| --- | --- | --- | --- | --- | --- |
| CockroachDB `posts` | post_id (time, shard): author_id, request_id, text, deleted, likes, bucket | shard | 3.8 PB | 3 | truth |
| `likes` | post_id, person_id | shard | 1.8 PB | 3 | truth |
| Kafka | post_id: likes, changes | post_id | 5 TB a day | 3 | truth until counted |
| Cassandra `by_time`, `by_likes` | term, (bucket,) post_id, highest first: near | term, part | 3.5 PB | 3 | rebuilt from `posts` |
| Redis | term: both lists, if popular | term, part | 2.4 TB | 2 | rebuilt from Cassandra |
| Saved lists, other Redis servers | list ID: post IDs | list ID | 5.3 TB | 2 | temporary |

CockroachDB (SQL) and Cassandra (sorted within a term) confirm in two of three zones. Cassandra holds every list: Redis replicas can lack confirmed writes (NFR5). The lists are custom-built (LLD1).

### Posts and Likes

Unlike LLD2, posts reach the database before Kafka, a durable log, because deletes must work with Kafka stopped (EC4). One transaction writes a post and its unique `(author_id, request_id)`, whose hash picks the shard that `post_id` carries (FR1).

One transaction inserts up to 10,000 waiting likes of a post and counts the new ones (FR2): at 50 ms per 1,000 (guess), twice EC3's rate. Posts run in parallel, so a hot one delays only itself.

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
    A->>DB: through the Post service: new post with its request_id<br/>in one transaction, or a delete
    DB-->>A: 201 or 204, held in two zones. A retry meets<br/>the same pair and gets the same post_id
    A->>L: PUT like
    L->>K: like (post, person)
    K-->>L: held in two zones
    L-->>A: 202
    K->>C: likes waiting for one post,<br/>up to 10,000
    C->>DB: one transaction: insert new rows,<br/>add their number, set bucket
    DB->>K: change feed: new post, or bucket changed
    K->>W: 5 s of changes, grouped by term
    Note over W,S: a busy term's post goes to one<br/>of its ten parts, each filed, cut<br/>and filled like a term of its own
    W->>S: one write: the new place,<br/>the old one expires in a minute
    S-->>W: two of three zones
    W->>R: same entries, kept only where the list exists
    W->>K: done up to here
```

### Index Lists

Index writers skip places below the recorded floor. A late or repeated change loses: the highest bucket wins, in Cassandra as the write's timestamp.

**Busy terms.** A word in most posts would add 40,000 rows/s to three machines already at 95,000 of a guessed 100,000. So terms in over a tenth of posts keep `by_time` in ten parts (EC4).

**Redis.** A term's lists sit in two zones, so a lost zone adds nothing to Cassandra (NFR5).

```mermaid
sequenceDiagram
    participant S as Search service
    participant R as Redis, one of two copies
    participant C as Cassandra
    participant W as Index writer
    participant DB as CockroachDB
    Note over S,C: Filling, at a term's second search in an hour
    Note over R: a nearly full server takes no new term
    S->>R: create both lists, marked filling
    Note over R: searches use the other copy, or Cassandra
    W->>C: change
    W->>R: same change, kept because the list exists
    Note over R,C: a change ignored before the lists<br/>existed is already in Cassandra
    S->>C: both lists, top 10,000 posts,<br/>by likes one query a bucket
    C-->>S: entries
    S->>R: merge, highest bucket wins, mark ready
    Note over R: dropped after an hour unsearched
    Note over R,DB: Unreachable
    R->>DB: renew the lease, 10 s
    W-xR: changes, refused for 5 s
    W->>DB: mark this server out, no more renewals
    Note over R: lease ends, stops answering
    Note over W: waits 10 s, then goes on without it
    R->>DB: back: start empty
```

**Cutting.** One filed entry in 10,000, at random, has its writer record the list's floor, and delete below it a minute later, after open reads. Floors only rise: deleted posts keep their places (NFR4).

**Pros:** losing Redis loses nothing. **Cons:** popular lists are written three times; cuts read up to five Cassandra entries for each filed.

### Search and Paging

**Finding.** One or two words read one list to its 10,000th post: by likes, one query a bucket, down to the recorded floor, as filling and cuts do. A post moving up meanwhile is met at its old place, kept a minute; the higher one counts. Above the floor, old places belong to posts still higher, so a query meets at most 10,000, plus 10,000 posts.

Three or more words (EC1) read the list with the lowest floor: a match contains every pair, so that list holds every match the others do. Recorded floors lag, so Search compares again.

`near`, one-byte hashes of the two words either side of the pair, settles four words; texts settle repeated pairs and longer phrases.

**Saving (EC5).** Results are stored in two zones first.

**Speed.** One word's first page from Redis: 75 ms of NFR2's 500 at the edge; ten words from Cassandra: 1.0 s, or 3.5 s past five dead machines (NFR5).

**Edge.** Caches keep pages 10 s and merge equal requests (EC2).

**The minute (NFR3).** 30 s to the index (target, 10 for a dead writer), 15 s for a cut-off Redis's lease, 10 s at the edge. Deletes take 20 s.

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
    Note over I: Cassandra answers if the term isn't in Redis,<br/>or both copies are slow or out, up to 15,000 lists/s.<br/>Terms Redis lacks go first. Over the limit: 503
    Note over S,I: a list by likes in Cassandra: its recorded floor,<br/>then one query a bucket, all at once, down to that floor
    alt one or two words
        S->>I: the term's list from the top, 10,000 posts,<br/>or a busy term's ten parts, merged
        I-->>S: post IDs in order
    else ten words, nine pairs
        S->>I: nine floors
        I-->>S: recorded floors. A missing one counts as lowest
        S->>I: the list with the lowest floor, from the top
        I-->>S: up to 10,000 posts, with near
        opt its 10,000th post is above another's floor
            S->>I: those lists too, at most eight
            I-->>S: keep the one that is now lowest
        end
        S->>S: compare near
        opt over four words, or a repeated pair
            S->>DB: texts of what is left, at most 10,000
            DB-->>S: texts, false matches are dropped, unread ones stay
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
    S->>DB: the first 20 posts, unless just read,<br/>from any copy at most 10 s behind, else the leader
    DB-->>S: posts, deleted ones and chance matches are dropped,<br/>which leaves gaps
    S-->>E: page, cursor (list ID, place 20)
    E-->>A: page, cursor
```

A later page:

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
    DB-->>S: posts, deleted ones and chance matches are dropped,<br/>which leaves gaps
    S-->>E: page, cursor (list ID, place 40)
    E-->>A: page, cursor
```

**Pros:** pages can't move. **Cons:** 14 TB of memory.

## Alternatives Considered

### Index Lists

**Chosen:** Every list in Cassandra, popular ones also in Redis.

- **Cassandra alone.** Pro: no filling or leases. Con: a popular word's searches all read three machines (LLD2).
- **One query for all of `by_likes`.** Pro: one, not 31. Con: posts of 1,000 likes leave over 100,000 old places, where Cassandra fails the read (NFR5).
- **No `by_likes` for lists under 10,000 posts.** Pro: Search sorts them, halving the index. Con: reading buckets from `posts` fills CockroachDB at 1,470 searches/s (NFR5); from `by_time`, a writer misjudging when a list fills loses likes (FR5).

### Search and Paging

**Chosen:** One match per search, saved in two zones.

- **A cursor over the live lists.** Pro: nothing stored. Con: a like reaches a phrase's lists at different moments, so posts repeat (EC5).

## Failure Modes and Observability

Five modes:

- **A machine or zone is lost.** Other writers take over within 10 s (target; the defaults miss it).
- **A saved list loses both copies.** Readers get `410`: a known miss of EC5. Full servers refuse more (`503`).
- **A store is slow or busy.** After 500 ms of silence, a call tries another copy, then, for Redis, Cassandra: at most 15,000 lists/s, so index writes keep room. The rest get `503`, as do long phrases when page reads need CockroachDB.
- **The feed stops (EC4).** Searches, posts and deletes go on. With Kafka down, likes fail, unconfirmed and safe to retry (FR2).
- **One of eight CockroachDB clusters is down.** 93% of pages come back `partial`, uncached.

`503`s and `partial` pages count against NFR5.

Metrics that track:

- Index lag, slow and `partial` searches, the longest read, texts read, Redis's share, saved-list memory (alert before it fills).

## Open Questions

1. **How many entries are of rare pairs?** Current design: assumed 30%. Each 10% more adds 3.4 PB.
2. **What is a word?** Current design: assumed Unicode's rules; some languages need a splitter.
3. **Is the write peak twice the average?** Current design: assumed. If higher, the feed grows.
4. **Do a million terms in Redis answer 90% of searches?** Current design: assumed; check search logs early. At 80%, Cassandra's limit must rise.
5. **How many searches check 10,000 texts?** Current design: assumed under 0.9%, the limit with a zone lost. If more, `near` grows.
6. **How many rows/s can a Cassandra machine write?** Current design: assumed 100,000, which leaves no margin while a backlog clears: if less, EC4's hour is missed. At half, 5,020 machines.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Index Lists | Writing, filling, leases, cutting (NFR4, NFR5, LLD1, LLD2). | none |
| 2 | Search and Paging | The two flows (FR3, FR4, FR5, NFR2, EC1, EC2, EC5). | Task 1 |
| 3 | Posts and Likes | Shards, counter, feed (FR1, FR2, EC3). | none |
| 4 | Load test | A zone killed at the peak, list reads at the limit, text checks, a hot post (NFR1, NFR3, NFR5, EC3, EC4). | Tasks 1, 2, 3 |
| 5 | Old posts | Sorted files: the feed needs 3.8 years (NFR4). | Task 1 |

## Appendix

**Index entries.** Google found 315M pairs at least 40 times in 1.02T words; NFR1's posts hold 353 times more, so about as many fill a list:

```text
full lists    315M × 10,000                       =   3T
rare pairs    3.6T posts × 99 pairs × 30%         = 107T  (share assumed)
Cassandra     110T × 2 orders × 16 B × 3          = 10.6 PB
Redis         1M popular terms × 20,000 × 121 B   = 2.4 TB
CockroachDB   3.6 PB + 36T likes × 50 B + 3.6T requests × 50 B = 5.6 PB

Cassandra     10.6 PB ÷ 4 TB = 2,640; 251M ÷ 100,000 rows/s = 2,510 (guesses)
  lists/s     10% of 100,000 searches miss Redis, and half more = 15,000
  zone lost   15,000 × 30,000 entries × 2 copies ÷ 1,760 = 511,000/s
Redis         50M × 2 ÷ 250,000/s + 100,000 ÷ 1,500/s = 467 (measured)
CockroachDB   5.6 PB × 3 ÷ 10 TB = 1,674; tested to 256 a cluster, so eight
```

**Bucket changes.** A post with 1, 2, 4, 8 or 16 likes has changed bucket 1 to 5 times. That curve flattens, so NFR1's average, 10 likes, means at most 4.25.

**Ten words from Cassandra:**

| Step | Work | ms |
| --- | --- | --- |
| Floors | nine rows | 30 |
| Lowest list | 20,000 entries a bucket, at once | 200 (guess) |
| Second look | eight more, in parallel | 200 (guess) |
| Compare | 90,000 posts | under 1 |
| Texts | 10,000, about 20 from one machine | 600 |
| Save | 80 KB, twice | 10 |

Total 1.04 s; with five waits of 500 ms, 3.54. One word: floor 30, list 200 (Redis: 5 for both), save 10, posts 60.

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
| 25M entries/s at the peak, 50M with a backlog; 125M and 251M Cassandra rows/s | Per second on average 3.98M inserts + 8.46M moves = 12.4M entries; rows (3.98M + 2 × 8.46M) × 3 copies = 62.7M, since a move writes one place and makes one expire; × 2 and × 4. None is counted as skipped for lying below a floor, so it is an upper bound: most moves in full lists are skipped, by a share that is none yet, measure in Task 4 | assumed |
| 2,640 Cassandra machines by disk, 2,510 by writes | 10.6 PB ÷ 4 TB; 251M ÷ 100,000 rows/s. Both rates are guesses, none yet: load one machine in Task 4. At 50,000 rows/s, writes decide instead, with 5,020. Losing a zone adds no write to the machines left: each zone holds one copy | assumed |
| 2M post reads/s for pages, in both columns | NFR1's 100,000 searches/s × 20; a backlog adds none, because the feed's messages carry the text | inferred |
| Room for 1.5% of searches to check 10,000 texts, 0.9% with a zone lost | 1,674 machines × 10,000 reads/s (guess; `concepts/capacity-numbers.md` has 50,000 for a relational database) = 16.7M - 2M for pages = 14.7M ÷ 10,000 = 1,470 searches/s of 100,000; with 1,116 machines, 9.2M ÷ 10,000 = 916 | assumed |
| 315M pairs seen at least 40 times in 1.02T words | [3] in `scoping-record.md`, read there as an extract; the page was unreachable this session | assumed |
| 110T entries an order, 10.6 PB | 315M × 10,000 + 3.6T × 99 × 30%; 110T × 2 × 16 B × 3; the 30% and the 16 B (13 bytes of data: ID 8, bucket 1, `near` 4, plus overhead) are none yet, measure on a sample of posts loaded into Cassandra | assumed |
| 121 bytes an entry in a Redis sorted set | Probe: redis-server 7.0.15, 200 sets of 10,000 entries with 12-byte members, `used_memory` growth ÷ entries = 121.1 (`MEMORY USAGE`: 113.1) | observed |
| 2.4 TB a copy for a million popular terms | 1M × 20,000 × 121 B; the million is none yet, measure from search logs | assumed |
| Cassandra takes at most 15,000 list reads/s, 511,000 entries/s a machine with a zone lost | 10% of 100,000 searches/s miss Redis (the share is none yet, measure from search logs), and half more for fills, second looks and Redis's slow spells. A list is 10,000 entries by time and about 50,000 by likes, where `sim7.py`'s lists of ten likes a post average under 30,000 over their life and peak at 61,661; with half the searches each way (assumed), 30,000: 15,000 × 30,000 × 2 copies read = 900M ÷ 2,640 or 1,760 machines = 341,000 or 511,000. At the guess of 10,000 entries in 100 ms for one read, that is 3.4 or 5.1 cores a machine, on top of the writes; Task 4 measures both together | assumed |
| The limit holds when all of Redis slows down | Each Search server keeps its own count of lists it may read from Cassandra a second: 15,000 ÷ the live Search servers. So no central counter is asked, and a stale server count is off for seconds only. A term Redis says it doesn't hold goes first, since nothing else can answer it: 10,000/s at the peak. Calls that timed out on both Redis copies get what is left, 5,000/s at the peak, and the rest `503`. Without the limit, 100,000 lists/s would be 6.7 times the size, and index writes share those machines. After all of Redis is lost, the million terms' two lists need at least 2M ÷ 15,000 = 133 s of the whole limit to come back | inferred |
| One Redis copy isn't enough | A lost zone would move a third of Redis's searches, 30,000/s, to Cassandra, twice its whole limit, so at least 15,000 searches/s would get `503` (NFR5) | inferred |
| A list can be dropped an hour after its last search, however often it is written | Redis `EXPIRE` page, lines 6 to 13 and 46 to 52, https://github.com/redis/redis-doc/blob/1044224477fceacc5af56a636b0a7495d19e533c/commands/expire.md, read 01/01/27: changing a key's value leaves its timeout alone, and asking again renews it. Redis's own least-recently-used eviction wouldn't do: writes count as use. New terms are refused before memory fills, because a full server refuses writes too, which would look like a lost one | observed |
| One Redis server adds about 250,000 entries/s through an "add if the list exists" script | Same probe, scripts of 200 entries, 251,244/s and 253,193/s in two runs; shows that Redis can take every entry and drop what it doesn't hold. 50M × 2 copies ÷ 250,000 = 400 | observed |
| One Redis server reads 1,500 whole lists of 10,000 a second, each in 0.6 ms when idle | `redis-benchmark`, redis-server 7.0.15 on the same 4-core machine, `ZRANGE 0 -1 REV`: 1,540/s with 20 clients, p50 0.63 ms with one; one floor 0.09 ms. 100,000 ÷ 1,500 = 67. With 500 servers and a third lost, each of the 333 left does 100M ÷ 500 ÷ 250,000 = 80% of its writes' limit and 100,000 ÷ 333 ÷ 1,500 = 20% of its reads' | observed |
| One Redis server saves 24,800 lists of 80 KB a second and reads 122,500 pages of 20 IDs | Same machine, `SET` with an expiry and `GETRANGE`; a saved list takes 82 KB of memory. 100,000 saves/s need 5 servers' commands a copy, so memory and network set their number | observed |
| 5.6 PB of posts, likes and request IDs, 1,674 machines, eight clusters | NFR1: 3.6T × 1 KB; (10 likes + 1 request ID) × 3.6T × 50 B (assumed), the request ID being the unique index on `posts`, so 3.6 + 0.2 = 3.8 PB there; × 3 ÷ CockroachDB's advised 10 TiB a node, and its 256-node test: https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/performance.md#L38, read 01/01/27 | assumed |
| A post and its request ID can't come apart | A transaction can't span two clusters. The shard is a hash of (author_id, request_id) alone, so a retry goes to the same cluster, where the unique pair finds the first post or nothing; of two tries at once, one commits and the other reads it. There is no moment between two writes to crash in. Shards are a fixed number, far above eight, and move between clusters whole, posts, likes and index together, so adding a cluster changes no hash. Reads and likes find the shard in `post_id` | inferred |
| 5 TB a day in Kafka | 86,400 s × (10,000 posts × 1 KB + 42,500 bucket changes × 1 KB of text + 100,000 likes × 50 B) = 5.0 TB; a day is kept, against EC4's hour | assumed |
| Filling loses no entry if writers go to Cassandra first and the list is created before the read | Exhaustive simulation: 3 two-step writes against a 4-step load, 18,900 interleavings: 0 lost; controls: Redis first 8,460, read before create 3,060 | observed |
| A search over one or several lists misses nothing it owes and repeats nothing, while posts move between its bucket queries | Simulation `sim6.py`, 60 seeds for each order, phrases of 2 to 5 words, lists of 60, each like landing in each list after its own delay of 1 to 9 ticks. By likes, every bucket is its own query, asked at its own tick of four: in any order, lowest bucket first, or highest first. Old places last 8 ticks after a move; cuts at random (one filed entry in 60) delete 8 ticks later. 64,777 searches, 955,639 posts owed (in the rarest pair's top 60 whichever recent likes count), 0 missed, 0 repeated, 0 false. Later pages read the saved list | observed |
| The simulation can fail | Same run, by likes. Old places deleted at once: 284 missed with buckets in any order, 276 with the highest first; 0 with the lowest first, as expected, since a post only moves to a bucket not read yet. A query that stops at half a list: 35,427 missed. No second look: 2,510 missed. Cuts that delete at once: 1 missed. Duplicates kept: 4,855 repeated. In checkpoint 1's run (`sim2.py`), a cursor over the live lists repeated 133 | observed |
| `near` never drops a true match | Simulation, 30 seeds each of 3, 4 and 6 words: 0 lost; without the mark for repeated pairs 814, 95 and 3 lost | observed |
| A read meets every post it owes, in whatever order its bucket queries run | Say a post is at place p when the read starts. p lasts until a minute after a later move, and a read ends within 5 s, so the query for p's bucket meets it there, and another may meet it higher. If that query stopped before p, or the merged list ends above p, 10,000 others were above p, and likes only move those up, so the post wasn't in the 10,000 (NFR4). A bucket under the recorded floor is never owed, since floors only rise | inferred |
| One write files the new place and makes the old one expire a minute later | The old place is written again with a time to live and a higher timestamp than its first write, in one batch for one partition: Cassandra Data Manipulation page under References, lines 346 to 394 and the `BATCH` section, read 01/01/27 | observed |
| Floors only rise | Counts never fall (out of scope: taking back a like), and NFR4 lets a deleted post keep its place | inferred |
| The list with the lowest floor holds every match that any other pair's list holds | A match contains every pair. If it lies at or above floor r, and floor j is at or below floor r, it lies above floor j, and list j holds every post with pair j above floor j. So EC1's matches in the rarest pair's 10,000 are in list j, and come first in its order | inferred |
| A stale floor can't hide a match | Floors only rise, so a recorded floor is a lower bound, and a list with none recorded counts as lowest. Once the 10,000th post of the list read is at or below every other recorded floor, it is lowest; any list with a lower recorded floor is read in the second look, in parallel. A floor computed from one copy that lacks some changes is only lower | inferred |
| One query for one bucket meets at most 10,000 old places and 10,000 posts, 20,000 entries, at any number of likes | An old place above the floor belongs to a post still above it, and a post has one place in a bucket. Above any bucket whose answer is needed lie fewer than 10,000 posts, or the list would have ended there, so the bucket holds fewer than 10,000 old places. That is true on each copy, since one batch writes the new place and expires the old one. A query stops at 10,000 posts, which are enough alone. `sim7.py`, lists of 10,000 to 1,000,000 posts over ten days, likes heavy-tailed (exponent 1.1 to 5), cuts at random, 120 cases each for 10, 100 and 1,000 likes a post: at most 9,999 old places and 18,883 entries a query. A bucket between the recorded floor and the real one can hold more, 22,100 old places in the same run, but its answer isn't needed, so Search doesn't wait for it and a failure there changes nothing | observed |
| One query for a whole `by_likes` list fails for posts of about 1,000 likes | Same simulation, the control: from the top to the 10,000th post it meets 102,964 old places at 1,000 likes a post, 70,827 at 100, 40,185 at 10. Cassandra fails a query at 100,000 such markers: https://github.com/apache/cassandra/blob/22adc0f21c319a5dcea7b0e57b2b6f9f7014c355/conf/cassandra.yaml#L1842. It counts them for each query apart: https://github.com/apache/cassandra/blob/22adc0f21c319a5dcea7b0e57b2b6f9f7014c355/src/java/org/apache/cassandra/db/ReadCommand.java#L529-L601, both read 01/01/27 | observed |
| A list by likes has at most 31 buckets, and reading by bucket changes no stored key | NFR1's 1 billion people like a post once each (FR2), so buckets are 0 and 2^0 to 2^29. `by_likes` is already sorted by bucket, then post, within a term. 15,000 lists/s, half by likes, × 31 queries × 2 copies ÷ 1,760 machines = 264 queries/s a machine, most of them for empty buckets | inferred |
| All of a list's buckets are asked at once, not one after another | A read meets up to 141,226 entries at 1,000 likes a post (`sim7.py`), 1.4 s one after another at the guessed 100 ms per 10,000. Ten words would take 30 + 1,412 + 1,412 + 600 + 10 = 3.46 s, but 5.96 s with five waits, over NFR5's 5. At once, the largest bucket decides: 200 ms. That needs about ten free cores on a list's machines for a moment; Task 4 measures it | assumed |
| Cuts at random, one for 10,000 filed entries, cost up to five entries read for each filed | A cut reads like a search, about 50,000 entries, from one copy (`sim7.py`: 2.8 entries read for each filed, at 10 and at 1,000 likes a post): at most 5 × 50M = 250M/s ÷ 2,640 = 95,000/s a machine, less by what floors skip, and by time a fifth of that. Lists then hold about 10,000 entries too many: 315M × 2 × 10,000 × 16 B × 3 = 0.3 PB, 3% of the index. A batch cuts a list once. Reads don't depend on cuts, so a late one costs space only. A full pass instead would read 6.3T entries for the full lists alone | assumed |
| Floors skip most moves | `sim4.py`: of a 1% word's changes, 11% to 100% are filed in its first hour and about 1% over its first day. 315M terms × 2 floors × 17 B = 11 GB, which the writers hold in memory | observed |
| Ordering short lists at search time halves the index but lost | Saves 107T × 16 B × 3 = 5.1 PB, so 1,356 machines by disk. Buckets from `posts`: of the 10,000 searches/s that miss Redis, half by likes, 5,000/s, have 14.7M ÷ 5,000 = 2,900 posts each before CockroachDB is full, and phrases' text checks share that room. Buckets kept in `by_time` avoid those reads, but the write bound then decides: (1.99M + 1.69M + 2 × 7.20M + 1.26M) × 3 × 4 = 232M rows/s, 2,320 machines, 12% fewer; and a writer must know exactly when a list fills, where a stale floor now costs only a wasted write. Worth another look if Task 4 shows that floors skip most writes | assumed |
| One post can take 20,000 likes/s, twice EC3's | 1,000 inserts and one update in 50 ms: none yet, a guess from a commit of 5 to 15 ms (`concepts/capacity-numbers.md:22`), measure in Task 4. Batches grow with the queue, so a slow spell is absorbed by fewer, larger commits. Likes are deduplicated by their key, so those replayed after a crash don't count twice; Kafka is marked done only up to the oldest unfinished like, so none is lost | assumed |
| One cluster of eight down touches 93% of pages | 1 - (7/8)^20 = 0.93, posts being spread by hash. A phrase's candidates whose text can't be read stay in the saved list and are checked when shown, as every shown post is read anyway. A repeated first page is a new search | inferred |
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
| A 10,000-entry read from Cassandra takes 100 ms, so a bucket's 20,000 take 200, and other buckets and lists at the same time no longer | none yet; a guess, measure in Task 4, on a list of posts with 1,000 likes too. A copy silent for 500 ms is left for another | assumed |
| Ten words take 1.04 s, and 3.54 s with a dead machine at every step (NFR5's 5 s), at 1,000 likes a post as at ten | Floors 30 + list 200 + second look 200 + texts 600 + save 10. Texts: 10,000 over 1,674 machines is 6 each, and about 17 on the fullest by chance; 20 × 30 ms, one after another; 10 MB is 8 ms at 10 Gbit/s. Comparing 90,000 entries took 0.05 ms and scanning 10,000 near-miss texts 2.8 ms (`scan.c`). Five calls in a row × 500 ms; a dead machine is silent to all the buckets of a list at once, so they cost one wait | assumed |
| One word from Cassandra takes 0.3 s, and 2.3 s with a dead machine at every step, at 1,000 likes a post as at ten | Floor 30 + list 200 + save 10 + posts two rounds × 30 = 300; four calls in a row × 500 ms | assumed |
| 75 ms for a first page from Redis (NFR2's 500 ms) | List 5 (0.6 measured, plus network), save 10 (under 1 measured, plus 1 to 2 between zones), posts two rounds × 30 | assumed |
| 30 s from a commit to the index, 55 s to the reader | 5 s of batching twice for likes, 10 s for the change feed and writing, 10 s for a dead writer's successor; then 15 s to cut off a Redis server (5 refused, 10 of lease) and 10 s at the edge: 30 + 15 + 10 = 55, under NFR3's 60. A target, none yet: measure in Task 4, which kills a zone at the peak. The successor needs no state: with no floors loaded it files entries it could have skipped. The post that waits longest is the first one missed; the feed is built for twice the peak, so the queue only shrinks after it | assumed |
| A successor within 10 s is faster than the products' defaults | Kafka's consumers count as dead after 45 s, and its brokers accept 6 s and more: https://github.com/apache/kafka/blob/3.9.0/clients/src/main/java/org/apache/kafka/clients/consumer/ConsumerConfig.java#L409 and https://github.com/apache/kafka/blob/3.9.0/group-coordinator/src/main/java/org/apache/kafka/coordinator/group/GroupCoordinatorConfig.java#L55. A CockroachDB change feed whose leading node dies waits up to 40 s for that node's session to end and up to 30 s for another to pick the job up: https://github.com/cockroachdb/cockroach/blob/v25.4.0/pkg/sql/sqlliveness/slbase/slbase.go#L20 and https://github.com/cockroachdb/cockroach/blob/v25.4.0/pkg/jobs/config.go#L31, all read 01/01/27. Both must be shortened; if the change feed can't be, a second one led from another zone covers it, since repeats lose | observed |
| No list adds more than 4,000 rows/s to a machine | After a backlog 40,000 posts/s are filed (NFR1's 10,000 × 2 × 2), so a term in under a tenth of posts gets under 4,000, and a tenth of a word in every post is 4,000; 95,000 + 4,000 is under the guessed 100,000. The list by likes of such a term needs no parts: its floor, the 10,000th most liked of billions of posts, skips nearly every change (1% filed for a word in 1% of posts after one day, `sim4.py`, and less later). The ten parts go to ten places on the ring, and in Redis to ten servers | inferred |
| About 94 words, and fewer pairs, are in over a tenth of posts | `hot.py`: if the word of rank r is 0.1/r of all words (the usual rough law for English), 94 words are in over a tenth of 100-word posts, 27 a post. None yet for real posts: count a sample. A term that grows busy, which is rare, is filed both ways for a minute before Search reads the parts: its 10,000 newest arrive in under 10 s | assumed |
| Ten parts give the same answer as one list | Each part keeps its own 10,000 newest, and a post among the term's 10,000 newest is among its part's. `hotsim.py`, 50 seeds, also with most posts in one part: 0 missed; control, parts that keep a tenth each: 68,944 missed. For the lowest floor, the highest recorded floor of the parts counts: each part's floor is at or below the merged list's 10,000th post | observed |
| 5.3 TB a copy, 10.6 TB in two zones, 8 GB/s of writes a copy for saved lists | NFR1's peak of 100,000/s × 660 s × 10,000 IDs × 8 B, if every search is a first page, distinct and full. The first draft's 480 TB was wrong by a thousand: at the average rate it is 480 GB. Expired lists wait for Redis's clean-up, up to a quarter of the keys (Redis `EXPIRE` page, https://github.com/redis/redis-doc/blob/1044224477fceacc5af56a636b0a7495d19e533c/commands/expire.md#how-redis-expires-keys, read 01/01/27), so plan a third more: 10.6 × 4/3 = 14.1 TB | inferred |
| 11 minutes cover EC5's ten | Save, then up to 5 s to answer, 10 s at the edge, 600 s, 5 s for the last page = 620 s, under 660 | inferred |
| Saved-list servers refuse new lists when full, if nothing may be evicted | Redis eviction page, https://github.com/redis/redis-doc/blob/1044224477fceacc5af56a636b0a7495d19e533c/docs/reference/eviction/index.md, line 49, read 01/01/27 | observed |
| Two rivals for counting likes lost | A Redis counter a post: fastest, but a retried like counts twice (FR2). Straight to the database: counted at once, but 10,000 transactions/s queue for one row (EC3) | inferred |
| 3.8 years to load old posts through the feed | 3.6T ÷ (40,000 - 10,000)/s = 120M s | assumed |
| Hello Interview's solution | LLD2 and `scoping-record.md`'s Evidence; the page was unreachable this session | assumed |

## Revision log

- R0: first draft.
- C1: revised to the staff engineer's correction. A, B, C: the live cursor is gone; the first page matches once, keeps the higher place of a post met twice, and saves the IDs in two zones for 11 minutes before it answers (Overview, API, Data model, Search and Paging with two new diagrams, Alternatives, Failure Modes, Work Breakdown). The 15-minute late cutting is gone; a cut now waits one run of its job, because a list being read must keep its 10,000 (Index Lists). D: the nine lists' 90,000 texts are replaced by one list, the one with the lowest floor, so at most 10,000 texts, 0.84 s or 3.34 s with a dead machine at every step (Search and Paging, Appendix). B's two lists therefore never meet in one result; within a list the higher place stays. E: rates and Cassandra's count by disk and by writes (Estimates, Appendix). F: one table of stores replaces the schema sketch (Data model). G: the reason for every list in Cassandra is stated there. H: the departure from LLD2's order is stated (Posts and Likes). I: EC1 copied from the amendment. Also: request IDs are now counted in CockroachDB's size, Open Question 5 is new, a slow store is left after 500 ms instead of 1 s, and the two rivals for counting likes moved from the Appendix to Evidence for space. The rival that counts places from the top is dropped, also for space. No conflict with a requirement.
- R1: answers round 1 and adds D2's wording edits. R1-1: both orders are read from the top to the 10,000th post, an old place outlives its move by a minute, and cuts are triggered by writes (Index Lists, Search and Paging, three of the four flow diagrams, Appendix, two new simulations). R1-2: Redis holds two copies in two zones and drops a term after an hour unsearched; Cassandra's search load is stated (Estimates, Data model, Index Lists, Open Question 4, Appendix). R1-3: the rival and its kill reason are in Alternatives. R1-4: `partial` pages (API, Failure Modes). R1-5: batches of up to 10,000 likes, posts in parallel (Posts and Likes). R1-6: every edit of D2 (Estimates, API, Search and Paging's cons, Failure Modes, Open Question 6, Task 4). Dropped for space: the rivals "split by post" and "read every pair's list", and the arithmetic of the machine counts moved to the Appendix. changes confirmed: R1-1, R1-2, R1-4, R1-5
- R2: answers round 2 and adds D3's wording edits. R2-1: a read by likes meets about 50,000 entries, not 22,000, with no hard bound; the sums for ten words, Cassandra's reads and cuts follow; the failing read at 100,000 entries and its alert are in Failure Modes (Index Lists, Search and Paging, Failure Modes, Appendix, a new simulation). R2-2: one takeover time, 10 s, inside the 30 s to the index (Search and Paging, Failure Modes, Task 4). R2-3: the `requests` table is gone; a unique pair on `posts` picks the shard, so one transaction writes both (Data model, Posts and Likes, first diagram). R2-4: Cassandra takes at most 15,000 list reads/s (API, search diagram, Failure Modes, Open Question 4, Appendix). R2-5: `by_time` of a term in over a tenth of posts has ten parts (Data model, Index Lists, first and third diagrams). D3: A's two edits, C's "measure early" (Open Question 4), E's hot post in Task 4. Dropped for space: the Simulations note in the Appendix and the prose on filling and leases that the diagram already shows. changes confirmed: R2-3, R2-4, R2-5
- C4: revised to D4's correction. B: a list by likes is read from Cassandra with one query a bucket, all at once, down to the recorded floor, by searches, Redis filling and cuts alike, so a query meets at most 10,000 old places and 10,000 posts at any number of likes (Search and Paging, the filling and first-page diagrams, Appendix). Conditions met: posts that move between bucket queries are simulated, 0 missed and 0 repeated, with controls that fail; at 1,000 likes a post, one word takes 0.3 s, or 2.3 s past four dead machines, and ten words 1.04 s, or 3.54 s past five. One after another, ten words would take 5.96 s with five waits, which is why the queries go out at once. No stored key changes. The single query for a whole list moved to Alternatives. Cut: the failing read at 100,000 entries, "failed reads", the 70,000 alert and "no hard bound" (Failure Modes, Search and Paging). C: "target; the defaults miss it" (Failure Modes). F: Open Question 6. Also cut for space: the cost of cutting, now in Evidence only (Index Lists), and a few words in Problem Statement, Index Lists, Search and Paging, Alternatives and Failure Modes. No conflict with a requirement.
- editorial: adopted with corrections. The rewrite kept the meaning everywhere; these are the additions. R3-1: the cost of cuts among the cons (Index Lists). R3-2: CockroachDB's 1,674 machines (Estimates). R3-3: what people do today (Background). Three unclear phrases, settled from Evidence: the 75 ms is a one-word first page from Redis, not a cache hit, out of NFR2's 500 ms, which count at the edge (Search and Paging, Speed); 3.5 is in seconds (same sentence); `post_id` carries the shard, not the hash (Posts and Likes). Cut to pay for the words, each said elsewhere: "so posts are filed under words and pairs", now only in Terminologies and the Overview, with "entries" made "index entries" (Problem Statement); "merged by Search", now only in the first-page diagram (Index Lists, Busy terms); "Longer phrases and repeated pairs need texts", now only in the same diagram (Search and Paging, Finding); "Terms Redis lacks go first", now only in the same diagram (Failure Modes). 1,500 words; Appendix 298.
- E1: E1-1, the exception is back (Search and Paging, Finding). Cut to pay for it and for the diagram's lead-in and legend, each said elsewhere: "a retry finds both", now in the API and the posts and likes diagram (Posts and Likes); "all at once", now in the first-page diagram and the Appendix (Finding); "for 11 minutes", now in the architecture and first-page diagrams, with 660 s in Estimates (Saving). 1,500 words; Appendix 298.
- diagram: embedded (Mermaid, from diagrams/architecture.md), with a lead-in and a two-line legend (Overview). 1,500 words.

## Objection responses

### Round 1

- R1-1: accepted. A read no longer starts at the recorded floor. In both orders it starts at the top and stops at the 10,000th post, so what was added since the last cut is never read, and a list with no floor is read the same way. What made the first draft read upward, a post that moves up behind the read, is closed by letting its old place expire a minute after the move. Simulated: at most 21,810 entries a read, 0 posts missed in 32,476 searches, and 412 missed when old places go at once. Cuts now follow writes: one filed entry in 10,000, at random, causes one, at about two entries read for each one filed, with no pass over 6.3T. Your 185,000 deleted places came from reading up from an old floor; from the top, a read meets only the old places of posts it returns.
- R1-2: accepted. Redis's share is assumed at 90% (Open Question 4). The rest is 167,000 entries/s a Cassandra machine, 250,000 with a zone lost. Redis gets a second copy in another zone, so a lost zone moves no search to Cassandra. A term leaves after an hour without a search, and a nearly full server takes no new one.
- R1-3: accepted: the kill reason is given, the rival isn't adopted. It halves the index. With buckets read from `posts`, 1,470 searches a second of 10,000 posts fill CockroachDB, and phrases need the same room. The stronger form keeps buckets in `by_time`; it saves 12% of the machines under the write bound, and a writer that misjudges when a list fills loses likes, where a stale floor now only wastes a write. Evidence has the sums, and what would reopen it.
- R1-4: accepted. A page shows the posts it can check, says `partial`, and isn't cached; asked again later, it's whole. These count against NFR5.
- R1-5: accepted. 50 ms per 1,000 likes (guess, in Task 4), batches of up to 10,000, so a post takes twice EC3's rate. Different posts of a Kafka partition run in parallel, so the others pass the hot one.
- R1-6: accepted. All six are in: `503` for long phrases over the limit, after page reads; a like's error while Kafka is stopped; `410` as a known miss of EC5; 14 TB with an alert before it fills; 251M as an upper bound; the write rate as Open Question 6, with 5,020 machines at half.

### Round 2

- R2-1: accepted, and the true number is higher than yours. At NFR1's ten likes a post, a list that has just reached 10,000 posts holds up to 52,500 places; `sim5.py` finds up to 50,281 over 120 cases. The RFC says about 50,000, in simulation, with no hard bound. Ten words now take 1.64 s, or 4.14 s past five dead machines, still under NFR5's 5 s. Cuts read up to five entries per one filed. Posts of about 1,000 likes each pass 100,000, where Cassandra fails the read: it's in Failure Modes, counted against NFR5, with an alert at 70,000.
- R2-2: accepted. One takeover time, 10 s, inside the 30 s to the index: 30 + 15 + 10 = 55 s. It's a target. Kafka's and CockroachDB's defaults are slower, so Evidence says what must be shortened and the fallback, and Task 4 kills a zone.
- R2-3: accepted. There is no longer an order of two writes. The request ID is a column of `posts`, unique with the author, and the hash of that pair picks the shard. One transaction in one cluster writes both, so a crash leaves both or neither, and a retry goes to the same cluster and finds the post or creates it. `post_id` carries the shard for reads and likes.
- R2-4: accepted. Search sends Cassandra at most 15,000 list reads/s, each Search server holding its share, and that is what Cassandra is sized for, with a zone lost. Terms that Redis says it lacks go first; calls that timed out on both Redis copies get the rest of the limit, then `503`, counted against NFR5.
- R2-5: accepted. A term in over a tenth of posts keeps `by_time` in ten parts, each with its own 10,000 newest, merged by Search. So no list adds over 4,000 rows/s to a machine: 99,000 with the 95,000 share, against the guessed 100,000. `by_likes` needs no parts, since its floor skips nearly every change of such a term.

### Round 3, Unaddressed

- R3-1: accepted. Index Lists' cons now say that cuts read up to five Cassandra entries for each one filed. Evidence keeps the share a machine, 95,000/s at most, and Open Question 6 says there is no write margin while a backlog clears.
- R3-2: accepted. Estimates' machine line has CockroachDB's 1,674, from the Appendix.
- R3-3: accepted. Background says what people do today: they read posts in their feed, and can't find an older one by its words. It stays at two sentences, for the word budget.

### Editorial check 1

- E1-1: accepted. Finding now says that `near` settles four words, and that texts settle repeated pairs and longer phrases, as the first-page diagram does (EC1).
