# Flink

## What it is
Apache Flink is a system that runs programs over endless streams of events, such as "clicks per ad per minute" or "three failed logins within ten seconds". It spreads the work over many machines and keeps the running counts itself, inside the program. After a crash it restores those counts to a consistent point and goes on. This kind of software is called a stream processor.

## Why it matters
A service reads clicks from [Kafka](kafka.md) and adds them up in memory, one total per ad and minute. Then three things happen. It crashes, and the last minutes of totals are gone. Traffic doubles, and the totals have to be divided over more machines while events keep arriving. A phone that was in a tunnel sends clicks from four minutes ago, for a minute whose total was already published. Each has a known cure, and building all three together is a project of months. Flink has them ready, and costs a cluster that somebody has to run.

Used in: no design yet. [youtube-top-k](../design_docs/youtube-top-k/) considered it and builds its own counters with a second live copy, because its lists can't wait while a lost machine's state is restored

## How it works
A program is a chain of steps: a source, operators, a sink. `keyBy(ad_id)` sends all events of one ad to the same worker, which keeps that ad's state on the spot, so there's no database call for each event.

**Windows** cut the endless stream into pieces: every minute (tumbling), the last five minutes recomputed each minute (sliding), or until a user is quiet for 30 minutes (session).

**Watermarks** say when a piece is complete. Flink can count by the time in the event. A watermark of 12:01:00 in the stream declares that nothing older is expected any more [1]. A common rule sets it some seconds behind the highest time seen.

**Worked example.** Clicks on ad 7, one-minute windows, watermark 10 seconds behind:

| Click arrives, with time | Watermark after it | Window 12:00 |
|---|---|---|
| 12:00:05 | 11:59:55 | 1 |
| 12:00:58 | 12:00:48 | 2 |
| 12:01:04 | 12:00:54 | 2 (this one belongs to 12:01) |
| 12:00:40, delayed | 12:00:54 | 3 |
| 12:01:12 | 12:01:02 | closed, result 3 |
| 12:00:59, very late | 12:01:02 | dropped by default |

A longer delay catches more stragglers and publishes every result later. Windows can also stay open for late events for a set time and correct their result, or hand late events to a separate output [2].

**Checkpoints.** At intervals, Flink sends markers (barriers) through the stream along with the events. An operator that has seen the marker on all its inputs saves its state to remote storage. All those saves together, with the positions in Kafka, form one consistent picture, taken without stopping the stream [3].

**A crash in numbers.** 200,000 clicks a second, a checkpoint each minute, a crash 40 seconds after the last one, and 30 seconds to restart. Flink loads the counts as of the checkpoint and rewinds Kafka to the matching position. 70 seconds of clicks are waiting, 14 million. If the job can process 600,000 a second while 200,000 arrive, it has caught up after 35 seconds. No click is lost or counted twice in the state, and the dashboards stood still for about a minute.

## Trade-offs and variants
**Is it needed?** Hello Interview's first advice is to ask whether the result must be there in seconds [4]. The simpler ways, in order:

| Way | Results after | Good for |
|---|---|---|
| A query over the raw rows | on demand | up to some millions of rows |
| A batch job every few minutes | minutes | reports, billing |
| A consumer adding to [Redis](redis.md) or a database | a second | plain counters, where a small error is fine |
| Kafka Streams, a library | a second | state per key, without a cluster of its own |
| Spark Structured Streaming | seconds | teams that already have Spark |
| Flink | under a second | windows by event time, joins of streams, large state |

**Exactly once, and where it ends.** The checkpoint makes the state correct. It says nothing about what was already sent out: after a restart, the last results are sent again. Either the sink accepts repeats, such as `SET total = 3` for a key of ad and minute, or it takes part in the checkpoint with a two-phase commit, as Kafka can [5]. In the second case readers see results only after each checkpoint, so an interval of one minute means up to a minute of delay.

**Where state lives.** On the heap it's fast and limited by memory. In RocksDB, an [LSM tree](lsm-trees.md) on local disk, it can grow as large as the disk, and each access costs more [6]. Large state also means slow recovery: 36 GB for each machine at 100 MB/s takes 6 minutes.

**Hot keys.** One viral ad lands on one worker. Count in two steps: each worker adds up what it sees, and a second step adds the parts.

**A watermark that stands still.** An operator goes by the slowest of its inputs. One Kafka partition without events holds back every window, and results stop with no error anywhere. Sources can be marked idle after a while, and the alarm belongs on watermark delay.

**Backpressure.** When the sink slows, Flink slows its source instead of dropping events. The lag then grows in Kafka, which has the room.

**A correction path.** Programs have bugs. Keep the raw events, and recompute a day in batch to compare with the [rollups](rollups.md). For money, the batch result is the one that counts.

At ten times the events, add workers, up to the number of partitions in Kafka and of key groups, which is fixed when a job first starts. Windows by minute keep state small, while "unique users in 30 days" grows with the users, and is often an estimate by a sketch instead.

## In real systems
- **Flink with Kafka** can be exactly once from end to end: results are written in a Kafka transaction that commits when the checkpoint is complete [5].
- **The paper on Flink's snapshots** measured little slowdown with frequent ones, because processing goes on while they're taken [7].
- **YouTube top-k in this repository** computed the restore above, 6 minutes for a lost machine, against a limit of 5, and chose two live copies [8].

## Check your understanding
1. In the worked example, the watermark delay is changed from 10 to 2 seconds. Which result changes, when is it published, and how would one choose the delay from real data?
2. A job writes "add 3" to a database after each window, and restarts from a checkpoint. Show the wrong total, and give two sinks that are right.
3. Results stopped at 14:05, with no errors, and Kafka lag is zero. What is the likely cause, and what should have raised an alarm?

## My notes
<!-- yours -->

## Sources
1. [Timely stream processing](https://nightlies.apache.org/flink/flink-docs-stable/docs/concepts/time/), Apache Flink, undated. Read 12/31/26.
2. [Windows](https://nightlies.apache.org/flink/flink-docs-stable/docs/dev/datastream/operators/windows/), Apache Flink, undated. Read 12/31/26.
3. [Stateful stream processing](https://nightlies.apache.org/flink/flink-docs-stable/docs/concepts/stateful-stream-processing/), Apache Flink, undated. Read 12/31/26.
4. [Flink](https://www.hellointerview.com/learn/system-design/deep-dives/flink), Hello Interview, undated. Read 12/31/26.
5. [An overview of end-to-end exactly-once processing in Apache Flink](https://flink.apache.org/2018/02/28/an-overview-of-end-to-end-exactly-once-processing-in-apache-flink-with-apache-kafka-too/), Apache Flink, 2018. Read 12/31/26.
6. [State backends](https://nightlies.apache.org/flink/flink-docs-stable/docs/ops/state/state_backends/), Apache Flink, undated. Read 12/31/26.
7. [Lightweight Asynchronous Snapshots for Distributed Dataflows](https://arxiv.org/pdf/1506.08603), Carbone et al., 2015. Read 12/31/26.
8. [YouTube top-k RFC](../design_docs/youtube-top-k/rfc.md), this repository. Read 12/31/26.
