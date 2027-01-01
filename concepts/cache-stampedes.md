# Cache stampedes

## What it is
A cache stampede happens when many requests miss the same key at the same moment and all go to the database to rebuild it. The cure is to let one request do the work while the others wait or take a slightly old value. The same thinking covers a key too hot for its server and a cache that disappears.

## Why it matters
A home page is cached for 60 seconds, read 1,000 times a second, and takes 200 ms to rebuild. When it expires, 200 requests arrive before the first rebuild finishes, and the database runs the same heavy query 200 times at once. That slows it, so the rebuild takes 2 seconds, and now 2,000 requests pile up. The cache's average hit rate still reads 99%. Facebook measured the effect on a set of keys prone to it: a peak of 17,000 database queries a second, which fell to 1,300 once one client at a time could rebuild a key [1].

Used in: [distributed-cache](../design_docs/distributed-cache/) (a token lets one caller fetch), [url-shortener](../design_docs/url-shortener/) (requests for the same code share one read), [news-feed](../design_docs/news-feed/) (a page server asks once and shares the answer)

## How it works
Three defenses, from the simplest up:

1. **Request coalescing** (also "single flight"). Inside one server, the first miss starts the work, and later requests for that key wait for its result. Go has a package for it [2]. With 50 servers the database sees at most 50 queries, and for most systems that's enough.
2. **A lease from the cache.** The cache gives one caller in the whole fleet the right to rebuild, and tells the others to wait briefly or use the old value. Facebook's servers hand out one such token per key every 10 seconds [1].
3. **Early refresh.** Rebuild before the value expires. Each reader rolls dice, and the chance of volunteering rises as expiry nears. A reader refreshes early when `now - delta * beta * ln(random())` is past the expiry time, where `delta` is how long a rebuild takes and `beta` is usually 1 [3].

**Worked example**, the home page above, simulated over 100 expiries [4]:

| Defense | Rebuilds per expiry | Most at the same time | What readers notice |
|---|---|---|---|
| none | 198 | 237 | 200 ms or worse for everyone in the window |
| coalescing on 50 servers | up to 50 | 50 | 200 ms for those who wait |
| lease, serving the old value | 1 | 1 | nothing, but the value is 200 ms older |
| early refresh, `beta` 1 | 2.8 | 20, in the worst case | nothing |

```mermaid
sequenceDiagram
    participant R1 as Request 1
    participant R2 as Requests 2 to 200
    participant C as Cache
    participant DB as Database
    R1->>C: get home
    C-->>R1: miss, and a lease
    R2->>C: get home
    C-->>R2: the old value, marked stale
    R1->>DB: rebuild, 200 ms
    DB-->>R1: new page
    R1->>C: set home, with the lease
```

## Trade-offs and variants
**Serving old values is the strongest defense and a product decision.** It turns an expiry into a background job. HTTP caches have it as `stale-while-revalidate`. It doesn't suit a value that must disappear at once, such as a deleted post.

**The one doing the work may die.** A lease needs a timeout longer than a normal rebuild, or the key stays empty. Waiters need a deadline too, so that one stuck query doesn't hold every request.

**Errors need caching as well.** If the key doesn't exist, every request misses for good. Storing "not found" for a few seconds stops a flood of requests for a deleted item.

**Three relatives need different cures:**

| Problem | Sign | Cure |
|---|---|---|
| Many keys expire together, for example after a bulk load | a saw-tooth in database load, once per TTL | add a random 10% to each TTL |
| One key outgrows its cache server | one server at its limit, the others idle | keep the key inside each application server for a second, or copy it to several cache servers |
| The cache is gone or empty | the hit rate drops to zero | limit the database's traffic, fail some requests quickly, and let traffic back in steps |

The last is the dangerous one. A database sized for 5% of reads can't serve 100%, and if every request times out, nothing is ever stored and the cache stays empty. Facebook keeps about 1% of its cache machines as spares, called Gutter, that take over a failed server's keys with short lifetimes [1]. The alternative is an admission limit: if the database can take 50,000 reads a second, admit that many, and the cache refills itself.

At ten times the traffic, coalescing in each server weakens, since the fleet is ten times larger too. That is the point to move the decision into the cache, with a lease, or to send each key to one rebuilding server.

## In real systems
- **Discord** put a service between its API and its database, and routes each channel's requests to one instance. When many people open the same announcement, the first request starts one query and the rest subscribe to its result [5].
- **nginx** has both defenses as settings: `proxy_cache_lock` lets one request fill a new entry, and `proxy_cache_use_stale updating` serves the old one during a refresh [6].
- **Facebook's Memcached** combines the two: callers without a lease can take a recently deleted value marked as stale, which most of its applications accept [1].

## Check your understanding
1. A key is read 5,000 times a second and takes 1 second to rebuild. Compute the pile-up without a defense, with coalescing on 40 servers, and with a lease. Which result is still dangerous if the query locks a table?
2. A team adds random jitter to all TTLs, and the home page still causes a spike every minute. Explain why, and pick the defense that fits.
3. The cache cluster restarts empty at peak. The hit rate was 95% and the database runs at 60% of its limit on a normal day. What share of requests can be admitted in the first second, and what makes that share rise?

## My notes
<!-- yours -->

## Sources
1. [Scaling Memcache at Facebook](https://www.usenix.org/system/files/conference/nsdi13/nsdi13-final170_update.pdf), Nishtala et al., 2013. Read 12/31/26.
2. [Package singleflight](https://pkg.go.dev/golang.org/x/sync/singleflight), Go project, undated. Read 12/31/26.
3. [Optimal Probabilistic Cache Stampede Prevention](https://cseweb.ucsd.edu/~avattani/papers/cache_stampede.pdf), Vattani, Chierichetti and Lowenstein, 2015. Read 12/31/26.
4. A simulation run for this note: 1,000 random arrivals a second, 60-second TTL, 200 ms rebuild. Read 12/31/26.
5. [How Discord Stores Trillions of Messages](https://discord.com/blog/how-discord-stores-trillions-of-messages), Discord, 2023. Read 12/31/26.
6. [Module ngx_http_proxy_module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html), nginx, undated. Read 12/31/26.
