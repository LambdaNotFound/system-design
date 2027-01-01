# Optimistic concurrency control

## What it is
Optimistic concurrency control, often called optimistic locking, lets a transaction read and compute without locking the data. Before its writes take effect, it checks that what it read still holds. If the check fails, it discards the work and retries. No lock is held while it computes.

## Why it matters
Without a check, two buyers read `units = 1`, both write `units = 0`, and one unit is sold twice. A [lock taken before the read](two-phase-locking.md) prevents that, but a slow client holding it stalls every other buyer.

Optimism removes the early lock. On a hot count, though, it turns waiting into failed attempts: in a flash sale, some buyers can run out of retries while stock remains.

Used in: [delivery-service](../design_docs/delivery-service/)

## How it works
1. **Read.** Fetch the data and something to check later, such as a version. Compute the change without a lock.
2. **Validate.** Check that the data read still meets the condition.
3. **Write.** Apply the change only if it does. Validation and write must be atomic, or another writer can slip between them. These are the classic three phases [8].

The smallest form is one conditional statement. Zero updated rows means a conflict:

```sql
UPDATE counts SET units = 3, version = 8
WHERE dc_no = 7 AND item_no = 42 AND version = 7;
```

**Worked example.** A count holds `units = 5, version = 7`. A wants 2 units, B wants 1, and both read version 7. A commits `3, version 8`. B's check for version 7 fails although 3 units remain. B retries from version 8 and commits `2, version 9`.

B's first failure is a false conflict: the version changed, but B's order was still valid. Checking the business rule avoids it:

```sql
UPDATE counts SET units = units - 1
WHERE dc_no = 7 AND item_no = 42 AND units >= 1;
```

Now zero rows means the count is missing or short. In PostgreSQL at Read Committed, B waits for A, then rechecks `WHERE` on the updated row [1]. Both forms take a row lock at the write, so neither is lock-free there.

**The cost on a hot key.** Let `W` be the time from a transaction's read until its commit is visible to the next reader. A version-checked writer must read after the previous commit, so successful commits are at least `W` apart. Throughput on the key can't exceed `1 / W`.

Assume a fixed `W` and attempts, retries included, that start at random at rate `a`. The average gap between successes is `W + 1/a`. At success rate `r`, each success therefore costs `1 / (1 - rW)` attempts. A lock held for the same `W` has the same cap but needs one attempt. The table uses `r = 100/s` and first-come, first-served locking:

| `W` | Optimistic attempts per success | Mean wait for the lock |
|---|---|---|
| 2 ms | 1.25 | 0.25 ms |
| 5 ms | 2 | 2.5 ms |
| 8 ms | 5 | 16 ms |
| 10 ms or more | can't sustain 100/s | queue grows without limit |

The results are illustrative, not benchmarks. Equal `W` also flatters optimism: its window includes planning, while a late lock's hold doesn't.

## Trade-offs and variants
- **Low contention.** Optimism fits long think time and rare conflicts, such as profile edits.
- **Retries need a limit.** Contention creates retries, and retries add load. If `N` writers repeatedly start together and one wins each round, they make `N(N + 1) / 2` attempts: 5,050 for 100 writers. Backoff with jitter spreads attempts out and cuts waste [9], but can't raise the `1 / W` cap.
- **Retries need idempotency.** A timeout may hide a successful commit. A retry needs the same idempotency key, or it can place a second order. The retry repeats the complete transaction, reads included [2].
- **Large transactions lose more often.** One hot item can discard the work for a 50-item order. Small orders may keep beating it, so it starves. Locking after a few retries gives it a way forward, if every transaction locks in one global order to avoid deadlocks [3].
- **Distance widens the window.** Each client round trip between read and commit adds to `W`. A read from a replica 3 s behind is almost certain to fail a version check on a key changing 100 times a second.
- **Shards need an atomic decision.** If items live on separate shards, separate successful updates can leave half an order. An atomic commit across them prevents that, but its round trips lengthen `W` on every hot key.
- **Failover can undo a correct check.** If failover loses an acknowledged decrement, the unit can sell again. Replication, not the locking choice, prevents that.

| Variant | Under contention | Pick it when |
|---|---|---|
| Version check | any change forces a retry | conflicts are rare, or any change invalidates the decision |
| Lock before reading | writers queue, and planning extends the hold | work is short, and each decision needs the latest value |
| Conditional decrement | writers may still queue, but enough stock means no false conflict | the rule fits one expression, such as `units >= q` |
| Plan without locks, then lock and validate | replans only when the chosen rows no longer suffice | planning has many candidates but uses few rows |
| Striped counts | load spreads, but one order may need several stripes | one count needs more than `1 / W` |
| Queue or batch per key | one writer combines requests, adding delay and a component to fail over | a short delay is acceptable, and batching shares the commit cost |
| Escrow, or reserved quotas | nodes sell from local allowances, and unused units can be stranded | coordinating every sale costs too much [10] |

For a hot inventory count in one database, start with a conditional decrement. If an order must choose among several locations, plan without locks, then lock and validate only the chosen rows. If the measured hold is still too long, stripe or batch.

The delivery-service design plans without locks, then runs one statement of conditional decrements per distribution center (DC), in `dc_id` order to avoid [deadlocks](deadlock-handling.md). The decrement is both the lock and the check, so a rival sale forces a replan only when it leaves a chosen row short. A miss or a deadlock restarts the whole transaction. After a third failure the order is refused even if stock remains, a risk that is highest for large orders. Locks last through the replicated commit: before queues, an estimated 5 ms at one DC and 17 ms across 25, the average number covering a location. A benchmark must still show that a hot count stays under 80% busy (orders per second × mean hold). Past that, an operator flags the item, and its orders fill from the covering DCs at random [11].

## In real systems
- **PostgreSQL:** at Repeatable Read, updating a row changed since the snapshot fails after any wait for the other writer. Serializable adds non-blocking predicate locks that track dependencies [1]. The docs warn that a retry isn't guaranteed to complete [2].
- **Aurora DSQL:** checks for conflicts at commit, and the earliest commit wins. Even `SELECT ... FOR UPDATE` is checked optimistically instead of blocking. The docs say to avoid contention on single keys [4].
- **DynamoDB:** its Java mapper checks a version attribute and raises `ConditionalCheckFailedException` on a mismatch. The docs warn that this doesn't work as expected with global tables, where the last writer wins [5]. Plain atomic counters aren't idempotent [6].
- **FoundationDB:** a transaction fails at commit if a concurrent transaction that committed first wrote a value it read. An atomic operation counts as a write without a read, so it can't make its own transaction conflict [7].

## Check your understanding
1. A count gets 100 valid orders a second. `W` rises from 5 ms to 8 ms, and later to 12 ms. Predict what happens to version-checked retries and to a lock queue at each step. Which problem can jitter reduce, and which can't it fix?
2. One location has 1,000 units, and every order takes one. The version check often fails, but no order is short. Choose a better check, and say what a failed check now means. Would that change alone be enough if the hold were 12 ms?
3. A 50-item order picks from 25 possible locations per item. Compare locking every candidate first with planning without locks and locking only the chosen rows. Which order could starve under the second approach, and what guarantees that it can still make progress?

## My notes
<!-- yours -->

## Sources
1. [Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), PostgreSQL Global Development Group, 2024. Read 11/29/26.
2. [Serialization Failure Handling](https://www.postgresql.org/docs/17/mvcc-serialization-failure-handling.html), PostgreSQL Global Development Group, 2024. Read 11/29/26.
3. [Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), PostgreSQL Global Development Group, 2024. Read 11/29/26.
4. [Concurrency control in Aurora DSQL](https://docs.aws.amazon.com/aurora-dsql/latest/userguide/working-with-concurrency-control.html), Amazon Web Services, 2026. Read 11/29/26.
5. [DynamoDBMapper optimistic locking](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBMapper.OptimisticLocking.html), Amazon Web Services, 2026. Read 11/29/26.
6. [Working with items](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/WorkingWithItems.html), Amazon Web Services, 2026. Read 11/29/26.
7. [Developer Guide](https://apple.github.io/foundationdb/developer-guide.html), FoundationDB, 2026. Read 11/29/26.
8. [On Optimistic Methods for Concurrency Control](https://www.eecs.harvard.edu/~htk/publication/1981-tods-kung-robinson.pdf), H. T. Kung and John T. Robinson, 1981. From memory.
9. [Exponential Backoff and Jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/), Marc Brooker, Amazon Web Services, 2015. From memory.
10. "The Escrow Transactional Method", Patrick E. O'Neil, *ACM Transactions on Database Systems*, 1986. From memory.
11. [design_docs/delivery-service/rfc.md](../design_docs/delivery-service/rfc.md), this repository, 2026. Read 12/28/26.
12. *Designing Data-Intensive Applications*, ch. 7, "Transactions". From memory.
13. *System Design Interview*, vol. 2, ch. 7, "Hotel Reservation System". From memory.
