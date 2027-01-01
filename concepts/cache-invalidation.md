# Cache invalidation

## What it is
Cache invalidation is telling every copy of a value that the value has changed, so that no cache goes on serving the old one. A lifetime alone only limits how long a copy can be wrong. Invalidation makes the change arrive sooner, and has to work even when messages arrive late, twice or out of order.

## Why it matters
A short link turns out to lead to a phishing page, and a moderator disables it. The database row changes in 5 ms. Copies of the redirect still sit in browsers, at a CDN and in Redis, and each goes on sending people to the page. Deleting the Redis key looks like the cure, and then the link comes back: a slow reader, which had fetched the row just before the change, stores it again. Nothing removes it until its lifetime ends, since a busy key is rarely evicted.

Used in: no design yet. [url-shortener](../design_docs/url-shortener/) avoids the problem, since its links never change (FR4), and [youtube](../design_docs/youtube/) uses links that expire, because a purge can miss a site

## How it works
[Caching](caching.md) shows the basic race between a slow reader and a delete. Read copies of the database make it worse: a reader that starts after the change can still fetch the old row from a copy that is behind.

**A version settles the order.** The row carries a number that goes up by one with every change, in the same transaction. Every write to the cache passes through one rule, run inside Redis as a script, which Redis executes atomically [1]:

```lua
-- KEYS[1] the key; ARGV: version, value, lifetime in ms. Stored as "version|value"
local cur = redis.call('GET', KEYS[1])
if cur and tonumber(string.match(cur, '^(%d+)|')) >= tonumber(ARGV[1]) then return 0 end
redis.call('SET', KEYS[1], ARGV[1] .. '|' .. ARGV[2], 'PX', ARGV[3])
return 1
```

An older value can't replace a newer one, whichever arrives first. "No such link" is stored as version 0, so a new link always beats a cached "not found".

**The gap is eviction.** If the cache drops the entry, it forgets the version too, and a late old value is accepted again. Meta's engineers name the same hole [2]. The cure is to write the current value a second time, once no old reader can be left.

**How long to wait** is a sum of limits. Say a read copy is taken out of use when it is 2 s behind, this is checked every second, and a reader that took over 1 s doesn't store its result. An old value can then arrive up to 2 + 1 + 1 = 4 s after the change. The second write goes out at 5 s.

**Worked example.** The link is at version 7 and is disabled at time 0:

| Time | Event | Redis holds |
|---|---|---|
| 0 s | version 8, "disabled", commits | 7 |
| 0.1 s | first sync: writes 8, purges the CDN | 8 |
| 0.4 s | a slow reader offers 7: refused | 8 |
| 2.0 s | memory runs short, the entry is evicted | nothing |
| 2.5 s | a reader gets 7 from a copy that is behind, and stores it | **7** |
| 5.0 s | second sync: writes 8, purges the CDN again | 8 |

The second purge matters as well: the CDN may have fetched version 7 from Redis at 3 s.

**The message must not get lost.** Both syncs are [outbox](message-queues.md) rows, written in the transaction that changes the link. They carry the key and not the value, and the worker reads the row from the primary when it runs. Repeated or reordered messages then end in the same place.

## Trade-offs and variants
Each tool closes one hole and leaves another:

| Tool | Stops | Still open |
|---|---|---|
| Lifetime only | nothing until it ends | a limit of 60 s needs lifetimes of 60 s, and the hit rate falls |
| Delete on write | most old values | slow readers, copies that are behind, a lost delete |
| Lease: a delete cancels the right to store | slow readers | a later miss that reads a copy that is behind |
| Marker on recently changed keys: a miss goes to the primary [3] | copies that are behind | the marker is evicted; more load on the primary |
| Version check | any older value, in any order | the entry is evicted, and its version with it |
| Version check and a second write | that as well | a delay longer than the wait |
| Filling from the primary only | copies that are behind | every miss loads the primary |

Delete on write with a lifetime beneath it is enough for most data. Versions earn their place where an old value does harm: a banned account, a revoked permission, a price.

**Not every cache can be told.** The header has to say a different thing to each:

| Cache | Can it be told? | What to send |
|---|---|---|
| Browser | no | `Cache-Control: private, max-age=300`: five minutes is the promise |
| Proxies that others run | no | the same `private` forbids them to store it [4] |
| CDN | yes, by a purge | `CDN-Cache-Control: max-age=86400`, which a CDN that supports it obeys in place of `Cache-Control` [5] |
| Redis | yes | the version check |

Errors need headers too. A 404 and a 410 may be kept by a cache that gets no instructions [6].

**A planned end needs no message.** A link that expires at 18:00 gets lifetimes that end by 18:00 in every cache.

**Where the sum breaks:**

- A reader checks its deadline, pauses for garbage collection, and then stores. The check has passed and the write is late. A lifetime beneath everything catches this.
- Redis confirms a write before copying it, so a failover can bring back an old value. The cure is to run the syncs of the last ten minutes again.
- The version and the data are read in two steps. An entry with the new version and the old data is never corrected. Meta found this one in production [2].

At ten times the traffic, syncs grow with changes and not with reads, so they stay cheap. Regions are the harder step: each has its own cache and its own copy, and the wait has to cover the lag between regions.

## In real systems
- **Meta's TAO**, a cache for the social graph, went from 99.9999% to 99.99999999% of cache writes consistent within five minutes. A separate service reads the caches as a client would and raises an alarm when one stays old [2].
- **Facebook's Memcached** sends its deletes along with the database's replication, so that a delete can't reach a region before the data does [3].
- **Cloudflare** purges by tag, hostname or prefix in under 150 ms, for half of all purges [7]. It obeys `CDN-Cache-Control` and passes `Cache-Control` on to the browser unchanged [8].

## Check your understanding
1. Redis never evicts anything. Is the second sync still needed for Redis? For the CDN?
2. Read copies may now fall 30 s behind. Which number in the worked example changes, what does a moderator notice, and which row of the tools table avoids it?
3. A disabled link must stop for people who already clicked it, within 10 seconds. Which header changes, and what does that cost in requests?

## My notes
<!-- yours -->

## Sources
1. [Scripting with Lua](https://redis.io/docs/latest/develop/programmability/eval-intro/), Redis, undated. Read 12/31/26.
2. [Cache made consistent](https://engineering.fb.com/2022/06/08/core-infra/cache-made-consistent/), Lu Pan, Meta, 2022. Read 12/31/26.
3. [Scaling Memcache at Facebook](https://www.usenix.org/system/files/conference/nsdi13/nsdi13-final170_update.pdf), Nishtala et al., 2013. Read 12/31/26.
4. [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111), IETF, 2022. Read 12/31/26.
5. [RFC 9213: Targeted HTTP Cache Control](https://www.rfc-editor.org/rfc/rfc9213), IETF, 2022. Read 12/31/26.
6. [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110), section 15.1, IETF, 2022. Read 12/31/26.
7. [Instant Purge: invalidating cached content in under 150ms](https://blog.cloudflare.com/instant-purge/), Cloudflare, 2024. Read 12/31/26.
8. [CDN-Cache-Control](https://developers.cloudflare.com/cache/concepts/cdn-cache-control/), Cloudflare, undated. Read 12/31/26.
