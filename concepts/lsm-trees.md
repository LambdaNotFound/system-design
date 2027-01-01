# LSM trees

## What it is
A log-structured merge tree (LSM tree) is a way to store sorted data that turns scattered small writes into large sequential ones. New data collects in memory, is written out as sorted files that never change, and is merged in the background [7]. Writes become cheap, and reads and background work pay for it.

## Why it matters
A chat service stores 200,000 messages a second. In a [B-tree](database-indexes.md), each insert changes a page at a random place: read 8 KB, change 100 bytes, write 8 KB. That is up to 1.6 GB a second of page writes for 20 MB of messages. An LSM tree writes the same 20 MB once to a log and once as part of a big file, then perhaps ten times more while merging: a few hundred megabytes, all sequential. Cassandra, RocksDB, ScyllaDB and many time-series databases are built this way, so their odd rules about deletes and disk space all trace back to it.

Used in: [whatsapp](../design_docs/whatsapp/), [google-docs](../design_docs/google-docs/), [youtube-top-k](../design_docs/youtube-top-k/), [netflix](../design_docs/netflix/)

## How it works
1. **Write.** The record is appended to a log on disk, so that it survives a crash, and put in a sorted structure in memory, the memtable. Then the write is confirmed.
2. **Flush.** A full memtable, often 64 MB, is written out as one sorted file, an SSTable. That file is never changed.
3. **Read.** The newest version wins: look in the memtable, then in the files from newest to oldest. Each file carries an index of its blocks and a **Bloom filter**, a few bits per key that can say "certainly not here". About 10 bits per key give 1% false alarms [1].
4. **Compact.** A background job merges files, keeps the newest version of each key and drops the rest.
5. **Delete.** Files can't be edited, so a delete writes a marker, a tombstone, that hides older versions until compaction removes both.

```mermaid
flowchart TB
    w["Write k=42"]:::ext --> log[("Log on disk")]:::store
    w --> mem["Memtable, sorted, in memory"]:::svc
    mem -->|"flush when full"| l0["Level 0: new files, ranges overlap"]:::store
    l0 -->|"merge"| l1["Level 1: 300 MB, no overlap"]:::store
    l1 -->|"merge"| l2["Level 2: 3 GB, no overlap"]:::store
    classDef ext fill:#f1f5f9,stroke:#64748b,color:#0f172a
    classDef svc fill:#dbeafe,stroke:#2563eb,color:#0f172a
    classDef store fill:#dcfce7,stroke:#16a34a,color:#0f172a
```

**Worked example.** With each level ten times the one above, 300 GB needs levels of 300 MB, 3 GB, 30 GB and 300 GB. Level 0 has 4 files. A read of a key that doesn't exist would check up to 4 + 4 = 8 files. With Bloom filters it reads a block only on a false alarm, 8 × 1% = 0.08 disk reads on average. A key that exists costs about one. A range scan can't use the filters and has to look in all eight.

On the way down, each record is rewritten several times per level, because moving one file into the next level rewrites the files it overlaps, up to ten of them. Four levels cost 10 to 30 writes to disk per record. This is **write amplification**, and it decides how fast flash drives wear and how much disk bandwidth is left.

## Trade-offs and variants
Three costs pull against each other: writing data repeatedly, looking in many files on a read, and keeping dead versions on disk. Lowering two raises the third.

| Compaction | How it merges | Writes per record | Files per read | Extra disk |
|---|---|---|---|---|
| Leveled | files in a level never overlap | high, 10 to 30 | few | about 10% |
| Size-tiered (universal) | merges files of similar size when enough pile up | low, about 5 | many | up to double during a big merge [2] |
| Time window | one group of files per hour or day, dropped whole when expired | lowest | few, for recent data | little |

Leveled suits reads and updates, size-tiered suits heavy inserts, and time windows suit logs and metrics with a fixed lifetime [3].

**When compaction falls behind**, files pile up in level 0 and every read slows. RocksDB then slows writers on purpose, and stops them if it gets worse [4]. In a load test the first hour looks excellent, and the truth appears when the merging debt comes due. A system sized on the first hour is too small.

**Tombstones bite twice.** A queue kept in such a store reads past thousands of markers to find the next live item. And in a replicated store a marker can't be dropped early: if one replica missed the delete and the marker is gone, that replica brings the record back. Cassandra keeps markers for ten days by default, and repairs have to finish within that time [5].

**Against a B-tree:** pick the LSM tree when writes dominate, when data compresses well, or when it expires by age. Pick the B-tree for reads and range scans with steady response times, and for transactions over rows that change in place. Measured on the same hardware, the gap is usually small until the data is much larger than memory.

At ten times the data, a leveled tree gains one level: one more file per read, and a few more writes per record. Compaction of a node that holds many terabytes takes days, and so does replacing it, which is why such databases advise a limit per node and grow by adding nodes.

## In real systems
- **RocksDB**, an embedded engine from Facebook, is the LSM tree inside many other databases. Its default is leveled compaction, with universal compaction for write-heavy uses [1][2].
- **MyRocks**, MySQL on RocksDB, halved storage for Facebook's social graph compared with compressed InnoDB, whose half-empty pages wasted space [6].
- **Cassandra** recommends its unified strategy for new tables, which can act as leveled or tiered by setting, and time windows for data that expires [3].

## Check your understanding
1. A store takes 50 MB a second of new data with a write amplification of 20, on a drive that writes 1.5 GB a second. What share of the drive is used, and what fails first if traffic doubles at night during a bulk import?
2. A team stores a work queue in an LSM database: insert a job, read the oldest, delete it. It gets slower every day although the queue is always short. Explain it, and give two fixes.
3. A node was offline for 12 days and rejoins a cluster that keeps delete markers for 10. What may users see, and what should the operator have done?

## My notes
<!-- yours -->

## Sources
1. [RocksDB Overview](https://github.com/facebook/rocksdb/wiki/RocksDB-Overview) and [RocksDB Bloom Filter](https://github.com/facebook/rocksdb/wiki/RocksDB-Bloom-Filter), Facebook, undated. Read 12/31/26.
2. [Universal Compaction](https://github.com/facebook/rocksdb/wiki/Universal-Compaction), Facebook, undated. Read 12/31/26.
3. [Compaction overview](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/compaction/overview.html), Apache Cassandra, undated. Read 12/31/26.
4. [Write Stalls](https://github.com/facebook/rocksdb/wiki/Write-Stalls), Facebook, undated. Read 12/31/26.
5. [Tombstones](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/compaction/tombstones.html), Apache Cassandra, undated. Read 12/31/26.
6. [MyRocks: A space- and write-optimized MySQL database](https://engineering.fb.com/2016/08/31/core-infra/myrocks-a-space-and-write-optimized-mysql-database/), Facebook, 2016. Read 12/31/26.
7. [The Log-Structured Merge-Tree](https://www.cs.umb.edu/~poneil/lsmtree.pdf), O'Neil et al., 1996. Read 12/31/26.
