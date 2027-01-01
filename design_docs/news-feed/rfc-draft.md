# RFC: News Feed

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Without a feed, people visit 388 authors in turn (assumed) to see what friends and Pages posted.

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
- Friend requests, accounts, sign-in: callers bring these. Moderation, legal erasure, other regions, region loss.

## Estimates

Loads are assumed (NFR1).

- **Index.** 15,000 posts/s ÷ 2 (average) × 30 days × 8 B = 155 GB, which fits one server.
- **Gathering.** 930,000 pages/s × 59 µs (probe) = 55 cores, so nothing is copied.
- **Database.** 930,000 lists × 1.02 (own posts) + 18.6 million texts × 0.47% cache misses = 1.04 million reads/s. The vendor's tests give 195 to 2,976 per vCPU; at 625, its rate for 99% reads: 150 nodes.

## Proposed Solution

### Overview

This RFC defines a feed gathered on every page load, never stored: a database holds posts and author lists, and each feed server 30 days of post times in memory. Page speed (NFR1) and EC4's commit times are untested.

A page gathers from three places:

```mermaid
flowchart TB
  apps(["Apps"]):::external

  subgraph region [Three zones]
    pages("Page servers ×60<br/>20 in every zone")
    writes("Write servers<br/>in every zone")
    feeds("Feed servers ×12<br/>4 in every zone<br/>30 days of all post<br/>times in memory")
    cache[("Memcached ×78<br/>26 in every zone<br/>3 days of texts")]:::store
    db[("CockroachDB ×150<br/>posts, author lists<br/>a copy in every zone")]:::truth
  end

  apps -->|GET /feed| pages
  apps -->|"posts, deletes,<br/>friends, follows"| writes
  pages -->|"20 newest<br/>post IDs"| feeds
  pages -->|"author list,<br/>own changes"| db
  pages -->|"texts,<br/>delete marks"| cache
  writes -->|"texts, delete<br/>marks"| cache
  writes ==>|every change| db
  feeds -.->|"poll changes,<br/>every second"| db

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef truth fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers; **green:** stores; **gray:** callers.
- **Thick:** the database and its writes; **dashed:** polling.
- Boxes span all zones; texts and marks reach every zone's cache.

Deep dives: Post Index (speed), Page Load (correctness).

### API

Callers bring the Pages they run. Writes carry a `request_id`; repeating a success returns its first result, and failures aren't stored (EC5). Apps stop resending after a newer action on the same friend or Page.

- `POST /posts` (FR1): `text`, optional `page_id`. `400` if empty or over 10 KB, `403` for another's Page.
- `DELETE /posts/{id}` (FR4): `403` for another's post.
- `PUT /friendships/{a}/{b}` (FR3): from the friend-request service; `409` past 6,000.
- `PUT /follows/{page_id}` (FR3): `409` past 5,000.
- `DELETE /friends/{id}`, `/follows/{page_id}` (FR3).
- `GET /feed?cursor` (FR2): up to 20 posts; a signed `next`, absent only at the end; `stale` past 7 seconds; `503` on failure; `429` past 60 pages a minute older than three days.

### Data model and storage

Access patterns: a person's authors, an author's newest posts, changes since T, a request.

```text
people    key: person_id. friends[], pages[],
          own_changed_at                     (last own post or delete)
          page_deleted_at                    (last delete for a Page)
posts     key: author_id, at. text, deleted, changed_at
          index: bucket, changed_at            (64 buckets, by author)
requests  key: caller_id, request_id. result   (kept 2 days)
```

All `at` fields are commit times; post IDs are `author_id` plus `at`.

CockroachDB, a SQL database, splits tables into ranges, each copied to three zones: commits need two (NFR4), and a leader, replaced if lost (NFR5), answers current reads. Memcached, an in-memory cache, holds three days of texts per zone.

### Publishing

Posts and unfriendings both write the author's `people` row, so a post made later commits later.

```mermaid
sequenceDiagram
    participant A as App
    participant W as Write server
    participant DB as Database
    participant M as Every zone's text cache
    participant F as Every feed server
    A->>W: POST /posts, request_id
    W->>DB: look up request_id
    alt already done
        DB-->>W: stored result
        W-->>A: the first post's ID
    else new, or an earlier try failed
        W->>DB: set own_changed_at in author's row (Pages have none),<br/>insert post and request
        Note over DB: commit held by two zones of three
        DB-->>W: committed, commit time
        W->>M: text
        W-->>A: post ID
    end
    A->>W: DELETE /posts/{id}, request_id
    W->>M: mark deleting (check the database), for a minute,<br/>skipping a cache that doesn't answer
    W->>DB: set deleted, changed_at, insert request, and in the caller's row<br/>own_changed_at, or page_deleted_at for a Page's post
    DB-->>W: committed
    W->>M: mark deleted (filling never replaces a mark)
    W-->>A: confirmed
    loop every second
        F->>DB: each bucket's changes since my last T, as of now less 1 s
        Note over DB: a write still open from before T<br/>is moved past T and retries
        DB-->>F: new and deleted posts
        F->>F: apply all, then set applied to T
    end
```

### Post Index

Each feed server answers alone, from a hash table:

```rust
struct Slot {
    author: AtomicU64,       // set last
    newest: AtomicI64,
    times: AtomicPtr<Times>, // sorted; replaced whole, no locks
}
fn page(authors, before, bound) -> (Vec<PostId>, Time); // 20 newest, applied
```

**Feeding it.** Each second's poll reads as of T, a second behind the database's clock; nothing can commit below a time already read. High-priority polls move open writes past T, so slow writes can't hold feeds back. Changes arrive within 3 seconds.

**Reading it.** A first page skips authors whose `newest` can't make the 20: at both limits it opens 168 of 11,000 lists. Further back, `newest` rules out few, so a page searches 6,973 lists, in 3.8 ms at p99 (NFR1). Returning readers cost no more; EC1 is fifty appends.

**Pros:** new friends need no backfill (FR3). **Cons:** 410 GB a server.

### Page Load

Author lists are current, the index seconds old. So a page first fixes a **bound** and hides others' posts past it:

```mermaid
sequenceDiagram
    participant A as App
    participant P as Page server
    participant DB as Database
    participant F as Feed server
    participant M as Text cache
    loop every second
        P->>F: applied? (asked of every feed server)
        F-->>P: applied, once caught up
    end
    A->>P: GET /feed, cursor after the first page
    P->>P: 1. bound = oldest applied in the group<br/>of fresh feed servers (later pages: the cursor's opened)
    P->>DB: 2. author list, own_changed_at, page_deleted_at
    DB-->>P: all current, and the database's time<br/>(an author added mid-scroll shows from here down)
    P->>F: 3. page(list and self, before, bound)<br/>to a random server of the group
    F-->>P: up to 20 post IDs, applied<br/>(also raises what this page server has heard)
    opt applied short of bound
        P->>F: ask others. If none has reached it,<br/>use the furthest along (EC3)
        F-->>P: up to 20 post IDs, applied
    end
    Note over P: limit = min(bound, applied)
    opt 4. own_changed_at is not below limit: the index may<br/>lack the reader's own changes (NFR2, NFR3, EC3)
        P->>DB: own 20 newest before the cursor,<br/>within 30 days
        DB-->>P: current own posts, replacing the index's
    end
    opt also 4. page_deleted_at is not below limit:<br/>the reader just deleted for a Page (NFR3, EC3)
        P->>DB: which of step 3's Page posts are deleted?<br/>(at most 20, read now, no held answers)
        DB-->>P: the deleted ones, which are dropped<br/>(no answer: 503)
    end
    P->>P: 5. merge, keep 20, none older than<br/>the floor: the last ID of a full 20 from step 3
    Note over P: cursor = last post kept, even if step 7 drops it<br/>as deleted, or the floor if under 20.<br/>No cursor if step 3 also gave under 20
    P->>M: 6. texts not asked for in the last 5 s
    M-->>P: texts and delete marks
    opt missing or deleting
        P->>M: if missing, ask the other zones
        P->>DB: still missing, or deleting: read the post,<br/>one read for all waiting pages
        DB-->>P: text, or deleted (no answer: 503)
    end
    P-->>A: 7. posts not deleted, cursor,<br/>opened = the first page's limit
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
    Note over P: bound = 12:00:00.0,<br/>oldest applied in the group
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

**Paging (FR2, EC2).** Later pages keep `opened` as their bound, so arrivals never shift them; feeds end only at 30 days. Step 5's floor stops an old own post jumping past unseen ones.

**Choosing servers (EC2, EC3).** A page's group is every feed server within 3 seconds of the freshest, or else the four freshest, enough for the peak. With its oldest `applied` as the bound, any member can serve later pages.

**Deletes (NFR3).** A failover can hide a delete from the index for 20 seconds, so a delete first marks the post in every zone's cache, and pages drop marked posts. Others see one for at most 7 seconds: 5 in a page server's copy and 2 finishing the page. A cache that doesn't answer is skipped, so deletes work (NFR5); the index then removes the post in under 10 seconds. Both faults together make it late. Whoever deletes a post, even a Page's, sees it gone at once, even in EC3: deleting even an already deleted post stamps their row, read on every page, and step 4 asks the database.

**Unfinished deletes.** A write server dying midway leaves "deleting" for a minute, longer than a delete may run. Each page server asks the database once and shares the answer for 5 seconds: 60 servers ÷ 5 = 12 reads a second, even for the hottest post.

**Pros:** 1.5 million modeled pages leaked, repeated and missed nothing. **Cons:** 150 database nodes; deletes wait for caches.

## Alternatives Considered

### Post Index

**Chosen:** All post times in every feed server's memory.

- **Copy friends' posts into stored feeds, merging Pages at read (Twitter).** Pro: opening merges 50 authors, not 388. Con: 3.1 million copies/s and backfills (FR3) save at most 55 cores; pages still need the current list (EC4).
- **Split the index over 20 servers (Facebook).** Pro: grows without limit. Con: 20 calls a page, waiting for the slowest (NFR1).

### Page Load

**Chosen:** Current lists from the database, after fixing a bound.

- **Author lists in feed servers' memory, with a version token (Zanzibar).** Pro: no current read. Con: the person's other devices lack the token and miss an unfollow (NFR3).

### Store

**Chosen:** CockroachDB across three zones.

- **PostgreSQL split by person.** Pro: mature, familiar. Con: friends' databases share no transaction or T (EC4).

## Failure Modes and Observability

Five failure modes matter:

- **A zone or a page server is cut off.** Load balancers drop page servers that can't reach the database and four feed servers for 15 seconds (NFR2, NFR5).
- **One bucket stops every feed.** A leaderless change bucket holds back `applied` everywhere until failover, within 20 seconds (untested), so posts show within 28 (NFR2).
- **A zone's cache returns empty.** Its 6.2 million misses/s go to the other zones' caches, sized for that, and at most 400,000 to the database; pages past that fail.
- **A machine is slow.** After 50 ms a page asks a second cache copy or feed server, for at most 5% of calls, and stops choosing a slow feed server. Ranges move off a slow database node (NFR1).
- **The database can't answer.** A leaderless range gives its people `503`; if the zones lose each other, everything fails.

Metrics that track:

- p99 and failures, by NFR1's reader groups.
- Age of `applied`, alerting at 7 s, and missed marks, urgent together (NFR3); test accounts' leaks (EC4).
- Writes moved or failed (NFR5).

## Open Questions

1. **Does a page meet 500 ms at p99?** Current design: assumed. Below 300 reads/s per vCPU, the store choice reopens.
2. **Is a stored `at` the commit time, and can high-priority polls read the past?** Current design: assumed. If not, EC4 leaks or slow writes delay feeds.
3. **Should feeds fail when the database can't answer?** Current design: assumed yes; old lists would break NFR3.
4. **Are scoping's guesses right?** Current design: assumed: the load, keeping old posts, no deadline or crate.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Post Index | Full-size probe (NFR1, EC1). | none |
| 2 | Store | Schema; test list reads, failover, polls, `at` (NFR4, NFR5). | none |
| 3 | Writes | All calls (FR1, FR3, FR4, EC5). | Task 2, **accounts service** (external, identities) |
| 4 | Index feed | Polling, restarts (NFR2, NFR3). | Tasks 1, 2 |
| 5 | Page Load | Bound, cursor, text cache (FR2, NFR3, EC2, EC3, EC4). | Tasks 3, 4 |

## Appendix

**Index probe.** 312 million authors, 1.74 billion post times, further back: 388 authors, 59 µs mean, 131 at p99; 11,000 authors, 1,867 and 3,798.

**Copying friends' posts.** 3.07 billion feeds × 44 a day × 2 (peak) = 3.1 million copies/s.

**Index memory.** 3.2 billion authors × 24 B ÷ 0.8 full = 96 GB, plus 155 GB × 2 (spare room) = 407 GB of 768. An extra hour serves open feeds.

**Restarting.** A feed server loads a disk copy or a neighbor's index, polls from before it, and joins once caught up.

**500-post ending.** Bounds a scroll, but a mid-scroll follow pushes posts out (EC2).

**Cassandra.** A leaderless store: no failover, but no reads as of T (EC4).

**Machines at peak.**

| Part | Arithmetic | Count |
| --- | --- | --- |
| Page servers | 930,000 × 1 ms (assumed) = 930 cores ÷ 0.5 busy ÷ 48 = 39 in two zones | 60, 20 a zone |
| Feed servers | 930,000 × (59 + 100 µs a call, assumed) = 148 cores ÷ 0.5 ÷ 48 = 7 in two zones; one zone alone, 77% busy | 12, 4 a zone |
| Text cache | 18.6 million/s ÷ 2 zones ÷ 600,000/s each (assumed) ÷ 0.6 busy = 26; 648 million posts a day × 1 KB × 3 = 1.9 TB | 78, 26 a zone |
| Database, load | (1.04 million reads ÷ 625 + 60,000 row writes ÷ 250) = 1,900 vCPUs ÷ 0.6 busy × 1.5 for a lost zone ÷ 32 = 149 | 150, 50 a zone |
| Database, year one | (9.5 TB lists + 237 TB posts + 9 TB index) × 3 ÷ 11 TB | 70 |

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
| 388 authors and 144 new posts a day per reader; peak is twice the average; 3.07 billion people a month; 1 KB a post | `design_docs/news-feed/scoping-record.md`, Evidence and the list left to the design | assumed |
| 19.4 billion posts in 30 days, 155 GB of post times | NFR1: 7,500/s × 86,400 × 30 = 19.44 billion; × 8 B = 155.5 GB | assumed |
| 3.1 million copies a second at peak if friends' posts are copied and Pages merged at read; 10.2 million if every post were | 3.07 billion × 44 ÷ 86,400 × 2 = 3.13 million; × 144, 10.23 million. The 44 and the 144 are scoping's | assumed |
| Copying friends' posts saves at most 55 cores | 930,000 × 59 µs is the whole merge, and the 50 Pages still need one. At 600,000 writes a second per machine (assumed), three copies of each feed and 60% busy, 3.13 million copies need 26 machines. A page still reads its current list: NFR3's "at once" on every device, and EC4 | assumed |
| A page costs 59 µs of one core at worst for an average reader, 1.9 ms on average and 3.8 ms at p99 at both limits | A Rust probe run 12/30/26 on a Core i7-8700B, six threads: a hash table of 312 million authors with 1.74 billion post times in 23.3 GB, random authors, 1.2 million average pages and 48,000 at both limits per case. At both limits a first page opened 168 lists and one further back, at a random point in the first 15 days, 6,973. Tested: lookup and merge from memory. Not tested: full size (about 11 times more post times), network calls, updates while reading, server hardware, the atomics and list replacement of the sketch, 100% of authors found by a skewed popularity | observed |
| 55 cores for all pages at peak | 930,000 × 59 µs = 54.9; it assumes a page costs the same at full size | assumed |
| Sixty times the data (5.2 million to 312 million authors) raised a page's cost by about half: 30 to 46 µs for a first page, 41 to 59 µs further back | the same probe at 5.2 million authors | observed |
| Index memory of 407 GB, 583 GB at five daily posts a Page | 3.19 billion × 24 B ÷ 0.8 = 96 GB, plus 2 × 155.5 GB; at five posts a day, (400 million + 615 million) × 30 × 8 B × 2 = 487 GB, plus 96 | assumed |
| A machine with 96 vCPUs (48 cores) and 768 GB can be rented, and larger ones up to 3 TB | [Amazon EC2 R8i](https://aws.amazon.com/ec2/instance-types/r8i/), read 12/30/26 | observed |
| Under the rules no ex-friend saw a later post; no post was repeated or missed; no delete by others showed after 10 s; own posts and deletes were right; and nothing past the window showed, in 772,391 pages, and in 718,505 more with every feed server's polls stuck for 20 s | A fourth Python model, run 12/30/26: 100 seeded runs of each, 45,574 scrolls to the end in pages of three. Four feed servers (groups of at least two), three page servers that each lose a fifth of their questions, database clocks up to 0.25 s off either way, an unfriending followed at once by a post, follows and new friendships during open feeds, own posts and deletes, deletes that mark three caches first, 3% of writes open for 3 s and pushed by polls, one server restarted from an old copy, a 2 s page limit, a 45 s window in place of 30 days. In the first set no first page lacked a post over 12 s old. A page past the 2 s limit is retried and counted apart: 1,462 and 3,117. Not tested: the real database or cache, real load, more than one reader's lists, lost zones, the cap on database text reads, a page server cut off from everything | observed |
| Each round 1 rule is needed | The same model with one rule removed, 20 seeds each, in about 145,000 to 165,000 pages. Setting the cursor after dropping deleted texts missed 87 posts; own posts without the 30-day limit showed 21,457 too old; without the floor, 5,709 missed. With polls stuck 20 s: no marks, 1,440 deleted posts shown past 10 s; marks set only after the commit, one write server in ten dying between, 222; filling that may replace a mark, 39; texts held 12 s instead of 5, 27 | observed |
| Earlier rules are still needed | The third model, 12/30/26, 20 seeds unless said: ending after a fixed count shown (30 there) missed 7,705 posts; no bound leaked 40 posts to ex-friends (100 seeds); without `own_changed_at`, 4,156 own posts missing; without pushing slow writes, 258 posts skipped by the index for good. Not rerun on the fourth | observed |
| Marks and the index cover each other | The fourth model, 20 seeds each: a tenth of marks lost with polls working, no late delete in 159,007 pages; a tenth lost and polls stuck, 132 late in 147,538 | observed |
| A page server that hears no answers to its own questions recovers from page answers | The same model, 20 seeds, one page server of three deaf for 37 s: 9,156 posts over 12 s old missing from first pages when only the questions count, none when page answers count too | observed |
| A later page's bound is `opened` itself | The third model, 100 seeds: with the smaller of `opened` and what this page server had heard, 8 posts were missed; none with `opened`. The bound stays below the list read (EC4), since `opened` was already below the first page's. A changed `opened` could undo that, so the cursor is signed | observed |
| With the group's oldest `applied` as the bound, almost any member can serve a later page | The fourth model, polls stuck 20 s: 222 second questions in 718,505 pages, against 17,619 in 147,662 when the bound is the newest heard | observed |
| Four feed servers carry the peak | 930,000 × 159 µs = 148 cores; ÷ (4 × 48) = 77%. A simulation run 12/30/26 of the choice alone, 12 servers, 200,000 pages a case. Busiest server, and age of the bound: normal, 26%, 2 s; polls stuck 20 s, 26%, 21 s; all stopped a minute ago, 26%, 61 s; one or two still fresh, 77%, 60 s; a zone gone and the rest stopped, 39%, 61 s; one an hour behind, 28%, 61 s, with that one unused. So in EC3 a zone with fewer than four fresh servers serves the older view. Not tested: queues, or a server failing at the same time | observed |
| Fewer than four servers within 3 s of the freshest means EC3, or a lost zone | 12 servers, four a zone: at least nine are behind, so all three zones have one; with a zone lost, at least five of eight, so both others do. A stuck bucket stops all alike, so all stay in the group | inferred |
| One slow feed server of 12 would keep 3.3% of pages slow | 1 ÷ 12 = 8.3% of calls, less the 5% that may ask twice; NFR1 allows 1%. One cache machine of 26 in a zone is 3.8%, inside the 5% | inferred |
| A write below the time of an earlier read of the same data is pushed to a later time | [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Timestamp cache, read 12/30/26 | observed |
| A read "as of" a past time sees the database as it stood then; the time may be given in nanoseconds or as a negative interval | [CockroachDB: AS OF SYSTEM TIME](https://docs.cockroachlabs.com/docs/stable/as-of-system-time), read 12/30/26 | observed |
| A transaction can store its own logical time, in the format a past read takes; doing so may raise contention or retries | [CockroachDB: functions.md, `cluster_logical_timestamp`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/docs/generated/sql/functions.md), read 12/30/26 | observed |
| That stored time equals the commit time under serializable isolation | [CockroachDB: txn.go, `CommitTimestamp`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/txn.go#L542-L564), read 12/30/26: it fixes the time "to ensure that the transaction cannot be pushed to a later timestamp and still commit"; [context.go, `GetClusterTimestamp`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/sql/sem/eval/context.go#L801-L824) calls it for the SQL function. Not run: Task 2 compares the stored time with the row's own version time | inferred |
| A read normally waits for an older unfinished write; a high-priority one pushes the write's time past it | [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Transaction conflicts; [queue.go, `CanPushWithPriority`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/kvserver/txnwait/queue.go#L83-L150); the vendor's own backups read a past time this way, [backup_processor.go](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/backup/backup_processor.go#L504-L507); all read 12/30/26. The grammar lets one transaction set both a priority and a past time, but no page read says they combine: Task 2 tests it | inferred |
| A write pushed that way retries, so it needs to commit within about a second | the write's time is fixed (above) and T trails the clock by one second; a write that keeps taking longer fails after its caller's limit and can be resent (EC5) | inferred |
| The post commits after the unfriending: both write the author's row | [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer): writes to one key are ordered by commit time under serializable isolation | inferred |
| Database clocks agree within 0.5 s, or the node stops | [cockroach start](https://docs.cockroachlabs.com/docs/stable/cockroach-start), `--max-offset`, default 500 ms; Transaction Layer: a node over 80% of it crashes; both read 12/30/26 | observed |
| A majority of copies must hold a write; the leaseholder serves current reads alone | [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), read 12/30/26 | observed |
| Failover "within a few seconds" for a dead node, under 20 s for a partition between a leaseholder and its followers | the same page, the vendor's own testing; Task 2 repeats it. New posts then show within 28 s: 20, plus the 7.5 below, inside NFR2's minute | observed |
| Between 625 and 2,976 reads a second per vCPU; this design sizes for 625 | [How we stress test and benchmark CockroachDB](https://www.cockroachlabs.com/blog/how-we-stress-test-and-benchmark-cockroachdb-for-global-scale/), read 12/30/26: 400,000/s at 99% reads on 20 nodes of 32 vCPUs = 625; a customer's 3 million point reads/s on 96 nodes of 48 = 651; 1 million mostly point reads/s on 21 nodes of 16 = 2,976. Its social-graph test at 91% reads, 187,000/s on 20 to 30 such nodes, is 195 to 292. Its writes are 9% of operations; here 60,000 row writes against 1.04 million reads are 5%, so the gap is not wide. 625 is chosen because most reads here fetch one row by its key. None used lists of 3 KB to 88 KB: Task 2 measures it | inferred |
| 250 row writes a second per vCPU | the same page: 160,000/s write-only on 20 nodes of 32 vCPUs | inferred |
| 1.04 million database reads a second | 930,000 × 1.02 = 948,600 lists and own-post reads, plus 930,000 × 20 × 0.47% = 87,420 texts. The 2%: 9,300 people's posts a second, each followed by two of the author's own pages (assumed) | assumed |
| 150 nodes for the load, 70 at the high rate, 434 to 296 at the social-graph test's, 290 at 300 a second, about 260 if own posts were read on every page | (1,036,020 ÷ 625 + 15,000 × 4 rows ÷ 250) ÷ 0.6 × 1.5 ÷ 32 = 148.3; the same sum gives 433.8 at 195, 295.9 at 292, 288.5 at 300; at 2,976 the load needs 46, so storage's 70 rules; two reads a page: (1,947,420 ÷ 625 + 240) ÷ 0.6 × 1.5 ÷ 32 = 262. Feed servers' polls, 768 range reads a second, are left out. Reopening the store choice at 300, about twice the machines, is a judgment | assumed |
| Rewriting an author's whole row for one time stamp costs 28 MB/s before copies | 9,300 people's posts a second × 3 KB (388 × 8 B) = 28 MB/s; 88 KB a row at both limits. EC4 needs both writes to meet on one row, not the lists rewritten with it | assumed |
| Every design that keeps NFR3's "at once" on all of a person's devices needs one current read a page | NFR3: the server must learn of a change just made on another device, which only a current copy holds | inferred |
| A list read touches one range, so one slow node of 150 touches 1 ÷ 150 = 0.7% of pages | the row is one key; leaders spread evenly (assumed). With a zone down it is 1 ÷ 100 = 1% | assumed |
| Moving leaders off a node is a supported operation | [CockroachDB: Node Shutdown](https://docs.cockroachlabs.com/docs/stable/node-shutdown), read 12/30/26: draining transfers leases to other nodes. What triggers it on a slow node is this design's | observed |
| A second request sent once the first is slow trims the tail for about 5% more load | [The Tail at Scale](http://www.barroso.org/publications/TheTailAtScale.pdf), Hedged requests, read 12/30/26: wait for the 95th-percentile latency first. The 50 ms here is assumed | observed |
| A load balancer can drop servers within 15 seconds | [Application Load Balancer health checks](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html), read 12/30/26: checks every 5 s at least, out after 2 failures or more; if all fail, traffic goes to all, which the design relies on when the range a check reads has no leader | observed |
| New posts show within 7.5 s | T trails by 1, a poll starts each 1, applying takes under 1 (assumed), the oldest in the group is at most 3 behind, a page server asks each 1, and database clocks differ by at most 0.5 | assumed |
| Others see a deleted post for at most 7 s, and 9.5 if its mark is missing | Marked: 5 s in a page server's copy, counted from when it asked, + 2 s to finish the page; it doesn't depend on the index. Counted from the answer's arrival it would be 9, since an answer may take the page's 2 s. In the fifth model the longest was 6.7 s; it didn't tell the two ways of counting apart, so the 9 is arithmetic. Unmarked: 3 s to reach the freshest index, 3 for the group's oldest, 1 because a page server's knowledge is up to a second old, 2 for the page, 0.5 for database clocks: 9.5, inside NFR3's 10. Unfriendings and unfollows: the list is read current on each page, so 2 s | inferred |
| A cache can refuse to overwrite a mark | [Memcached protocol](https://github.com/memcached/memcached/blob/master/doc/protocol.txt), read 12/30/26: `add` stores data "only if the server *doesn't* already hold data for this key", so fills use `add` and marks use `set`. The same page: an entry can carry its own expiry, after which nobody can read it, so "deleting" ends after a minute and "deleted" lives as long as a text. The first mark goes in before the commit, so a write server that dies midway leaves pages checking the database until it expires. A cache that doesn't answer is skipped after a short limit, and the index covers it. The author is checked from the post's ID before marking, so nobody can mark another's post | observed |
| An unfinished delete of the largest Page's post costs 12 database reads a second | It is on 205 million ÷ 3.07 billion = 6.7% of pages, 930,000 × 6.7% = 62,000 a second. Unshared, 62,000 ÷ (625 × 32) = 3.1 nodes' reads on one row. Shared: 60 page servers ÷ 5 s = 12. Each sends one read at a time per post, so an expiring copy or a slow answer starts no rush | assumed |
| A minute is longer than a delete may run | A write server gives a delete up before then, and failover takes under 20 s. After the minute the text is missing, so one page asks the database and fills it again. If a delete still committed later, with its write server dead, the index would remove the post in under 10 s | assumed |
| A page that gets no answer about a post fails, rather than showing the post or leaving it out | Shown, it may be a deleted post (NFR3); left out, it may be a post whose delete never committed (EC2); a failed page has a budget, and its cursor can be sent again. The worst single case, the largest Page's posts without a leader for 20 s, fails 6.7% of pages: 20 × 6.7% = 1.3 s of all pages, against NFR5's 0.01% of 30 days, 259 s | inferred |
| The rules for unfinished deletes and unanswered checks hold | A fifth Python model, run 12/30/26: the fourth, with four deletes in ten losing their write server after the first mark (half of those commit), 5% of text answers taking up to 2 s, and "deleting" ending after 12 s where a delete takes at most 3. 100 seeds each: 781,291 pages, and 721,143 with polls stuck 20 s: no late delete, leak, repeat or miss. 40 seeds each, with polls stuck: without sharing or holding answers, 4,567 checks of marked posts against 337; with marks that never end, 851. With text reads unanswered for 6 s: failing the page, none late or missed; leaving the post out, 276 missed; showing it, 37 late. With half of all writes taking 3 s, 60 seeds: marks ending after 1 s, 323 late; after 12 s, none. Not tested: real loads on one post, resends of a failed delete, a real cache's expiry | observed |
| Skipping a cache is safe while the index works | The same model, 40 seeds each: a tenth of marks skipped, no late delete in 311,114 pages; every mark skipped, none in 309,994; a tenth skipped and polls stuck 20 s, 292 in 285,522 | observed |
| Whoever deletes a Page's post sees it gone at once only with `page_deleted_at` and step 4's check | NFR3 names "the person who made it", whoever the author is. A sixth Python model, run 12/30/26: the fifth, with the reader following two Pages they run and deleting those Pages' posts. With the rule, 0 deleted posts shown to their deleter in 461,120 pages with polls working (60 seeds, 289 such deletes), 431,647 with polls stuck 20 s (60 seeds), 282,286 with three of four feed servers stuck 22 s, 306,611 with every mark skipped, and 287,934 with a tenth skipped and polls stuck (40 seeds each). Without it: 1,182 in 308,819 with polls working, 1,182 in 288,872 stuck, 771 in 283,503, and 1,789 in 288,872 with a tenth skipped and stuck (40 seeds each). No leak, repeat or miss in any set. Others saw a post late only with both faults together, as before. Not tested: the real database, two people deleting the same post, one of these checks going unanswered | observed |
| The stamp is written on every confirmed delete, even of a post someone else has just deleted | otherwise the second person's delete is confirmed while the index and a page server's copy can still show them the post (NFR3) | inferred |
| Step 4's check of Pages' posts fits the database | At most 20 reads by key a page, only while the deleter's stamp isn't below `limit`. Pages post 15,000 - 9,300 = 5,700 a second. Even if every one were deleted, each followed by two of the deleter's pages (assumed): 5,700 × 2 × 20 = 228,000 reads/s, so (1.04 million + 228,000) ÷ 625 + 240 = 2,270 vCPUs, 47% of 4,800. Real deletes should be a small part of that, so Estimates leaves them out. One stamp for both kinds of change would run the check after a person's own posts too: 930,000 × 2% × up to 20 = 372,000 reads/s | assumed |
| A zone's cache coming back empty doesn't load the database | 18.6 million texts/s ÷ 3 zones = 6.2 million misses/s. The other two then serve 9.3 million each, ÷ (26 × 600,000) = 60% busy, the load they are sized to take with a zone lost. On the database the misses would make (7.24 million ÷ 625 + 240) ÷ 4,800 vCPUs = 246%. Posts over three days old, 87,000 a second, ask the other zones in vain first, which is little beside that. In the model a zone emptied mid-run changed no count but second lookups | assumed |
| 400,000 text reads a second is a safe cap | (1.04 million + 400,000) ÷ 625 + 240 = 2,540 vCPUs, 79% of the 3,200 left with a zone lost; the normal 87,000 is under a quarter of it | assumed |
| 1 ms of core time a page on a page server | none yet; Task 5 measures it | assumed |
| 11 TB is the most a node should hold | [CockroachDB: Production Checklist](https://docs.cockroachlabs.com/docs/stable/recommended-production-settings), read 12/30/26: 10 TiB | observed |
| 70 nodes for storage after a year, 137 after two, 65 a year for posts alone | 9.5 TB = 3.07 billion × 388 × 8 B; 237 TB = 648 million × 365 × 1 KB; 237 × 3 ÷ 11 = 65; the 9 TB index is 40 B a row; (9.5 + 2 × 246.5) × 3 ÷ 11 = 137 | assumed |
| Spreading a time-ordered index over buckets avoids one hot range, and a range query must read every bucket | [CockroachDB: Hash-sharded Indexes](https://docs.cockroachlabs.com/docs/stable/hash-sharded-indexes), read 12/30/26 | observed |
| Three days of texts leave under 0.5% of reads to the database | A simulation run 12/30/26 of the first 40 posts for 200,000 readers, friends lognormal (median 200, mean 338), Pages lognormal (median 20, mean 50): 0.47% older than three days. It leaves out deeper scrolling, which the limit of 60 old pages a minute (assumed) bounds for each caller | assumed |
| 600,000 texts a second per cache machine | [memcached blog](https://memcached.org/blog/nvm-multidisk/), read 12/30/26: at about 500,000 requests a second, with answers under a millisecond on average, "most workloads fit comfortably". That test read part of its data from SSDs. A request here carries one or two texts, from memory | assumed |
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
- C2: P22: a page shows nothing older than the last ID of a full 20 from the index, and a short page's cursor is that floor (Page Load and its diagram, API). The second model hid the gap, since its code asked the index for others' posts alone; a third follows the design as written and shows the misses without the floor. P23: pages spread over every fresh server or, with fewer than four fresh, over all within 2 seconds of the freshest and at least the four freshest (Page Load and its diagram). Found while testing, not in D2: a later page's bound is now `opened` itself, since a page server that hears `applied` late could hide posts the first page had counted; the cursor is signed to keep that safe (Page Load diagram, API). Notes taken: P24 and P25 (Failure Modes), P26 (Estimates, Open Question 1), P28 (metrics), P29 (API). P27: Evidence only, since its 28 MB/s decides nothing. P30 to P36 ask for no edit. Cut for length, with no change of meaning: Estimates (EC1's copies, which the first rival merges at read), Data model, Publishing, Post Index (its signature repeated step 3), Page Load, Alternatives, Open Question 2, Appendix (Restarting). No requirement breaks.
- R1: R1-1: a delete marks the text in every zone's cache before it commits, so removal no longer waits for the index (Publishing and its diagram, Page Load and its diagram, Failure Modes, Alternatives' cons). R1-2: a cache miss asks the other zones before the database, whose text reads are capped (Page Load diagram, Failure Modes). R1-3, with P37 and P39: the cursor comes from the merge, and step 4 stops at 30 days (Page Load and its diagram). R1-4, with P38: page servers ask for `applied`, learn it from page answers, and fail their health check when cut off (Page Load diagram, Failure Modes). R1-5: the rival is now friends' posts copied and Pages merged (Estimates, Alternatives). R1-6: the sketch moved up from the Appendix, and deep pages are explained (Post Index). From the reviewer's rerun: a stuck bucket could make later pages miss posts, so the bound is now the oldest `applied` in a page's group and any member can serve them; one choosing rule replaces two (Page Load and its diagrams), and P40's wait is gone. Open Question 2, on 7 seconds of failover, is closed: 20 seconds now breaks no row. Open Question 3, now 2, also covers high-priority polls. For length, Cassandra and the 500-post ending moved to the Appendix, and Estimates, Out of Scope, both deep dives and Failure Modes were cut. No requirement breaks. changes confirmed: R1-1, R1-2, R1-3, R1-4
- R2: R2-1, with P49 and P50: page servers share one database answer a post for 5 seconds, "deleting" ends after a minute, and a page without an answer fails (Page Load and its diagram, Publishing's diagram). R2-2, with P52: a cache that doesn't answer is skipped, and the index covers it (Page Load, Publishing's diagram); missed marks together with an old `applied` are urgent (metrics). R2-3, with P51: the 5 seconds count from asking (Page Load and its diagram). P53 is left: EC3 excuses the old bound, and three servers alone would run at 103%. P54 to P59 ask for no edit. The memcached rate's source is quoted as it reads (Evidence). For length, with no change of meaning: the rival's arithmetic moved from Estimates to the Appendix; how the two rows meet in Publishing is said in fewer words; that the cursor counts dropped posts is now in Page Load's diagram alone; that balancers keep every server when all fail, the size of Task 2's lists, the 290 nodes and the 65 nodes a year are in Evidence alone; Overview, Post Index, Failure Modes, Open Questions 1 and 4, Task 2 and the Appendix lost words. No requirement breaks, and no confirmed choice changes: the API, the data model and the order of steps stand, and the new text states how long a mark and an answer are kept.
- R3: R3-1: a delete for a Page now stamps the row of the person who made it, `page_deleted_at`, and while the index may lack that delete, step 4 asks the database which of the page's posts by Pages are deleted (API, Data model, Publishing's diagram, Page Load and its diagram, Evidence). R3-2, with D5's figure: an unmarked delete is gone in under 10 seconds, 9.5 by the full sum (Page Load, Evidence). The same half second of clocks makes new posts 7.5 seconds, and 28 through a failover instead of 27 (Failure Modes, Evidence). For length, with no change of meaning: the 62,000 pages a second, the 7 seconds' count from asking (also in Page Load's diagram), "twice what storage needs", the rival's index of Pages and where Open Question 2's assumption comes from are now in Evidence alone or in a diagram; Background, Data model, Post Index, Paging and Open Question 1 lost words. No requirement breaks. changes confirmed: R3-1
- editorial: adopted with corrections: R4-1, in Page Load's Deletes: the last sentence says that deleting even an already deleted post stamps the person's row, and "for a Page too" became "even a Page's" for length. R4-2, in Page Load's first diagram, step 4: "(no answer: 503)" added to the answer about Pages' posts; and in Unfinished deletes: the last sentence, "Without an answer, the page fails", cut, since steps 4 and 6 both say it. The audited wording changes nothing in meaning. 1,485 words, Appendix 299.
- diagram: embedded (Mermaid, from diagrams/architecture.md). 1,500 words, Appendix 299.

## Objection responses

- R1-1: **accepted.** One machine's failover no longer delays a delete. Before a delete commits, every zone's cache is told to check the database for that post; after, that it is gone. Pages drop marked posts, so others see one for at most 7 seconds (5 in a page server's copy, 2 to finish the page), whatever the index knows. Unfriendings and unfollows never used the index. The 7-second threshold is gone from NFR3; new posts wait 20 + 7 = 27 seconds, inside NFR2's minute. With polls stuck for 20 seconds the model shows 0 late deletes in 718,505 pages, and 1,440 in 146,870 without marks. Late deletes now need two faults at once: a lost mark and a stuck bucket. Failing the pages instead was rejected: every feed would fail for up to 20 seconds each time a database machine is cut off (NFR5).
- R1-2: **accepted.** A miss asks the other two zones' caches first. They then serve 9.3 million texts a second each, 60% busy, which is what they are sized for with a zone lost, so the database sees none of the 6.2 million. Its text reads are capped at 400,000 a second, which keeps it under 80% busy with a zone down. Failure Modes has the mode.
- R1-3: **accepted.** Step 4 reads within the same 30 days as the index. The cursor is set from what the merge kept, before deleted texts are dropped. Without the first the model showed 21,457 posts past the window; without the second it missed 87.
- R1-4: **accepted.** Page servers now ask each feed server for `applied` every second, so silence is noticed by the one asking, and every page answer also raises what they know. One that can't reach four feed servers fails its health check and gets no readers. In the model, a page server deaf to its own questions left 9,156 new posts off first pages without the second path and none with it.
- R1-5: **accepted.** The rival is priced as that hybrid, 3.1 million copies a second. What kills it is how little it saves: at most the 55 cores of merging, while each page still needs the current author list (NFR3, EC4) and an index of Pages, and each new friendship needs a backfill (FR3).
- R1-6: **accepted.** Post Index gives both cases: 168 lists opened on a first page, 6,973 further back, where an author's newest time rules out little; 3.8 ms is the deep case. The sketch is in the body.
- Spot-check, stuck bucket (194 missed posts): fixed, though it had no ID. The bound is the oldest `applied` in the group, so later pages find what the first counted: none missed with polls stuck for 20 seconds.
- R2-1: **accepted.** Each page server asks the database about a post once at a time and shares the answer for 5 seconds, so the largest Page's post costs 60 ÷ 5 = 12 reads a second, not 62,000. "Deleting" ends after a minute, longer than a delete may run; after that the text is simply missing and is filled again. An unanswered check fails the page with `503`: showing the post could break NFR3, and leaving it out could skip a post whose delete never committed (EC2; 276 missed in the model). One such failure costs 1.3 seconds of NFR5's 259 a month.
- R2-2: **accepted.** Page Load now says that a cache that doesn't answer is skipped, so deletes work with a zone down, and that the index removes the post in about 8 seconds instead. With every mark skipped and polls working, the model showed no late delete in 309,994 pages.
- R2-3: **accepted.** The 5 seconds count from asking, so the 7 holds; counted from arrival it would be 9.
- R3-1: **accepted.** NFR3 says "the person who made it", so it covers someone who deletes for a Page, and scoping reads "at once" as every device. The delete stamps `page_deleted_at` in that person's own row, in the same transaction. Every page already reads that row current, so any device sees the stamp. Until `limit` has passed it, step 4 asks the database which of step 3's posts by Pages are deleted and drops them before the merge, so a page server's 5-second copy and a stale index no longer matter, even in EC3. Step 5's floor keeps the cursor right, as for the reader's own posts. In the model the rule takes such pages from 1,182 in 308,819 to 0 in 461,120. A separate stamp keeps the check rare: sharing `own_changed_at` would run it after each of a person's own posts. Checking only the Pages the caller runs was rejected, since someone may stop running a Page right after the delete.
- R3-2: **accepted.** The body says under 10, and the Evidence row adds the page server's second and the clocks' half: 3 + 3 + 1 + 2 + 0.5 = 9.5. The row for new posts had left out the same half second, so it is corrected too.
- R4-1: **accepted.** Deletes now says that deleting even an already deleted post stamps the caller's row, so nobody skips that write and the second deleter also sees the post gone at once. The rule itself is unchanged; it stood in the Evidence table alone. The reviewer's rerun shows 105 such pages without the write.
- R4-2: **accepted.** Step 4's check of Pages' posts now reads "(no answer: 503)" in Page Load's diagram, the words step 6 uses. The closing sentence of Unfinished deletes, "Without an answer, the page fails", is cut: it seemed to cover marked posts only, and both steps now state the rule where it applies.
