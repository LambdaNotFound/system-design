# Contention

## What it is
Contention is many requests trying to change the same thing at the same moment: the last seat, the highest bid, one stock count. Left alone, each request reads, decides and writes without seeing the others, and one decision overwrites another. Several tools prevent it, and the work is in choosing one.

## Why it matters
Two fans open the last free seat. Both requests read `free`, both write `sold`, and both cards are charged. No statement fails and no error is logged. The two requests must fall milliseconds apart, so the bug passes every test and appears on the busiest day.

Used in: [ticketmaster](../design_docs/ticketmaster/) (seats, and a lock per event), [whatnot](../design_docs/whatnot/) (one owner per show orders the bids), [delivery-service](../design_docs/delivery-service/) (stock counts), [uber](../design_docs/uber/) (one driver, one offer)

## How it works
The gap between the read and the write is the problem. Six tools close it, from the simplest to the most work, and the first one that fits is usually the right one [5][6]:

1. **Conditional write.** The check goes into the write itself: `UPDATE seats SET state = 'held' WHERE id = 12 AND state = 'free'`. The database runs two such writes on one row in turn. In PostgreSQL the second waits for the first, then tests its condition again on the new version of the row [1].
2. **[Row lock](two-phase-locking.md).** `SELECT … FOR UPDATE` locks the row before code looks at it, for a decision too complex for one statement.
3. **[Version check](optimistic-concurrency-control.md).** The write succeeds only if the row's version is still the one that was read.
4. **Serializable transaction.** It protects a rule that spans rows, such as "one doctor stays on call", where two transactions change different rows and break the rule together. [Snapshot isolation](snapshot-isolation.md) works through that case.
5. **A hold stored as data.** The row records who has it and until when. It outlives the transaction, so a person can take minutes.
6. **One worker per item.** All changes to one item go to one process, which applies them in order.

**Worked example.** Seat 12 can be held for 10 minutes. Each hold gets its own ID.

| Time | Statement | Rows changed |
|---|---|---|
| 10:00:00.000 | Fan 7: hold as `a1` until 10:10, if the seat is free or its hold has run out | 1 |
| 10:00:00.003 | Fan 9: the same, as `b1` | 0, so the seat is taken |
| 10:10:02 | Fan 9 tries again, as `b2` | 1, because `a1` ran out |
| 10:10:05 | Fan 7's payment arrives: mark sold, if the hold is still `a1` | 0, so the payment is cancelled |

The count of changed rows is the answer, and code that ignores it has the original bug again. The last line shows why the final write checks the hold too: a hold that ends on a clock can end while its owner is paying.

## Trade-offs and variants

| Tool | Pick it when | What it costs |
|---|---|---|
| Conditional write | the rule fits one expression on one row | nothing more, if the code acts on the row count |
| Row lock | code must decide between the read and the write, in milliseconds | others wait, each keeping a connection; [deadlocks](deadlock-handling.md) if rows are locked in different orders |
| Version check | there is thinking time or a remote call in between, and conflicts are rare | lost work and retries, which grow with the crowd |
| Serializable | the rule spans rows that no single write touches | transactions abort and must be retried |
| Hold as data | the claim lasts from seconds to hours | a policy for holds that run out, and a check on every late write |
| One worker per item | one item gets more changes than a row can take | requests must be routed to it, and its failure needs a takeover |

**Guard the thing people fight over.** A counter of free seats, decreased safely, stops the event from overselling in total. It doesn't stop two fans from both getting seat 12: that condition belongs on the seat's row.

**A lock in another system is rarely the first choice.** A Redis lock is a key with a time limit. It suits efficiency, where the worst case is that two workers build the same thumbnail. It can't guarantee correctness: a process can pause past the limit and then write, believing that it still holds the lock. The cure is a number that rises with every grant and goes along with each write, so that the store can refuse an older one [2]. A store that can check that number can usually check a condition on its own row, without the lock.

**One row has a ceiling.** If each change holds the row for 5 ms, the row takes at most 200 changes a second, and more servers only make the line longer. There are four ways out:

- Shorten the hold. A payment call of 300 ms inside the lock cuts the ceiling to about 3 a second.
- Split the item into several rows. Ten rows of stock take ten times the orders, but finding an item sold out means looking at all ten.
- Give the item one owner that commits many changes at once: 200 commits a second with 20 bids in each record 4,000 bids.
- Admit fewer people. A waiting line in front of a sale lets in about as many fans as there are seats.

At ten times the load, contention on many items spreads over [shards](sharding.md) and contention on one item doesn't. The number to ask for is the changes a second on the busiest item, which the average hides.

**When the seat and the payment sit in different systems,** no tool here covers both. The hold protects the seat, and a [saga](sagas.md) ties it to the payment.

## In real systems
- **PostgreSQL** repeats the condition check at its default isolation level. At Repeatable Read, the second writer gets an error instead and the application must run the whole transaction again [1].
- **Shopify** kept checkout reservations in Redis, apart from the stock ledger in MySQL, and the two could disagree after a failure. It then moved the reservations into the ledger's database, in time for its 2025 sales peak. One row with a quantity couldn't take the contention, so each unit is a row, up to 1,000 ready per item and location, and `SKIP LOCKED` lets a checkout pass over rows that others hold [3].
- **DynamoDB** takes a condition with a put, an update or a delete. A put that requires the key not to exist yet lets exactly one of several writers create an item [4].

## Check your understanding
1. A coupon can be used 500 times in all and once by each customer. Which tool guards each of the two rules, and what does each write check?
2. An order locks its stock row, calls a payment service that answers in 400 ms, and commits. How many orders a second can the item take? Redesign it with a hold, and say what happens when the payment is confirmed after the hold ran out.
3. A worker takes a Redis lock with a 30-second limit, pauses for 40 seconds and then writes its result to a database. List what happens, and what the database must check to stay correct.

## My notes
<!-- yours -->

## Sources
1. [Transaction Isolation](https://www.postgresql.org/docs/current/transaction-iso.html), PostgreSQL documentation, 2026. Read 12/31/26.
2. [How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html), Martin Kleppmann, 2016. Read 12/31/26.
3. [We replaced Redis with MySQL for inventory reservations](https://shopify.engineering/scaling-inventory-reservations), Shopify Engineering, 2026. Read 12/31/26.
4. [Condition expression examples](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html), Amazon DynamoDB Developer Guide, 2026. Read 12/31/26.
5. [Dealing with Contention](https://www.hellointerview.com/learn/system-design/patterns/dealing-with-contention), Hello Interview, 2026. Read 12/31/26.
6. *Designing Data-Intensive Applications*, ch. 7, "Transactions". From memory.
