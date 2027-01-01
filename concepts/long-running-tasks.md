# Long-running tasks

## What it is
Some work takes too long for a request: encoding a video, building a report, sending 100,000 emails. The server writes a job record, puts the job in a queue and answers at once with its ID. Separate workers do the work, and the client follows the record until it says `done` or `failed`.

## Why it matters
A report takes 45 seconds to build. A web server with 100 threads is full at 2.2 reports a second, and the login page on the same server then waits behind them. A deployment in second 40 throws the work away. The impatient user reloads the page and starts a second report beside the first.

Used in: [youtube](../design_docs/youtube/) (encoding), [job-scheduler](../design_docs/job-scheduler/) (running other teams' jobs is the product), [whatnot](../design_docs/whatnot/) (charging winners in the background)

## How it works
1. The API checks the request, writes a job row with state `pending`, and returns `202 Accepted` with the job's ID. HTTP defines `202` for this case: accepted, not finished, with a pointer to where the status can be read [1].
2. The job's ID goes into a [message queue](message-queues.md). The inputs stay in the database or in [object storage](large-blobs.md), so messages are small and never out of date.
3. A worker takes the message and claims the row: set `running` and raise `attempt`, if the row is still free.
4. While it works, it renews its claim, and writes its progress at the same time.
5. It stores the result, sets the row to `done`, and only then acknowledges the message.
6. The client asks for the status every few seconds, or is told through a [real-time connection](realtime-updates.md).

```mermaid
stateDiagram-v2
    [*] --> pending: request accepted
    pending --> running: claimed, attempt + 1
    running --> done: result stored
    running --> pending: claim ran out
    running --> failed: last attempt ended
    done --> [*]
    failed --> [*]: alert, kept for a person
```

**Worked example: how soon is a dead worker noticed?** An encode takes 4 minutes, and at worst 20. With a fixed claim, the time limit must cover the worst case, so a worker that dies in the first second delays its video by 20 minutes. With a claim of 60 seconds renewed every 20, the job is free again within a minute, and a 20-minute encode still keeps its claim. Two renewals in a row can be lost without harm.

Renewing brings back an old problem. Worker 1 freezes for 90 seconds, its claim runs out, and worker 2 starts attempt 2. Worker 1 then wakes up and finishes. Its last write must say "set `done` if `attempt` is still 1", which changes no row, so only the current attempt can publish. This is the late-write check in the [contention](contention.md) note.

## Trade-offs and variants

| Where the work runs | Pick it when | What goes wrong |
|---|---|---|
| In the request | it takes up to a few seconds | slow calls fill the server's threads |
| In a background thread of the web server | losing it is harmless, such as warming a cache | a restart loses it, and it competes with requests |
| Queue and workers | one step, or a few independent ones | the rest of this section |
| [Workflow engine](temporal.md) | several steps with state between them, undo steps, or waits of days | another system to run, and rules for changing running code |
| Scheduled batch | results can wait for the night | one failed run delays everything in it |

What the client gives up is the answer. It learns "accepted", and a failure arrives later, when the user may have left. The checks that can be made at once therefore belong in the request: a wrong file type should be a plain error, and never a job that fails two minutes later.

**The row and the message are two writes.** A crash between them leaves a `pending` row that no worker hears about. Either the message is written as an outbox row in the same transaction, or a sweep puts old `pending` rows back in the queue. With moderate traffic the jobs table can be the queue, as the [PostgreSQL](postgresql.md) note shows, and then there is one write.

**Every job can run twice.** A worker can die after doing the work and before saying so. Results stored under the job's ID can be written again without harm. An email or a charge needs an [idempotency](idempotency.md) key. The same key, sent by the client, also turns a double click into one job.

**A job that kills its worker** comes back and kills the next one. After three to five attempts [4] it goes to a dead-letter queue with an alert, and the row shows `failed` with a reason that the user can act on. The attempt is counted when it starts, since a crashing worker never gets to count it at the end.

**Jobs of different sizes don't share a queue well.** Ten workers busy with one-hour exports keep every 2-second thumbnail waiting. Short and long jobs get separate queues and workers. A customer who submits 50,000 jobs needs a limit on how many run at once, or everyone else waits behind them.

At ten times the load, web servers and workers grow separately, which is the main gain. The worker count should follow the age of the oldest job. The limit then moves to what the workers call: 500 of them can overload a database that 50 didn't, so each dependency needs a cap on jobs in progress. When jobs arrive faster than they finish for hours, the API has to refuse some, or promise a later time.

## In real systems
- **Google's APIs** share one form for this. A slow method returns an `Operation` with a name, a `done` flag, progress data and, at the end, a result or an error. The guideline gives 10 seconds as the point where a method should work this way, and asks that a half-made resource show in its state that it can't be used yet [2].
- **Amazon SQS** hides a taken message for 30 seconds by default, and its documentation recommends a heartbeat that extends this. The extensions stop at 12 hours after the message was first received, and longer work should be split or moved to a workflow engine [3].

## Check your understanding
1. Jobs take 30 seconds, and at worst 10 minutes. Workers die about once an hour. Choose a claim length and a renewal interval, and compare the worst delay with that of a fixed claim.
2. The API writes the row, sends the message, and crashes before it answers. The client tries again. Say what must be in place so that the user gets one report.
3. A nightly import adds 200,000 jobs to the queue that also serves password-reset emails. Describe what users see, and give two changes that fix it.

## My notes
<!-- yours -->

## Sources
1. [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html#name-202-accepted), section 15.3.3, IETF, 2022. Read 12/31/26.
2. [AIP-151: Long-running operations](https://google.aip.dev/151), Google, 2026. Read 12/31/26.
3. [Amazon SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html), Amazon SQS Developer Guide, 2026. Read 12/31/26.
4. [Managing Long Running Tasks](https://www.hellointerview.com/learn/system-design/patterns/long-running-tasks), Hello Interview, 2026. Read 12/31/26.
