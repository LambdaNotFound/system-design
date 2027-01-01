# Capacity numbers

## What it is
Capacity numbers are the rough limits and delays of today's servers, databases, caches and networks. They turn "a lot of traffic" into "three machines" or "three hundred". An estimate needs them only to the nearest power of ten, because its job is to choose between designs.

## Why it matters
A design for local business reviews opens with 64 database shards. The data is 10 million businesses at 1 KB, 10 GB, and perhaps 100 GB with the reviews. That fits in the memory of one ordinary server. The shards then cost months of work on cross-shard queries, and serve no purpose. Hello Interview calls premature sharding the most common mistake it sees [1]. The opposite error is rarer and worse: a plan for one database that turns out to need 300,000 writes a second.

Used in: the sizing section of every design in this repository, for example [url-shortener](../design_docs/url-shortener/), [youtube](../design_docs/youtube/) and [yelp](../design_docs/yelp/), which fits all its reviews on one SSD

## How it works
**Delays**, for one small operation [1][2]:

| | Time |
|---|---|
| Read from memory | 100 ns |
| Random read from SSD | 150 µs |
| Round trip inside a zone | 0.5 ms |
| Cache read over the network | under 1 ms |
| Round trip between zones | 1 to 2 ms |
| Database read: from its memory, from disk | 1 to 5 ms, 5 to 30 ms |
| Database commit | 5 to 15 ms |
| First byte from object storage [3] | 100 to 200 ms |
| Round trip between continents | 80 to 230 ms |

**Limits of one machine**, and when to think about more [1]:

| | Comfortable | Reconsider at |
|---|---|---|
| Cache server | 100,000 to 200,000 operations/s, up to 1 TB | 100,000/s sustained, or 1 TB |
| Relational database | 10,000 to 20,000 simple writes/s, 50,000 reads/s, 64 TiB | 10,000 writes/s, 50 TiB |
| Application server | 100,000 open connections, 8 to 64 cores | processor above 70% |
| Queue broker | up to 1 million small messages/s, 50 TB | 800,000/s |

**Arithmetic worth knowing.** A day has 86,400 seconds, close to 100,000. So 1 million a day is about 12 a second, and 1 billion a day is 12,000. Peak is usually 2 to 5 times the average. One KB times 1 billion is 1 TB.

**Worked example: a photo app.** 50 million daily users each open the app 5 times, and each opening reads 20 photos' records. 2% post one photo of 2 MB.

1. Opens: 50M × 5 ÷ 86,400 = 2,900/s, and 9,000/s at a peak of 3 times that.
2. Record reads at peak: 9,000 × 20 = 180,000/s. One database can't do it. A cache with a 95% hit rate takes most, which is one or two cache servers, and leaves 9,000/s for the database.
3. Writes: 1 million photos a day = 12/s, 36 at peak. Nothing to design.
4. Records: 1 million a day × 1 KB = 1 GB a day, under 2 TB in five years. One database, no shards.
5. Files: 1 million × 2 MB = 2 TB a day, 3.7 PB in five years: object storage.
6. Sent out at peak: 180,000 photos/s × 200 KB for a small version = 36 GB/s, or 288 Gbps. That needs a [content delivery network](content-delivery-networks.md).

Six lines settle the design: one database with a copy or two, a small cache, object storage and a CDN. Line 6 decided most and is the one often left out.

## Trade-offs and variants
**Which limit binds?** Each part has four: operations, bytes stored, bytes moved and connections. Computing one and moving on is the usual mistake. A cache of 50 GB at 20,000 reads a second looks idle, until each value is 200 KB and it has to send 32 Gbps.

| Old habit | Today |
|---|---|
| Shard past 100 GB | one server holds tens of TB |
| Cache because disks are slow | an indexed read from SSD takes about a millisecond or less |
| A queue in front of 5,000 writes/s | one PostgreSQL takes 10,000 to 20,000 simple ones |
| 10,000 connections are hard | 100,000 on one server is normal |

**Simple is the word that matters.** Limits for "writes" mean short ones with few indexes. A transaction over six rows with five [indexes](database-indexes.md) each is 30 changes, and a limit of 20,000 becomes less than 1,000. The honest way out is to measure: a test with real row sizes on one server takes an hour, and replaces most of this note.

**Copies are a separate question.** "It fits on one machine" settles capacity and says nothing about failure. The answer there is [replicas](replication.md), which most designs need from the first day.

**Averages hide the peak, and the peak hides the hot key.** 1 million reads a second over 1,000 shards is an easy 1,000 each, unless one celebrity draws 10%.

**State the assumption with the result.** "36 writes a second, if 2% post daily" can be corrected by whoever knows better. "Low write volume" can't.

At ten times the load, redo the lines and see which one crosses a limit first. In the photo app the writes still fit one database, and record reads pass 1.8 million a second, which takes some ten cache servers. The part that grows is rarely the one that a diagram spends its boxes on.

## In real systems
- **Kafka**: LinkedIn's test in 2014 reached 2 million messages of 100 bytes a second on three ordinary machines, each message stored on all three [4].
- **Amazon S3** takes at least 3,500 writes and 11,000 reads a second for each prefix of object names, and spreading names over more prefixes raises the total [3].
- **PostgreSQL** limits one table to 32 TB at its default page size, so a larger one has to be partitioned [5].
- **Amazon Aurora** grows one database volume to 256 TiB [6].

## Check your understanding
1. Estimate reads, writes, storage and outgoing bandwidth for a podcast app with 10 million daily listeners who each play 40 minutes at 64 kbps. Which number decides the design?
2. A queue is proposed in front of a database that gets 5,000 writes a second. List what would have to be true for the queue to be right.
3. A cache holds 100 GB and serves 80,000 reads a second of 100 KB each. Which limit is hit first on a 25 Gbps server, and how many servers does that take?

## My notes
<!-- yours -->

## Sources
1. [Numbers to Know](https://www.hellointerview.com/learn/system-design/core-concepts/numbers-to-know), Hello Interview, 2026 figures. Read 12/31/26.
2. [Latency Numbers Every Programmer Should Know](https://gist.github.com/jboner/2841832), after Jeff Dean and Peter Norvig, updated since. Read 12/31/26.
3. [Best practices design patterns: optimizing Amazon S3 performance](https://docs.aws.amazon.com/AmazonS3/latest/userguide/optimizing-performance.html), Amazon Web Services, undated. Read 12/31/26.
4. [Benchmarking Apache Kafka: 2 Million Writes Per Second](https://engineering.linkedin.com/kafka/benchmarking-apache-kafka-2-million-writes-second-three-cheap-machines), LinkedIn, 2014. Read 12/31/26.
5. [PostgreSQL Limits](https://www.postgresql.org/docs/current/limits.html), PostgreSQL project, undated. Read 12/31/26.
6. [Amazon Aurora size limits](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/CHAP_Limits.html), Amazon Web Services, undated. Read 12/31/26.
