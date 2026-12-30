# RFC: News Feed

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Without a feed, people visit 388 authors in turn (assumed) to see what friends and followed Pages posted.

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

- Ranking, ads, suggested posts, Stories, Reels, Groups, audience settings, blocking, muting, likes, comments, sharing, notifications, live updates, search, profile pages: no FR needs them.
- Photo and video upload, editing: posts are fixed text (FR1).
- Friend requests, accounts, sign-in: callers bring these.
- Moderation, legal erasure, other regions, region loss.

## Estimates

Loads are assumed (NFR1).

- **Index.** 15,000 posts/s ÷ 2 (average) × 30 days × 8 B = 155 GB, which fits one server.
- **Gathering.** 930,000 pages/s × 59 µs (probe at a tenth size) = 55 cores.
- **Copying instead.** 3.07 billion feeds × 144 posts a day × 2 (peak) = 10.2 million copies/s. EC1 adds 4.8 billion in a minute.
- **Database.** 930,000 lists × 1.02 (own posts) + 18.6 million texts × 0.47% cache misses = 1.04 million reads/s. At 625 to 2,976 per vCPU (vendor tests): 70 to 150 nodes.

## Proposed Solution

### Overview

This RFC defines a feed gathered on every page load, never stored: a database holds posts and author lists, and feed servers each hold 30 days of post times in memory. Page speed (NFR1) and removals during failover (NFR3) are untested.

*Diagram: load balancer, three zones; write servers to CockroachDB and cache; feed servers polling it; page servers to all three.*

Deep dives: Post Index (speed), Page Load (old lists, new posts).

### API

Callers arrive signed in, with the Pages they run. Writes carry a `request_id`; repeating a success returns its first result (EC5). Apps stop resending after a newer action on the same friend or Page.

- `POST /posts` (FR1): `text`, optional `page_id`. `400` if empty or over 10 KB, `403` for another's Page.
- `DELETE /posts/{id}` (FR4): `403` unless the author.
- `PUT /friendships/{a}/{b}` (FR3): from the friend-request service; `409` past 6,000.
- `PUT /follows/{page_id}` (FR3): `409` past 5,000.
- `DELETE /friends/{id}`, `/follows/{page_id}` (FR3).
- `GET /feed?cursor` (FR2): 20 posts; `next`, absent at the end; `stale` past 7 seconds old; on failure `503`, never an empty page.

### Data model and storage

Access patterns: a person's authors, an author's newest posts, changes since T, a request.

```text
people    key: person_id. friends[], pages[],
          own_changed_at                     (last own post or delete)
posts     key: author_id, at. text, deleted, changed_at
          index: bucket, changed_at            (64 buckets, by author)
requests  key: caller_id, request_id. result   (kept 2 days)
```

All `at` fields are commit times; post IDs are `author_id` plus `at`.

CockroachDB, a SQL database, splits tables into ranges, each copied to three zones: commits need two (NFR4), and a leader answers current reads. It offers transactions across people, reads as of a past moment, and failover (NFR5). Memcached, an in-memory key-value cache, holds three days of texts per zone, filled at publishing.

### Publishing

Posting is one transaction. Only successes are stored under `request_id`, so no fault or `409` blocks a resend (EC5). It updates the author's `people` row (Pages have none); unfriending rewrites both people's, so a later post commits after it.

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
        W->>DB: set own_changed_at in author's row, insert post and request
        Note over DB: commit held by two zones of three
        DB-->>W: committed, commit time
        W-->>A: post ID
    end
    loop every second
        F->>DB: each bucket's changes since my last T, as of now less 1 s
        Note over DB: a write still open from before T<br/>is moved past T and retries
        DB-->>F: new and deleted posts
        F->>F: apply all, then set applied to T
    end
```

### Post Index

Each feed server holds every author's post times and answers a page alone:

```rust
// 20 newest older than `before` and `bound`; `applied`
fn page(&self, authors: &[u64], before: PostId, bound: i64) -> (Vec<PostId>, i64);
```

**Feeding it.** Every second a server reads each bucket's changes as of T, the database's clock less one second, then sets `applied` to T. Nothing can commit below a time already read, so nothing before T turns up later. Changes show in 3 seconds (NFR2, NFR3). Polls read at high priority: a write still open is moved past T and retries, so it can't hold feeds back.

**Reading it.** Each author's slot holds their newest time, so `page` skips most lists: 3.8 ms at p99 at both limits. Returning readers cost the same (NFR1); EC1 is fifty appends.

**Pros:** posts are written once; new friends need no backfill (FR3). **Cons:** 410 GB a server.

### Page Load

Author lists come current from the database, posts from an index seconds old. So a page first fixes a **bound** and hides others' posts past it:

```mermaid
sequenceDiagram
    participant A as App
    participant P as Page server
    participant DB as Database
    participant F as Feed server
    participant M as Text cache
    F-->>P: applied, every second
    A->>P: GET /feed, cursor after the first page
    P->>P: 1. bound = newest applied heard<br/>(later pages: at most the cursor's opened)
    P->>DB: 2. author list, own_changed_at
    DB-->>P: both current, and the database's time
    P->>F: 3. page(list and self, before, bound)
    F-->>P: 20 post IDs, applied
    opt applied over 7 s old, or short of opened
        P->>F: ask another server, or if none is fresh the freshest
        F-->>P: 20 post IDs, applied
    end
    Note over P: limit = min(bound, applied)
    opt 4. own_changed_at is not below limit
        P->>DB: own 20 newest before the cursor
        DB-->>P: current own posts, replacing the index's
    end
    P->>P: 5. merge, keep 20
    P->>M: texts not held locally
    M-->>P: texts
    opt missing from the cache
        P->>DB: read the posts
        DB-->>P: texts, dropping deleted ones
    end
    P-->>A: 6. posts, cursor = last post, opened<br/>(opened = the first page's limit)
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
    P->>DB: Bob's author list
    DB-->>P: as of 12:00:01.2, Alice still a friend
    A->>W: unfriend Bob
    W->>DB: rewrite both people rows
    DB-->>W: committed at 12:00:01.3
    W-->>A: confirmed
    A->>W: post
    W->>DB: update Alice's row, insert the post
    DB-->>W: committed at 12:00:01.4
    W-->>A: confirmed
    F->>DB: changes since my last T, as of 12:00:01.5
    DB-->>F: Alice's post
    Note over P: slow step, now 12:00:02.6
    P->>F: page(Bob's list, bound 12:00:00.0)
    F-->>P: posts before 12:00:00.0, so not Alice's new one
    P-->>B: 20 posts and a cursor
```

**Unfriend, then post (EC4).** A list read after the confirmation lacks Alice. Otherwise commit times run bound < list read < unfriending < post, so step 3 drops the post, even in EC3. The first gap holds because T trails a second and database clocks agree within half.

**Paging (EC2).** Later pages continue below the last post, on a server whose `applied` has reached `opened`, so arrivals never shift them. Feeds end only at 30 days; the index keeps an extra hour. An author added mid-scroll shows below, and fully after a refresh.

**Freshness (NFR2, NFR3).** When `own_changed_at` shows the index may lack a person's own change, step 4 reads it, even in EC3. Others' removals take at most 9.5 seconds: 7 of index age by the database's own time, 2 to finish the page, 0.5 between database clocks. If none is that fresh, the page uses the freshest (EC3).

**Pros:** 1.1 million modeled pages leaked, repeated and missed nothing. **Cons:** current reads need 150 nodes where first-year storage needs 70 (137 after two years).

## Alternatives Considered

### Post Index

**Chosen:** All post times in every feed server's memory.

- **Copy posts into stored feeds, merging the largest Pages at read (Twitter).** Pro: opening reads one short list. Con: up to 10.2 million copies/s to save 59 µs a page.
- **Split the index over 20 servers (Facebook).** Pro: grows without limit. Con: 20 calls a page, waiting for the slowest (NFR1).

### Page Load

**Chosen:** Current lists from the database, after fixing a bound.

- **Author lists in feed servers' memory, with a token for the version needed (Google's Zanzibar).** Pro: no current read. Con: the person's other devices lack the token and miss an unfollow (NFR3); asking the database costs the read anyway.
- **End after 500 posts shown.** Pro: bounds a scroll. Con: a Page followed mid-scroll pushes original posts past the end (EC2).

### Store

**Chosen:** CockroachDB across three zones.

- **PostgreSQL split by person.** Pro: mature, familiar. Con: friends' databases share no transaction or T (EC4).
- **Cassandra, a key-value store without leaders.** Pro: no failover. Con: no reads as of a past moment, so no T (EC4).

## Failure Modes and Observability

Four failure modes matter:

- **A zone is lost or cut off.** Load balancers drop page servers that fail 15 seconds of checks. Checks read the database, so a zone cut off but alive goes too (NFR5).
- **One bucket stops every feed.** A leaderless change bucket holds back `applied` everywhere: after 7 seconds its deletes show late, after a minute NFR2 breaks for all.
- **A machine is slow.** After 50 ms a page also asks a second feed server or cache copy, for at most 5% of calls. One slow database node of 150 touches 0.7% of pages (NFR1), and a watchdog moves its ranges.
- **The database can't answer.** A leaderless range gives its people `503`. If the zones lose each other, publishing and every feed fail.

Metrics that track:

- p99 and failures, both-limits and returning readers apart.
- Age of `applied`, alerting at 7 s; test accounts' leaks (EC4).

## Open Questions

1. **Does a page meet 500 ms at p99?** Current design: assumed. Task 2 measures reads of 3 KB and 88 KB lists.
2. **Does failover take under 7 seconds?** Current design: assumed, from the vendor's "a few seconds". Longer shows some deletes late (NFR3), where scoping's default was an error.
3. **Is a stored `at` the commit time?** Current design: assumed, from CockroachDB's source. If not, EC4 leaks; Task 2 tests it.
4. **Should feeds fail when the database can't answer?** Current design: assumed yes; old lists would break NFR3.
5. **Are scoping's guesses right?** Current design: assumed: the load, old posts staying (65 nodes a year), no deadline or crate.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Post Index | Full-size probe (NFR1, EC1). | none |
| 2 | Store | Schema; test read rate, failover, slow writes, `at` (NFR4, NFR5). | none |
| 3 | Writes | All calls (FR1, FR3, FR4, EC5). | Task 2, **accounts service** (external, identities) |
| 4 | Index feed | Polling, restarts (NFR2, NFR3). | Tasks 1, 2 |
| 5 | Page Load | Bound, cursor, text cache (FR2, EC2, EC3, EC4). | Tasks 3, 4 |

## Appendix

**Index probe.** 312 million authors, 1.74 billion post times, further back: 388 authors, 59 µs mean, 131 at p99; 11,000 authors, 1,867 and 3,798.

**Index memory.** 3.2 billion authors × 24 B ÷ 0.8 full = 96 GB, plus 155 GB of times × 2 for spare room = 407 GB of 768.

**Restarting.** A feed server loads a disk copy or a neighbor's index, polls from before that copy began, and takes pages once caught up.

**Machines at peak.**

| Part | Arithmetic | Count |
| --- | --- | --- |
| Page servers | 930,000 × 1 ms (assumed) = 930 cores ÷ 0.5 busy ÷ 48 = 39 in two zones | 60, 20 a zone |
| Feed servers | 930,000 × (59 + 100 µs a call, assumed) = 148 cores ÷ 0.5 ÷ 48 = 7 in two zones; one zone alone, 77% busy | 12, 4 a zone |
| Text cache | 18.6 million/s ÷ 2 zones ÷ 600,000/s each (assumed) ÷ 0.6 busy = 26; 648 million posts a day × 1 KB × 3 = 1.9 TB | 78, 26 a zone |
| Database, load | (1.04 million reads ÷ 625 + 60,000 row writes ÷ 250) = 1,900 vCPUs ÷ 0.6 busy × 1.5 for a lost zone ÷ 32 = 149 | 150, 50 a zone |
| Database, year one | (9.5 TB lists + 237 TB posts + 9 TB index) × 3 ÷ 11 TB | 70 |

**Index types.** Readers never lock:

```rust
struct PostIndex { slots: Box<[Slot]>, applied: AtomicI64 } // readers load applied first
struct Slot {
    author: AtomicU64,       // 0 = empty; set last
    newest: AtomicI64,
    times: AtomicPtr<Times>, // replaced whole; freed after its last reader
}
```

## References

- [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), why nothing commits below a time already read, and clock limits.
- [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), majority commits and failover times.
- [CockroachDB: txn.go](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/txn.go), why a stored `at` should equal the commit time.
- [CockroachDB: AS OF SYSTEM TIME](https://docs.cockroachlabs.com/docs/stable/as-of-system-time), reading as of T.
- [CockroachDB: Hash-sharded Indexes](https://docs.cockroachlabs.com/docs/stable/hash-sharded-indexes), why the change index has buckets.
- [How we stress test and benchmark CockroachDB](https://www.cockroachlabs.com/blog/how-we-stress-test-and-benchmark-cockroachdb-for-global-scale/), the read and write rates per vCPU.
- [Serving Facebook Multifeed](https://engineering.fb.com/2015/03/10/production-engineering/serving-facebook-multifeed-efficiency-performance-gains-through-redesign/), gathering at read from a split index.
- [The Architecture Twitter Uses](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/), stored feeds with large accounts merged at read.
- [Zanzibar](https://www.usenix.org/system/files/atc19-pang.pdf), the "new enemy" problem that EC4 is a case of.
- [FB News Feed](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-news-feed), Hello Interview's hybrid design, the first rival above.
- [The Tail at Scale](http://www.barroso.org/publications/TheTailAtScale.pdf), asking a second server when the first is slow.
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
| Under the rules no ex-friend saw a later post, no post was repeated or missed, no removal by others showed after 10 s, and a person's own posts and deletes were right, in 1,112,856 pages | A second Python model, run 12/30/26: 100 seeded runs, 45,651 scrolls to the end, four feed servers, database clocks up to 0.25 s off either way, an unfriending followed at once by a post, 400 follows or new friendships during open feeds, own posts and deletes (missing own posts checked on first pages only), 3% of writes open for 3 s and pushed by polls, one server restarted from an old copy, a 2 s page limit. Not tested: the real database, real load, more than one reader's lists, a bucket's failover, neighbor copies, lost zones, the hourly index margin | observed |
| Each rule is needed | The same model with one rule removed. Ending after a fixed count shown (30 there) missed 35,660 posts; no bound leaked 47 posts to ex-friends; the runs without `own_changed_at`, without pushing slow writes, and with any server in place of the freshest used 20 seeds each: 4,200 own posts missing, 367 posts skipped by the index for good, 70,887 missed in scrolls | observed |
| With one bucket stuck for 15 s, still no leak, repeat or miss, but removals by others show late | The same model, 20 seeds, 209,483 pages: 694 deleted posts shown past 10 s. With two of four servers stuck, none | observed |
| A write below the time of an earlier read of the same data is pushed to a later time | [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Timestamp cache, read 12/30/26 | observed |
| A read "as of" a past time sees the database as it stood then; the time may be given in nanoseconds or as a negative interval | [CockroachDB: AS OF SYSTEM TIME](https://docs.cockroachlabs.com/docs/stable/as-of-system-time), read 12/30/26 | observed |
| A transaction can store its own logical time, in the format a past read takes; doing so may raise contention or retries | [CockroachDB: functions.md, `cluster_logical_timestamp`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/docs/generated/sql/functions.md), read 12/30/26 | observed |
| That stored time equals the commit time under serializable isolation | [CockroachDB: txn.go, `CommitTimestamp`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/txn.go#L542-L564), read 12/30/26: it fixes the time "to ensure that the transaction cannot be pushed to a later timestamp and still commit"; [context.go, `GetClusterTimestamp`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/sql/sem/eval/context.go#L801-L824) calls it for the SQL function. Not run: Task 2 compares the stored time with the row's own version time | inferred |
| A read normally waits for an older unfinished write; a high-priority one pushes the write's time past it | [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Transaction conflicts; [queue.go, `CanPushWithPriority`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/kvserver/txnwait/queue.go#L83-L150); the vendor's own backups read a past time this way, [backup_processor.go](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/backup/backup_processor.go#L504-L507); all read 12/30/26. The grammar lets one transaction set both a priority and a past time, but no page read says they combine: Task 2 tests it | inferred |
| A write pushed that way retries, so it needs to commit within about a second | the write's time is fixed (above) and T trails the clock by one second; a write that keeps taking longer fails after its caller's limit and can be resent (EC5) | inferred |
| The post commits after the unfriending: both write the author's row | [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer): writes to one key are ordered by commit time under serializable isolation | inferred |
| Database clocks agree within 0.5 s, or the node stops | [cockroach start](https://docs.cockroachlabs.com/docs/stable/cockroach-start), `--max-offset`, default 500 ms; Transaction Layer: a node over 80% of it crashes; both read 12/30/26 | observed |
| A majority of copies must hold a write; the leaseholder serves current reads alone | [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), read 12/30/26 | observed |
| Failover "within a few seconds" for a dead node, under 20 s for a partition between a leaseholder and its followers | the same page, the vendor's own testing | observed |
| Between 625 and 2,976 reads a second per vCPU; this design sizes for 625 | [How we stress test and benchmark CockroachDB](https://www.cockroachlabs.com/blog/how-we-stress-test-and-benchmark-cockroachdb-for-global-scale/), read 12/30/26: 400,000/s at 99% reads on 20 nodes of 32 vCPUs = 625; a customer's 3 million point reads/s on 96 nodes of 48 = 651; 1 million mostly point reads/s on 21 nodes of 16 = 2,976. Its social-graph test at 91% reads, 187,000/s on 20 to 30 such nodes, is 195 to 292, with a larger share of writes than here (15,000 posts against 1.04 million reads). None used lists of 3 KB to 88 KB: Task 2 measures it | inferred |
| 250 row writes a second per vCPU | the same page: 160,000/s write-only on 20 nodes of 32 vCPUs | inferred |
| 1.04 million database reads a second | 930,000 × 1.02 = 948,600 lists and own-post reads, plus 930,000 × 20 × 0.47% = 87,420 texts. The 2%: 9,300 people's posts a second, each followed by two of the author's own pages (assumed) | assumed |
| 150 nodes for the load, 70 at the high rate, about 260 if own posts were read on every page | (1,036,020 ÷ 625 + 15,000 × 4 rows ÷ 250) ÷ 0.6 × 1.5 ÷ 32 = 148.3; at 2,976 the load needs 46, so storage's 70 rules; two reads a page: (1,947,420 ÷ 625 + 240) ÷ 0.6 × 1.5 ÷ 32 = 262. Feed servers' polls, 768 range reads a second, are left out | assumed |
| Every design that keeps NFR3's "at once" on all of a person's devices needs one current read a page | NFR3: the server must learn of a change just made on another device, which only a current copy holds | inferred |
| A list read touches one range, so one slow node of 150 touches 1 ÷ 150 = 0.7% of pages | the row is one key; leaders spread evenly (assumed). With a zone down it is 1 ÷ 100 = 1% | assumed |
| Moving leaders off a node is a supported operation | [CockroachDB: Node Shutdown](https://docs.cockroachlabs.com/docs/stable/node-shutdown), read 12/30/26: draining transfers leases to other nodes. The watchdog that triggers it is this design's | observed |
| A second request sent once the first is slow trims the tail for about 5% more load | [The Tail at Scale](http://www.barroso.org/publications/TheTailAtScale.pdf), Hedged requests, read 12/30/26: wait for the 95th-percentile latency first. The 50 ms here is assumed | observed |
| A load balancer can drop servers within 15 seconds | [Application Load Balancer health checks](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html), read 12/30/26: checks every 5 s at least, out after 2 failures or more; if all fail, traffic goes to all | observed |
| 9.5 seconds at most for others' removals | 7 + 2 + 0.5. Both the list read's time and `applied` come from database clocks, so a page server's own clock plays no part; it only times the 2 s | inferred |
| 1 ms of core time a page on a page server | none yet; Task 5 measures it | assumed |
| 11 TB is the most a node should hold | [CockroachDB: Production Checklist](https://docs.cockroachlabs.com/docs/stable/recommended-production-settings), read 12/30/26: 10 TiB | observed |
| 70 nodes for storage after a year, 137 after two, 65 a year for posts alone | 9.5 TB = 3.07 billion × 388 × 8 B; 237 TB = 648 million × 365 × 1 KB; 237 × 3 ÷ 11 = 65; the 9 TB index is 40 B a row; (9.5 + 2 × 246.5) × 3 ÷ 11 = 137 | assumed |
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
- C1: P1: feeds end only at 30 days, and the cursor counts nothing (Page Load, its diagram, Alternatives). P2: `own_changed_at` in `people` removes the second database read from about 98% of pages, and the database is sized at the lower published rate, 150 nodes (Estimates, Data model, Publishing, both flow diagrams, Page Load, Alternatives, Open Question 1, Task 2, Appendix). Notes taken: P3 (Post Index, Failure Modes), P4 (Page Load, Open Question 2), P5 (Open Question 3, now backed by the vendor's source), P6 (Page Load), P7 (Failure Modes), P8 (Appendix), P9 and P10 (Failure Modes), P11 (Alternatives), P12 (API, Publishing, Page Load, Appendix), P15 (Open Question 4). P11 in part: EC1's 80 million copies stay in Estimates, since the rival merges the largest Pages. P13, P14 and P16 to P21 ask for no edit. Also edited: Background, Out of Scope, Overview, References and Evidence; Post texts moved into Data model. No requirement breaks.

## Objection responses
