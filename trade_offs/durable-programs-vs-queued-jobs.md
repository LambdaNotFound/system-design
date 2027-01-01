# Durable programs vs queued jobs for Job Scheduler

Design: [job-scheduler](../design_docs/job-scheduler/rfc.md) · Compared with: Hello Interview's [Job Scheduler](https://www.hellointerview.com/learn/system-design/problem-breakdowns/job-scheduler) · Reviewed in: rounds 1 to 5 ([ledger](../design_docs/job-scheduler/review-ledger.md)) · Decided: 12/30/26, durable programs, by the staff engineer on the user's delegation

## These are two problems

| | Hello Interview: a cron service | This design: a workflow engine |
| --- | --- | --- |
| Unit of work | One task, such as "send the report" | A program of about 10 steps that may sleep for months |
| Load | 10,000 jobs/s | 5,000 starts/s, 50 million programs open at once, nearly all asleep |
| On time means | Within 2 s of the due time | Within 1 s for a sleep, 200 ms for a ready step |
| After a crash | The job runs again from its start | The program goes on from its last recorded step |
| Who uses it | Users, who schedule and watch jobs | Backend teams, each with a share of the capacity |

Hello Interview's product is close to cron with a status page. This design is close to [Temporal](../concepts/temporal.md), a server that remembers how far a program got.

## The two answers

**Queued jobs.** A table holds every execution, filed by the hour it is due. Every 5 minutes a poller reads what is due next and puts it into Amazon SQS, a managed queue, with a delay of up to 5 minutes. Workers take messages when they become visible. A worker that dies stops renewing its message, so the queue shows it to another worker after 30 seconds.

**Durable programs.** One database transaction records what happened in a program and the work it causes next. There's no separate queue: ready work is a row, and the one machine that owns the program hands it out.

## Where they part

A single job has nothing to remember between steps, so a queue suits it. Chain the jobs, and the worker has to do two things after each step: save the result and queue the next step. A crash can land between them.

```mermaid
sequenceDiagram
    participant W as Worker
    participant DB as Jobs table
    participant Q as Queue
    W->>DB: charge done
    Note over W: crashes here
    Note over Q: never told to ship
    Note over DB: reads "charged" for good,<br/>and nobody looks again
```

Swapping the two calls moves the gap: the next step may then run although the result was never saved. This is the [forcing question](../design_docs/job-scheduler/rfc.md) of the RFC, and FR2 is the row behind it: after any crash a program goes on from what was recorded.

**The same gap exists in the queued design, in one corner.** A job due within 5 minutes is written to the table and also sent straight to the queue, since the poller would come too late. If the server dies between the two, the job waits for a poller that only looks forward. The repair is small: the poller also takes rows that are overdue and still pending. That works there because one row is the whole state.

**Why not a queue fed by an outbox?** An outbox row, written in the same transaction and forwarded later, closes the gap ([message queues](../concepts/message-queues.md)). The RFC rejects it on cost alone. Each hand-out is recorded before it is sent anyway (FR3), so copying 105,000 of them a second into a second system saves no commit.

## What the engine costs

- 215,000 changes a second at peak, against 10,000 jobs: every step is stored on the way out and on the way back.
- 78 database nodes and 51 engine machines, sized to survive a zone.
- A rule for programmers: replay must take the same path, so code can't be changed freely under a program that sleeps for a year (EC1).
- Two known misses of its own requirements, listed in the RFC's Failure Modes, both about sharing capacity after an outage.

## When queued jobs are better

- Each job is one task, or its steps are safe to repeat from the start.
- A few chained steps can live in one job that checks what is already done.
- The team wants managed parts and little of its own code. The whole scheduler is a table, a timer and a queue.
- The chained case is real, but buying is allowed. Then the answer is Temporal or a hosted service. This design was told not to use one (LLD2), which is a practice constraint more than a sensible one.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Due work | Table partitioned by hour, with random suffixes to spread a hot hour; then a delay queue | Every owner keeps its programs' timers in memory, backed by rows |
| Dead worker | The message reappears after 30 seconds without renewal | Each step has its own time limit and retry policy (FR3) |
| Doing it twice | Jobs must be idempotent | The same, with a fixed key on each try, plus "never retry" steps that may end as "outcome unknown" |
| One heavy user | Not covered | Shares for each team (NFR5) |
| Listing a user's jobs | A second index by user | By program ID, and lists of stuck programs |

## In an interview

"Design a job scheduler" nearly always means the left column: a definitions table and an executions table, a poller plus a delay queue, visibility timeouts, idempotent jobs. Ask one question early: "Is a job one task, or a chain of steps that must survive a crash halfway?" If it's a chain, draw the gap above, then name a workflow engine and say what it stores.

## Check your understanding

1. The poller runs every 5 minutes and dies for 12. Which jobs are late, which are lost, and what should it read when it comes back?
2. A three-step job (charge, ship, email) is written as one queued job with an idempotency key for each step. Which promise of the engine does that give, and which doesn't it?
3. The 30-second visibility timeout expires while a slow worker is still running. What happens in each design?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/job-scheduler/rfc.md), its requirement doc and its review ledger, for every figure not listed below, and Hello Interview's article. The article doesn't discuss the lost job between table and queue; that case and its repair are this note's reasoning.
