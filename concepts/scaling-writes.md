# Scaling writes

## What it is
Scaling writes means accepting more changes than one database machine can store. Copies and caches don't help, because every copy has to take every write. Four things do: make each write cheaper, send fewer of them, spread them over machines, or spread them over time.

## Why it matters
A fleet of 1 million phones reports a position every 5 seconds: 200,000 writes a second, against about 10,000 for one relational database ([capacity numbers](capacity-numbers.md)). Adding four read copies leaves five machines that each have to apply 200,000 writes. A queue in front fills by 190,000 messages a second and never empties.

Used in: [youtube-top-k](../design_docs/youtube-top-k/) (views added up by video and minute), [facebook-live-comments](../design_docs/facebook-live-comments/) (comments in a flood, inserted in batches), [whatnot](../design_docs/whatnot/) (several bids in one commit), [whatsapp](../design_docs/whatsapp/) (messages spread over partitions)

## How it works
The four moves, in the order to try them:

1. **Cheaper writes.** Drop indexes that no query needs. Let the database flush many commits to disk together. Use a bigger machine. If nearly everything is a write, use a store that appends instead of updating in place, built on an [LSM tree](lsm-trees.md).
2. **Fewer writes.** Collect changes for a short time, add up those for the same key, and write the sum.
3. **Spread over machines.** [Shard](sharding.md) by a key that divides the writes evenly [6]. Split a table by use as well: a post's text changes once and its like count changes constantly, so they belong in different stores.
4. **Spread over time.** A [queue](message-queues.md) absorbs a short burst. Past that, drop the writes that matter least.

**Worked example: does batching help?** A site gets 50,000 likes a second. A batcher adds up likes for each post and writes one sum per post at the end of each window. The number of different posts is an assumption.

| Window | Likes in it | Different posts | Writes a second | Saved |
|---|---|---|---|---|
| none | | | 50,000 | |
| 1 s | 50,000 | 40,000 | 40,000 | 1.25 times |
| 10 s | 500,000 | 200,000 | 20,000 | 2.5 times |
| 60 s | 3,000,000 | 600,000 | 10,000 | 5 times |

Batching saves only as much as keys repeat within the window. Where likes are spread thin, a minute of delay buys a factor of 5. For one viral post with 20,000 likes a second, a window of 1 second turns 20,000 writes into 1. So batching is the cure for a hot key, and shards are the cure for sheer volume. A site with both problems needs both.

## Trade-offs and variants

| Move | Pick it when | What it costs |
|---|---|---|
| Append-only store | writes dominate, and reads go by key | reads look in several places |
| Batching | many writes hit the same keys, or a short delay is fine | the window's delay, and its contents in a crash |
| Shards | the total is too large, and a good key exists | queries across shards, and moving data later |
| Queue | bursts are short | answers say "accepted", and "stored" comes later |
| Shedding | some writes are worth less than others | lost data, chosen in advance |

**A batch in memory can be lost.** If the batcher reads from a log such as [Kafka](kafka.md), it can read again after a crash. Then the danger is counting twice: it wrote `+100`, died before saving its position, and writes `+100` again. Saving the position in the same transaction as the sum closes that gap. If the batcher itself told the users "done", a crash loses what they were promised.

**A queue hides an overload.** With 12,000 writes a second arriving and 10,000 stored, the line grows by 2,000 a second. After an hour 7.2 million writes wait, and each new one is 12 minutes late. That is fine for a one-hour peak and a failure as a steady state. The queue buys time only if the average is below what the database can store.

**One key can outgrow a shard.** A counter can be split into 10 rows under 10 names: each write picks one, and a read adds up all ten. Splitting only the keys that are hot saves reads, but writers and readers must then agree on which keys are split. The simple version has readers always look for the extra rows [1]. This works for values that can be added. Values that depend on order, such as bids, need [one owner](contention.md) that applies them in turn.

**What to drop.** The best writes to lose are those the next one replaces: a position from 5 seconds ago is worthless once a new one arrives. Refusing isn't free either. Google's guide to overload describes servers that spend most of their processor time turning requests away, and has clients stop sending when too many of their recent requests were refused [2].

**Adding up in layers.** When every server sends its sums to one place, that place becomes the hot spot. A layer in between helps: 1,000 servers report to 30, and those to 1. Each layer adds its window to the delay.

At ten times the load, move 1 is used up and the shard key decides the rest. A key that is even today can fail tomorrow, when one customer grows to half the traffic, so the busiest key deserves its own alarm beside the total.

## In real systems
- **DynamoDB's guide** spreads a busy key by adding a suffix. Its example writes one day's items under 200 suffixes, and reading the day takes 200 queries. A suffix computed from the order's ID spreads writes as well, and lets one order be found with one read [3].
- **PostgreSQL** groups commits that wait for the same disk flush. It can also confirm a commit before the flush: a crash then loses the last few transactions, without damaging the rest. The setting can be chosen per transaction, so view counts can use it while payments don't [4].
- **Stripe** keeps a share of its servers for critical calls, such as creating charges, and refuses less important ones above the rest. When servers still back up, it drops traffic by worth, starting with test requests [5].

## Check your understanding
1. Sensors send 100,000 readings a second from 100,000 devices, one each per second. Every reading must be kept. Say which of the four moves helps and which doesn't, and why.
2. In the worked example, the window grows from 60 seconds to 10 minutes. Estimate what it saves, and say what gets worse for the author of a new post.
3. A batcher writes its sums and then saves its position in the log. It crashes between the two. What does the count show afterwards, and what would change if the order were reversed?

## My notes
<!-- yours -->

## Sources
1. [Scaling Writes](https://www.hellointerview.com/learn/system-design/patterns/scaling-writes), Hello Interview, 2025. Read 12/31/26.
2. [Handling Overload](https://sre.google/sre-book/handling-overload/), *Site Reliability Engineering*, ch. 21, Google, 2016. Read 12/31/26.
3. [Using write sharding to distribute workloads evenly](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-sharding.html), Amazon DynamoDB Developer Guide, 2026. Read 12/31/26.
4. [Asynchronous Commit](https://www.postgresql.org/docs/current/wal-async-commit.html), PostgreSQL documentation, 2026. Read 12/31/26.
5. [Scaling your API with rate limiters](https://stripe.com/blog/rate-limiters), Stripe, 2017. Read 12/31/26.
6. *Designing Data-Intensive Applications*, ch. 6, "Partitioning". From memory.
