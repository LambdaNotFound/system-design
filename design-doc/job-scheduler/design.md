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

- **Changes.** (1 start + 4 × 10 steps + 2 to end) × 5,000/s = 215,000/s; a million sleeps × 3 ÷ 60 s add 50,000. 265,000/s needs partitions.
- **Partitions.** 1,024 take 260 changes/s each, 1,040 at four times the load: 10 per 10 ms commit (assumed), so 1,024 stays fixed.
- **Store.** 108 rows a run × 5,000/s + 150,000 for sleeps = 690,000 rows/s. At a benchmark's 13,300 a node: 52 nodes, 78 to survive a zone.

## Proposed Solution

### Overview

This RFC defines an engine that records each change to a run, and the work it causes, in one store transaction, through one machine at a time. Losing a machine or zone costs up to a minute, if the store recovers in 20 s (Open Question 1). Steps may repeat.

*Diagram: API servers, partition owners, queue homes, allocator, three-zone store, workers; commits, reads, polls, claims.*

Deep dives: Run Owner (one history through pauses), Fair Dispatch (speed through floods).

### API

Callers reach only their team's runs, by sign-in (LLD4).

- `PUT /runs/{id}`: program, queue, input, `start_at` (FR1). Repeats return the run, or `409` if program or input differs.
- `PUT /runs/{id}/messages/{name}`: `409` once finishing, ended or at four fifths (EC2). `POST /runs/{id}/cancel`, `/end` (FR4). Repeats change nothing.
- `GET /runs/{id}`, `/history?part&after` (FR5): read from the store (NFR3), 100 changes a page. `/stuck?after`, `/unserved?after`: from memory.
- `PUT`, `GET`, `DELETE /schedules/{id}`: cron, a start's fields, `paused`.
- `PUT /teams/{team}/share`, for operators: `409` past 100%.
- Workers: `POST /queues/{queue}/poll` waits for work; `POST /turns/{token}`, `/steps/{token}` answer. Repeats get the first reply, superseded tries `409`.
- A turn's answer carries the last change it saw, steps (queue, input, time limit, retry policy or never), sleeps, waits with an optional limit, named changes, and finish, fail or restart with its input; or a mismatch (EC1).

Errors: `400`, `404`, `413` over 256 KB (a step fails, unretried), `429` at share zero, `503`.

### Data model and storage

Access patterns: advance, read or expire a run; load a partition. Tables, keys first:

```text
partitions  p; epoch, owner
runs        p/team/run/part; start_hash, program, queue, status, stuck,
            size, expires_at (indexed with p)
history     p/team/run/part/n; one change's events and payloads
work        p/team/run/part/item; kind: TURN, STEP,
            SLEEP (or a wait's limit), START, FIRE;
            state: WAITING, READY, OUT; queue, due, attempt, last_error
```

More: Appendix. `p` hashes team and ID, so no transaction leaves a partition (LLD4). In a `TURN`, a worker's library reruns the program on its history, reusing results, until it waits (FR2, LLD1).

CockroachDB, a SQL database, keeps a copy per zone, commits by majority (NFR4) and spreads onto added nodes (NFR1).

### Run Owner

A partition's owner makes every change:

```text
commit, one at a time, for many runs:
  epoch is mine? add history, update runs, swap finished work for new
  then acknowledge, offer the new work
takeover: raise the epoch, load all work
```

**Fencing.** Commits are serializable, so a raised epoch defeats any in flight. Hand-outs are changes too, so a replaced owner records, confirms and hands out nothing (NFR3).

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
    Note over A,S: had no reply come, A would raise the epoch itself,<br/>if still 7, and reload
    Note over A: pauses, lease runs out
    Note over B: survivors split A's partitions by hashing
    B->>S: raise epoch to 8, load work rows
    S-->>B: TURN of x is READY
    Note over S,B: after a zone loss, back in 35 s:<br/>store 20, lease 10, loading 5 (assumed)
    B->>S: epoch is 8? TURN is OUT, attempt 1
    S-->>B: committed
    B-->>W: turn and history
    Note over A: wakes
    A->>S: epoch is 7? TURN is OUT
    S-->>A: refused
    Note over A: drops the partition, tells nobody
```

**Takeover.** Machines renew 10 s leases; survivors divide a dead one's partitions. After store outages, claims wait 10 s for renewals. Steps then out get 60 s more (NFR4). New machines take released partitions (NFR1).

**Steps.** A try silent past its limit, lost hand-outs included, is superseded: after the policy's delay it goes out again, same key, or a never-retry step records "outcome unknown" (FR3). A dead worker shows only then, so split long work.

**One turn at a time.** A run has at most one `TURN` row, so answers can't conflict (FR2). A result, ended sleep, message or cancel readies one. While it is out, later ones are only recorded, and the commit that takes its answer, or gives up on it, readies one turn for them all.

**Finishing.** So a finish that missed something refuses further messages and readies another turn; otherwise the run ends (FR4). A restart carries messages and a cancel over; failure or `/end` marks messages in history (EC2).

**Nothing stranded.** Every open run has a `work` row or is waiting for a message. An answer breaking this gets `400`.

**Pros:** no second queue to reconcile. **Cons:** one slow commit delays its partition; a result may wait out a turn's 10 s.

### Fair Dispatch

A queue's home, the owner of its `queues` row, holds waiting polls in memory.

```mermaid
sequenceDiagram
    participant W as Worker
    participant H as Queue's home
    participant O as Run's owner
    participant S as Store
    W->>H: poll
    O->>H: offer: queue has ready work
    Note over H,O: repeated every second, so a new home catches up
    H->>O: claim one for this worker, void when its poll ends
    O->>O: wait in the team's lane
    O->>S: epoch is mine? STEP is OUT, attempt 1, limit
    S-->>O: committed
    O-->>W: step, key, token
    W->>O: result, token
    O->>S: epoch is mine? add result, drop STEP, add TURN if the run has none
    S-->>O: committed
    O-->>W: recorded
    alt TURN was added
        O->>H: offer: the program's turn
    else the run has one
        Note over O: if READY, it will carry the result<br/>if OUT, its answer's commit readies the next
    end
```

Owners keep a lane of changes per team:

```mermaid
flowchart TD
    R["Each second, every owner<br/>reports by team: changes<br/>recorded, changes waiting,<br/>planned starts due next"]
    A["Allocator,<br/>partition 0's owner"]
    C["Changes: 265,000/s,<br/>split by machine, and each<br/>team's share by where<br/>its work waits"]
    P["Planned starts: what<br/>callers leave of 5,000/s,<br/>at least 2,000.<br/>1. each team, up to its share<br/>2. the rest, teams in turn<br/><br/>Overload: 2,000, only for<br/>teams within share;<br/>if that fails, none"]
    L["Each commit, from lanes:<br/>1. each team, up to its share<br/>on this machine<br/>2. the rest, by share<br/><br/>Share 0: hand-outs and<br/>planned starts stay,<br/>the rest use step 2"]
    R --> A
    A --> C
    A --> P
    C --> L
    P --> L
```

A simulated flood left a team within its share late for 4 s (NFR5).

**Overload (EC4).** When demand passes the rate or commits slow, starts of teams over share are refused and their planned ones wait: the 2,000 floor serves only teams within theirs. If work within shares still waits 200 ms, nothing starts.

**Sleeps.** 50 million items × 200 bytes (assumed) = 10 GB, so owners time them in memory, 100 ms late for clock skew (LLD4).

**Planned starts.** They get what callers leave of 5,000 starts a second, but at least 2,000, shared by team: 100,000 take at most 50 s (NFR2), and callers past 3,000 may get `503`.

**Pros:** queues can't disagree with histories. **Cons:** one machine matches each queue; teams over share may lose scheduled runs (EC5).

### Programs

A history mismatch stops the run (LLD3), retried after 1 s, doubling to 10 minutes; `changed(name)` records the path taken (EC1).

Turns have 10 s, and a warning past four fifths (EC2). After three unanswered, the queue's home tries stuck runs singly, longest untried first, gaps doubling until a success (EC3).

### Schedules

A scheduled run's ID is `schedule@time`, and `p` hashes only what precedes `@`, barred from callers' IDs. So one commit checks the last run and starts or records a skip. Of times missed in an engine outage, a team's pause or EC4, only the latest starts (EC5). A schedule its caller paused doesn't catch up.

## Alternatives Considered

### Run Owner

**Chosen:** One owner per partition, its commits checking an epoch.

- **No owner, a version check per run.** Pro: no takeovers. Con: every machine polls, colliding on 105,000 hand-outs a second (NFR2).
- **A turn per result.** Pro: results never wait. Con: two workers' answers for one run conflict (FR2).

### Fair Dispatch

**Chosen:** Ready work stays with its run; lanes by share.

- **A durable queue, like Kafka.** Pro: absorbs any backlog. Con: queue and history can disagree, reopening the stranding crash.
- **A flat 2,000 planned starts a second.** Pro: callers go uncounted. Con: half of 4,000 due together are late (NFR2).

### Store

**Chosen:** CockroachDB, one key prefix per partition.

- **Our own replicated log per partition.** Pro: one append a change, not 2.5 rows. Con: replication, snapshots and moves to build.

## Failure Modes and Observability

Four failure modes matter:

- **A machine dies or pauses.** Its partitions await takeover; without an allocator, the last rates stand.
- **The store slows or loses a zone.** EC4 begins, or calls get `503` until majorities re-form.
- **A bad deploy.** Runs get stuck, not failed.
- **One queue outgrows its home.** Its team splits it.

Metrics that track:

- Lateness of dispatch, sleeps and planned starts, by share; commit and takeover time; refused starts; stuck runs.
- Stranded runs, counted by slow background scan: alert at one.

## Open Questions

1. **Does the store recover in 20 s, and commit in 10 ms at peak?** Current design: assumed. If not, NFR4 fails, or partitions double.
2. **Can one cluster reach 312 nodes?** Current design: assumed. If not, partitions split across two.
3. **Will teams keep old code paths for a year?** Current design: assumed. If not, runs pin a build, recorded every turn.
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

**Rows written by 10 steps in a row**, payloads inside history rows:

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
| FINISHING | asked to finish, changes unseen; new messages refused |
| COMPLETED, FAILED, ENDED, RESTARTED | part over; reads as absent after 7 days |

**A step's key:** run ID, part, step number.

**The other tables:**

```text
machines    id; lease_until
schedules   p/team/schedule; cron, input, paused, next, last_run, skips
queues      p/team/queue; gap, next_trial
messages    p/team/run/name; kept_at
teams       0/team; share
```

**Disk.** 100 million runs × 54.5 KB × 7 days × 3 copies = 114 TB, 1.5 TB a node.

**Replay cost.** A turn goes first to the worker that ran the last, which needs only new events.

**Minor rivals.**

- PostgreSQL, many primaries: familiar, but growth needs live partition moves we'd build (NFR1).
- A fixed rate limit per team: no allocator, but idle capacity is wasted (NFR5).
- Saving the program's memory, not replaying: no replay rule, but it dies with its build (EC1).
- Catching up after a caller's pause: loses no run, but starts one the caller held back.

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
| 43 changes for a run of 10 steps in a row | FR2, FR3, NFR3: start 1; each step 4 (step handed out, result, turn handed out, turn answered); last turn 2; 1 + 4 × 10 + 2 = 43. Matches the scoping record's 4N+3. Steps in parallel share turns, so they make fewer | inferred |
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
| With at most one `TURN` a run, no two turns are out at once, no recorded change is left without a turn, and no run ends with one unseen; with a turn per result, two or more go out at once | A random simulation of one run (step results, messages, hand-outs, answers, turns given up on): 50,000 orders each. This rule: never more than one out, none ended with a change unseen. A turn per result: 32,721 of 50,000 had two or more out. Scratch script, not kept | observed |
| A result waits at most a turn's 10 s for the next turn | One turn at a time, and the 10 s after which a turn is given up on; EC3 is the exception | inferred |
| 4,000 planned starts due in one second go out in that second when callers use 1,000 of the 5,000; at a flat 2,000 a second, half are late | 5,000 - 1,000 = 4,000; 4,000 ÷ 2,000 = 2 s. Over 1,024 partitions that is 4 each, less than the 10 changes of one 10 ms commit (assumed), so a second's grant goes out at once, not spread over it. With the 100 ms for clock skew they are well inside NFR2's second | assumed |
| 100,000 planned starts take at most 50 s; callers past 3,000 a second may be refused meanwhile | NFR2: 100,000 ÷ 2,000 = 50 s; NFR1's 5,000 - 2,000 = 3,000. The rush is paced, so with callers at 3,000 or fewer it stays inside NFR1's 5,000 and EC4 doesn't begin. More than 5,000 in all is more than NFR1 names, so the refusals are EC4's, in its order: teams over their share first | inferred |
| In overload, a floor that served teams over their share could push work within shares past 200 ms, and so get starts within shares refused | 2,000/s × 43 changes = 86,000 changes a second, 32% of the 265,000 rate. EC4 refuses starts within shares only after those of teams over theirs, so the floor serves only teams within theirs. What waits is late, not lost, under EC4's exception to NFR2; of a schedule's waiting times only the latest starts (EC5) | inferred |
| Every open run has a `work` row or is waiting for a message | By cases, over this RFC's rules. A planned run has START. A run with a turn due or out, finishing or stuck, has TURN. A superseded step keeps STEP, or records "outcome unknown" and adds TURN. The commit that takes a turn's answer adds its STEP and SLEEP rows, or TURN if something was recorded meanwhile, or ends the run; an answer that leaves none of these and no wait for a message is refused, and its TURN stays, so after three tries the run is listed as stuck (EC3) | inferred |
| A slow background scan can find a run that breaks this, with no new column or index | It reads a run and its `work` rows in one snapshot; only a run with no row has its history read, for a wait not yet met. One pass a day over 7 days of runs and the open ones: (100 million × 7 + 50 million) ÷ 86,400 = 8,700 runs a second, against 690,000 rows written. NFR1's load is assumed | assumed |
| One team's rush of planned starts doesn't delay another's | A small model of the grants, second by second: with 100,000 due for one team, another's 100 all go in the first second at the floor of 2,000, against 2% of them first come, first served. With nine teams rushing 10,000 each, a team with a 40% share and 1,500 due is on time too. Scratch script, not kept | observed |
| Limiting requests is not enough, since accepted work makes more work | Uber, "Cadence Multi-Tenant Task Processing", search excerpt on 12/30/26 only; the page is unreachable from this session | assumed |
| An engine can run with a partition count fixed at creation, and with a generation number as its fence | Temporal, History Service, https://github.com/temporalio/temporal/blob/3d5633b060526deb3c357ed5158a7518b1004c45/docs/architecture/history-service.md, read 12/30/26. Precedent that it works, not the reason for it | observed |
| An engine can keep its state in its own replicated log, one leader per partition | Camunda, Partitions, https://github.com/camunda/camunda-docs/blob/c84c76943457a1357f66a0fd7d29a0d4081dc851/docs/components/zeebe/technical-concepts/partitions.md, read 12/30/26 | observed |
| A turn may take 10 s; one machine can match any one queue | none yet; the first is this RFC's choice, the second is measured in Task 3 | assumed |

## Revision log

- R0: first draft. Deep dives: Run Owner and Fair Dispatch.
- C1: the four corrections, with no requirement broken. (1) One `TURN` a run: Run Owner (One turn at a time, Finishing, Cons), the hand-out sequence, the `work` table, the FINISHING state. (2) Planned starts at 2,000 a second as a floor, up to what callers leave of 5,000, shared out by team: Fair Dispatch (Planned starts, Overload, the allocator's drawing), Metrics. EC4 still holds them all when work within shares waits 200 ms, as its row says. (3) API: what a turn's answer carries, with two additions, the last change it saw and a mismatch (EC1); `409` for a different program. (4) Schedules: times in a caller's pause never start. The note on long steps is in Steps. The replaced options are in Alternatives Considered (a turn per result, a flat 2,000) and in the Appendix (catching up after a caller's pause). Evidence: five rows added, one extended. To keep the budget, with no change of meaning: the allocator's text sketch became a drawing, the no-reply rule, the repeated offers and the 35 s sum moved into the sequence diagrams, keys are written `p/team/run/part`, saved memory moved to the Appendix's minor rivals, and wording was trimmed in Estimates, API, Data model, Run Owner, Fair Dispatch, Programs, Alternatives, Open Questions and the Appendix. Cut from the body: that every open run has a `work` row or awaits a message (it follows from the one-turn rule), the 14 s under fixed local shares and the published 256 nodes (both still in Evidence).
- C2: the two sentences, with no requirement broken. (1) In EC4's first stage, planned starts of teams over their share wait too, and the 2,000 floor serves only teams within theirs; the second stage is as it was. Fair Dispatch: Overload, the allocator's drawing, and Cons, which names the cost. (2) Run Owner says again that every open run has a `work` row or is waiting for a message, under Nothing stranded, and Failure Modes and Observability counts the runs that break it, with an alert at one. One consequence added: a turn's answer that would break it gets `400`, since a program that asks for nothing would otherwise strand its own run. Evidence: three rows added, one extended. To keep the budget, with no change of meaning, wording was trimmed in API, Data model (which now says how a library reruns a program, moved from Programs), Run Owner (dividing partitions by hashing moved into its sequence diagram), Planned starts, Programs, Schedules and Alternatives.

## Objection responses
