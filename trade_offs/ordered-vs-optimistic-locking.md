# Ordered locking vs optimistic locking for multi-cell orders

Design: [delivery-service](../design_docs/delivery-service/rfc.md) · Raised by: review 1, V1-1 and V1-2 ([ledger](../design_docs/delivery-service/review-ledger.md)) · Decided: 12/16/26, ordered locking, which the RFC now uses

## The scenario

A cell is one item's count at one DC. An order takes units from up to 50 cells at once, all or nothing, and the store copies every write to two of three zones before it counts. The busiest cell is assumed to see 35 orders a second.

Before review 1, the RFC took all of an order's cells in one guarded statement:

```sql
UPDATE counts SET units = units - n WHERE units >= n  -- every planned cell at once
```

The store locked those cells in parallel, in no fixed order. Without a deadlock, a lock is held about 5 ms (two round trips and two consensus rounds), so one cell can serve about 200 orders a second.

## The problem: a deadlock costs 20 holds

Order A takes AirPods at North, then charger at South. Order B takes them the other way round. Each locks its first cell, then waits on the other's.

```mermaid
sequenceDiagram
    participant A as Order A
    participant N as AirPods at North
    participant S as Charger at South
    participant B as Order B
    A->>N: lock, granted
    B->>S: lock, granted
    A->>S: lock, waits on B
    B->>N: lock, waits on A
    Note over A,B: no deadlock check for 100 ms
    Note over A,B: one order aborted, 40001, restarts
```

The store checks for a deadlock only after a waiter has waited 100 ms, so a deadlock holds a hot cell about 105 ms. Every order queued behind it waits that long too.

| Orders on the hot cell that deadlock | Average hold | Cell's ceiling |
| --- | --- | --- |
| 0%, as the RFC then assumed | 5 ms | 200/s |
| 10% | 15 ms | 67/s |
| 25% | 30 ms | 33/s, under the 35/s demand |

Below demand the queue grows, waits pass the 900 ms deadline, and orders that stock could fill come back `REFUSED`.

A cycle needs two orders that span two or more DCs and lock them in opposite orders. One DC's cells are about 5 MB, so most likely one range, and a single batch to one range takes its latches together. Orders that use one DC probably can't deadlock each other. The likely trigger is a popular item running short at its nearest DC, so orders spill over to a second one: a flash sale.

## The two contenders

### Ordered locking

Take the cells one DC at a time, in `dc_id` order, each DC's cells in one guarded statement, all inside the same transaction.

| Pros | Cons |
| --- | --- |
| No cycle can form: everyone takes North before South, so B waits about 5 ms behind A instead of deadlocking. | The DC statements run one after another: each extra DC adds a round trip, about 0.5 ms, to the order. |
| Removes the 100 ms term, rather than shortening it. | The first DC's locks are held while the later DCs are taken: 5 + 0.5 × (k − 1) ms for k DCs, so 5.5 ms and about 182/s for a two-DC order. |
| Keeps the guarded decrement: an order fails only when stock is really short, not when someone else touched the cell. | Queueing remains. It removes cycles, not waiting, so one cell is still capped near 200/s. |
| Keeps one transaction, all or nothing, with no requirement change. | The order is by `dc_id`, not by how hot a cell is, so a hot cell in a low-numbered DC is held while the rest are taken. |
|  | Holds chain: an order keeps its earlier DCs locked while it queues at a later hot cell. At 35/s on a 17 ms cell (60% busy), the mean queue wait is about 12.5 ms (M/D/1), so an order over 25 DCs (the average covering a location; at most 100) with a busy cell later holds its first cell about 29.5 ms (review 1 check 1, V1.1-1). A cell's mean hold is lower, since most orders touch fewer DCs. Once a cell is 80% busy (a 23 ms mean hold at 35/s), an operator flags the item, and the RFC fills its orders from the covering DCs at random. The parallel take has the same problem, so this is a cost of holding several locks at once, not of ordering them. |
| Small change: one statement becomes one per DC. | Assumes one DC's cells lock together. If a range boundary splits a DC, two orders' statements at that DC can still deadlock. Past 6% of a DC's orders deadlocking, the RFC takes that DC one cell at a time, in key order. |

### Optimistic locking

Read the cells with a version, plan, then commit only if no version changed (`WHERE version = v`, or `SERIALIZABLE` with whole-transaction retries). On a conflict, abort and retry.

| Pros | Cons |
| --- | --- |
| Never waits, so it can never deadlock. | At a hot cell, conflicts are the normal case. With a 10 ms read-to-commit window (assumed) and 35 commits/s on the cell, about 35 × 0.01 = 35% of attempts abort. |
| Holds no lock while planning. | A conflict aborts even when stock remains: a version check, unlike the guarded decrement, can't tell "someone bought one" from "sold out". |
| Needs no lock-ordering discipline. | Retries are wasted work, and with three attempts some fillable orders are `REFUSED`: 0.35³ ≈ 4% of single-hot-cell orders, more in a burst. |
| Does best when contention is low, which describes most cells. | Large orders starve: a 50-cell order is the most likely to meet a conflict on every attempt ([concept note](../concepts/optimistic-concurrency-control.md)). |
|  | Doesn't remove the commit-time hold. To commit 50 cells across ranges the store still places write intents through the consensus round. |

**Why ordered locking wins here.** The problem is one hot cell with many writers. Under those conditions a lock queue serves every order in turn, while optimistic control turns the same contention into aborts and retries. Optimistic control wins where conflicts are rare, and the design already uses it there: the plan reads without locks, and the guarded `WHERE units >= n` retries only on a real shortage.

## The other alternatives

| Option | How it handles the cost | Cost | Changes a requirement? | When it would win |
| --- | --- | --- | --- | --- |
| Parallel single statement (the RFC before review 1) | Deadlocks break after 100 ms | 20 holds per deadlock; unknown rate | No | Orders almost never span DCs |
| Short `lock_timeout` or no-wait | A waiter gives up after, say, 10 ms | Ordinary queueing at a hot cell times out too, refusing fillable orders | No, but more refusals | Contention is light and short waits are rare |
| Wait-die or wound-wait | An older transaction preempts or outlives a younger one, so no cycle forms and old orders don't starve | The store has no such policy; transaction priorities only approximate it | No | A store that offers it |
| Saga with reservations: one single-row write per cell, put back on failure | No lock spans two cells. Each write is a one-row commit | A failed order briefly takes units: another order may see a false `SHORT`, a query a dip, and a crash mid-order needs a durable log to put units back | Yes: FR2's "takes no units" becomes "eventually" | 10× the scale, or cells far past 200/s |
| Escrow or striping: split a hot cell into N sub-counts | Divides one cell's contention by N | A false `SHORT` when stock sits unevenly across stripes; more cells to plan | No | One DC holds all of a hot item, so the RFC's answer past 80% busy, filling from other covering DCs at random (Open Question 1), can't help |
| Lock-free structures (CAS, atomics) | Not applicable | A CAS is one word in one machine's memory, and a cell must be replicated across zones and changed together with up to 49 others | — | Local copies with one writer, such as the query nodes' `AtomicU32` cells, which already use them |

## What still needs measuring

- How often orders span two or more DCs, and how often they span them in opposite order. This sets the deadlock rate the parallel statement would have, and the extra round trips ordered locking costs.
- The real lock hold at a hot cell (RFC Open Question 1, Task 1).
- The share of a DC's orders that deadlock, from the RFC's count of 40001 restarts per DC (V1-4, resolved). Past 6%, that DC goes to one statement per cell.
- Large-order refusals after three attempts, which the RFC accepts as a named cost and counts by order size (V1-3, resolved).

## Check your understanding

1. A sale sends 80 orders a second to one cell, all one-DC orders. Does ordered locking help? What does?
2. Why would a version check refuse an order that the guarded decrement accepts? Trace both with 10 units in stock and two orders of 1.
3. Ordered locking takes DCs in `dc_id` order. Construct the case where a hot cell's hold is longest, and give its hold.
4. Which requirement would have to change for the saga to win, and what would a customer see in the gap?

## Sources

- **Read 12/16/26, by the review 1 bar-raiser:** CockroachDB `lock_table_waiter.go`, the 100 ms wait before a deadlock push. CockroachDB Transaction Layer and Read Committed docs: a deadlock aborts one transaction with 40001.
- **Read for the RFC** (its References): CockroachDB SAVEPOINT, locks kept on a savepoint rollback.
- **Cited from memory, not read this session:** CockroachDB's `lock_timeout` session setting and its one-phase-commit fast path for single-range transactions; *Designing Data-Intensive Applications*, ch. 7, on optimistic control degrading under high contention; Rosenkrantz, Stearns and Lewis (1978) for wait-die and wound-wait; O'Neil, "The Escrow Transactional Method" (1986).
- **Assumed:** the 10 ms optimistic window, the 0.5 ms round trip, and the 35/s demand (the last is the RFC's own assumption).
