# Deadlock handling

## What it is
A deadlock is a cycle of transactions, each holding a lock the next one is waiting for, so none can proceed. A [lock-based](two-phase-locking.md) system handles it in one of three ways: it prevents cycles from forming, it detects a cycle and aborts one member, or it gives up on any wait that runs too long. Each way trades wasted work against time spent waiting.

## Why it matters
Two orders lock the same two rows in opposite order and wait on each other forever unless something breaks the cycle. The break isn't free. PostgreSQL looks for a cycle only after a waiter has waited `deadlock_timeout`, one second by default [1]. CockroachDB waits 100 ms before pushing the holder to find one [6]. A row that normally holds its lock for 5 ms is held for 100 ms or a full second while the deadlock lasts, and every transaction queued behind it waits too.

Used in: [delivery-service](../design_docs/delivery-service/)

## How it works
**Wait-for graph.** Each waiting transaction points at the transaction holding the lock it wants. A deadlock is a cycle in that graph [11]. Detection searches for one. Prevention guarantees that no cycle can form.

**Prevention by ordering.** Every transaction takes its locks in one global order, such as by primary key. A wait then always points toward a lock later in the order, so no cycle can close. PostgreSQL's documentation calls a consistent order the best defense, and says to take the most restrictive mode first so a later upgrade can't deadlock [3]. The delivery-service design takes an order's rows one DC at a time in `dc_id` order for this reason [9][10].

**Prevention by timestamps.** Each transaction gets a start timestamp that it keeps across restarts [8]. When a requester meets a holder:

| Scheme | Older requester, younger holder | Younger requester, older holder |
| --- | --- | --- |
| Wait-die | requester waits | requester aborts ("dies") |
| Wound-wait | holder aborts ("is wounded") | requester waits |

Waits only ever point one way in age, so neither scheme can form a cycle. A restarted transaction keeps its timestamp, becomes the oldest in time, and so can't starve.

**Detection.** A waiter waits for a delay `d`, then checks the graph. If it finds a cycle, it aborts one member, the victim, and the survivors proceed. The delay exists because the search is costly and most waits end on their own [1][6].

**Timeouts and no-wait.** A lock timeout aborts any wait longer than `t`, whether or not there's a cycle [2]. No-wait is the limit `t = 0`: a conflict fails at once.

**Worked example.** Order A (timestamp 10) holds the North row and asks for South. Order B (timestamp 12) holds South and asks for North. The normal hold is 5 ms.

| Scheme | What happens | North row held |
| --- | --- | --- |
| Detection, `d` = 100 ms | both wait 100 ms, then one aborts | about 105 ms |
| Global order (North first) | B asks for North first and waits behind A, holding nothing | 5 ms |
| Wait-die | A is older, so it waits for South. B is younger, so it dies on asking for North | 5 ms plus a restart |
| Wound-wait | A is older, so it wounds B and takes South | 5 ms plus B's restart |

If a share `p` of transactions on a row get caught in a deadlock, the row's mean hold is about `h + p·d`, and its ceiling is `1 / (h + p·d)`. With `h` = 5 ms and `p` = 6%, `d` = 100 ms gives 11 ms (about 90/s), and `d` = 1 s gives 65 ms (about 15/s). The figures are illustrative, not measured.

## Trade-offs and variants

| Variant | Costs | Fails when | Pick it when |
| --- | --- | --- | --- |
| Global order | steps taken one at a time; earlier locks stay held while later ones queue | the lock set isn't known up front, or one code path breaks the order | the locks are known in advance, such as an order's planned rows |
| Wait-die or wound-wait | aborts transactions that might never have deadlocked | contention is high, so false aborts dominate | finding a cycle across nodes costs too much |
| Detection with delay | each deadlock holds its locks for `d`; searches cost CPU | many threads wait on one lock | deadlocks are rare and transactions arbitrary |
| Lock timeout | can't tell a deadlock from a slow holder | a hot row's normal queue runs past `t` | as a backstop, or with detection off |
| No-wait | every conflict is an abort | contention isn't rare | the caller can skip the row or try later |

- **The delay is a dial, not a fix.** Lowering `d` shortens each deadlock but runs more searches on waits that would have ended. PostgreSQL suggests keeping it above the typical transaction time [1].
- **Every abort needs a safe retry.** The victim restarts from the beginning, so the client needs an idempotency key, as with [optimistic concurrency control](optimistic-concurrency-control.md).
- **The victim rule decides who starves.** Aborting the smaller transaction wastes less work, but a rule by size can abort the same transaction every time. Only a timestamp kept across restarts guarantees progress.
- **At ten times the load**, cycles get more likely, prevention aborts more transactions that were never deadlocked, and detection runs longer searches behind the same hot lock.

## In real systems
- **PostgreSQL:** checks for a deadlock after `deadlock_timeout` (1 s by default) and aborts one transaction, which the docs say not to rely on predicting [1][3]. `lock_timeout` is off by default [2].
- **MySQL InnoDB:** detects deadlocks by default and rolls back the smaller transaction, measured in rows changed. On high-concurrency systems the docs allow turning detection off and relying on `innodb_lock_wait_timeout`. A wait-for list past 200 transactions is treated as a deadlock [4].
- **CockroachDB:** a waiter pushes the holder after `kv.lock_table.deadlock_detection_or_liveness_push_delay`, 100 ms by default, on the stated assumption that deadlocks are rare [6]. The waits feed a per-transaction wait queue [5]. A no-wait request pushes at once and errors if the holder is still live [6].
- **Spanner:** uses wound-wait. An older transaction aborts a younger one, and age is set by the transaction's first read, query or commit. Each `ABORTED` retry raises a transaction's lock priority [7].

## Check your understanding
1. A row's lock is normally held 5 ms and must serve 35 transactions a second. On PostgreSQL's default settings, what share of deadlocked transactions drops it below demand? Lowering `deadlock_timeout` to 20 ms would fix that. What does the lowered setting cost on every other wait?
2. A 50-row transaction is aborted again and again by smaller ones. Compare a lock timeout with wait-die: under which one is it guaranteed to finish, and what makes the guarantee hold?
3. A team turns detection off and sets a 50 ms lock timeout. At peak, a hot row's queue wait averages 30 ms, with bursts past 100 ms. Predict what customers see during a sale, and which metric would show the cause.

## My notes
<!-- yours -->

## Sources
1. [19.12. Lock Management](https://www.postgresql.org/docs/17/runtime-config-locks.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
2. [19.11. Client Connection Defaults](https://www.postgresql.org/docs/17/runtime-config-client.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
3. [13.3. Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
4. [17.7.5.2 Deadlock Detection](https://dev.mysql.com/doc/refman/8.4/en/innodb-deadlock-detection.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
5. [Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Cockroach Labs, v26.4, 2026. Read 12/16/26.
6. [`lock_table_waiter.go`](https://github.com/cockroachdb/cockroach/blob/11147ab57483aac4cbd8bf18193ff0492f409db6/pkg/kv/kvserver/concurrency/lock_table_waiter.go), Cockroach Labs, 2026. Read 12/16/26.
7. [Spanner: Transactions](https://docs.cloud.google.com/spanner/docs/transactions), Google Cloud, 2026. Read 12/16/26.
8. "System Level Concurrency Control for Distributed Database Systems", Daniel J. Rosenkrantz, Richard E. Stearns and Philip M. Lewis II, *ACM Transactions on Database Systems*, 1978. From memory.
9. [design_docs/delivery-service/rfc.md](../design_docs/delivery-service/rfc.md), this repository, 2026. Read 12/16/26.
10. [trade_offs/ordered-vs-optimistic-locking.md](../trade_offs/ordered-vs-optimistic-locking.md), this repository, 2026. Read 12/16/26.
11. *Designing Data-Intensive Applications*, ch. 7, "Transactions". From memory.
