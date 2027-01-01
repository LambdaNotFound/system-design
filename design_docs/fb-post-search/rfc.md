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

