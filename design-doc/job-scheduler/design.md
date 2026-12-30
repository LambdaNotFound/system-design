# RFC: Job Scheduler

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Backend teams build long programs from a jobs table, a poller and a queue.

## Problem Statement

A crash between saving state and queueing the next step strands a run. The forcing question is how to record progress and the work it causes together, under one owner, while 50 million runs sleep.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can start a program now or later under an ID it picks, where a repeated start gets the same run, through any restarts of itself, until 7 days after it ended, or is refused if its program or input differs, and can set, pause and delete a schedule, where each due time makes its own run, named by the schedule and the time (assumed). |
| FR2 | A program in ordinary code can call steps in a row or in parallel, sleep for up to a year and wait for messages, and after any crash goes on from what was recorded, never repeating a step whose result was (assumed). |
| FR3 | A step has a time limit and a retry policy, runs at least once with the same key on every try, or at most once if marked never to retry, and has one result recorded unless its run ends first, which is "outcome unknown" if a never-retry step was handed out and not heard from. |
| FR4 | A caller can send a run messages, each refused or kept once by the name its sender gives it, remembered for 7 days from then, and handed to the program in order before it finishes, ask it to cancel, which lets it clean up, or end it at once; once the program asks to finish, new messages are refused until it ends or restarts itself, though it may still do work for those it is then handed, and a run that fails or is ended at once leaves its unseen ones marked in its history (assumed). |
| FR5 | A team can read a run's state and history until 7 days after it ended, or after each part ended if it restarted itself, and list its runs stuck by EC1 or EC3 and its queues with work waiting and no worker asking, and an operator can set each team's share, where zero refuses new starts and holds back steps, turns and planned starts, but takes every other call and records sleeps as they end, as an exception to FR1 to FR4 and NFR2 (assumed). |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold at a peak of 5,000 starts a second, scheduled ones included, and 100 million a day, with 10 steps a run on average, 50 million runs open and payloads of 1 KB on average and at most 256 KB, and the engine grows to four times that by adding machines without stopping (assumed). |
| NFR2 | **Speed.** 99% of steps and program turns reach a waiting worker within 200 ms of being recorded as ready; by the engine's clock no sleep ends early and no start planned for later or by a schedule happens early, and 99% are at most 1 second late, or all within a minute when a million sleeps end or 100,000 planned starts come due in the same second, though one team's rush never delays another team's (assumed). |
| NFR3 | **One history.** One machine at a time extends a run's history: one that was replaced while paused or cut off records nothing, confirms nothing and hands out no work, and a read by ID shows every acknowledged change. |
| NFR4 | **Surviving a failure.** Losing any machine or zone loses nothing acknowledged, and at peak everything works again within 1 minute, until when calls may be refused and work may wait, as an exception to FR1 to FR5, NFR2 and NFR5, and no step's time limit runs out until a minute after its run is back, as an exception to FR3 (assumed). |
| NFR5 | **Fairness.** Only a team within its share, a percentage of the changes the engine can record, is promised NFR2, whatever the others do, and others may use what it leaves idle, except that NFR2 may fail it for up to 10 seconds while it takes that back (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | New code doesn't match a run's history: the run stops, is listed as stuck, tries again with gaps that grow to 10 minutes, as an exception to FR2 and NFR2, and goes on once the code is fixed, while code changed on purpose leaves each run on the path it first took (assumed). |
| EC2 | A run nears 5,000 steps, sleeps and messages or 50 MB of history: at four fifths it is warned and new messages are refused, and at the limit it fails, as an exception to FR2, unless it has restarted itself under the same ID with a fresh history and its unseen messages (assumed). |
| EC3 | A run's turn crashes its worker or gets no answer three times in a row: the run is listed as stuck, and a queue's runs stuck this way are tried one at a time, longest untried first, with gaps that grow to a minute after failures and vanish after a success, as an exception to FR2 and NFR2 (assumed). |
| EC4 | More is asked than NFR1 and NFR2 name, or the store is slower than it should be: new starts are refused, those of teams over their share first and the rest only after them, planned starts wait, and open runs go on, as an exception to FR1, NFR2 and NFR5. |
| EC5 | A scheduled time that comes while the schedule's last run is still going or stuck is skipped and recorded, and of the times missed while the engine was down, the team was paused or starts waited under EC4 only the latest starts, once, unless that run is still going or stuck, as an exception to FR1 and NFR2. |

### Out of Scope

- Placing work by free CPU, scaling workers: teams' job (LLD1).
- Child runs: steps can start runs.
- Holidays, time zones: schedules use UTC.
- Graph editor, undo logic, library insides beyond replay, arbitrary search, web console, querying program memory, rewinding, step priorities, payload encryption, region loss.

## Estimates

On NFR1's assumed load:

- **Recorded changes.** (1 start + 4 × 10 steps + 2 to end) × 5,000/s = 215,000/s; a million sleeps × 3 ÷ 60 s add 50,000. At 265,000/s the engine needs partitions.
- **Partitions.** 1,024 take 260 changes/s each, or 1,040 at four times the load: 10 per 10 ms commit (assumed), so 1,024 stays fixed.
- **Store.** 108 rows a run × 5,000/s + 150,000 for sleeps = 690,000 rows/s. At a published benchmark's 13,300 per node: 52 nodes, 78 to survive a zone.

## Proposed Solution

### Overview

This RFC defines an engine that records each change to a run, and the work it causes, in one store transaction, through one machine at a time. Losing a machine or zone costs up to a minute, if the store recovers in 20 s (Open Question 1). Steps may repeat.

*Diagram: API servers, partition owners, queue homes, allocator, three-zone store, workers; epoch commits, direct reads, polls, claims.*

Deep dives: Run Owner (one history through pauses), Fair Dispatch (speed through floods).

### API

Sign-in names the caller's team (LLD4), and callers reach only its runs.

- `PUT /runs/{id}`: program, queue, input, `start_at` (FR1). Repeats return the run; different input, `409`.
- `PUT /runs/{id}/messages/{name}`: `409` once finishing, ended or at four fifths (EC2). `POST /runs/{id}/cancel`, `/end` (FR4). Repeats change nothing.
- `GET /runs/{id}`, `/history?part&after` (FR5): read from the store (NFR3), 100 changes a page. `/stuck?after`, `/unserved?after`: from machines' memory.
- `PUT`, `GET`, `DELETE /schedules/{id}`: cron, a start's fields, `paused`.
- `PUT /teams/{team}/share`, for operators: `409` past 100% overall.
- Workers: `POST /queues/{queue}/poll` waits for work; `POST /turns/{token}`, `/steps/{token}` answer. Repeats get the first reply, superseded tries `409`.

Errors: `400`, `404`, `413` over 256 KB (a step fails, unretried), `429` at share zero, `503` retry.

### Data model and storage

Access patterns: advance a run, load a partition's work, read a run, find expired ones:

```text
partitions  p; epoch, owner
runs        p, team, run, part; start_hash, program, queue, status, stuck,
            size, expires_at (indexed with p)
history     p, team, run, part, n; one change's events and payloads
work        p, team, run, part, item; kind: TURN, STEP, SLEEP, START, FIRE;
            state: WAITING, READY, OUT; queue, due, attempt, last_error
```

Keys precede semicolons; more tables: Appendix. `p` hashes team and ID, so no transaction leaves a partition (LLD4). In a `TURN`, a worker runs the program until it waits. Every open run has a `work` row or awaits a message.

CockroachDB, a SQL database, keeps a copy per zone, commits by majority (NFR4) and spreads onto added nodes (NFR1). Expired rows read as absent until swept.

### Run Owner

A partition's owner makes every change:

```text
commit, one at a time, holding many runs' changes:
  1. Read epoch; abort unless mine.
  2. Per change: add history, update the run, replace finished work with new.
  3. Once committed: acknowledge, offer the new work.
takeover: raise the epoch, load all work.
no reply to a commit: the same, if the epoch is still mine.
```

**Fencing.** Commits are serializable, so a raised epoch defeats any still in flight. A replaced owner can't record, so it confirms nothing and hands out nothing: a hand-out is itself a change (NFR3).

```mermaid
sequenceDiagram
    participant C as Caller
    participant A as Owner A, epoch 7
    participant S as Store
    participant B as Machine B
    participant W as Worker
    C->>A: PUT /runs/x
    A->>S: epoch is 7? add run, history, TURN row
    S-->>A: committed
    A-->>C: 201
    Note over A: pauses, lease runs out
    B->>S: raise epoch to 8, load work rows
    S-->>B: TURN of x is READY
    B->>S: epoch is 8? TURN is OUT, attempt 1
    S-->>B: committed
    B-->>W: turn and history
    Note over A: wakes
    A->>S: epoch is 7? TURN is OUT
    S-->>A: refused
    Note over A: drops the partition, tells nobody
```

**Takeover.** Machines renew 10 s leases; survivors divide a dead machine's partitions by hashing, and the epoch settles disputes. After store outages, claims wait 10 s for renewals. Store 20 s + lease 10 s + loading 5 s (assumed) fits NFR4's minute; steps then out get 60 s more. New machines take released partitions (NFR1).

**Steps.** A try silent past its limit, lost hand-outs included, is superseded: after the retry policy's delay the row goes out again under the same key. A never-retry step records "outcome unknown" instead (FR3).

**Finishing.** A turn's answer names the last message seen. If a finish finds newer ones, the same commit refuses more and readies another turn; otherwise the run ends (FR4). A restart carries them over; failure or `/end` marks them in history (EC2).

**Pros:** no second queue to reconcile. **Cons:** one slow commit delays its partition.

### Fair Dispatch

Each queue's home, the owner of its `queues` row, holds waiting polls in memory. Owners repeat offers every second, so a new home catches up.

```mermaid
sequenceDiagram
    participant W as Worker
    participant H as Queue's home
    participant O as Run's owner
    participant S as Store
    W->>H: poll
    O->>H: offer: queue has ready work
    H->>O: claim one for this worker, void when its poll ends
    O->>O: wait in the team's lane
    O->>S: epoch is mine? STEP is OUT, attempt 1, limit
    S-->>O: committed
    O-->>W: step, key, token
    W->>O: result, token
    O->>S: epoch is mine? add result, drop STEP, add TURN
    S-->>O: committed
    O-->>W: recorded
    O->>H: offer: the program's turn
```

Owners queue changes in a lane per team:

```text
each second: from each team's recorded and waiting changes, the allocator
             (partition 0's owner) splits the 265,000/s by machine, and each
             team's share by where its work waits
each commit: 1. each team, up to its share here   2. the rest, by share
share 0:     hand-outs and planned starts stay; other changes use step 2
```

In a simulated flood, a team within its share whose work sat in one partition fell 14 s behind under fixed local shares; here, under 1 s, for 4 s (NFR5).

**Overload (EC4).** When demand passes the rate, or slow commits lower it, starts of teams over their share are refused and planned ones held; if work within shares still waits 200 ms, everyone's.

**Sleeps.** 50 million items × 200 bytes (assumed) = 10 GB, so owners time them in memory, 100 ms late to absorb clock skew (LLD4). Planned starts go at 2,000/s: 100,000 in 50 s (NFR2).

**Pros:** queues can't disagree with histories. **Cons:** one machine matches each queue.

### Programs

Workers' libraries rerun a program on its history, reusing results (FR2, LLD1). A request that differs stops the run (LLD3), retried after 1 s, doubling to 10 minutes; `changed(name)` records which path a run took (EC1).

Turns have 10 s, and a warning past four fifths (EC2). After three unanswered, the queue's home tries stuck runs singly, longest untried first, gaps doubling to a minute until a success (EC3).

### Schedules

A scheduled run's ID is `schedule@time`, and `p` hashes only what precedes `@`, barred from callers' IDs. So one commit checks the last run and starts or records a skip; after a gap, only the latest missed time starts (EC5).

## Alternatives Considered

### Run Owner

**Chosen:** One owner per partition, its commits checking an epoch.

- **No owner, a version check per run.** Pro: no takeovers. Con: every machine polls for ready work, colliding on 105,000 hand-outs a second (NFR2).
- **Saving the program's memory, not replaying.** Pro: no replay rule. Con: saved memory dies with its build, stranding year-long sleepers (EC1).

### Fair Dispatch

**Chosen:** Ready work stays with its run; lanes by share.

- **A durable queue, like Kafka.** Pro: absorbs any backlog. Con: queue and history become two records, reopening the stranding crash.

### Store

**Chosen:** CockroachDB, one key prefix per partition.

- **Our own replicated log per partition.** Pro: one append a change, not 2.5 rows, so fewer machines. Con: replication, snapshots and partition moves to build first.

## Failure Modes and Observability

Four failure modes matter:

- **A machine dies or pauses.** Its partitions await takeover; without an allocator, the last rates stand.
- **The store slows or loses a zone.** EC4 begins, or calls get `503` until majorities re-form.
- **A bad deploy.** Runs get stuck, not failed.
- **One queue outgrows its home.** Its team splits it.

Metrics that track:

- Dispatch and sleep lateness, within and over share; commit and takeover time; refused starts; stuck runs.

## Open Questions

1. **Does the store recover in 20 s, and commit in 10 ms at peak?** Current design: assumed. If not, NFR4 fails, or partitions must double.
2. **Can one cluster reach 312 nodes?** Published scaling ends at 256. Current design: assumed. If not, partitions split across two.
3. **Will teams keep old code paths for a year?** Current design: assumed. If not, runs are pinned to a build, recorded every turn.
4. **Is the load real?** Current design: assumed. If lower, fewer machines.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Run Owner | Commits, takeover (FR1 to FR4, NFR3, EC2). | none |
| 2 | Store drill | Zone loss at peak (NFR1, NFR4). | Task 1 |
| 3 | Fair Dispatch | Lanes, overload, sleeps (NFR2, NFR5, EC4). | Task 1 |
| 4 | Library | Replay (FR2, EC1, EC3). | Task 3 |
| 5 | Schedules | Firing (FR1, EC5). | Task 3 |
| 6 | Reads | History, lists, expiry (FR5). | Task 3, **sign-in service** (external, teams) |

## Appendix

**Rows written by a 10-step run**, history and payloads in one row a change:

| Change | Count | Rows each | Which |
| --- | --- | --- | --- |
| Start | 1 | 3 | run, history, TURN |
| Hand-out | 21 | 1 | the work row |
| Result | 10 | 4 | run, history, STEP removed, TURN added |
| Turn asking for a step | 10 | 4 | run, history, TURN removed, STEP added |
| Last turn | 1 | 4 | run, its expiry index, history, TURN removed |

**A run's states:**

| State | Meaning |
| --- | --- |
| PLANNED | waits for `start_at` |
| OPEN | turns, steps, sleeps; may be marked stuck |
| FINISHING | asked to finish, messages unseen; new ones refused |
| COMPLETED, FAILED, ENDED, RESTARTED | this part is over; expires 7 days later |

**A step's key:** run ID, part, step number.

**The other tables:**

```text
machines    id; lease_until
schedules   p, team, schedule; cron, input, paused, next, last_run, skips
queues      p, team, queue; gap, next_trial
messages    p, team, run, name; kept_at
teams       p (always 0), team; share
```

**Disk.** 100 million runs × 54.5 KB × 7 days × 3 copies = 114 TB, 1.5 TB on each of 78 nodes.

**Replay cost.** A turn goes first to the worker that ran the last, which needs only new events.

**Minor rivals.**

- PostgreSQL, many primaries: familiar, but growth needs live partition moves we'd build (NFR1).
- A fixed rate limit per team: no allocator, but idle capacity is wasted (NFR5).

## References

- [CockroachDB: Transaction Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/transaction-layer.md), the serializable commits the epoch check rests on.
- [CockroachDB: Replication Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/replication-layer.md), majority commits, and recovery from a dead node.
- [CockroachDB: Benchmarking Overview](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/performance.md), the 81-node result behind the store's size, and scaling to 256 nodes.
- [Temporal: History Service](https://github.com/temporalio/temporal/blob/3d5633b060526deb3c357ed5158a7518b1004c45/docs/architecture/history-service.md), an existing engine with a fixed number of partitions and a fencing number.
- [Camunda: Partitions](https://github.com/camunda/camunda-docs/blob/c84c76943457a1357f66a0fd7d29a0d4081dc851/docs/components/zeebe/technical-concepts/partitions.md), an engine built on its own replicated log, the store's rival.
- [Optimistic concurrency control](../../concepts/optimistic-concurrency-control.md), the version check behind the epoch and its rival.
- [Two-phase commit](../../concepts/two-phase-commit.md), what staying inside a partition avoids.
- *Designing Data-Intensive Applications*, the chapter on the trouble with distributed systems, fencing tokens.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| 43 changes for a run of 10 steps in a row | FR2, FR3, NFR3: start 1; each step 4 (step handed out, result, turn handed out, turn answered); last turn 2; 1 + 4 × 10 + 2 = 43. Matches the scoping record's 4N+3 | inferred |
| 215,000 changes a second at peak, and 265,000 with a million sleeps ending in a minute | NFR1: 5,000/s × 43 = 215,000; NFR2: 1,000,000 × 3 (sleep ends, turn out, turn answered) ÷ 60 = 50,000. NFR1's load is assumed | assumed |
| 105,000 hand-outs a second at peak | NFR1: 5,000/s × (10 steps + 11 turns) | assumed |
| 108 rows written a run; 150,000 rows a second for the sleeps | The Appendix table: 3 + 21 × 1 + 10 × 4 + 10 × 4 + 4 = 108; sleeps: 16,667/s × (4 + 1 + 4) = 150,000. The schema is this RFC's, the load NFR1's and NFR2's | assumed |
| 690,000 rows a second at peak | 5,000 × 108 + 150,000 | assumed |
| A published benchmark ran 1,684,437 tpmC on 81 nodes, and near-linear scaling is claimed to 256 nodes on a read-heavy workload (95% reads) | https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/performance.md, "Benchmarking Overview", read 12/30/26; nodes are `c5d.9xlarge`, https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/performance-benchmarking-with-tpcc-large.md, read 12/30/26 | observed |
| That benchmark writes about 13,300 rows a second a node | 1,684,437 ÷ 60 = 28,074 new orders/s. TPC-C mix 45% new order, 43% payment, 4% delivery, and rows written each: 23, 4 and 130 (from memory of the TPC-C specification; the tables written were seen in cockroachdb/cockroach `pkg/workload/tpcc`, `new_order.go`, `payment.go`, `delivery.go`, read 12/30/26). 28,074 × (23 + 43/45 × 4 + 4/45 × 130) = 1,077,000 rows/s ÷ 81. The benchmark nodes were not spread over three zones. Settled by the load test in Task 2 | assumed |
| 52 store nodes, 78 to carry the peak on two zones, 312 at four times | 690,000 ÷ 13,300 = 52; × 3/2 = 78; × 4 = 312 | assumed |
| 114 TB on disk, 1.5 TB a node | The scoping record's 54.5 KB a run (65 events × 500 bytes + 22 payloads × 1 KB) × 100 million × 7 × 3, over 78 nodes | assumed |
| 10 GB holds every waiting item | NFR1: 50 million × 200 bytes; the row size is none yet, measure after Task 1 | assumed |
| A commit takes 10 ms at peak across three zones | none yet; the docs give a p50 write under 5 ms across zones (https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/data-resilience.md, read 12/30/26). Measure p99 in Task 2 | assumed |
| Serializable transactions re-check what they read if their timestamp moves, so a raised epoch aborts an older commit in flight | https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/transaction-layer.md, "Read refreshing" and "Timestamp cache", read 12/30/26 | inferred |
| Checking the epoch inside the commit prevents a forked history, delayed and unanswered commits included | A random simulation of three machines sharing one partition (takeovers, delayed commits, lost replies): 20,000 schedules, 426,687 changes, no fork and no acknowledged change lost; with the check removed it forks. Scratch script, not kept | observed |
| Reads through the store see every acknowledged change | https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/transaction-layer.md: strongly consistent reads go through the range's leaseholder, and stale reads happen only on request; it holds within the store's clock bound, and LLD4 gives 100 ms | inferred |
| The store recovers from a lost zone within 20 s | https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/replication-layer.md, read 12/30/26: a lease moves off a dead node "within a few seconds", and partitions between a leaseholder and its followers heal "in less than 20 seconds". Neither is a zone lost at peak. Task 2 measures it | assumed |
| Work is back within 35 s of a loss | 20 s store + 10 s lease (or the 10 s wait after a store outage) + 5 s loading; about 49,000 rows of 200 bytes a partition, load time unmeasured | assumed |
| New nodes take a part of the data by themselves | https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/replication-layer.md, read 12/30/26 | observed |
| A team within its share, with work in one partition, falls 14 s behind under fixed local shares, and under 1 s for 4 s under this RFC's rule | A simulation of 30 machines at 265,000 changes/s, one team flooding, nine teams using 7% against a share of 8%, one using 0.8% against 1%, all on one machine. Fixed shares: p99 wait 14.5 s, never catching up. This rule: 870 ms in its first second, 50 ms in its fifth, then 10 ms. Scratch script, not kept | observed |
| Limiting requests is not enough, since accepted work makes more work | Uber, "Cadence Multi-Tenant Task Processing", search excerpt on 12/30/26 only; the page is unreachable from this session | assumed |
| An engine can run with a partition count fixed at creation, and with a generation number as its fence | Temporal, History Service, https://github.com/temporalio/temporal/blob/3d5633b060526deb3c357ed5158a7518b1004c45/docs/architecture/history-service.md, read 12/30/26. Precedent that it works, not the reason for it | observed |
| An engine can keep its state in its own replicated log, one leader per partition | Camunda, Partitions, https://github.com/camunda/camunda-docs/blob/c84c76943457a1357f66a0fd7d29a0d4081dc851/docs/components/zeebe/technical-concepts/partitions.md, read 12/30/26 | observed |
| A turn may take 10 s; one machine can match any one queue | none yet; the first is this RFC's choice, the second is measured in Task 3 | assumed |

## Revision log

- R0: first draft. Deep dives: Run Owner and Fair Dispatch.

## Objection responses
