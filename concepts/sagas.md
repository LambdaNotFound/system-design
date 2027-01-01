# Sagas

## What it is
A saga carries out one business operation as a series of separate commits, often in different services or shards, and pairs each early step with a step that undoes it. If the operation can't finish, the undo steps run in reverse. It gives "all done or all undone" in the end, without holding locks across systems.

## Why it matters
Selling a concert seat touches a seat database and a payment provider. No transaction covers both, because the provider doesn't join anyone's [two-phase commit](two-phase-commit.md). If the service charges the card and crashes before recording the seat, the fan has paid for nothing and no error appears anywhere. If it records the seat first and the card is declined, the seat is sold to nobody. The same gap opens inside one company as soon as the data is [sharded](sharding.md) or split between services.

Used in: [ticketmaster](../design_docs/ticketmaster/) (hold, authorize, sell, capture), [whatnot](../design_docs/whatnot/) (charges after an auction, and reversals)

## How it works
Steps fall into three kinds [1]:

1. **Compensable steps** come first. Each commits on its own and has an undo: hold a seat, release it; authorize a card, cancel the authorization.
2. **The pivot** is the point of no return. Once it commits, the saga will finish.
3. **Retryable steps** follow. They can't be refused, only delayed, so they repeat until they succeed.

Something must remember how far the saga got. Its progress is stored after every step, so that another worker can pick it up, and every step and undo carries an [idempotency](idempotency.md) key, because a worker that dies after acting and before writing will act again.

**Worked example**, the ticketmaster payment:

```mermaid
sequenceDiagram
    participant W as Worker
    participant DB as Seat database
    participant P as Payment provider
    W->>DB: 1. hold seats 11 and 12 (undo: release)
    W->>P: 2. authorize $240 (undo: cancel)
    alt authorized in time
        W->>DB: 3. pivot: mark paid, seats sold
        W->>P: 4. capture, repeated until confirmed
    else declined, or no answer by the deadline
        W->>DB: mark failed, release the seats
        W->>P: cancel, repeated until confirmed
    end
```

If the worker dies between steps 2 and 3, the stored state says "payment running" and nothing more. Its replacement asks the provider about the payment by its key, then goes on or undoes. A "yes" that arrives after the saga gave up changes nothing, because the record already says failed.

The order is the design. Authorizing reserves the money without taking it, so undoing it costs nothing. Charging first would make the undo a refund, which shows on a statement and can take days.

## Trade-offs and variants
**A saga has no isolation.** Between steps, other requests see the unfinished state: a seat that is neither free nor sold, a balance that has left one account and not reached the other. The common answers [1]:

- **Show it as its own state.** Mark the row `held` or `pending` and make other operations respect it. This is the usual choice, called a semantic lock.
- **Put the irreversible step last,** or at least after every step that can be refused.
- **Check again before acting.** The seat must still be held by this fan when it's marked sold.
- **Use changes that commute,** such as adding and subtracting, so an undo is right whatever happened in between.

**Undo isn't rollback.** A sent email can't be unsent. An undo is a new action with its own failures, and it has to succeed in the end, so an undo that keeps failing needs an alert and a person.

| | Choreography | Orchestration | Two-phase commit |
|---|---|---|---|
| Who drives | each service reacts to the last one's event | one coordinator calls each service | one coordinator, with locks held |
| Where the state is | spread over the services | one record per saga | the coordinator's log |
| Hard part | nobody can see the whole flow; adding a step touches several teams | the coordinator must be durable | a dead coordinator leaves locks held |
| Pick it when | two or three steps that rarely change | more steps, time limits, or money | all parties are databases that support it, close together, and short waits are fine |

Orchestration is the usual choice past three steps. A workflow engine such as [Temporal](temporal.md) supplies the durable coordinator, so the saga reads like ordinary code whose progress survives crashes [2].

**Events need a safe exit.** In choreography a service must commit its change and publish its event together. Writing the event into an outbox table in the same local transaction, and publishing from that table afterwards, closes the gap.

The best saga is often none. If two rows are always changed together, putting them on one shard makes the operation an ordinary transaction. A single slow step, such as sending an email, needs only a queue and a worker, the pattern in [long-running tasks](long-running-tasks.md) [4]. At ten times the load a saga scales well, since no step waits for another operation's locks. What grows is the number of stuck ones: at 1 million sagas a day, a one-in-100,000 failure leaves ten a day for a person to settle, so a list of sagas older than their time limit is part of the design.

## In real systems
- **Azure's architecture guide** names the three kinds of step and lists the anomalies a saga allows: lost updates, dirty reads, and reads that change halfway through [1].
- **Temporal** runs sagas as code. Its guide registers each undo before running the step it belongs to, since a step can take effect and still report a failure [2].
- **Microservices.io**, the pattern catalog by Chris Richardson, creates the order in a `PENDING` state first and approves or rejects it at the end, which is the semantic lock in practice [3].

## Check your understanding
1. A trip booking reserves a flight (refundable), a hotel (refundable) and a concert ticket (not refundable). Order the steps, name the pivot, and say what happens when the hotel service is down for an hour.
2. In the worked example, the worker crashes after the provider captured the money and before the capture was recorded. What does the next worker do, and what stops a second charge?
3. A bank moves $100 between two shards by subtracting, then adding. An auditor sums all balances in between and finds $100 missing. Explain why no bug occurred, and change the design so that the audit adds up at every moment.

## My notes
<!-- yours -->

## Sources
1. [Saga distributed transactions pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/saga), Microsoft, undated. Read 12/31/26.
2. [Compensating Actions, Part of a Complete Breakfast with Sagas](https://temporal.io/blog/compensating-actions-part-of-a-complete-breakfast-with-sagas), Temporal, 2023. Read 12/31/26.
3. [Pattern: Saga](https://microservices.io/patterns/data/saga.html), Chris Richardson, undated. Read 12/31/26.
4. [Multi-step Processes](https://www.hellointerview.com/learn/system-design/patterns/multi-step-processes), Hello Interview, 2026. Read 12/31/26.
