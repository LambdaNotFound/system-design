# Two-phase locking

## What it is
Two-phase locking (2PL) is a rule for lock-based transactions: a transaction may take locks as it runs, but once it releases any lock it may take no more. If every transaction locks what it touches and follows the rule, every schedule the locks allow is equivalent to some serial order [1]. It isn't two-phase commit, which decides whether a transaction that spans nodes commits everywhere or nowhere [11]. Spanner runs both, one inside the other [7].

## Why it matters
Locking each item while touching it isn't enough. Take `A = B = 50` with the rule `A = B`. T1 adds 100 to both, T2 doubles both. T1 locks A, writes 150 and unlocks A. T2 then locks both, writes `A = 300, B = 100` and unlocks. T1 locks B and writes 200. The result, 300 and 200, matches neither serial order (300 and 300, or 200 and 200), though no item was ever touched unlocked. T1 broke the rule by locking B after releasing A [1].

Used in: [delivery-service](../design_docs/delivery-service/)

## How it works
1. **Lock before access.** A read takes a shared lock, a write an exclusive one. Two locks on one item conflict when they belong to different transactions and at least one is exclusive. A conflicting request waits [8].
2. **Growing phase.** The transaction acquires locks and releases none.
3. **Shrinking phase.** It starts at the first release. From then on, no new lock.

Once T2 takes a lock that T1 released, T1 can take no lock after it, so it can't come back and conflict with T2 the other way. Every conflict between the two runs in one direction [8], and the proof orders transactions by when each first releases a lock [1].

**Worked example.** The schedule above under 2PL:

| Step | T1 | T2 | A, B |
| --- | --- | --- | --- |
| 1 | lock A, write | | 150, 50 |
| 2 | lock B, write | asks for A, waits | 150, 150 |
| 3 | commit, release both | gets A, then B | 150, 150 |
| 4 | | double both, commit | 300, 300 |

The end state equals T1 then T2.

**Strict 2PL** holds write locks until the transaction commits or aborts. Under basic 2PL, T1 could release A after step 2. If T2 then read `A = 150` and T1 aborted, T2 would hold a value that never committed and would have to abort too, a cascading abort [8]. Almost every implementation uses it [8]. PostgreSQL and InnoDB hold all their locks, shared ones included, to the end [2][5].

**Phantoms.** Locking the rows a query found doesn't stop an insert into the set it read. The paper's audit sums the Napa accounts while another transaction opens one. Locking the predicate (`location = 'Napa'`) solves it, but deciding whether two arbitrary predicates overlap is undecidable [1]. Real systems lock index ranges instead, such as InnoDB's next-key locks [4].

**Not two-phase commit.**

| | Two-phase locking | Two-phase commit |
| --- | --- | --- |
| Solves | isolation between concurrent transactions | atomic commit across nodes |
| Phases | acquire locks, then release them | participants prepare and vote, then the coordinator decides |
| Typical failure | waits and deadlocks | a participant prepared, the coordinator gone, its locks held in doubt [12] |

## Trade-offs and variants

| Variant | Releases locks | Prevents | Costs | Pick it when |
| --- | --- | --- | --- | --- |
| Basic | any time in the shrinking phase | non-serializable schedules | cascading aborts | rarely built [8] |
| Strict | writes at commit or abort | cascading aborts too | longer write holds | the default |
| All locks to the end | everything at commit or abort | same, simpler to build | readers hold locks too | PostgreSQL and InnoDB do this [2][5] |
| Conservative | after the last operation | deadlocks: all locks are taken up front | read and write sets declared first, often overstated | the lock set is known, such as precompiled transactions [8] |

- **Hold time is the cost.** Under strict 2PL a lock is held from the statement that takes it to the end of commit, so a row can't commit more than `1 / hold` times a second. Locked by the first of three statements 0.5 ms apart, before a 4 ms replicated commit, a hot row is held 5 ms: at most 200 a second. Locked by the last statement, it's held 4 ms: 250, while the other rows are held longer. The figures are illustrative. The delivery-service design holds each DC's rows from its turn in `dc_id` order to commit, so earlier DCs stay locked while later ones queue [10].
- **Waits make cycles.** Two growing transactions can each hold what the other wants. Ordering, wound-wait, detection and timeouts are in [deadlock handling](deadlock-handling.md).
- **Readers and writers block each other.** In pure 2PL a long read stalls every writer of its rows. PostgreSQL and InnoDB serve plain reads from snapshots and lock only writes and locking reads [2][5], which alone isn't serializable. PostgreSQL's Serializable adds predicate locks that never block and aborts on a dangerous pattern instead [3].
- **Blocking, not restarts, collapses throughput.** Under strict 2PL, adding transactions past a point lowers throughput because too many sit in lock queues, while restarts can be as low as 1 to 2% of throughput. Half the transactions blocked probably means thrashing. When aborts are cheap, restarting on every conflict can beat blocking past that point [8].
- **Against optimism.** [Optimistic concurrency control](optimistic-concurrency-control.md) never blocks but discards work on conflict. Spanner chose locking because long transactions do poorly under optimism when conflicts happen [7].
- **At ten times the load,** the hold stays the same but queues grow, more cycles form, and a two-phase commit across nodes adds its round trips to every hold.

## In real systems
- **PostgreSQL:** every row lock lasts to the end of the transaction. An `UPDATE` takes `FOR NO KEY UPDATE`, and a plain `SELECT` waits only on `ACCESS EXCLUSIVE` [2]. Serializable is snapshot isolation plus `SIReadLock` predicate locks that never block [3].
- **MySQL InnoDB:** releases every lock at commit or abort [5]. At the default Repeatable Read, locking reads and writes take next-key locks on the ranges they scan, which stops phantoms. At Serializable, plain reads take shared next-key locks too, the closest to textbook strict 2PL [4][5]. Read Committed drops gap locks and releases locks on rows the `WHERE` rejected, which breaks the rule [4].
- **CockroachDB:** a write intent is a replicated exclusive lock and provisional value, resolved after commit. A plain read takes no lock but waits on an older intent it meets under Serializable, and `SELECT FOR UPDATE` locks are best-effort and unreplicated by default [6].
- **Spanner:** each Paxos leader keeps a lock table for 2PL and avoids deadlock with wound-wait. In two-phase commit, participants take write locks, then prepare, and release them only after commit wait, which averages at least twice the clock uncertainty [7]. Read locks upgrade to exclusive at commit, and read-only transactions lock nothing [9].

## Check your understanding
1. T1 transfers 30 from account A to account B, releasing A's lock as soon as it has written A. T2 reads both balances to print a total. Starting at 100 each, give a schedule in which T2 prints a total no serial order allows. Which variant of 2PL stops it, and when does T1 release each lock under that variant?
2. A hot row is locked by the second of four statements 1 ms apart, and commit takes 6 ms. What's the row's ceiling? Move its statement last and recompute. What does the move cost the transaction's other locks?
3. A nightly audit sums one branch's accounts while deposits open new accounts there. Compare InnoDB at Serializable with PostgreSQL at Serializable: what happens to the audit and to the deposits in each, and in which do depositors wait?

## My notes
<!-- yours -->

## Sources
1. [The Notions of Consistency and Predicate Locks in a Database System](https://doi.org/10.1145/360363.360369), K. P. Eswaran, J. N. Gray, R. A. Lorie and I. L. Traiger, *Communications of the ACM*, 1976. Read 12/16/26.
2. [13.3. Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
3. [13.2. Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
4. [17.7.1 InnoDB Locking](https://dev.mysql.com/doc/refman/8.4/en/innodb-locking.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
5. [Locks Set by Different SQL Statements in InnoDB](https://dev.mysql.com/doc/refman/8.4/en/innodb-locks-set.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
6. [Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Cockroach Labs, 2026. Read 12/16/26.
7. [Spanner: Google's Globally-Distributed Database](https://static.googleusercontent.com/media/research.google.com/en//archive/spanner-osdi2012.pdf), James C. Corbett et al., OSDI, 2012. Read 12/16/26.
8. [Concurrency Control and Recovery in Database Systems, ch. 3, "Two Phase Locking"](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/05/chapter3.pdf), Philip A. Bernstein, Vassos Hadzilacos and Nathan Goodman, 1987. Read 12/16/26.
9. [Spanner: Transactions](https://docs.cloud.google.com/spanner/docs/transactions), Google Cloud, 2026. Read 12/16/26.
10. [design_docs/delivery-service/rfc.md](../design_docs/delivery-service/rfc.md), this repository, 2026. Read 12/16/26.
11. *Designing Data-Intensive Applications*, ch. 7, "Transactions". From memory.
12. *Designing Data-Intensive Applications*, ch. 9, "Consistency and Consensus". From memory.
