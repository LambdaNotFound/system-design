# Kafka

## What it is
Apache Kafka is a cluster of servers that stores streams of messages as append-only files and lets many programs read them at their own pace. A stream is called a topic and is split into partitions, each a strictly ordered log. Reading doesn't remove anything: messages stay for a set time, often a week.

## Why it matters
Clicks on a site feed the ad bill, the fraud check, the dashboards and the recommendations. If the web server calls all four, it's as slow as the slowest and as reliable as the product of all four, and a fifth reader means a new release. With Kafka the server appends one message. Each reader follows the log on its own, and one that was down for an hour continues where it stopped. A new one can start from last week. The price is a system that thinks in partitions: their number and their key decide how far it scales, and what stays in order.

Used in: [youtube-top-k](../design_docs/youtube-top-k/) (views and events). Considered and rejected: [job-scheduler](../design_docs/job-scheduler/), [facebook-live-comments](../design_docs/facebook-live-comments/), [whatnot](../design_docs/whatnot/), [whatsapp](../design_docs/whatsapp/) (a log discards by age, and a chat must discard by confirmation)

## How it works
1. A producer sends a message with a key. The hash of the key picks the partition, so all messages with one key stay in order.
2. The partition's leader appends it. Followers on other servers copy it. Those that keep up form the in-sync set.
3. With `acks=all`, the producer gets its answer when the whole in-sync set has the message. `min.insync.replicas=2` refuses writes when fewer than two copies would exist [1].
4. Readers form a **consumer group**. Each partition goes to one member of the group, and the group stores how far it has read, the offset [2].
5. If a member dies, its partitions go to the others, which start at the last stored offset.

**Worked example.** 200,000 clicks a second of 500 bytes, kept for 7 days.

- Traffic in: 100 MB/s. With three copies: 300 MB/s of disk writes across the cluster.
- Storage: 100 MB/s × 604,800 s × 3 = 181 TB, so about 10 servers of 20 TB.
- Partitions: one consumer process handles 5,000 clicks a second, so 40 consumers are needed, and thus at least 40 partitions. 100 leave room, because more consumers than partitions sit idle.

**Why it's fast.** Messages travel in batches and are written in sequence to files that the operating system caches. To send them on, Kafka lets the system copy from that cache straight to the network [3]. LinkedIn measured 2 million small messages a second on three ordinary machines, each message stored three times [4].

**What a crash repeats.** A consumer reads messages 100 to 199, writes results to a database, and dies before storing its offset. Its successor starts at 100 and does them again. Storing the offset first would lose them instead. So delivery is at least once in practice, and the writes must be [idempotent](idempotency.md), for example by storing the offset in the same database transaction as the result.

## Trade-offs and variants
**Kafka or a task queue.** Kafka suits events that several systems read, in order, perhaps again. A [queue](message-queues.md) such as SQS suits jobs: one worker each, retries one by one, no order. Used as a job queue, Kafka has a flaw that surprises people: one job that takes 10 minutes blocks all those behind it in its partition.

**Choosing the key.** It should spread evenly and hold together what must be in order. `user_id` does both for clicks. `ad_id` puts a viral ad's whole traffic on one partition. Hello Interview lists the remedies: no key if order doesn't matter, a random suffix (`ad7:3`) with a second step that adds the parts up, or a compound key [5].

**Settings that lose data:**

| Setting | Gains | May lose |
|---|---|---|
| `acks=1` | a few ms | messages the leader confirmed and hadn't copied |
| `acks=all` with `min.insync.replicas=1` | writes go on with one copy left | the same, when that copy dies |
| Unclean leader election | availability | everything the new leader hadn't copied |
| Automatic offset storing | less code | messages taken and not yet processed |

Three copies, `acks=all` and a minimum of 2 is the usual safe set. It survives one lost server without losing messages or stopping.

**"Exactly once"** holds inside Kafka. A producer can write to several partitions and store its offsets in one transaction, and readers can skip messages of unfinished ones [6]. An email or a charge outside Kafka isn't covered.

**Keeping the latest per key.** A compacted topic keeps at least the last message for each key and drops older ones [7]. It then works as a table of current values that any new reader can load from the start.

**Poison messages.** One that always crashes its consumer blocks its partition forever. Kafka has no dead-letter queue of its own. The consumer has to catch the failure, send the message to another topic and move on.

**More work at once in one partition.** A consumer that waits 200 ms for another service does 5 messages a second, so 100 a second need 20 partitions. Handing messages to a pool of threads lifts that limit: 2 partitions with 10 threads each do the same. But threads finish out of order. Say 49 and 50 are done and 48 is still running. Storing 50 and then crashing skips 48 for good. Only the position before 48 may be stored, and after a crash 49 and 50 are done again. Order is lost as well, unless all messages with one key go to one thread [11][12].

At ten times the load, add brokers and move partitions. Adding partitions is easy and has one catch: `hash(key) mod partitions` changes, so new messages of a key go to another partition than its old ones, and order across that moment is lost. Most teams start with several times the number they need.

## In real systems
- **LinkedIn** built Kafka to carry activity data and logs to both real-time and batch systems, with consumers that pull at their own speed [8].
- **Newer Kafka versions** run without ZooKeeper, the separate coordination service it needed for years. A group of controllers keeps the cluster's metadata in a Raft-style log [9].
- **YouTube top-k in this repository** counts a view once it's in Kafka in two zones, and rebuilds lost counters by reading on from a stored position [10].

## Check your understanding
1. A topic has 12 partitions, and its group of 12 consumers falls behind by 1 million messages an hour. Is adding 12 consumers the fix? Give the order of steps that works.
2. Payments for one account must be applied in order, and one large account makes 20% of the traffic. Choose a key, and say what happens to its partition.
3. A team sets three copies, `acks=all` and `min.insync.replicas=3`. What did they gain over 2, and what happens during a routine restart of one server?

## My notes
<!-- yours -->

## Sources
1. [Kafka replication](https://docs.confluent.io/kafka/design/replication.html), Confluent, undated. Read 12/31/26.
2. [Kafka consumer design](https://docs.confluent.io/kafka/design/consumer-design.html), Confluent, undated. Read 12/31/26.
3. [Kafka: Design](https://github.com/apache/kafka/blob/trunk/docs/design/design.md), Apache Kafka, undated. Read 12/31/26.
4. [Benchmarking Apache Kafka: 2 Million Writes Per Second](https://engineering.linkedin.com/kafka/benchmarking-apache-kafka-2-million-writes-second-three-cheap-machines), LinkedIn, 2014. Read 12/31/26.
5. [Kafka](https://www.hellointerview.com/learn/system-design/deep-dives/kafka), Hello Interview, undated. Read 12/31/26.
6. [Message delivery guarantees for Apache Kafka](https://docs.confluent.io/kafka/design/delivery-semantics.html), Confluent, undated. Read 12/31/26.
7. [Kafka log compaction](https://docs.confluent.io/kafka/design/log_compaction.html), Confluent, undated. Read 12/31/26.
8. [Kafka: a Distributed Messaging System for Log Processing](https://notes.stephenholiday.com/Kafka.pdf), Kreps, Narkhede and Rao, LinkedIn, 2011. Read 12/31/26.
9. [KRaft: Apache Kafka Without ZooKeeper](https://developer.confluent.io/learn/kraft/), Confluent, undated. Read 12/31/26.
10. [YouTube top-k RFC](../design_docs/youtube-top-k/rfc.md), this repository. Read 12/31/26.
11. [KafkaConsumer](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html), section "Multi-threaded Processing", Apache Kafka, undated. Read 12/31/26.
12. [Parallel Consumer](https://github.com/confluentinc/parallel-consumer), Confluent, undated, the README. Read 12/31/26.
