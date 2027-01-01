# Temporal

## What it is
Temporal is a system that runs long programs which survive crashes. The program, called a workflow, is ordinary code. Each step's result is recorded in a history on Temporal's servers, so after a crash another machine can run the code again, take finished steps from the history, and continue where it stopped. This approach is called durable execution.

## Why it matters
An order means: charge the card, reserve the stock, ask for shipping, wait up to five days for delivery, send a review email. Written as a plain function, it dies with the first deploy. Written by hand to survive, it becomes a table of states, a job that looks for stuck rows, a timer service, retry counters and a queue, and the five lines of business logic are spread over all of them. The bug is then in the gap between two steps: the card was charged, the server died, and nobody knows.

Used in: no design yet as a product. [job-scheduler](../design_docs/job-scheduler/) designs an engine of this kind from scratch

## How it works
A workflow calls **activities**, functions that touch the outside world. **Workers**, processes run by the team, execute both. Temporal's servers store histories and hand out work, and never run the team's code.

```mermaid
sequenceDiagram
    participant W1 as Worker 1
    participant T as Temporal
    participant W2 as Worker 2
    W1->>T: run activity: charge card
    T->>W1: do it
    W1-->>T: done, payment p9
    Note over T: history: charge done, p9
    Note over W1: crashes
    T->>W2: continue this workflow, with its history
    Note over W2: runs the code from line 1,<br/>"charge" returns p9 from history
    W2->>T: run activity: reserve stock
```

**Replay needs the same path.** Worker 2 runs the code from the beginning, so the code must make the same decisions each time. Reading the clock, drawing a random number or calling a service directly inside a workflow could send it down another path, and then the history no longer fits. Temporal's libraries offer recorded versions of time and randomness, and everything else goes into activities [1].

**Worked example.** The order has 5 steps. Its history holds roughly 3 entries for each activity (scheduled, started, completed), a few for the 5-day timer and the delivery signal, and some for the workflow's own turns: about 30 in all, a few KB. While it waits for five days it occupies no thread and no memory on any worker, only its rows in Temporal's store. A million waiting orders are a storage question: a few GB.

**Activities may run twice.** If the card was charged and the worker died before reporting it, Temporal sees a timeout and runs the activity again. Activities should be [idempotent](idempotency.md) for that reason [2], here with a payment key made from the order's ID. Failed activities are retried by default, with growing pauses [3].

**Signals and timers.** The carrier's webhook sends the workflow a signal, "delivered". The code waits for the signal or for a timer, whichever comes first.

## Trade-offs and variants

| Way | Where the state is | Good | Bad |
|---|---|---|---|
| Status column and a polling job | rows in the service's database | no new system | each flow rebuilds retries, timers and stuck-run checks |
| Services reacting to each other's events | nowhere as a whole | loose coupling | "where is order 7?" has no single answer |
| AWS Step Functions | a managed state machine, written as JSON | nothing to run | logic in JSON; awkward past simple branches |
| Temporal | a history, driven by code | loops, conditions and tests in a normal language | a system to run or pay for; the rules of replay |

Step Functions comes in two kinds, which show the same choice. The standard kind runs each step once and for up to a year. The express kind is for high volume, runs up to five minutes, and may run things twice [4].

**When it's too much.** One step with a retry is a [queue](message-queues.md). Two steps in one database are a transaction. Temporal starts to pay with several outside systems, waits of hours or days, or undo steps, which are written as plain error handling ([sagas](sagas.md)). Hello Interview places it there as well, for flows that must not stop halfway [5].

**Changing code under running workflows** is the cost that arrives last. A workflow started on Monday replays Tuesday's code. If a step was added in the middle, its history doesn't match. The choices are to branch on a version recorded in the history, or to keep old workers running until old workflows end.

**Long histories.** Each replay reads the whole history. Temporal warns past 10,240 events and ends a workflow past 51,200 [6]. A workflow without an end, such as one per customer, must now and then restart itself with a clean history, carrying its state along.

**Big data stays out.** Inputs and results are stored in the history, so a video is passed as a link to object storage.

**Latency.** Each step is a few writes to Temporal's store, so it adds tens of milliseconds. That's invisible in an order, and wrong for a search request.

At ten times the workflows, the history store carries the load. Temporal splits workflows over a fixed number of history shards, chosen when the cluster is created, and each shard handles its workflows' changes one after another. Workers are added freely.

## In real systems
- **Temporal's server** has four parts that scale separately: a front end, a history service, a matching service that holds the queues, and internal workers [7].
- **AWS Step Functions** is the managed alternative in many designs, with the two kinds above [4].
- **The job scheduler in this repository** uses the same idea: one transaction records a change together with the work it causes, and programs are rerun from their history [8].

## Check your understanding
1. A workflow reads `now()` to decide on same-day shipping, and a worker crashes at 16:59. Describe what can go wrong on replay, and the fix.
2. An activity sends an email through a service that has no idempotency keys. What is the best that can be promised to the customer, and which order of steps would one choose?
3. A subscription charges monthly for years. Sketch its workflow, and say where its history and its code versions become a problem.

## My notes
<!-- yours -->

## Sources
1. [Temporal Workflow Definition](https://docs.temporal.io/workflow-definition), Temporal, undated. Read 12/31/26.
2. [Activities](https://docs.temporal.io/activities), Temporal, undated. Read 12/31/26.
3. [Retry policies](https://docs.temporal.io/encyclopedia/retry-policies), Temporal, undated. Read 12/31/26.
4. [Choosing workflow type in Step Functions](https://docs.aws.amazon.com/step-functions/latest/dg/concepts-standard-vs-express.html), Amazon Web Services, undated. Read 12/31/26.
5. [Temporal](https://www.hellointerview.com/learn/system-design/deep-dives/temporal), Hello Interview, undated. Read 12/31/26.
6. [Events and Event History](https://docs.temporal.io/workflow-execution/event), Temporal, undated. Read 12/31/26.
7. [Temporal Server](https://docs.temporal.io/temporal-service/temporal-server), Temporal, undated. Read 12/31/26.
8. [Job scheduler RFC](../design_docs/job-scheduler/rfc.md), this repository. Read 12/31/26.
