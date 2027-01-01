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

