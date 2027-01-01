# Scaling reads

## What it is
Scaling reads is a sequence of steps for answering more reads than the database can: make each read cheaper, then keep more copies of the data, then keep finished answers close to the reader. Every step makes the answer a little older or the system a little harder to run, so the cheap steps come first.

## Why it matters
A login looks up a user by email in a table of 20 million rows with no index on email. Each lookup reads the whole table, 10 GB, and takes about 5 seconds from a fast disk. Three read copies give three machines that each need 5 seconds. A cache misses on nearly every login, since each user signs in once. One index brings the lookup to a few milliseconds.

Used in: [url-shortener](../design_docs/url-shortener/) (one cached copy per zone), [news-feed](../design_docs/news-feed/) (post texts cached, lists gathered on opening), [yelp](../design_docs/yelp/) (in-memory indexes and database copies), [delivery-service](../design_docs/delivery-service/) (query nodes with copies in memory), [netflix](../design_docs/netflix/) and [youtube](../design_docs/youtube/) (a CDN)

## How it works

| Step | What it cures | What it costs |
|---|---|---|
| 1. [Indexes](database-indexes.md) and better queries | one read that touches far more rows than it returns | each index adds work to writes |
| 2. Store the answer in the shape it is read | joins and sums repeated on every read | more writes, and copies to keep in step |
| 3. A bigger machine | a working set that no longer fits in memory | money, and there is a largest machine |
| 4. Read copies, by [replication](replication.md) [5] | many different reads | a full machine for each, and answers as old as the lag |
| 5. A [cache](caching.md) | the same reads over and over | wrong values until they expire or are deleted |
| 6. A [content delivery network](content-delivery-networks.md) | readers far away, and content that everyone shares | less control over old copies |
| 7. [Shards](sharding.md) | data too large for one machine | no joins or transactions across shards |

Steps 1 to 3 change one database. Most systems then need one of steps 4 to 6 [4], and few need step 7 for reads alone.

**Worked example.** A shop's product page runs 12 queries, and 60,000 pages a second are opened at peak: 720,000 queries a second, against a comfortable 50,000 for one database ([capacity numbers](capacity-numbers.md)).

| Change | Queries a second at the database |
|---|---|
| Start | 720,000 |
| Store each page's data as one row | 60,000 |
| Cache that row, with a 95% hit rate | 3,000 |
| Let the CDN hold pages for 10 seconds, which answers 80% of visitors | 600 |

One database with a copy for safety now has plenty of room. Doing it in the other order hides the problem: caching the 12 separate queries at 95% still leaves 36,000 a second, and every miss is as slow as before.

## Trade-offs and variants
**Read copies or a cache.** The choice follows the shape of the traffic:

| | Read copies | Cache |
|---|---|---|
| Works for | any query, including ones never seen before | keys that are read again soon |
| Each machine adds | one database's worth of reads | 100,000 or more reads a second |
| How old an answer is | the replication lag, usually under a second | up to the time limit, or until it is deleted |
| If one dies | the others carry its share | its share falls on the database |
| Pick it when | reads are varied, or reports would slow the main database | a few items take most of the reads |

**How old may it be?** The requirement sets this, and then the design follows. "Results at most 30 seconds old" is a time limit of 30 seconds on the cache [1]. Two needs are stricter than they look:

- People expect to see their own change at once. Their reads go to the main database for a few seconds after a write, or a [read copy](follower-reads.md) proves that it's recent enough.
- A decision can't rest on a copy. A product page may show old stock, as long as the order checks the real count ([contention](contention.md)).

**A new key instead of a delete.** Deleting a cached value can fail or race with a reader who stores the old one. In the versioned form, the row has a version that rises in the same transaction as each change, and the cache key includes it: `product:12:v43`. Old entries are never read again and expire by themselves. The reader needs the current version first, which is a second lookup, and if that is cached too, it can be old as well. The form fits single items: a list or a search result depends on too many rows to have one version.

**One very hot item.** Copies spread many keys well and one key badly, because a key lives on one cache server. An item read 500,000 times a second needs more than that server can send. Each application server can keep it in its own memory for a second, or the cache can hold ten copies under ten names, with readers picking one at random and a change having to reach all ten. When such a key expires, all its readers go to the database together, which is a [cache stampede](cache-stampedes.md).

**The system learns to depend on the cache.** In the example the database gets 600 queries a second. If the CDN and the cache are emptied together, it gets 60,000, more than it can take. The day the cache is lost needs a plan: a limit on what reaches the database, and a slow refill.

**When copies don't help.** A system that writes as often as it reads, such as one tracking drivers' positions, needs [write scaling](scaling-writes.md) instead.

At ten times the load, steps 5 and 6 grow almost without effort, and the trouble moves to keeping copies fresh. Step 2 can also turn against the system: [gathering at read vs precomputed feeds](../trade_offs/gather-at-read-vs-precomputed-feeds.md) shows a case where the copies cost more than the reads they save.

## In real systems
- **Discord** put a service between its API and its message database to protect busy channels. When many users ask for the same row at once, the service sends one query and shares the answer. Requests are routed by channel, so those for one channel meet on one instance [2].
- **Amazon RDS** keeps read copies up to date asynchronously, so they can lag behind the main database. A copy can also be promoted to a database of its own, which makes it part of the plan for a failure [3].

## Check your understanding
1. A dashboard runs 400 different reports an hour over the same orders table and slows down checkout. Choose between read copies and a cache, and say what the users of the reports will notice.
2. In the worked example, the page also shows "only 3 left". Which of the steps can serve that number, and what must happen when the customer orders?
3. A news site's front page takes 90% of all reads, and an editor's correction must appear within 5 seconds. Choose the steps and the time limits, and say what happens in the second after the front page expires.

## My notes
<!-- yours -->

## Sources
1. [Scaling Reads](https://www.hellointerview.com/learn/system-design/patterns/scaling-reads), Hello Interview, 2025. Read 12/31/26.
2. [How Discord Stores Trillions of Messages](https://discord.com/blog/how-discord-stores-trillions-of-messages), Discord, 2023. Read 12/31/26.
3. [Working with DB instance read replicas](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html), Amazon RDS User Guide, 2026. Read 12/31/26.
4. *System Design Interview*, vol. 1, ch. 1, "Scale From Zero To Millions Of Users". From memory.
5. *Designing Data-Intensive Applications*, ch. 5, "Replication". From memory.
