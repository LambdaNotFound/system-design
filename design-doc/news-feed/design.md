# RFC: News Feed

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People want to see what friends and followed Pages posted. Without a feed they visit 388 authors in turn (assumed).

## Problem Statement

Copying posts costs most for the largest Page's 205 million followers; gathering on opening, for a reader's 11,000 authors. The forcing question is how to gather fast enough to copy nothing, without an old friend list meeting a new post.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A person or a Page can publish a text post, which appears in the feeds of that person's friends or that Page's followers. |
| FR2 | A person can open their feed and page back, newest first, through the last 30 days of posts by themselves, their friends and the Pages they follow, though it may end after the 500 that were newest when it opened (assumed). |
| FR3 | Two people who have agreed elsewhere can become friends and either can end it, and a person can follow or unfollow a Page: the authors' posts, older ones included, come into or leave the feeds. |
| FR4 | An author can delete their post, which removes it from every feed. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** At peak, 930,000 pages of 20 posts and 15,000 new posts a second (assumed), 99% of pages load within 500 ms at the server, also counted separately for readers at both limits (6,000 friends, 5,000 Pages, assumed) and first pages after 30 days away. |
| NFR2 | **Freshness.** Once a post, a new friendship or a follow is confirmed, any feed opened or refreshed more than 1 minute later shows what it adds (assumed), and a person's own post is there at once. |
| NFR3 | **Removal.** Once confirmed, a delete, an unfriending or an unfollow takes effect at once in the pages loaded by the person who made it, and within 10 seconds in everyone else's (assumed). |
| NFR4 | **Durability.** Once confirmed, a post, a delete, or a change to a friendship or a follow survives the loss of any one machine or zone. |
| NFR5 | **Availability.** 99.99% of a month's feed pages load and meet NFR2, so 0.01% may not, and 99.99% of other calls succeed (assumed); if a zone is lost or cut off, calls may fail and NFR1 to NFR3 and EC2 lapse for up to 1 minute. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | The fifty largest Pages, with 4.8 billion follows between them, post in the same minute at NFR1's peak, with every zone up: NFR1 to NFR3 still hold, for their posts and everyone else's. |
| EC2 | Posts arrive while someone pages back: for an hour after opening the feed (assumed), they see no post twice and miss none of FR2's posts that had reached it when it opened, except those NFR3 removes. |
| EC3 | Storing works, but a fault keeps changes from reaching the feeds in two or more zones: pages keep loading with what feeds have, as an exception to NFR2, NFR3, EC2 and NFR5's count, publishing still works, and people see their own posts and removals. |
| EC4 | A person unfriends someone and, once that is confirmed, posts: the ex-friend never sees that post, even within NFR3's 10 seconds or during EC3, unless they become friends again. |
| EC5 | A client resends a request within a day (assumed): it never takes effect twice, so no second post appears and nothing removed since comes back, and it isn't refused because an earlier try failed; the same text in a new request is a new post. |

### Out of Scope

- Ranking, ads, suggested posts, Stories, Reels, Groups, audience settings, blocking, muting: FR1 and FR2 need none.
- Likes, comments, sharing, notifications, live updates, search, profile pages.
- Photo and video upload, editing: posts are fixed text (FR1).
- Friend requests, accounts, sign-in: callers bring these.
- Moderation, legal erasure, other regions, region loss.

## Estimates

Loads are assumed (NFR1); the Appendix sizes the machines.

- **Index.** 15,000 posts/s ÷ 2 (average) × 86,400 s × 30 days × 8 B = 155 GB, which fits one server.
- **Gathering.** 930,000 pages/s × 59 µs (probe at a tenth size) = 55 cores, if the index is local.
- **Copying instead.** 3.07 billion feeds × 144 posts ÷ 86,400 s × 2 (peak) = 10.2 million copies/s; EC1 adds 4.8 billion ÷ 60 s = 80 million/s.
- **Hot texts.** 4.8 billion follows ÷ 3.07 billion people × 930,000 = 1.5 million reads/s of EC1's fifty texts, so page servers cache them.

## Proposed Solution

### Overview

This RFC defines a feed gathered on every page load, never stored: a database holds posts and author lists, and every feed server holds 30 days of post times in memory. NFR1's 500 ms, and NFR3's 10 seconds during failover, are untested (Open Questions 1, 2).

*Diagram: three zones; app to page and write servers; writes to CockroachDB; feed servers polling it; page servers to database, feed servers, text cache.*

Deep dives: Post Index (speed) and Page Load (old lists, new posts).

### API

Callers arrive signed in, with the Pages they run. Writes carry a `request_id`; repeats return the first result (EC5). The app stops resending once a newer action touches the same friend or Page.

- `POST /posts` (FR1): `400` if empty or over 10 KB, `403` for someone else's Page.
- `DELETE /posts/{id}` (FR4): `403` unless the author.
- `PUT /friendships/{a}/{b}` (FR3): from the friend-request service. `409` past 6,000.
- `DELETE /friends/{id}`, `PUT` and `DELETE /follows/{page_id}` (FR3): `409` past 5,000.
- `GET /feed?cursor` (FR2): 20 posts; `next`, absent at the end; `stale` during EC3. `503`, never an empty page, on failure.

### Data model and storage

Access patterns: a person's authors, an author's newest posts, changes since T, a request.

```text
people    key: person_id. friends[], pages[]
posts     key: author_id, at. text, deleted, changed_at
          index: bucket, changed_at            (64 buckets, by author)
requests  key: caller_id, request_id. result   (kept 2 days)
```

`at` and `changed_at` are commit times; post IDs are `author_id` plus `at`.

CockroachDB, a SQL database, splits tables into ranges, each copied to three zones; commits need two (NFR4). It offers transactions across people, reads as of a past moment, and failover (NFR5).

### Publishing

One transaction returns the stored result if `request_id` exists, else reads the author's `people` row and inserts post and request. Failed tries leave nothing to block a resend (EC5). Reading `people` puts the post after any confirmed unfriending, which rewrites both rows. Deletes move `changed_at`.

```mermaid
sequenceDiagram
    participant A as App
    participant W as Write server
    participant DB as Database
    participant F as Every feed server
    A->>W: POST /posts, request_id
    W->>DB: look up request_id
    alt already done
        DB-->>W: stored result
        W-->>A: the first post's ID
    else new, or an earlier try failed
        W->>DB: read author's row, insert post and request
        Note over DB: commit held by two zones of three
        DB-->>W: committed, commit time
        W-->>A: post ID
    end
    loop every second
        F->>DB: each bucket's changes since my last T, as of now less 1 s
        DB-->>F: new and deleted posts
        F->>F: apply all, then set applied to T
    end
```

### Post Index

Each feed server holds every author's post times and answers a page alone:

```rust
// 20 newest posts older than `before` and `bound`, and `applied`:
// every change committed before it is in
fn page(&self, authors: &[u64], before: PostId, bound: i64) -> (Vec<PostId>, i64);
```

**Feeding it.** Every second a server takes T, the database's clock less one second, applies each bucket's changes since its last T, read as of T, then sets `applied` to T. Nothing can commit below a time already read, so nothing before T turns up later. Changes show in 3 seconds (NFR2, NFR3).

**Reading it.** Each author's slot holds their newest time, so `page` skips most lists: 3.8 ms at p99 at both limits. Returning readers cost the same (NFR1); EC1 is fifty appends.

**Restarting.** Servers load a neighbor's index or their hourly disk copy, then poll.

**Pros:** posts are written once; new friends need no backfill (FR3). **Cons:** 410 GB a server.

### Page Load

Author lists come current from the database, posts from an index seconds old. A page first fixes a **bound**, past which it shows nobody else's posts:

```text
1. bound: newest `applied` in feed servers' one-second pings;
          later pages: at most the cursor's `opened`
2. database, current: author list; own 20 newest before the cursor
3. feed server: page(list, before, min(bound, its applied))
4. merge with own, keep 20, fetch texts
5. cursor: opened (step 3's limit), last post, count shown
```

```mermaid
sequenceDiagram
    participant A as App
    participant P as Page server
    participant DB as Database
    participant F as Feed server
    participant M as Text cache
    F-->>P: applied, every second
    A->>P: GET /feed, cursor after the first page
    P->>P: 1. fix the bound
    P->>DB: 2. author list, own 20 newest before the cursor
    DB-->>P: both current
    P->>F: 3. page(list, before, bound)
    F-->>P: 20 post IDs, applied
    opt applied over 7 s old, or short of the cursor's opened
        P->>F: ask another server, or in EC3 keep the answer
        F-->>P: 20 post IDs, applied
    end
    P->>P: 4. merge with own, keep 20
    P->>M: texts not held locally
    M-->>P: texts
    opt missing from the cache
        P->>DB: read the posts
        DB-->>P: texts, dropping deleted ones
    end
    P-->>A: 20 posts, 5. cursor
```

```mermaid
sequenceDiagram
    participant A as Alice's app
    participant W as Write server
    participant DB as Database
    participant F as Feed server
    participant P as Page server
    participant B as Bob's app
    B->>P: GET /feed
    Note over P: bound = 12:00:00.0,<br/>newest applied time heard
    P->>DB: Bob's author list and own posts
    DB-->>P: as of 12:00:01.2, Alice still a friend
    A->>W: unfriend Bob
    W->>DB: rewrite both people rows
    DB-->>W: committed at 12:00:01.3
    W-->>A: confirmed
    A->>W: post
    W->>DB: read Alice's row, insert the post
    DB-->>W: committed at 12:00:01.4
    W-->>A: confirmed
    F->>DB: changes since my last T, as of 12:00:01.5
    DB-->>F: Alice's post
    Note over P: slow step, now 12:00:02.6
    P->>F: page(Bob's list, bound 12:00:00.0)
    F-->>P: posts before 12:00:00.0, so not Alice's new one
    P-->>B: 20 posts and a cursor
```

**Unfriend, then post (EC4).** A list read after the confirmation lacks Alice. Otherwise commit times run bound < list read < unfriending < post, so step 3 drops the post, even in EC3. The first gap holds because T trails by a second and database clocks agree within half of one.

**Paging (EC2).** Later pages continue below the last post, on a server whose `applied` has reached `opened`, so arrivals never shift them. Feeds end after 500 posts or 30 days; the index keeps an extra hour.

**Freshness.** Lists and own posts bypass the index, so a person's own changes show at once, even in EC3 (NFR2, NFR3). Pages finish within 2 seconds and skip servers whose `applied` is over 7 old, unless two zones have no fresh one (EC3).

**Pros:** 430,000 modeled pages leaked, repeated and missed nothing; without the bound, 280 posts leaked. **Cons:** every page needs the database.

### Post texts

Texts never change, so any copy is right; the index decides what shows. Memcached, an in-memory key-value cache, holds three days per zone; misses go to the database.

## Alternatives Considered

### Post Index

**Chosen:** All post times in every feed server's memory.

- **Copy posts into stored feeds, merging the largest Pages at read (Twitter).** Pro: opening reads one short list. Con: EC1's Pages and returning readers (NFR1) need this index anyway, and copying saves only 59 µs a page.
- **Split the index over 20 servers (Facebook).** Pro: grows without limit. Con: 20 calls a page, waiting for the slowest (NFR1).

### Page Load

**Chosen:** Current lists from the database, after fixing a bound.

- **Author lists in feed servers' memory.** Pro: no database read. Con: seconds old, so unfollows aren't at once (NFR3).
- **Stamp posts with the list version they need (Google's Zanzibar).** Pro: any copy can serve lists. Con: it may miss this person's own unfollow (NFR3).

### Store

**Chosen:** CockroachDB across three zones.

- **PostgreSQL split by person.** Pro: mature, familiar. Con: friends' databases share no transaction or T (EC4).
- **Cassandra, a key-value store without leaders.** Pro: no failover. Con: no reads as of a past moment, so no T (EC4).

## Failure Modes and Observability

Three failure modes matter:

- **A zone is lost or cut off.** Its servers drop out after three missed pings, ranges elect new leaders, and two zones carry the peak (NFR5).
- **Changes stop reaching the index.** Pages use other zones, or in EC3 the old index.
- **A database range is slow or leaderless.** Its people get `503` after 2 seconds. A stuck change bucket stops T, though other buckets' deletes still apply.

Metrics that track:

- p99 and failures, both-limits and returning readers apart.
- Age of `applied`, alerting at 7 s; test accounts' EC4 leaks.

## Open Questions

1. **Does a page meet 500 ms at p99?** Current design: assumed. If not, add database nodes.
2. **Does a range fail over within 7 seconds?** Current design: assumed. The vendor claims "a few seconds", 20 for a cut link; past 7, some deletes show late (NFR3).
3. **Is the load right?** Current design: assumed. At five daily posts a Page, 580 GB a server.
4. **Where do old posts go?** Current design: assumed they stay, 65 nodes a year.
5. **Is there a deadline, or a crate?** Current design: assumed neither.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Post Index | Full-size probe (NFR1, EC1). | none |
| 2 | Store | Schema, failover test (NFR4, NFR5). | none |
| 3 | Writes | All calls (FR1, FR3, FR4, EC5). | Task 2, **accounts service** (external, identities) |
| 4 | Index feed | Polling, restarts (NFR2, NFR3). | Tasks 1, 2 |
| 5 | Page Load | Bound, cursor, text cache (FR2, EC2, EC3, EC4). | Tasks 3, 4 |

## Appendix

**Index probe.** 312 million authors, 1.74 billion post times, 23 GB, six threads, Core i7-8700B:

| Page | Authors | Mean µs | p99 µs |
| --- | --- | --- | --- |
| Average reader, first | 388 | 46 | 104 |
| Average reader, further back | 388 | 59 | 131 |
| Both limits, first | 11,000 | 999 | 2,097 |
| Both limits, further back | 11,000 | 1,867 | 3,798 |

**Index memory.** 3.2 billion authors × 24 B ÷ 0.8 full = 96 GB; times, 155 GB doubled for spare room = 311 GB; 407 GB of 768.

**Machines at peak.**

| Part | Arithmetic | Count |
| --- | --- | --- |
| Feed servers | 930,000 × (59 + 100 µs a call, assumed) = 148 cores ÷ 0.5 busy = 296 ÷ 48 cores = 7 in two zones | 12, 4 a zone |
| Text cache | 18.6 million/s ÷ 2 zones ÷ 600,000/s each (assumed) = 16; memory: 648 million posts a day × 1 KB × 3 = 1.9 TB | 48, 16 a zone |
| Database, reads | 930,000 × 2 ÷ 3,000/s per vCPU (vendor test) = 620 ÷ 0.6 busy × 1.5 for a lost zone = 1,550 ÷ 32 | 49 |
| Database, year one | (9.5 TB lists + 237 TB posts + 9 TB index) × 3 ÷ 11 TB | 70 |

**Index types.** Readers never lock:

```rust
struct PostIndex { slots: Box<[Slot]>, applied: AtomicI64 }
struct Slot {
    author: u64,
    newest: AtomicI64,
    times: AtomicPtr<Times>, // ascending; replaced whole
}
```

## References

- [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), why nothing commits below a time already read, and clock limits.
- [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), majority commits and failover times.
- [CockroachDB: AS OF SYSTEM TIME](https://docs.cockroachlabs.com/docs/stable/as-of-system-time), reading as of T.
- [CockroachDB: Hash-sharded Indexes](https://docs.cockroachlabs.com/docs/stable/hash-sharded-indexes), why the change index has buckets.
- [How we stress test and benchmark CockroachDB](https://www.cockroachlabs.com/blog/how-we-stress-test-and-benchmark-cockroachdb-for-global-scale/), the read rate per vCPU.
- [Serving Facebook Multifeed](https://engineering.fb.com/2015/03/10/production-engineering/serving-facebook-multifeed-efficiency-performance-gains-through-redesign/), gathering at read from a split index.
- [The Architecture Twitter Uses](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/), stored feeds with large accounts merged at read.
- [Zanzibar](https://www.usenix.org/system/files/atc19-pang.pdf), the "new enemy" problem that EC4 is a case of.
- [FB News Feed](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-news-feed), Hello Interview's hybrid design, the first rival above.
- [Amazon EC2 R8i](https://aws.amazon.com/ec2/instance-types/r8i/), 768 GB machines.
- [Follower reads](../../concepts/follower-reads.md), the concept note on reading from copies.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| 930,000 pages and 15,000 posts a second at peak, 20 posts a page, 6,000 friends and 5,000 Pages | NFR1 | assumed |
| 388 authors and 144 new posts a day per reader; peak is twice the average; 3.07 billion people a month; 1 KB a post | `design-doc/news-feed/scoping.md`, Evidence and the list left to the design | assumed |
| 19.4 billion posts in 30 days, 155 GB of post times | NFR1: 7,500/s × 86,400 × 30 = 19.44 billion; × 8 B = 155.5 GB | assumed |
| 10.2 million copies a second at peak if every post were copied; 80 million more in EC1 | 3.07 billion × 144 ÷ 86,400 × 2 = 10.23 million; EC1: 4.8 billion ÷ 60 | assumed |
| A page costs 59 µs of one core at worst for an average reader, 1.9 ms on average and 3.8 ms at p99 at both limits | A Rust probe run 12/30/26 on a Core i7-8700B, six threads: a hash table of 312 million authors with 1.74 billion post times in 23.3 GB, random authors, 1.2 million average pages and 48,000 at both limits per case. Tested: lookup and merge from memory. Not tested: full size (about 11 times more post times), network calls, updates while reading, server hardware, the atomics and list replacement of the sketch, 100% of authors found by a skewed popularity | observed |
| 55 cores for all pages at peak | 930,000 × 59 µs = 54.9; it assumes a page costs the same at full size | assumed |
| Sixty times the data (5.2 million to 312 million authors) raised a page's cost by about half: 30 to 46 µs for a first page, 41 to 59 µs further back | the same probe at 5.2 million authors | observed |
| Index memory of 407 GB, 583 GB at five daily posts a Page | 3.19 billion × 24 B ÷ 0.8 = 96 GB, plus 2 × 155.5 GB; at five posts a day, (400 million + 615 million) × 30 × 8 B × 2 = 487 GB, plus 96 | assumed |
| A machine with 96 vCPUs (48 cores) and 768 GB can be rented, and larger ones up to 3 TB | [Amazon EC2 R8i](https://aws.amazon.com/ec2/instance-types/r8i/), read 12/30/26 | observed |
| No ex-friend saw a later post, and nothing was repeated or missed, in 434,698 pages; without the bound 280 posts leaked; without the `opened` check 77 were missed | A Python model run 12/30/26: 150 seeded runs, four feed servers, 12 authors, clocks up to 0.25 s off either way, random delays, an unfriending followed at once by a post, and half of a batch visible before `applied` moves. With two servers stuck for 15 s: still no leak, repeat or miss. Not tested: the real database, the 7-second rule, lost zones, own posts | observed |
| A write below the time of an earlier read of the same data is pushed to a later time | [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Timestamp cache, read 12/30/26 | observed |
| A read "as of" a past time sees the database as it stood then; the time may be given in nanoseconds or as a negative interval | [CockroachDB: AS OF SYSTEM TIME](https://docs.cockroachlabs.com/docs/stable/as-of-system-time), read 12/30/26 | observed |
| A transaction can store its own logical time, in the format a past read takes; doing so may raise contention or retries | [CockroachDB: functions.md, `cluster_logical_timestamp`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/docs/generated/sql/functions.md), read 12/30/26 | observed |
| That stored time equals the commit time under serializable isolation | follows from the function fixing the transaction's time, which its docs imply but don't state; settle it with a test in Task 2 that compares it with the row's own version time | assumed |
| The post commits after the unfriending: it reads a row the unfriending wrote | [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer): serializable order, and an uncertain read moves its transaction past the value it met | inferred |
| Database clocks agree within 0.5 s, or the node stops | [cockroach start](https://docs.cockroachlabs.com/docs/stable/cockroach-start), `--max-offset`, default 500 ms; Transaction Layer: a node over 80% of it crashes; both read 12/30/26 | observed |
| A majority of copies must hold a write; the leaseholder serves current reads alone | [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), read 12/30/26 | observed |
| Failover "within a few seconds" for a dead node, under 20 s for a partition between a leaseholder and its followers | the same page, the vendor's own testing | observed |
| 3,000 reads a second per vCPU | [How we stress test and benchmark CockroachDB](https://www.cockroachlabs.com/blog/how-we-stress-test-and-benchmark-cockroachdb-for-global-scale/), read 12/30/26: up to 1 million mostly point reads a second on 21 nodes of 16 vCPUs, rows up to 5 KB; 1,000,000 ÷ 336 = 2,976. Whether all were current reads isn't stated | inferred |
| 11 TB is the most a node should hold | [CockroachDB: Production Checklist](https://docs.cockroachlabs.com/docs/stable/recommended-production-settings), read 12/30/26: 10 TiB | observed |
| 70 nodes after a year, 65 a year for posts alone | 9.5 TB = 3.07 billion × 388 × 8 B; 237 TB = 648 million × 365 × 1 KB; 237 × 3 ÷ 11 = 65; the 9 TB index is 40 B a row | assumed |
| Spreading a time-ordered index over buckets avoids one hot range, and a range query must read every bucket | [CockroachDB: Hash-sharded Indexes](https://docs.cockroachlabs.com/docs/stable/hash-sharded-indexes), read 12/30/26 | observed |
| Three days of texts leave under 0.5% of reads to the database | A simulation run 12/30/26 of the first 40 posts for 200,000 readers, friends lognormal (median 200, mean 338), Pages lognormal (median 20, mean 50): 0.47% older than three days | assumed |
| 600,000 texts a second per cache machine | [memcached blog](https://memcached.org/blog/nvm-multidisk/), read 12/30/26, calls about 500,000 requests a second normal for one machine, and a request here carries one or two texts | assumed |
| 100 µs of core time per feed-server call beyond the merge | none yet; Task 1 measures it | assumed |
| Facebook gathers a feed when it is opened, from about 20 leaf servers that together index all users | [Serving Facebook Multifeed](https://engineering.fb.com/2015/03/10/production-engineering/serving-facebook-multifeed-efficiency-performance-gains-through-redesign/), read 12/30/26 | observed |
| Twitter stored 800 entries a timeline, merged the most-followed accounts at read, and rebuilt absent users' timelines | [The Architecture Twitter Uses](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/), read 12/30/26 | observed |
| Hello Interview's best answer is the same hybrid | [FB News Feed](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-news-feed), read 12/30/26 | observed |
| Applying an old access list to new content is Zanzibar's "new enemy" problem, solved by storing a token with the content | [Zanzibar](https://www.usenix.org/system/files/atc19-pang.pdf), section 2.2, read 12/30/26 | observed |
| Cassandra can't read many partitions as of one past moment, and separate PostgreSQL databases share no snapshot | from memory (*Designing Data-Intensive Applications*, chapters 7 and 9) | assumed |
| A page meets 500 ms at p99 | none yet; a load test at NFR1's peak after Task 5 | assumed |

## Revision log

- R0: first draft.

## Objection responses
