# Redis

## What it is
Redis is a server that keeps data structures in memory: strings, hashes, lists, sets, sorted sets, streams. Programs read and change them over the network with small commands that run one at a time. It's used as a cache, a counter, a ranking, a lock and a light message bus [10]. Valkey is an open-source fork with the same commands.

## Why it matters
A limit of 100 requests a minute for each user needs a count that every server can read and raise at once. In a relational database that is a row update on each request, with a commit of several milliseconds. In Redis, `INCR` takes microseconds of work and returns the new count, and two servers can't read the same old value, because nothing else runs in between. The same server will also lose its latest writes in some failures, after it has confirmed them. Designs go wrong when they use it for the first property and forget the second.

Used in: [rate-limiter](../design_docs/rate-limiter/) (Valkey, 24 machines paired across zones). Considered and rejected, each time because a failover can forget confirmed writes: [ticketmaster](../design_docs/ticketmaster/), [uber](../design_docs/uber/), [chatgpt](../design_docs/chatgpt/), [distributed-cache](../design_docs/distributed-cache/)

## How it works
**One command at a time.** Commands run on a single thread, so each is atomic without locks. One server does about 180,000 small `SET`s a second in Redis's own benchmark, with a median of 0.14 ms [1]. The same thread explains the main trap: one slow command stops everyone. `KEYS *` over 10 million keys may block for seconds.

**Several steps as one.** A Lua script runs without interruption, so "read, decide, write" can't be raced [2].

**Worked example: a sliding limit.** At most 3 requests per 60 seconds for user 42, with a sorted set whose scores are times:

| Time | Script does | Set afterwards | Answer |
|---|---|---|---|
| 10 | drop scores below -50, count 0, add 10 | 10 | allow |
| 30 | count 1, add 30 | 10, 30 | allow |
| 65 | drop below 5, count 2, add 65 | 10, 30, 65 | allow |
| 68 | drop below 8, count 3 | 10, 30, 65 | refuse |
| 71 | drop below 11, which removes 10; count 2, add 71 | 30, 65, 71 | allow |

**Keeping data.** Two ways, often together [3]. A snapshot (RDB) writes everything to disk every few minutes, and a crash loses what came since. A log (AOF) records each write, and by default is forced to disk once a second, so a crash loses up to a second.

**Copies.** A primary confirms a write before its replicas have it [4]. If it dies in that gap, the promoted replica never knew the write.

**Cluster.** Keys hash to 16,384 slots, and each primary owns some. Clients remember the map, and a server that gets the wrong key answers `MOVED` with the right address. Commands over several keys work only within one slot. `{user:42}:posts` and `{user:42}:likes` share one, because only the part in braces is hashed [5].

## Trade-offs and variants

| Used as | Structure | What can go wrong |
|---|---|---|
| [Cache](caching.md) | strings with a TTL | full memory refuses writes unless an [eviction policy](cache-eviction.md) is set |
| Ranking | sorted set: update and top 10 in microseconds | one huge set lives on one server |
| Rate limit | counter or sorted set, in a script | a failover forgets recent requests: usually fine |
| Lock | `SET key token NX PX 30000` | two holders, see below |
| Job queue | stream with consumer groups | memory fills when workers stop |
| Live fan-out | pub/sub | a subscriber that is away misses the message for good [6] |

**A lock that isn't one.** A client takes a lock for 30 seconds and pauses for 40, in garbage collection or on a slow disk. The lock expires, a second client takes it, and then the first wakes up and writes. Both believed they held it. Kleppmann separates two uses [7]. For saving work, as in "only one server should rebuild this page", a rare double is cheap and one Redis is enough. For correctness, the resource itself must check: each lock grant carries a growing number, and the store refuses a number lower than one it has seen. Redis's lock doesn't provide such a number. A row lock or a condition in the database often replaces the whole thing.

**What about `WAIT`?** It holds a client until some replicas have the write. Redis's documentation is clear that this makes loss rarer and doesn't make the system strongly consistent [4].

**Against Memcached.** Memcached stores plain values on many threads and does nothing else, so it's a fine pure cache. Redis adds structures, scripts, copies and persistence.

**Hot keys.** All traffic for one key goes to one server and one thread. Remedies are a copy inside each application server for a second, reads from replicas, or splitting a counter into `likes:7:0` to `likes:7:9` and adding them up.

At ten times the traffic, adding primaries works as long as load is spread over many keys. Memory is the other bound: 1 billion small keys take roughly 100 GB once overhead is counted, so very large sets with rare access belong on disk.

## In real systems
- **Redis Cluster's own specification** promises only a best effort to keep confirmed writes, and says that the window for loss is larger for clients on the minority side of a network split [5].
- **Slack** ran its job queue on Redis lists, until a slow database let the queue fill the memory and even removing jobs failed. Kafka now sits in front as the durable part [8].
- **The rate limiter in this repository** checks and counts a request's three rules in one message, with a function that Valkey runs uninterrupted [9].

## Check your understanding
1. Replace the sorted set in the worked example with one counter for each minute. Show a burst that the counter allows and the sorted set refuses, and say what the counter saves.
2. A shop holds seats with an expiring Redis key for 10 minutes while the buyer pays. List the two failures that sell a seat twice, and the check that prevents both.
3. A leaderboard for 200 million players is one sorted set, and its server is at its limit. Propose a split that still answers "top 100" and "my rank".

## My notes
<!-- yours -->

## Sources
1. [Redis benchmark](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/), Redis, undated. Read 12/31/26.
2. [Scripting with Lua](https://redis.io/docs/latest/develop/programmability/eval-intro/), Redis, undated. Read 12/31/26.
3. [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/), Redis, undated. Read 12/31/26.
4. [Redis replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/), Redis, undated. Read 12/31/26.
5. [Redis cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/), Redis, undated. Read 12/31/26.
6. [Redis Pub/sub](https://redis.io/docs/latest/develop/pubsub/), Redis, undated. Read 12/31/26.
7. [How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html), Martin Kleppmann, 2016. Read 12/31/26.
8. [Scaling Slack's Job Queue](https://slack.engineering/scaling-slacks-job-queue/), Slack, 2017. Read 12/31/26.
9. [Rate limiter RFC](../design_docs/rate-limiter/rfc.md), this repository. Read 12/31/26.
10. [Redis](https://www.hellointerview.com/learn/system-design/deep-dives/redis), Hello Interview, 2026. Read 12/31/26.
