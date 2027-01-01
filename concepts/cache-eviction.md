# Cache eviction

## What it is
Eviction is how a full cache chooses what to throw out to make room. A good policy drops what won't be asked for again, and since nobody knows the future, each policy is a guess based on what has been used lately or often. It's separate from expiry, which drops a value because it has become too old to trust.

## Why it matters
Memory is the costly part of a cache, and a better policy does the work of more memory. The worst case is a scan. A nightly job reads millions of rows once, each one enters the cache as "just used", and the items that users really want are pushed out. In the simulation below, a scan half as long as the catalog raises the miss rate from 40% to 50% for the next 20,000 requests, and every extra miss lands on the database.

Used in: [distributed-cache](../design_docs/distributed-cache/) (drops the oldest of a few samples), [url-shortener](../design_docs/url-shortener/), [netflix](../design_docs/netflix/) (popularity decides which titles an edge server keeps)

## How it works
Most policies combine two signals: **recency** (used lately) and **frequency** (used often).

1. **LRU (least recently used)** keeps items in a list, moves each hit to the front, and evicts from the back. It adapts quickly and takes every newcomer seriously.
2. **LFU (least frequently used)** counts hits and evicts the lowest count. It resists scans, but yesterday's hit keeps its high count, so counts must decay over time.
3. **FIFO (first in, first out)** evicts in order of arrival and ignores hits. It is the cheapest, since a hit changes nothing.
4. **Policies with a trial period** put newcomers in a small queue and promote only those that are used again. S3-FIFO gives 10% of the space to that queue, and remembers the keys it has just evicted, so that an item asked for again goes straight to the main part [1].

**Worked example.** 100,000 items whose popularity falls off as in typical web traffic, a cache that holds 10,000, and 1 million requests. Then the same run with a scan over 50,000 items that are never asked for again [2]:

| Policy | Miss rate | Miss rate just after the scan |
|---|---|---|
| FIFO | 44% | 50% |
| LRU | 40% | 50% |
| LRU by sampling 5 items | 40% | 50% |
| S3-FIFO | 33% | 32% |

Three lessons. Sampling gives up almost nothing against true LRU. The scan flushes every policy that lets newcomers in freely, and leaves the one with a trial period untouched. And S3-FIFO's 33% against LRU's 40% means 18% fewer database reads from the same memory.

The reason is in the traffic. Most items are asked for once in the time they'd stay cached. LRU carries each of them through the whole list before letting it go, and a trial queue drops them after a tenth of that.

## Trade-offs and variants

| Policy | Cost of a hit | Weak spot | Pick it when |
|---|---|---|---|
| LRU | moves a list entry, under a lock | scans, one-time items | a safe default for one process and general traffic |
| Sampled LRU | writes a timestamp | the same | memory per item matters: no list pointers |
| LFU with decay | bumps a small counter | slow to notice new favorites | popularity is stable: product pages, video titles |
| S3-FIFO | bumps a 2-bit counter, no lock | an item needs a second hit to stay | many threads, large caches, scans |
| W-TinyLFU | updates a sketch of counts | more parts to understand | the best hit rate in one process |

**Locks matter as much as hit rates** on many cores. LRU reorders a list on every hit, so threads queue for it. FIFO-based designs write almost nothing on a hit, and S3-FIFO's authors measured up to 6 times the throughput of a tuned LRU at 16 threads [1].

**Size and cost differ between items.** One 1 MB value takes the room of a thousand 1 KB ones, and a value that took 2 seconds to compute is worth more than a row read in 2 ms. Simple policies ignore both. Separate pools for different kinds of data are the practical answer: a cheap, fast-changing kind can't push out a costly, stable one.

**Expiry and eviction interact.** If most values expire before memory fills, the policy hardly matters. If values are evicted long before their TTL, the cache is too small, and the eviction rate next to the hit rate is the signal to watch.

**Refusing to evict is also a policy.** A store that holds locks, sessions or a queue must not drop keys silently. It should return an error when full, and run apart from the cache.

At ten times the catalog with the same memory, hit rates fall slowly, because popularity is concentrated. More memory and a better policy are two ways to buy the same thing: in the run above, LRU with double the memory brings misses from 40% down to 29%, and S3-FIFO brings them to 33% with none added [2].

## In real systems
- **Redis** approximates LRU by sampling a few keys and evicting the one idle longest, since a real list would cost memory on every key. It recommends `allkeys-lru` when nothing better is known, offers LFU with decay, and with `noeviction` refuses writes when full [3].
- **Memcached** splits its LRU into hot, warm and cold queues. An item that is never hit twice can't enter the warm one, which shields it from crawlers reading old posts [4].
- **Caffeine**, a Java library, admits an item past a small window only if a compact sketch says that it's asked for more often than the item it would replace, and resizes the window to suit the traffic [5].

## Check your understanding
1. A news site's cache uses LFU without decay. Describe the front page a week after a huge story, and name the smallest fix.
2. A Redis server holds both cached pages and distributed locks under `allkeys-lru`. What goes wrong under memory pressure, and how should the data be split?
3. A cache evicts 5,000 items a second, its hit rate is 70%, and the average evicted item had 50 minutes of its hour-long TTL left. Should the team lengthen the TTL, change the policy or add memory? Justify it from the numbers.

## My notes
<!-- yours -->

## Sources
1. [S3-FIFO](https://s3fifo.com/), Yang et al., 2023. Read 12/31/26.
2. A simulation run for this note: 1 million requests over 100,000 items with Zipf exponent 0.9, a cache of 10,000, second half measured. Read 12/31/26.
3. [Key eviction](https://redis.io/docs/latest/develop/reference/eviction/), Redis, undated. Read 12/31/26.
4. [Replacing the cache replacement algorithm in memcached](https://memcached.org/blog/modern-lru/), Memcached project, 2018. Read 12/31/26.
5. [Caffeine: Efficiency](https://github.com/ben-manes/caffeine/wiki/Efficiency), Ben Manes, undated. Read 12/31/26.
