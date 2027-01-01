# Snapshot isolation

## What it is
Snapshot isolation (SI) gives each transaction a consistent view of the database as of one moment, its snapshot, and lets it commit only if no concurrent transaction that committed first wrote a row it also wrote [4]. Multiversion concurrency control (MVCC) is the mechanism: a write adds a new version of a row instead of overwriting it, so a reader picks the version its snapshot can see and never waits for a writer. SI isn't serializable, because it allows write skew.

## Why it matters
A report sums two accounts holding 100 each while a transfer moves 30 from A to B. At Read Committed each statement gets a fresh snapshot, so the report can read A before the transfer commits and B after it, and print 230: read skew [4]. Under [two-phase locking](two-phase-locking.md) the report is right, but its shared locks stall every transfer touching rows it has read until it commits. SI prints 200 and blocks nobody [2][4].

Used in: [delivery-service](../design_docs/delivery-service/)

## How it works
1. **Versions.** Each row version records the transaction that created it and, once updated or deleted, the one that replaced it. PostgreSQL calls these `xmin` and `xmax` and writes an update as a new tuple. InnoDB and Oracle update in place and rebuild older versions from undo records [5][8][9].
2. **Visibility.** A snapshot is the set of transactions whose effects it shows: those committed when it was taken [5]. A version is visible if its creator is in the set and its replacer isn't. A transaction also sees its own writes [4].
3. **One snapshot per transaction.** Every statement reads the same snapshot. PostgreSQL takes it at the first statement after `BEGIN`, not at `BEGIN` [1]. Read Committed takes a new one per statement instead [1].
4. **Write-write conflicts.** The paper's rule is first-committer-wins: at commit, abort if a transaction that committed during this one's lifetime wrote the same item. It prevents lost updates [4]. Engines enforce it with row write locks, first-updater-wins: the second writer of a row waits; if the first commits, the second aborts, and if the first rolls back, the second proceeds [1][5]. PostgreSQL reports `could not serialize access due to concurrent update` and the whole transaction must be retried [1].
5. **Cleanup.** A version replaced before the oldest live snapshot was taken is invisible to everyone and can be reclaimed [3][8].

**Worked example.** Account A has one version, `100`, created by T90. T103 takes its snapshot while T105 is running. T105 writes version `70` and marks `100` as replaced by T105, then commits. T103 reads A: T105 isn't in its snapshot, so it sees `100`. T110 starts after the commit and sees `70`. Once T103 ends, no snapshot can see `100`, and cleanup may reclaim it.

**Write skew.** Alice and Bob are on call, and at least one must stay on. Each transaction counts the doctors on call, sees 2, and takes its own doctor off [5]:

```mermaid
sequenceDiagram
    participant T1 as T1 (Alice)
    participant DB as Database
    participant T2 as T2 (Bob)
    Note over DB: on call: Alice, Bob
    T1->>DB: count doctors on call
    DB-->>T1: 2, from T1's snapshot
    T2->>DB: count doctors on call
    DB-->>T2: 2, from T2's snapshot
    T1->>DB: set Alice off call, commit
    T2->>DB: set Bob off call, commit
    Note over DB: SI: both commit, nobody on call
    Note over DB: SSI: T2 aborts with 40001
```

They wrote different rows, so first-committer-wins finds no conflict [4][5]. The paper's version is two accounts whose sum must stay non-negative, each debited by a separate transaction [4]. An insert escapes the same way: two transactions each add a 1-hour task under an 8-hour cap, and neither new row existed for the other's snapshot [4]. Under SI the fixes are to lock the rows read with `SELECT ... FOR UPDATE`, turning the read into a write conflict, or to keep the invariant in one row both transactions update [14].

**Serializable Snapshot Isolation (SSI).** Every non-serializable SI execution contains two consecutive read-write antidependencies between concurrent transactions: T1 read a version T2 replaced, and T2 read a version T3 replaced [5]. SSI keeps SI's snapshots, records reads in non-blocking `SIREAD` locks, and aborts a transaction when one has both an incoming and an outgoing edge [5][6]. Each doctor's transaction read the row the other wrote, so one fails with SQLSTATE `40001` [1][5]. Not every such pair closes a cycle, so some aborts are false positives [5].

## Trade-offs and variants

| Level | Snapshot | Second writer of a row | Write skew | Pick it when |
| --- | --- | --- | --- | --- |
| Read Committed | per statement | waits, then rechecks `WHERE` on the newest version [1] | allowed, read skew too | guards fit one statement, such as a [conditional decrement](optimistic-concurrency-control.md) |
| Snapshot isolation | per transaction | waits, then aborts if the first committed | allowed | read-heavy work whose invariants live in the rows it writes |
| SSI | per transaction | same, plus aborts on two-edge patterns | prevented | invariants span rows and retries are cheap |
| [2PL](two-phase-locking.md) serializable | none: reads lock | waits | prevented | reads need the latest value and waits are acceptable |

The delivery-service design runs orders at Read Committed: a guarded decrement that meets a rival sale reruns on the newest committed row [13], where a transaction snapshot with first-updater-wins would abort it.

- **One old snapshot pins every newer version.** Cleanup can't reclaim a version a live snapshot might read. A 6-hour report on a table taking 2,000 updates a second pins about 43 million dead versions, and tables, indexes and scans bloat with them. In PostgreSQL an abandoned replication slot or prepared transaction holds the horizon the same way [3]. InnoDB asks that even read-only transactions commit regularly, or undo fills its tablespace [8]. Oracle reuses undo instead and fails the long query with `snapshot too old` [9].
- **Transaction IDs wrap.** PostgreSQL's 32-bit IDs require every table to be frozen at least once per 2 billion transactions; with under 3 million left it refuses writes. Autovacuum forces a freeze at 200 million by default [3], every 2.8 hours at 20,000 write transactions a second. A held-back horizon delays freezing too.
- **Long writers lose.** A long update transaction is unlikely to be the first writer of everything it writes, so under contention it keeps aborting [4].
- **What SSI costs.** In PostgreSQL's paper SSI cost under 7% of SI's throughput; on an auction benchmark SI served 435 requests a second, SSI 422 and two-phase locking 208 [5]. `SIREAD` locks outlive their transaction until every concurrent one finishes, so one long transaction pins thousands of others' state. PostgreSQL bounds that memory by summarizing it, which raises false positives [5]. A sequential scan takes a predicate lock on the whole table [1]. `SERIALIZABLE READ ONLY DEFERRABLE` waits for a snapshot no anomaly can touch and then skips tracking: a median of 1.98 s in the paper's test, all within 20 s [1][5]. It still holds a snapshot, so it still holds back cleanup.
- **At ten times the load,** hot rows see more first-updater aborts, SSI sees more edges and false positives, and versions pile up faster behind every long reader.

## In real systems
- **PostgreSQL:** Repeatable Read is SI and also prevents phantoms. Serializable is SSI, its locks visible as `SIReadLock` in `pg_locks`. Before 9.1, Serializable meant SI [1].
- **MySQL InnoDB:** at the default Repeatable Read, plain `SELECT`s read the snapshot set by the first read, but DML doesn't: an `UPDATE` can change rows committed after the snapshot that the transaction couldn't see, and they then become visible to it [7]. So the later writer of a row isn't aborted, and the level isn't first-committer-wins SI. Purge removes old versions from undo logs [8].
- **Oracle:** Serializable reads one snapshot per transaction and raises `ORA-08177` when it updates a row changed by a transaction that committed after it began [9]. Nothing checks its reads, so it is SI and admits write skew [12].
- **CockroachDB:** keeps timestamped MVCC versions but reaches Serializable, its default, by pushing a conflicting transaction's timestamp forward and revalidating its reads (read refreshing), not by SSI's dangerous-structure check [11]. It offers only Serializable and Read Committed [10]. Its doctors-on-call demo fails the second commit with `RETRY_SERIALIZABLE` [15].

## Check your understanding
1. One customer's two accounts hold 100 each, and their sum must stay non-negative. Two withdrawals of 150 start together, one per account, at PostgreSQL's Repeatable Read. Predict the end state, then predict it at Serializable. Give one change that makes Repeatable Read safe here.
2. A table takes 5,000 updates a second, and an analyst runs a 3-hour Repeatable Read export on the primary. How many dead versions can't be reclaimed by its end? Would switching to `SERIALIZABLE READ ONLY DEFERRABLE` change that number? Say why.
3. Two transactions run `UPDATE counts SET units = units - 1 WHERE item_id = 42 AND units >= 1` on a row holding 5, at once. Predict the second statement's outcome at Read Committed, at PostgreSQL's Repeatable Read and at InnoDB's Repeatable Read. Which suits a hot counter, and what must the client add under the others?

## My notes
<!-- yours -->

## Sources
1. [13.2. Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
2. [13.1. Introduction](https://www.postgresql.org/docs/17/mvcc-intro.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
3. [Routine Vacuuming](https://www.postgresql.org/docs/17/routine-vacuuming.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
4. [A Critique of ANSI SQL Isolation Levels](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/tr-95-51.pdf), Hal Berenson, Phil Bernstein, Jim Gray, Jim Melton, Elizabeth O'Neil and Patrick O'Neil, SIGMOD, 1995. Read 12/16/26.
5. [Serializable Snapshot Isolation in PostgreSQL](https://arxiv.org/abs/1208.4179), Dan R. K. Ports and Kevin Grittner, PVLDB, 2012. Read 12/16/26.
6. "Serializable Isolation for Snapshot Databases", Michael J. Cahill, Uwe Röhm and Alan D. Fekete, SIGMOD, 2008. From memory.
7. [17.7.2.3 Consistent Nonlocking Reads](https://dev.mysql.com/doc/refman/8.4/en/innodb-consistent-read.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
8. [InnoDB Multi-Versioning](https://dev.mysql.com/doc/refman/8.4/en/innodb-multi-versioning.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
9. [Data Concurrency and Consistency](https://docs.oracle.com/en/database/oracle/oracle-database/19/cncpt/data-concurrency-and-consistency.html), Oracle, Database Concepts 19c, 2019. Read 12/16/26.
10. [Transactions](https://docs.cockroachlabs.com/docs/stable/transactions), Cockroach Labs, v26.4, 2026. Read 12/16/26.
11. [Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Cockroach Labs, v26.4, 2026. Read 12/16/26.
12. "Making Snapshot Isolation Serializable", Alan Fekete, Dimitrios Liarokapis, Elizabeth O'Neil, Patrick O'Neil and Dennis Shasha, *ACM Transactions on Database Systems*, 2005. From memory.
13. [design_docs/delivery-service/rfc.md](../design_docs/delivery-service/rfc.md), this repository, 2026. Read 12/16/26.
14. *Designing Data-Intensive Applications*, ch. 7, "Transactions". From memory.
15. [Serializable Transactions](https://docs.cockroachlabs.com/docs/stable/demo-serializable), Cockroach Labs, v26.4, 2026. Read 12/16/26.
