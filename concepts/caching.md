# Caching

## What it is
A cache keeps copies of data that is slow or costly to fetch in a place that is fast to read, usually memory. Reads that find their data there (hits) skip the slow source. In return, the system has a second copy that can be wrong.

## Why it matters
A product page needs 20 database reads of 5 ms each, and 50,000 people a second open one. That is 1 million reads a second, far past one database. If 95% are answered from memory in under a millisecond, the database sees 50,000, and pages get faster too. The hit rate does the work, and it isn't linear: falling from 95% to 90% looks small and doubles the database's load.

Used in: [distributed-cache](../design_docs/distributed-cache/), [url-shortener](../design_docs/url-shortener/) (one copy of each link per zone), [news-feed](../design_docs/news-feed/) (three days of post texts in Memcached), [yelp](../design_docs/yelp/), [chatgpt](../design_docs/chatgpt/), [netflix](../design_docs/netflix/)

## How it works
Copies can sit at four levels, and a request stops at the first hit:

| Level | Reached in | Shared by | Good for |
|---|---|---|---|
| Client (browser, app) | no network | one user | images, the user's own data |
| [Content delivery network](content-delivery-networks.md) | 10 to 40 ms | users near one site | public files and pages |
| Inside the server process | under a microsecond | one server | small, very hot values: settings, a viral item |
| Cache server (Redis, Memcached) | about 0.5 ms | all servers | the general case |

The usual pattern at the last level is **cache-aside** [1][2]. The application reads the cache. On a miss it reads the database, stores the result with a time to live (TTL), and returns it. On a write it updates the database, then deletes the cached copy.

**Why delete instead of update.** Two servers write one after the other, and their cache updates can arrive in the other order, leaving the older value cached until it expires. A delete has no order to get wrong. Facebook's Memcached layer deletes for this reason [3].

**Worked example: a race that remains.** The stored price is $10.

| Time | Server A (reading) | Server B (writing) | Cache | Database |
|---|---|---|---|---|
| 1 | misses, reads $10 | | empty | $10 |
| 2 | slow to continue | writes $12, deletes the key | empty | $12 |
| 3 | stores $10 | | **$10** | $12 |

The cache now serves $10 until the TTL ends. Ten minutes is a long time for a wrong price and harmless for a bio. Facebook closes the gap with a token: a miss hands out a 64-bit lease, a delete cancels it, and a store with a cancelled lease is refused [3].

## Trade-offs and variants

| Pattern | Who fills and writes | Strength | Weakness |
|---|---|---|---|
| Cache-aside | the application | only requested data is cached, and the cache can die without losing data | the first read is slow; stale values are possible |
| Read-through | the cache loads on a miss | the same, with the logic in one place | the cache product must know the database |
| Write-through | writes go to the cache, which writes the database before answering | reads after writes are fresh | slower writes, and much cached data is never read |
| Write-behind | the cache answers, then writes the database later | very fast writes, many merged into one | a lost cache server loses confirmed writes |

Cache-aside is the default. Write-behind suits view counts and metrics, where losing a second of data is acceptable.

**Freshness is a product decision.** Three tools, often combined: a TTL (bounds how wrong a value can be), deletion on write (usually fresh in milliseconds, but a lost delete stays lost), and deletion driven by the database's own change log, which also covers writes that come from scripts and other services. The safe habit is to delete on write and keep a TTL as the net beneath it. Where an old value does harm, [cache invalidation](cache-invalidation.md) has the stronger tools.

**What not to cache.** Data that changes as often as it's read, lookups that are already fast by primary key under modest load, and anything a decision depends on. A seat's status shown on a map can come from a cache. The sale itself checks the database.

**The cache becomes load-bearing.** With a 95% hit rate, losing the cache multiplies the database's load by 20. A plan for that day is part of the design: limits on database traffic, a second cache copy, or gradual warming. [Cache stampedes](cache-stampedes.md) covers it, and [cache eviction](cache-eviction.md) covers what to drop when memory runs out.

At ten times the traffic, a shared cache is split over servers by [consistent hashing](consistent-hashing.md), and then a single hot key outgrows its server. That is when the in-process level earns its place: with 200 application servers keeping the hottest 1,000 items for 1 second each, a key read 1 million times a second costs the cache at most 200 reads a second.

## In real systems
- **Facebook** runs Memcached as a cache-aside layer, where web servers delete keys after writing. A separate process reads the database's commit log and sends deletes to other clusters, so no write is missed [3].
- **DynamoDB Accelerator (DAX)** is a write-through cache sold with DynamoDB. AWS warns that an application writing to the table directly leaves DAX holding the old item [4].
- **Redis** can tell clients when a key they hold in their own memory changes. It either remembers which client read which key, which costs server memory, or broadcasts changes by key prefix [5].

## Check your understanding
1. A cache has a 98% hit rate and the database behind it runs at 40% of its limit. What is the lowest hit rate the system survives, and what could cause a fall to it?
2. In the worked example, would a shorter TTL, updating the cache in place of deleting, or reading the database twice fix the race? Take each in turn.
3. A profile service writes through to its cache, and a nightly script fixes names directly in the database. Predict the bug reports, and give two ways to stop them.

## My notes
<!-- yours -->

## Sources
1. [Caching](https://www.hellointerview.com/learn/system-design/core-concepts/caching), Hello Interview, undated. Read 12/31/26.
2. [Caching strategies for Memcached](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/Strategies.html), Amazon Web Services, undated. Read 12/31/26.
3. [Scaling Memcache at Facebook](https://www.usenix.org/system/files/conference/nsdi13/nsdi13-final170_update.pdf), Nishtala et al., 2013. Read 12/31/26.
4. [DAX and DynamoDB consistency models](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DAX.consistency.html), Amazon Web Services, undated. Read 12/31/26.
5. [Client-side caching reference](https://redis.io/docs/latest/develop/reference/client-side-caching/), Redis, undated. Read 12/31/26.
