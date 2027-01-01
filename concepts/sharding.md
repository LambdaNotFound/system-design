# Sharding

## What it is
Sharding splits one dataset across several database machines, each holding some of the rows and serving all traffic for them. It raises the limits on storage and writes that one machine sets. Partitioning is the same split inside a single machine, where it makes big tables cheaper to scan and clean but adds no capacity.

## Why it matters
Read load has easier cures: indexes, a cache, replicas. Writes and storage don't, because every replica applies every write. When one primary can't keep up, splitting the data is what's left. Notion reached that point in 2020, when PostgreSQL's cleanup process (`VACUUM`) began to stall on its largest tables: dead rows kept their disk space, and the database was heading for transaction ID wraparound, where PostgreSQL refuses writes to protect itself [1].

Sharding too early is the commoner mistake. A single well-run PostgreSQL machine holds tens of terabytes and takes over 10,000 simple writes a second [2], which covers most products ([capacity numbers](capacity-numbers.md)).

Used in: [whatsapp](../design_docs/whatsapp/) (80,000 partitions, one scheme for chats and another for people), [chatgpt](../design_docs/chatgpt/) (256 shards of people), [distributed-cache](../design_docs/distributed-cache/), [facebook-live-comments](../design_docs/facebook-live-comments/), [yelp](../design_docs/yelp/) (rejected: 2.3 TB fits one machine)

## How it works
Two decisions carry the design: which column splits the rows, and what rule maps its values to machines [2][7].

**The shard key.** A good key has many values, spreads load evenly, and appears in the most frequent queries, so each of those goes to one shard. A chat system that splits messages by `chat_id` reads a conversation from one machine. Split by `message_id`, the same read would ask every machine.

**The rule.**

1. **Hash.** `hash(key)` picks the shard. Load spreads evenly and range scans over the key are lost. This is the usual default.
2. **Range.** Each shard holds a span of values, and a span that grows too large splits in two. Scans stay cheap, but a key that always rises, like a timestamp, sends every new row to the last shard.
3. **Directory.** A table says where each key lives. Any single customer can be moved, at the price of a lookup on every request and one more component that must stay up.

**Logical shards.** Hashing straight to machines makes growth painful, so most teams hash to a fixed, larger number of logical shards and place those on machines. Notion chose 480 logical shards on 32 databases, because 480 divides evenly by 32, 40, 48 and many more [1]. Growing from 32 to 40 machines moves whole shards, 15 a machine down to 12, and no row changes its logical shard.

**Worked example.** 6 TB of messages and 60,000 writes a second, on machines trusted with 2 TB and 10,000 writes each. Storage needs 3 machines and writes need 6, so writes decide: 8 machines leave a quarter spare. With 240 logical shards each machine holds 30, at 250 writes a second each. The busiest chat in the company does 400 writes a second. That is more than the average shard's whole load, but only 4% of a machine, so it's harmless. If one chat reached 12,000, no placement would help, since a single key can't be split by moving shards.

## Trade-offs and variants
**What is lost.** A transaction across shards needs [two-phase commit](two-phase-commit.md) or a [saga](sagas.md). A unique constraint holds only within a shard, unless the unique column is the shard key. A query without the shard key goes to all shards and is as slow as the slowest: if each of 64 shards answers slowly 1% of the time, 47% of such queries hit at least one slow shard.

**Hot shards** come from three causes with three different cures:

| Cause | Example | Cure |
|---|---|---|
| Rising key with range sharding | orders by `created_at` | hash the key, or prefix it with a small hash bucket and read all the buckets |
| One very hot key | a celebrity's profile | reads: cache or replicate it. Writes: append a number from 0 to N to the key and sum on read [3] |
| Uneven tenants | one customer with half the rows | a directory entry that gives it its own shard, or a second column in the key |

**Resharding** is where projects go wrong. The safe sequence is the same whatever the tool: copy the rows, apply new changes continuously, compare both copies, then switch reads and writes with a way back. Vitess, which shards MySQL, ships each of these as a command, comparison included [4].

| Variant | Pick it when |
|---|---|
| Application routes queries | there is one main access path and a small team that must keep its current database |
| Proxy that understands SQL (Vitess, Citus) | many services query the database and can't all change |
| A database that shards itself (DynamoDB, Cassandra, CockroachDB, Spanner) | the system is new, or its query patterns fit the product's limits |

Self-sharding databases remove the operations and keep the design problem. DynamoDB caps one partition at 3,000 read units and 1,000 write units a second [5], so a badly chosen key is throttled however large the table's budget is.

At ten times the load, a good key needs only more machines. What breaks first is whatever crosses shards: global counters, search, and reports move to their own systems fed by a change stream.

## In real systems
- **Notion** splits by workspace, since users query one workspace at a time, and keeps every table related to a block on the same shard so they can still share a transaction [1].
- **Figma** shards PostgreSQL behind its own proxy. Tables that share a key form a group and can be joined within it. It chose not to support atomic transactions across shards, and let product code handle partial failures [6].
- **DynamoDB** documents the suffix trick for hot keys: a random number from 1 to 200 after a date spreads one day's writes over 200 key values, and a read for the day must then query all 200 [3].

## Check your understanding
1. A ride-hailing service shards trips by `city_id` with a hash. Name the load problem that appears on New Year's Eve, and a key that keeps "trips of this rider" on one shard. What does that second key make expensive?
2. A table has 480 logical shards on 32 machines and must grow to 50. What goes wrong, and which machine counts near 50 avoid it?
3. A design has 800 GB of data, 3,000 writes a second and 90,000 reads a second. Argue for or against sharding, and say which number would change the answer.

## My notes
<!-- yours -->

## Sources
1. [Herding elephants: Lessons learned from sharding Postgres at Notion](https://www.notion.com/blog/sharding-postgres-at-notion), Notion, 2021. Read 12/31/26.
2. [Numbers to Know](https://www.hellointerview.com/learn/system-design/core-concepts/numbers-to-know) and [Sharding](https://www.hellointerview.com/learn/system-design/core-concepts/sharding), Hello Interview, undated. Read 12/31/26.
3. [Using write sharding to distribute workloads evenly](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-sharding.html), Amazon Web Services, undated. Read 12/31/26.
4. [Vitess: Resharding](https://vitess.io/docs/user-guides/configuration-advanced/resharding/), Vitess project, undated. Read 12/31/26.
5. [Designing partition keys](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html), Amazon Web Services, undated. Read 12/31/26.
6. [How Figma's databases team lived to tell the scale](https://www.figma.com/blog/how-figmas-databases-team-lived-to-tell-the-scale/), Figma, 2024. Read 12/31/26.
7. *Designing Data-Intensive Applications*, ch. 6, "Partitioning". From memory.
