# Gathering at read vs precomputed feeds for the News Feed

Design: [news-feed](../design_docs/news-feed/rfc.md) · Raised by: review round 1, R1-5 ([ledger](../design_docs/news-feed/review-ledger.md)) · Decided: 12/30/26, gather at read, confirmed by the staff-engineer persona in the user's place

## The scenario

A feed page shows the 20 newest posts by the reader's friends and the Pages they follow. Something has to bring each author's posts together with each reader, either when a post is made or when a feed is opened.

| Input | Value | From |
| --- | --- | --- |
| Feed pages at peak | 930,000/s | assumed (NFR1) |
| New posts at peak | 15,000/s | assumed (NFR1) |
| Authors per average reader | 388: 338 friends and 50 Pages | friends from a 2014 survey, Pages assumed |
| Authors per reader at the limits | 11,000 | 6,000 friends and 5,000 Pages |
| New posts in an average feed | 144 a day: 44 from friends, 100 from Pages | arithmetic on the rows above |
| Largest Page | 205 million followers | observed |

Two signed rows do most of the deciding. An unfriending must take effect within 10 seconds (NFR3), and someone who was unfriended and then posts must never have that post seen by the person who left (EC4).

## The problem: the two costs sit in opposite places

Copying is expensive for authors with many followers. Copying every post to every reader takes 10.2 million copies a second at peak, and the fifty largest Pages posting in the same minute would need 80 million.

Gathering is expensive for readers with many authors, if each author costs a database query. At 388 authors a page, that is 361 million lookups a second.

The usual answer, which Hello Interview recommends and Twitter used, is a hybrid: copy ordinary people's posts into stored feeds, and merge the largest accounts in when a feed is opened. This design does neither kind of copying.

```mermaid
flowchart TB
  subgraph hybrid["Precompute (hybrid)"]
    direction TB
    hp["A friend posts"] -->|"1 post"| hq["Queue and copy workers"]
    hq ==>|"338 copies,<br/>3.1 million/s in all"| hf[("Stored feeds,<br/>one per reader")]
    hr["Reader opens the feed"] --> hs["Page server"]
    hs -->|"own stored feed"| hf
    hs -->|"posts of 50 Pages"| hi[("Index of Page posts")]
    hs -->|"current author list"| hd[("Database")]
  end
  subgraph gather["Gather at read"]
    direction TB
    gp["A friend or a Page posts"] -->|"1 row"| gd[("Database")]
    gd -->|"changes, every second"| gf["Feed servers, each holding<br/>30 days of everyone's post times"]
    gr["Reader opens the feed"] --> gs["Page server"]
    gs -->|"current author list"| gd
    gs ==>|"1 call, 59 µs of work"| gf
  end
  classDef server fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  class hq,hs,gf,gs server
  class hf,hi,hd,gd store
  class hp,hr,gp,gr external
```

- **Blue:** servers. **Green:** stores. **Gray:** people.
- **Thick arrows:** where each design does its main work.

Both sides read the current author list from the database on every page. That arrow is why precomputing saves so little here.

## The two contenders

### Precompute, with Pages merged at read

Workers copy each person's post into the stored feed of each friend. Opening a feed reads that list, merges the posts of the Pages followed, and drops anything the reader should no longer see.

| Pros | Cons |
| --- | --- |
| Opening a feed merges about 50 Pages instead of 388 authors. | 3.1 million copies a second at peak, which is 3.4 copies for every page loaded. |
| Built from standard parts: a queue, workers and a key-value store. | Two systems to run: the stored feeds, and an index of Page posts that is the gathering design in small. |
| No machine has to hold an index of everyone's posts. | Up to 25 TB for one copy of the feeds (500 entries × 16 bytes × 3.07 billion people). |
| Reading stays cheap if page loads grow much faster than posts. | A new friendship needs a backfill of 30 days of posts, and an unfriending a cleanup, including of copies still in the queue (FR3, NFR3). |
| It is the answer interviewers expect. | A feed can lag behind the friend list, so each page still checks the current list (NFR3, EC4). |

### Gather at read

Each feed server holds the time of every post from the last 30 days, grouped by author, and polls the database for changes every second. One call finds the 20 newest posts for a list of authors.

| Pros | Cons |
| --- | --- |
| Nothing is copied per reader: 930,000 pages/s × 59 µs is 55 cores. | 407 GB of memory a server, on 12 servers, each holding everything. |
| A new friend's older posts appear at once, and an ex-friend's vanish, because the list decides what is read (FR3). | A custom in-memory service to build, run and restart. |
| The largest Pages cost the same as anyone: one entry a post (EC1). | A reader at the limits costs 1.9 ms on average and 3.8 ms at p99, about 30 times an average one. |
| One path for friends and Pages. | One stuck part of the change feed holds back new posts for everyone, for up to about 28 seconds (untested). |

## Why gathering wins here

**It is cheap in this design.** An entry is 8 bytes, because the index holds times and not text. Thirty days of posts is 155 GB, so it fits in one machine, and 388 database queries become one call to one server.

**Precomputing saves at most those 55 cores.** Spread over the copies, 55 cores is 18 µs a copy. Once a copy costs more than that to queue, route and store, copying uses more processor time than gathering.

**The larger cost stays either way.** Reading the current author list is 92% of the database's 1.04 million reads a second, and both designs need it. This is the case that forces it:

```mermaid
sequenceDiagram
    participant A as Ana
    participant DB as Database
    participant W as Copy worker
    participant F as Ana's stored feed
    participant B as Bo
    B->>DB: post 1
    DB->>W: copy post 1 (waits in the queue)
    A->>DB: unfriend Bo
    DB-->>A: confirmed
    B->>DB: post 2
    W->>F: post 1, late
    Note over W,F: with an old friend list, post 2 too
    A->>DB: open the feed: who are my friends now?
    DB-->>A: Bo isn't one
    Note over A,F: only this check hides both posts
```

Better workers narrow the gap but can't close it for a copy already in the queue. Checking the current list on each page closes it, and once a page pays for that read, the stored feed has little left to save.

## When precomputing would win

| What changes | Effect | Better choice |
| --- | --- | --- |
| The team won't run a custom in-memory index, so gathering means a query per author | 361 million lookups a second, against 3.1 million copies | The hybrid, clearly. This is the case Hello Interview's answer assumes |
| Ten times the page loads, the same posts | Gathering grows to 550 cores; copies stay at 3.1 million a second | The hybrid starts to pay |
| Friend lists may be a minute old, and nothing like EC4 is required | The list can be cached, and the largest database cost goes | Either; the remaining choice is 55 cores or 3.1 million copies |
| More than about twice the posts, or 90 days of them | The index passes one machine's 768 GB (90 days needs about 1,030) | Split the index, as Facebook did over 20 servers, before copying anything. Each page then waits for the slowest of 20 |
| Ranked instead of newest first | Each page needs many candidates and their signals when it opens | Gathering: Facebook ranks at open |

## The other alternatives

| Option | How it handles the cost | Why it isn't the choice |
| --- | --- | --- |
| Copy every post to every reader | Opening a feed is one read | 10.2 million copies a second, and 80 million when the fifty largest Pages post together (EC1) |
| Query the database for each author | No index and no copies | 361 million lookups a second |
| Split index (Facebook) | Each server holds a twentieth | Not needed while the index fits in one machine; 20 calls a page (NFR1) |

## In an interview

Start with the hybrid, since it is the expected answer, and say what it costs. Then size the alternative: "Post times are 8 bytes, so 30 days of them is about 155 GB. That fits in memory, so I can gather at read and skip the copies, the backfills and the special case for large accounts." Name the price in the same breath: a custom service, and a limit of about twice today's posts before the index has to be split.

## What still needs measuring

- Whether a page meets 500 ms at p99 (RFC Open Question 1). Nothing has tested the whole path.
- The 59 µs. It comes from a probe with 312 million authors and random data, a tenth of the full author count. Sixty times more data raised the cost by about half.
- What a copy really costs. Under about 18 µs of processor time each, the hybrid saves some of the 55 cores.
- The load. Opens, posts and Pages followed are guesses, and the comparison turns on page loads per post.

## Check your understanding

1. Page loads double and posts stay the same. Which costs in each design double, and which don't move?
2. The product asks for 90 days of history instead of 30. What breaks first in the gathering design, and what is the next step before copying anything?
3. The copy workers fall 20 seconds behind. Trace what Ana sees after unfriending Bo, with and without the check of the current list on each page.
4. An interviewer allows friend lists to be a minute old. Which argument against precomputing disappears, and which ones remain?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/news-feed/rfc.md), its review ledger and its scoping record, for every figure not listed below. Hello Interview, [FB News Feed](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-news-feed), the hybrid and its requirements.
- **Read for the RFC on 12/30/26, not read again:** [Serving Facebook Multifeed](https://engineering.fb.com/2015/03/10/production-engineering/serving-facebook-multifeed-efficiency-performance-gains-through-redesign/), gathering from a split index. [The Architecture Twitter Uses](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/), stored feeds with the largest accounts merged at read.
- **This note's own arithmetic, not in the RFC:** 361 million lookups (930,000 × 388), 3.4 copies a page and 18 µs a copy (55 cores ÷ 3.1 million), 92% of database reads, 25 TB of stored feeds, 550 cores at ten times the loads, and the limits of twice the posts and 1,030 GB at 90 days (96 GB of authors + 2 × the post times).
