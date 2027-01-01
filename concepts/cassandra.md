# Cassandra

## What it is
Apache Cassandra is a database spread over many equal machines, with no leader. Any machine accepts any request, each row lives on several of them, and the client chooses for each request how many must answer. It looks a little like SQL, with tables and rows, but a query may only follow the table's key. ScyllaDB is a faster rewrite with the same interface.

## Why it matters
A service records 500,000 sensor readings a second, around the clock. On a database with one leader that is far past the limit, and [sharding](sharding.md) it by hand means failovers, rebalancing and routing to build and run. Cassandra was made for that: add machines and the write capacity grows with them, and losing one isn't an event that stops writes. The bill comes with the first new question. "Which sensors were above 40 degrees yesterday?" can't be answered from a table keyed by sensor, short of reading everything.

Used in: [netflix](../design_docs/netflix/) (viewing positions, written in any region). Considered and rejected: [whatsapp](../design_docs/whatsapp/) (two replicas could give out the same place in a chat), [chatgpt](../design_docs/chatgpt/) (deleted text can come back), [facebook-live-comments](../design_docs/facebook-live-comments/)

## How it works
**Placement.** A hash of the partition key gives a position on a ring, and the next three machines along it, in different zones, hold the row ([consistent hashing](consistent-hashing.md)). Machines learn about each other by gossip: each tells a few others, every second, what it knows [1].

**The key has two parts.** In `PRIMARY KEY ((channel_id, day), message_id)`, the part in double brackets is the partition key and decides the machines. The rest, the clustering key, sorts rows inside the partition. "The newest 50 messages of channel 7 today" is one read from one place.

**Worked example: consistency per request.** Three copies, A, B and C. A write of `x = 2` reaches A and B, while C is restarting.

| Write waits for | Read asks | Result |
|---|---|---|
| ONE | ONE | may ask C and get the old value |
| QUORUM (2) | QUORUM (2) | any two include A or B, so the new value is seen |
| QUORUM | ONE | may ask C: old |
| ALL | ONE | the write fails while C is down |

When copies disagree, the value with the newest timestamp wins [1]. Two people who edit the same cell at the same time aren't both kept, and a machine with a fast clock wins arguments it should lose.

**Storage** is an [LSM tree](lsm-trees.md): a log, a table in memory, sorted files that never change, and merging in the background [2].

**Repairing what was missed** happens in three ways. The machine that took the write keeps a hint for a copy that is down, for up to 3 hours by default [3]. A read that sees different answers fixes the stale copy. And a scheduled repair compares copies, and must run more often than the ten days for which delete markers are kept, or deleted rows come back.

## Trade-offs and variants
**Model a table for each question.** There are no joins. Messages by channel and messages by author are two tables, and the application writes both. [Data modeling](data-modeling.md) covers this way of working.

**Limit partitions.** A partition lives whole on its machines. With `channel_id` alone as the key, a busy channel grows for years until reads slow down and repairs fail. Adding a time bucket to the key, such as the day, caps it. Cassandra's guide shows how to compute the size and when to split [4]. Discord keys its messages by channel and a fixed time window for the same reason [7].

**No transactions in the usual sense.** A single row, or several rows of one partition, change together. For "insert only if absent" there are lightweight transactions, which run a round of agreement (Paxos) among the copies and cost several times a normal write [5]. Hello Interview's article says that Cassandra has no transactions at all [9], which is a fair rule for choosing it and slightly too strong as a fact.

| | Cassandra | [DynamoDB](dynamodb.md) | [PostgreSQL](postgresql.md) |
|---|---|---|---|
| Writes at | any copy | the partition's leader | one leader |
| Consistent reads | by quorum, last write wins | yes, on request | yes |
| Operations | a team's job | none | moderate |
| Several regions | built for it | global tables | replicas only |
| New questions | a new table | a new index or table | a query |

**Choose it** for huge, steady, append-heavy data with known questions: messages, sensor data, activity logs, viewing history. **Avoid it** for money, stock or anything that reads, decides and writes, for data that fits one PostgreSQL server, and for work queues, whose deletes leave markers that every read must pass.

**Writes are cheap, reads less so.** A read may look into several files on two machines. With a [cache](caching.md) or a service that joins identical requests in front, hot partitions become bearable.

At ten times the load, double the machines and then double again. Each step moves data for hours, so it has to start before the cluster is full. Half-empty disks are normal, since merging needs room to write new files before old ones go.

## In real systems
- **Facebook** built Cassandra for searching the inbox, with writes from many regions [6].
- **Discord** ran trillions of messages on 177 Cassandra machines. Hot channels and pauses caused constant care, and it moved to ScyllaDB with 72 machines and a service in front that merges equal reads [7].
- **Netflix's design in this repository** lets every region write viewing positions, and the highest time wins. Film rights stay out of it, because a region couldn't tell that it had missed a change [8].

## Check your understanding
1. Design the table for "a user's notifications, newest first, kept for 90 days". Give the full key and the largest partition for a very active user.
2. With three copies, writes at QUORUM and reads at ONE, which promise to users breaks, and what are the two ways to restore it, with their costs?
3. A machine was down for 5 hours. Say which writes it has after one hour back, which it lacks, and how it gets them.

## My notes
<!-- yours -->

## Sources
1. [Cassandra: Dynamo](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html), Apache Cassandra, undated. Read 12/31/26.
2. [Storage engine](https://cassandra.apache.org/doc/latest/cassandra/architecture/storage-engine.html), Apache Cassandra, undated. Read 12/31/26.
3. [Hints](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/hints.html), Apache Cassandra, undated. Read 12/31/26.
4. [Evaluating and refining data models](https://cassandra.apache.org/doc/latest/cassandra/developing/data-modeling/data-modeling_refining.html), Apache Cassandra, undated. Read 12/31/26.
5. [Guarantees](https://cassandra.apache.org/doc/latest/cassandra/architecture/guarantees.html), Apache Cassandra, undated. Read 12/31/26.
6. [Cassandra: A Decentralized Structured Storage System](https://www.cs.cornell.edu/projects/ladis2009/papers/lakshman-ladis2009.pdf), Lakshman and Malik, Facebook, 2009. Read 12/31/26.
7. [How Discord Stores Trillions of Messages](https://discord.com/blog/how-discord-stores-trillions-of-messages), Discord, 2023. Read 12/31/26.
8. [Netflix RFC](../design_docs/netflix/rfc.md), this repository. Read 12/31/26.
9. [Cassandra](https://www.hellointerview.com/learn/system-design/deep-dives/cassandra), Hello Interview, undated. Read 12/31/26.
