# Every list in Cassandra vs Redis with cold files for post search

Design: [fb-post-search](../design_docs/fb-post-search/rfc.md) · Compared with: Hello Interview's [FB Post Search](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-post-search) · Reviewed in: rounds 1 to 3 ([ledger](../design_docs/fb-post-search/review-ledger.md)) · Decided: 01/01/27, every list in Cassandra and popular ones also in Redis, by the staff-engineer persona in the user's place

## What both share

Both build an [inverted index](../concepts/inverted-index.md) by hand: for each word, and each pair of neighboring words, one list of posts by time and one by likes. Both cap a list, at 10,000 posts here. Both move a post in the by-likes list only when its likes double, so that 100,000 likes a second don't become millions of writes. They part on where the lists live.

## The two answers

**Redis with cold files.** [Redis](../concepts/redis.md), a store that keeps its data in memory, holds the index. Words that nobody has searched for a while move to cheap file storage.

**Every list in Cassandra.** [Cassandra](../concepts/cassandra.md), a database that spreads rows over many machines and writes cheaply to disk, holds every list. Redis keeps a second copy of about a million popular ones, and can lose it.

## Where they part

**Size.** Pairs make the index large. An entry takes 121 bytes in Redis and 16 in Cassandra.

| What is held | Entries, both orders | One copy in Redis | Three copies in Cassandra |
| --- | --- | --- | --- |
| A million popular lists | 20 billion | 2.4 TB | 1 TB |
| Every full list | 6 trillion | 726 TB | 0.3 PB |
| Rare pairs as well | 220 trillion | 27 PB | 10.6 PB |

So nobody keeps it all in memory, and the real choice is between files and a database for the rest.

**New posts for cold words.** A cold list still gets new posts. At 10,000 posts a second, and with 30% of pairs rare (a guess), that is about 300,000 entries a second, and nearly each one belongs to a different list. A file can't take one more entry: it is read, changed and written again. Cassandra adds a row, and merges it later ([LSM trees](../concepts/lsm-trees.md)). If cold files are changed only now and then, a new post with a rare pair misses NFR3's minute.

**What a crash loses.** A Redis replica can lack writes that were already confirmed. When Redis is the only home of a list, a failover can lose posts from it, and the repair is to replay [Kafka](../concepts/kafka.md), the log that fed it. Here, a lost Redis server is filled again from Cassandra.

**What Cassandra costs:**

- 2,640 machines against 500 for Redis, with no spare write speed while an hour's backlog clears, if a machine writes 100,000 rows a second (a guess).
- Two copies of popular lists to keep equal. That needs filling, a 10-second lease for each Redis server, and a rule that the highest place wins.
- Slower reads for what Redis lacks: 200 ms for a list (a guess) against 5 ms.
- A database that refuses a read over 100,000 deleted or expired entries. That is why a list by likes is read bucket by bucket.

## When Redis with cold files is better

- Search covers single words, or a few thousand known phrases, so the whole index fits in memory.
- Old or rare words may be hours behind.
- The interview has 45 minutes. It has fewer parts to explain, and the move to cold files is one sentence.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Order by likes | Fetches twice as many candidates, then sorts them by true counts | Shows the stored order, which FR5 allows to be off by a factor of two |
| Where a post goes first | Kafka | The database, so that deletes work with Kafka stopped |
| Deletes | Not covered | Checked when a page is shown, never waiting for the index |
| Three or more words | A phrase, looked up by its pairs | The pair with the fewest posts, then a check of the text |

## In an interview

Start with Redis, and say what fits: a million popular words take 2.4 TB. Then count the pairs on the board. When the total passes a petabyte, ask how fresh a rare phrase must be. "Hours" keeps the cold files. "A minute" brings in the database.

## Check your understanding

1. The average post shrinks from 100 words to 20. Which row of the size table shrinks most, and does the choice change?
2. A cold word suddenly trends. Describe what happens to its first thousand searches in each design.
3. Redis loses all its servers. What do people see here for the next few minutes, and what limits it?

## Sources

- **The [RFC](../design_docs/fb-post-search/rfc.md) and its review ledger,** for every figure not listed below. Most of its rates are guesses that its load test must settle.
- **Hello Interview's article,** read 12/31/26, as recorded in the design's [scoping record](../design_docs/fb-post-search/scoping-record.md).
- **This note's own arithmetic:** 1M × 20,000 entries × 121 B = 2.4 TB, and × 16 B × 3 = 0.96 TB; 315M lists × 10,000 × 2 = 6.3T entries, taken as 6T: × 121 B = 726 TB, and × 16 B × 3 = 0.29 PB; 110T × 2 × 121 B = 26.6 PB; rare pairs, 10,000 × 99 × 30% = 297,000 a second.
