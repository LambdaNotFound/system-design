# Concepts

Notes on building blocks and theory: consistent hashing, replication, CAP, LSM trees, and so on. Design docs link here instead of re-explaining them.

Start one in Claude Code with `/write-concept <concept>`. Claude reads the primary sources, writes `concepts/<slug>.md` to this [spec](../.claude/skills/write-concept/note-spec.md), and adds its line to the index below. Every source in a note says whether Claude read it or cites it from memory. Annotate freely under **My notes**: Claude never edits that section, also when it revises the note.

A concept can have a crate too: `/implement-design <slug>` builds it in `src/<slug>/`, adds a `**Code:**` line under the note's title, and keeps its plan and review ledger in a folder beside the note, `concepts/<slug>/`.

## Patterns

Most interview problems combine two or three of these. The list and the problems are from Hello Interview's [patterns](https://www.hellointerview.com/learn/system-design/patterns) (read 12/31/26). [Problem breakdowns](../design-doc/problem-breakdowns.md) says which of the problems have a design here.

| Pattern | The sign that a problem needs it | Notes | Problems that use it |
|---|---|---|---|
| Contention | two people can claim the same thing, and only one may get it | [contention](contention.md), then the lock or check it picks | Ticketmaster, Online Auction, Rate Limiter, Online Chess, Flash Sale |
| Real-time updates | someone has to see a change soon, without asking for it | [real-time updates](realtime-updates.md) | Ticketmaster, Uber, WhatsApp, Robinhood, Google Docs, Strava, Online Auction, FB Live Comments, Online Chess, ChatGPT, Flash Sale |
| Scaling reads | each item is read far more often than it changes | [scaling reads](scaling-reads.md), [caching](caching.md) | Ticketmaster, Bitly, Instagram, FB News Feed, YouTube Top K, Yelp, Distributed Cache, Rate Limiter, YouTube, FB Post Search, Local Delivery Service, News Aggregator, Metrics Monitoring |
| Scaling writes | events, positions or counters arrive faster than one database stores them | [scaling writes](scaling-writes.md), [sharding](sharding.md) | YouTube Top K, Strava, Rate Limiter, Job Scheduler, Ad Click Aggregator, FB Post Search, Metrics Monitoring, Notification System, Flash Sale |
| Large blobs | users send or fetch files of more than about 10 MB | [large blobs](large-blobs.md), [content delivery networks](content-delivery-networks.md) | Instagram, Dropbox, YouTube |
| Long-running tasks | one request starts work that takes more than a few seconds | [long-running tasks](long-running-tasks.md), [message queues](message-queues.md) | Instagram, LeetCode, Job Scheduler, ChatGPT |
| Multi-step processes | several services must all act, and a failure halfway has to be undone | [sagas](sagas.md), [Temporal](temporal.md), [idempotency](idempotency.md) | Uber, Payment System, Notification System |
| Nearby search | results depend on where the user is | [geospatial indexes](geospatial-indexes.md) | Uber, Local Delivery Service |

## Index

- [API authentication](api-authentication.md): how a server recognizes a caller on every request, by a session, a signed token or a key, how each is revoked, and where the ownership check belongs
- [API gateway](api-gateway.md): the one address clients know: routing to services, with credentials and rate limits checked once on the way in
- [API styles](api-styles.md): REST, gRPC and GraphQL: what each exposes, where each fits, and how errors and versions stay compatible
- [Cache eviction](cache-eviction.md): what a full cache throws out: LRU, LFU, FIFO and the newer policies with a trial period, and why a scan hurts the simple ones
- [Cache invalidation](cache-invalidation.md): telling every copy that a value has changed, from the browser to Redis, with version numbers and a second write for the messages that arrive late
- [Cache stampedes](cache-stampedes.md): many requests rebuilding the same expired key at once, and the cures: one rebuild shared by all, a lease, early refresh, and a plan for an empty cache
- [Caching](caching.md): keeping copies of slow or costly data in a fast place, the four patterns for reading and writing through it, and how the copies go stale
- [CAP theorem](cap-theorem.md): when the network splits a replicated store, each operation is refused or may be answered with old data; without a split the choice is between latency and consistency
- [Capacity numbers](capacity-numbers.md): rough limits and delays of today's servers, databases, caches and queues, and how to turn a traffic guess into a machine count
- [Cassandra](cassandra.md): a database of equal machines without a leader, where each request chooses how many copies must answer and each question needs its own table
- [Choosing a database](choosing-a-database.md): five questions in order, starting from PostgreSQL and looking for a reason to leave: how it's read, what changes together, how much, how long it may stop, and which totals
- [Consistency models](consistency-models.md): what a read may return when data has several copies, from strong and causal to read-your-own-writes, bounded staleness and eventual
- [Consistent hashing](consistent-hashing.md): spreading keys over servers so that adding or removing one moves only its share of the keys, with virtual nodes, fixed partitions and the other variants
- [Content delivery networks](content-delivery-networks.md): caching servers in many cities that answer for the origin: cache keys, lifetimes, purging, and the middle tier that protects the origin
- [Contention](contention.md): how to choose among conditional writes, locks, version checks, holds and a single owner when many requests change one thing
- [Data modeling](data-modeling.md): deciding what records exist, what identifies them and which facts are stored twice, starting from the questions the system must answer
- [Database indexes](database-indexes.md): sorted copies of some columns that find rows without reading the table: B-trees, column order, covering and partial indexes, and what each write pays
- [Database types](database-types.md): the ten main categories of database, the most popular products in each, and what each gives up for what it does well
- [Deadlock handling](deadlock-handling.md): break or prevent cycles of transactions waiting on each other's locks, by lock ordering, wait-die or wound-wait, delayed detection, or timeouts
- [DynamoDB](dynamodb.md): AWS's managed key-value database: partition and sort keys, limits per partition, conditional writes, indexes, and what each request costs
- [Elasticsearch](elasticsearch.md): a search engine on a cluster of machines: shards, one-second visibility, two-step queries, and how the copy is kept in step with the database
- [Flink](flink.md): a stream processor that keeps state inside the program: windows by event time, watermarks for late events, and checkpoints that survive a crash
- [Follower reads](follower-reads.md): a read served by a non-leader replica at a timestamp it can prove complete, trading a few seconds of staleness for a local answer
- [Geospatial indexes](geospatial-indexes.md): finding rows near a point by cutting the map into fixed cells or a tree: geohash, hexagons, quadtree and R-tree, and why borders need care
- [Idempotency](idempotency.md): making a repeated request harmless, by nature or with a key that the server remembers in the same transaction as the work
- [Inverted index](inverted-index.md): a map from each word to the documents that hold it, which makes text search read a few lists, at the cost of many writes per document
- [Kafka](kafka.md): ordered logs split into partitions that many groups read at their own pace: keys, in-sync copies, offsets, and which settings lose data
- [Large blobs](large-blobs.md): moving big files straight between the client and storage with signed links, in parts that resume, while the application keeps only the record
- [Load balancing](load-balancing.md): spreading requests over servers that do the same work: layer 4, layer 7 or in the client, how a server is picked, and what counts as healthy
- [Long-running tasks](long-running-tasks.md): answering a slow request at once with a job ID while separate workers do the work, and what happens when a worker dies
- [LSM trees](lsm-trees.md): storage that collects writes in memory and merges sorted files in the background, so writes are cheap and reads, deletes and disk space pay
- [Message queues](message-queues.md): storing work between the program that makes it and the one that does it: task queues and logs, redelivery, order, and what a backlog costs
- [Multi-region](multi-region.md): running in data centers far apart to outlive a lost region or be near users: where each row may be written, what a write then costs, and what a failover loses
- [Optimistic concurrency control](optimistic-concurrency-control.md): work without locks, check before the writes take effect, and retry on conflict, which wastes work on hot keys
- [Pagination](pagination.md): returning a long list in parts, by offset or by cursor, and what happens to the reader when the list changes between pages
- [Phantom reads](phantom-reads.md): rows that enter or leave a query's result because of a concurrent write, which row locks miss; stopped by range locks, a materialized row, a unique constraint or serializable snapshot isolation
- [PostgreSQL](postgresql.md): the relational database to start with: transactions over everything in one store, row versions and vacuum, and the order of remedies before sharding
- [Real-time updates](realtime-updates.md): getting new data to a client soon after it appears, by polling, long polling, server-sent events or WebSockets, and catching it up after a disconnect
- [Redis](redis.md): data structures in memory behind small atomic commands: cache, counter, ranking, lock and message bus, and the confirmed writes a failover can forget
- [Replication](replication.md): keeping copies of the data on several machines: who may accept a write, how many copies must have it before it counts, and what a failover can lose
- [Retries and circuit breakers](retries-and-circuit-breakers.md): timeouts, backoff with jitter, retry budgets and breakers, which hide brief faults and, used carelessly, turn a small fault into an outage
- [Rollups](rollups.md): ready-made totals by minute or hour in place of raw events, which of them can be added up again later, and when the raw events stay the truth
- [Sagas](sagas.md): one operation done as a series of separate commits, each early step paired with an undo, for work that spans services or shards without a shared transaction
- [Scaling reads](scaling-reads.md): the order of steps when reads outgrow the database, from an index to read copies, caches and a CDN, and how to match the step to the cause
- [Scaling writes](scaling-writes.md): four moves when changes outgrow one database: cheaper writes, batching, shards, and queues or shedding, with what each can lose
- [Sharding](sharding.md): splitting one dataset over several database machines by a shard key, which raises the limits on writes and storage and makes work across shards expensive
- [Snapshot isolation](snapshot-isolation.md): each transaction reads one consistent snapshot without blocking writers and aborts on a write-write conflict, which still allows write skew
- [Temporal](temporal.md): long programs that survive crashes, because every step's result is in a history that the code is replayed against
- [Transport protocols](transport-protocols.md): TCP, UDP and QUIC: what each guarantees, how many round trips it spends before the first byte, and what one lost packet stalls
- [Two-phase commit](two-phase-commit.md): commit on every participant or on none, by a vote and then a logged decision, at the cost of blocking when the coordinator fails
- [Two-phase locking](two-phase-locking.md): take locks as a transaction runs and release none until it takes no more, usually holding them to commit, which makes concurrent transactions serializable at the cost of waits
- [ZooKeeper](zookeeper.md): a small voting store where servers agree who leads and who is alive, with ephemeral nodes, watches and the fencing that the protected store has to add
