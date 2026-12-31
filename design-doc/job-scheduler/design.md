# RFC: Job Scheduler

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Backend teams build long programs from a jobs table, poller and queue.

## Problem Statement

A crash between saving state and queueing the next step strands a run. The forcing question is how to record progress and the work it causes together while 50 million runs sleep.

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
| NFR4 | **Surviving a failure.** Losing any machine or zone loses nothing acknowledged, and at peak everything works again within 1 minute, until when calls may be refused and work may wait, except that for up to 3 minutes starts may be refused, planned ones wait, steps and turns take up to 1 second to reach a worker, and sleeps end up to 2 minutes late, all as an exception to FR1 to FR5, NFR2 and NFR5, and no step's time limit runs out until a minute after its run is back, as an exception to FR3 (assumed). |
| NFR5 | **Fairness.** Only a team within its share, a percentage of the changes the engine can record, is promised NFR2, whatever the others do, and only for the first 20,000 steps and program turns a second in any one queue, a limit that adding machines doesn't raise; others may use what it leaves idle, except that NFR2 may fail it for up to 10 seconds while it takes that back (assumed). |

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

- **Changes.** (1 start + 4 × 10 steps + 2 to end) × 5,000/s = 215,000/s; a million sleeps × 3 ÷ 60 s add 50,000: 265,000/s.
- **Partitions.** 1,024, fixed, take 260 changes/s each, 1,040 at four times: 10 per 10 ms commit (assumed).
- **Store.** 108 rows a run × 5,000/s + 150,000 for sleeps = 690,000 rows/s. At a benchmark's 13,300 a node: 52 nodes, 78 to survive a zone.
- **Machines.** 265,000/s × 1 ms of processor (assumed) = 265 cores: 34 half-busy 16-core machines, 51 to survive a zone.

## Proposed Solution

### Overview

This RFC defines our own engine (LLD2): one store transaction, through one machine at a time, records each change and the work it causes. Losing a machine or zone costs up to a minute, some starts and sleeps three, rarely more, if the store recovers in 20 s (Open Question 1). Steps may repeat; a queue past 20,000 hand-outs/s runs late (NFR5).

*Diagram: API servers, partition owners, queue homes, allocator, three-zone store, workers; commits, reads, polls, claims.*

Deep dives: Run Owner (one history through pauses), Fair Dispatch (speed through floods).

### API

Callers reach only their team's runs, by sign-in (LLD4).

- `PUT /runs/{id}`: program, queue, input, `start_at` (FR1). Repeats return the run, or `409` if program or input differs.
- `PUT /runs/{id}/messages/{name}`: `409` once finishing, ended or at four fifths (EC2). `POST /runs/{id}/cancel`, `/end` (FR4). Repeats change nothing.
- `GET /runs/{id}`, `/history?part&after` (FR5): read from the store (NFR3), 100 changes a page. `/stuck?after`, `/unserved?after`: from memory.
- `PUT`, `GET`, `DELETE /schedules/{id}`: cron, a start's fields, `paused`.
- `PUT /teams/{team}/share`, for operators: `409` past 99% in all.
- Workers: `POST /queues/{queue}/poll` waits for work; `POST /turns/{token}`, `/steps/{token}` answer. Repeats get the first reply, superseded tries `409`.
- A turn's answer carries the last change it saw, steps (queue, input, time limit, retry policy or never), sleeps, waits with an optional limit, named changes, and finish, fail or restart with its input, or a mismatch (EC1).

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
```

**Fencing.** Commits are serializable, so a raised epoch defeats any in flight: a replaced owner records, confirms and hands out nothing (NFR3).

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
    Note over B: survivors split A's partitions by hashing<br/>(after a store outage, 10 s later, so leases can renew)<br/>and new machines take released ones (NFR1)
    B->>S: raise epoch to 8, load work rows
    S-->>B: TURN of x is READY
    Note over S,B: after a zone loss, back in 35 s:<br/>store 20, lease 10, loading 5 (assumed).<br/>No step out expires until 60 s<br/>after its run is back (NFR4)
    B->>S: epoch is 8? TURN is OUT, attempt 1
    S-->>B: committed
    B-->>W: turn and history<br/>(only new events, if W ran the last turn)
    Note over A: wakes
    A->>S: epoch is 7? TURN is OUT
    S-->>A: refused
    Note over A: drops the partition, tells nobody
```

**Steps.** A try silent past its limit, lost hand-outs included, is superseded: after the policy's delay it goes out again, same key, or a never-retry step records "outcome unknown" (FR3).

**One turn at a time.** A run has at most one `TURN` row (FR2). A result, ended sleep, message or cancel readies one. While it is out, later ones are only recorded; the commit taking or giving up on its answer readies one for all.

**Finishing.** A finish that missed something refuses messages and readies another turn; otherwise the run ends (FR4). A restart carries messages and a cancel over; failure or `/end` marks messages in history (EC2).

**Nothing stranded.** Every open run has a `work` row or awaits a message that can still come. An answer breaking this gets `400`. Once messages are refused, a wait with none left ends as closed.

**Pros:** no second queue. **Cons:** one slow commit delays its partition; a result may wait out a turn's 10 s.

### Fair Dispatch

A worker polls its queue's home:

```mermaid
sequenceDiagram
    participant W as Worker
    participant H as Queue's home:<br/>owner of its queues row
    participant O as Run's owner
    participant S as Store
    W->>H: poll
    Note over H: holds waiting polls in memory
    O->>H: offer: queue has ready work
    Note over H,O: repeated every second, so a new home catches up
    H->>O: claim one for this worker, void when its poll ends
    Note over H,O: at most 20,000 claims a second, each for a waiting poll,<br/>and unclaimed work is in no lane
    O->>O: wait in the team's lane
    O->>S: epoch is mine? STEP is OUT, attempt 1, limit
    S-->>O: committed
    O-->>W: step, key, token
    Note over W,O: a dead worker shows only at the limit,<br/>so split long work into short steps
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

Owners keep a lane per team:

```mermaid
flowchart TD
    R["Each second, every owner<br/>reports by team: changes<br/>that joined its lanes,<br/>changes recorded, changes<br/>still waiting in lanes,<br/>callers' starts asked for,<br/>planned starts and sleeps<br/>due next second"]
    A["Allocator,<br/>partition 0's owner.<br/>Demand in lanes: changes<br/>recorded and still waiting.<br/><br/>A tally for each team:<br/>last second's, plus what<br/>joined, less its share.<br/>Over 100 ms' worth of its<br/>share, the team is over it.<br/>Then cut to what waits"]
    C["Changes: 265,000/s,<br/>split by machine, and each<br/>team's share by where<br/>its lanes wait and its<br/>sleeps come due.<br/>What waits beyond a team's<br/>tally is added, out of what<br/>others recorded over<br/>their shares: a flood<br/>delays a team within share<br/>about 2 s (NFR5).<br/>Rates lag a second, and<br/>carry the tallies, for<br/>a new allocator to collect.<br/>Until it has, the last<br/>ones stand"]
    P["Planned starts: what<br/>callers leave of 5,000/s,<br/>at least 2,000.<br/>Teams go in order of the<br/>changes their due starts<br/>will cause ÷ share, least<br/>first, each judged by its<br/>worst second in the last 60.<br/>100,000 alone take 50 s<br/>(NFR2). In a rush, callers<br/>past 3,000/s may get 503<br/><br/>Overload: each team's<br/>starts, callers' and<br/>planned: what its share can<br/>carry, counted over 10 s,<br/>beside its sleeps going in,<br/>of all the changes they<br/>will cause. The rest are<br/>refused or wait.<br/>If that fails, none start.<br/><br/>From an outage until no<br/>start is refused, or 3<br/>minutes after the loss,<br/>all starts, callers' and<br/>retries too: what lanes can<br/>carry, beside the sleeps<br/>going in, of all the changes<br/>they will cause, split as<br/>lanes are. Retries left<br/>then go in as they come,<br/>and may make their own<br/>team late for up to 3<br/>minutes more"]
    S["Ended sleeps, last in<br/>their team's lane.<br/>The allocator adds up all<br/>of a team's due next<br/>second, 3 changes each.<br/>The part that fits its share,<br/>beside its other work last<br/>second and its rushes still<br/>going in, goes in at once<br/>and ends on time:<br/>every owner lets in<br/>that part of its own.<br/>The rest go in evenly<br/>over the next minute"]
    L["Each commit, from lanes:<br/>1. each team, up to its<br/>share on this machine, and<br/>at least one each 10 ms if<br/>the team is within its share<br/>2. the rest, by share<br/>3. with room left, sleeps<br/>not let in yet<br/><br/>Share 0: hand-outs aren't<br/>claimed and planned starts<br/>stay; all else goes as one<br/>team of 1%, each in turn"]
    R --> A
    A --> C
    A --> P
    A --> S
    C --> L
    P --> L
    S --> L
```

**Overload (EC4).** While commits are slow, work within shares waits 200 ms in its lane for 10 s, or demand in lanes passes the rate for 90 s, each team starts, planned runs included, only what its share carries. If work within shares still waits so 10 s in, nothing starts.

**After an outage.** For up to 3 minutes, starts that lanes can't carry get `503` or, if planned, wait, then catch up (NFR4). Then only EC4 refuses.

**Sleeps.** Owners time 50 million in memory, 100 ms late for clock skew (LLD4); a million take a minute (NFR2). For 3 minutes after a loss, any may be 2 late (NFR4).

**Pros:** queues can't disagree with histories. **Cons:** teams over share may pile up late work for 90 s, then lose scheduled runs (EC5).

### Programs

A history mismatch stops the run (LLD3), retried after 1 s, doubling to 10 minutes; `changed(name)` records the path taken (EC1).

Turns have 10 s, and a warning past four fifths (EC2). After three unanswered, the queue's home tries stuck runs singly, longest untried first, gaps doubling to a minute until a success (EC3).

### Schedules

A scheduled run's ID is `schedule@time`, and `p` hashes only what precedes `@`, barred from callers' IDs. One commit checks the last run and starts or records a skip. Of times missed in an engine outage or held after it, in a team's pause or EC4, only the latest starts (EC5). A caller's pause never catches up.

## Alternatives Considered

### Run Owner

**Chosen:** One owner per partition, its commits checking an epoch.

- **No owner, a version check per run.** Pro: no takeovers. Con: all machines collide on 105,000 hand-outs/s (NFR2).

### Fair Dispatch

**Chosen:** Ready work stays with its run; lanes by share.

- **A durable queue, like Kafka, fed by an outbox row.** Pro: spreads a hot queue past 20,000/s. Con: that row is our `work` row, and the owner records each hand-out first (FR3), so 105,000 copies/s save no commit.

### Store

**Chosen:** CockroachDB, one key prefix per partition.

- **Our own replicated log per partition.** Pro: one append a change, not 2.5 rows. Con: replication, snapshots and moves to build.

## Failure Modes and Observability

Four failure modes matter:

- **A machine dies or pauses.** Its partitions await takeover.
- **The store slows or loses a zone.** EC4 begins, or calls get `503` until majorities re-form. Two known misses: if every partition stops as a million sleeps end, 16,000 starts may outlast 3 minutes, making work late (NFR4); beside an endless flood, either makes a team at 95% of its share late for 5 minutes, both for 6, some starts refused for up to 20 (NFR5).
- **A bad deploy.** Runs get stuck, not failed.
- **One queue outgrows its home.** Only its team is late (NFR5). New starts name a new queue; started runs finish on the old.

Metrics that track:

- Lateness of dispatch, sleeps and planned starts, by share; commit and takeover time; refused starts; stuck runs.
- Hand-outs/s by queue: alert its team at 16,000.
- Stranded runs: alert at one.

## Open Questions

1. **Does the store recover in 20 s, and commit in 10 ms at peak?** Current design: assumed. If not, NFR4 fails, or partitions double.
2. **Can one cluster reach 312 nodes?** Current design: assumed. If not, partitions split across two.
3. **Will teams keep old code paths for a year?** Current design: assumed. If not, runs pin a build.
4. **Is the load real?** Current design: assumed. If lower, fewer machines.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Run Owner | Commits, takeover (FR1 to FR4, NFR3, EC2). | none |
| 2 | Store drill | Zone loss at peak, rates by machine (NFR1, NFR4). | Task 1; Task 3 for rates |
| 3 | Fair Dispatch | Lanes, overload, sleeps (NFR2, NFR5, EC4). | Task 1 |
| 4 | Library | Replay (FR2, EC1, EC3). | Task 3 |
| 5 | Schedules | Firing (FR1, EC5). | Task 3 |
| 6 | Reads | History, lists, expiry (FR5). | Task 3, **sign-in service** (external, teams) |

## Appendix

**Rows written by 10 steps in a row**, payloads in history:

| Change | Count | Rows each | Which |
| --- | --- | --- | --- |
| Start | 1 | 3 | run, history, TURN |
| Hand-out | 21 | 1 | work row |
| Result | 10 | 4 | run, history, STEP removed, TURN added |
| Turn adding a step | 10 | 4 | run, history, TURN removed, STEP added |
| Last turn | 1 | 4 | run, expiry index, history, TURN removed |

**Run states:**

| State | Meaning |
| --- | --- |
| PLANNED | waits for `start_at` |
| OPEN | turns, steps, sleeps; may be stuck |
| FINISHING | asked to finish, changes unseen |
| COMPLETED, FAILED, ENDED, RESTARTED | over; absent after 7 days |

**Step key:** run ID, part, step number.

**Other tables:**

```text
machines    id; lease_until
schedules   p/team/schedule; cron, input, paused, next, last_run, skips
queues      p/team/queue; gap, next_trial
messages    p/team/run/name; kept_at
teams       0/team; share
```

**Disk.** 100 million × 54.5 KB × 7 days × 3 copies = 114 TB.

**Minor rivals.**

- PostgreSQL, many primaries: familiar, but we'd build partition moves (NFR1).
- Fixed team limits: no allocator, but idle capacity wasted (NFR5).
- Several homes per queue: no limit, but forwarded polls.
- No start refused past a minute, but 19% more machines (NFR4).
- Unpaced outage retries: simpler, but planned starts stay late (NFR4).
- Refusing floods every start: clears sooner, but catches our outage's retries (NFR5).
- EC4 after 10 s: less late work, but a million sleeps start it.
- Turn per result: no waits, but answers conflict (FR2).
- Saving memory: no replay rule, but dies with its build (EC1).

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
| Checking the epoch inside the commit prevents a forked history, delayed and unanswered commits included | By steps. Every change is a transaction that reads the partition's epoch, and every takeover writes it. Serializable transactions have an order (the row above). A commit by epoch 7 is either before the write of 8, and then the new owner's load, which follows that write, sees it; or after, and then it reads 8 and is refused. So no change of 7 lands after 8 has loaded, and one whose reply was lost is in the load if it landed. Acknowledgements and hand-outs follow a commit, so a refused owner makes none | inferred |
| Reads through the store see every acknowledged change | https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/transaction-layer.md: strongly consistent reads go through the range's leaseholder, and stale reads happen only on request; it holds within the store's clock bound, and LLD4 gives 100 ms | inferred |
| The store recovers from a lost zone within 20 s | https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/replication-layer.md, read 12/30/26: a lease moves off a dead node "within a few seconds", and partitions between a leaseholder and its followers heal "in less than 20 seconds". Neither is a zone lost at peak. Task 2 measures it | assumed |
| Work is back within 35 s of a loss | 20 s store + 10 s lease (or the 10 s wait after a store outage) + 5 s loading; about 49,000 rows of 200 bytes, 10 MB, a partition. A lost zone's 341 partitions over the 34 machines left are 10 or 11 each, so about 20 MB/s a machine; load time unmeasured | assumed |
| New nodes take a part of the data by themselves | https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/replication-layer.md, read 12/30/26 | observed |
| Under a flood, a team within its share is late for about 2 s, however much of its share it uses | By steps. Let the engine record R = 265,000 changes a second, and let the team want a changes a second, at most its share s. The allocator's rates are one second old. In the first second its work is on a machine where it had none, and it records r1. What waits in its lanes is a - r1; work no worker has claimed is not counted. Its tally is 0, since a is at most s, so all that waits is owed to it. In the second its rate there is s + (a - r1), at least the a that arrive plus all that wait, so by its end only the last commit's changes wait. The changes it is repaid exist: with every second full, what some teams fell short of their shares is what others recorded over theirs, and only that is taken, so a team never pays out of its own share. Checked by a script in this session, whose inputs were: 51 machines, a step of 10 ms, one team flooding every machine, nine teams with shares of 8% using 7%, and the tested team with a share of 1%, all on one machine, waits counted first in, first out. Seconds with a 99th percentile over 200 ms: 2 when it uses 0.8%, 0.95% or 0.99%. Rerun for round 3 with random arrivals and the tally: 2 in all three, and the team is never marked as over its share; rerun for checkpoint 9 with the repayment held to what was recorded over shares: 2 in all three. Without the repayment, the round 0 rule: 4, 14 and more than 30, so the earlier claim of 4 s held only for a team using 80% of its share. R rests on NFR1's assumed load, and the reports' own delay is unmeasured | assumed |
| A small team is not late for as long as a flood lasts | By steps. A share of 0.1% is 265 changes a second, 5.2 on each of 51 machines, so two arrivals together on one machine could wait 1 ÷ 5.2 = 190 ms or more for the second. At least one change each 10 ms on every machine lets it record up to 100 a second there. A team that is idle and then floods gets 51 × 100 = 5,100 changes that way, 2% of the rate, for the second until it counts as over its share. Same script, a share of 0.1% using 0.08% or 0.095% and arriving on random machines: the 99th percentile stays over 370 ms in every second without this rule, and at 10 ms with it | assumed |
| A team at share zero always makes progress | By steps. Shares add up to 99% at most, so 1%, 2,650 changes a second, is never another team's. Teams at zero are one lane with that 1%, served first like any share, and in turn inside it, so each one's oldest change commits after at most the others' one each. Hand-outs and planned starts stay out of it, so it holds only what FR5 still accepts. A million ended sleeps and 300 results a second clear in 1,000,000 ÷ (2,650 - 300) = 426 s, late but recorded, under FR5's exception to NFR2. R rests on NFR1's assumed load | assumed |
| With at most one `TURN` a run, no two turns are out at once, no recorded change is left without a turn, and no run ends with one unseen; with a turn per result, two can be out at once | By steps. A run's changes all commit through one owner, one at a time, and each reads the run's state. A `TURN` is added only when the run has none, so there are never two. A change recorded with no `TURN` adds one; with one READY, the hand-out that follows carries the change, since it reads the history then; with one OUT, the answer names the last change it saw, so the commit that takes it sees the later one and adds a `TURN`, and a finish then becomes FINISHING, not ended. With a turn per result, two results in a row add two, and two workers can hold them | inferred |
| A result waits at most a turn's 10 s for the next turn | One turn at a time, and the 10 s after which a turn is given up on; EC3 is the exception | inferred |
| 4,000 planned starts due in one second go out in that second when callers use 1,000 of the 5,000; at a flat 2,000 a second, half are late | 5,000 - 1,000 = 4,000; 4,000 ÷ 2,000 = 2 s. Over 1,024 partitions that is 4 each, fewer than the 10 changes of one 10 ms commit (assumed), so a second's grant goes out at once, not spread over it. With the 100 ms for clock skew they are well inside NFR2's second | assumed |
| A million sleeps ending at the full hour start no overload, end within a minute, and delay no team within its share | By steps. Of a team's sleeps due in one second, the part whose changes, 3 each, fit its share beside its other work joins its lane at once. The rest are let in evenly over 60 s, so all rushes from one second ask for at most 1,000,000 × 3 ÷ 60 = 50,000 changes a second; with NFR1's 215,000 that is the 265,000 rate Estimates sizes, not more. Sleeps go last in their lane, so their team's results, messages and hand-outs pass them; those not let in yet commit only when no lane wants the room, and count as no demand. Checked by a script in this session, in 10 ms steps, the engine taken as one machine of 265,000 a second, each sleep adding a hand-out at once and an answer 50 ms to 2 s later, ordinary work at 215,000 a second. Five cases: 99 teams at 1% each and 0.8% used, with the million split evenly; the million from one idle 50% team, with four others using all of the peak, over their shares; from one 1% team; from a 50% team while a quiet 1% team has 200 sleeps of its own; and 85,000 of it from idle teams, each just inside its share. Rerun for round 3 with the part that fits let in at once (883 to 85,000 of the million) and the tally. All sleeps ended in about 60 s and no team within its share waited over 100 ms in its lane, in five random runs of each case. Demand in lanes, what is recorded in a second and what still waits at its end, passed the rate for at most 60 s in a row, under the 90 s that start EC4: 54 to 60 s in the last case, 60 or less in the others. The rule before these, all sleeps straight into lanes, failed all five: demand reached 1,190,000 or more, and work within shares waited 3 s or longer | assumed |
| The loads NFR1 and NFR2 name keep demand over the rate for about 60 s, not 9 s, and 90 s leaves half again | By steps. Of a million sleeps, let F fit their teams' shares and enter at once; the rest enter over 60 s. F sleeps add 3F changes. The room left is 265,000 - 215,000 - 3 × (1,000,000 - F) ÷ 60 = F ÷ 20 a second. 3F ÷ (F ÷ 20) = 60 s, whatever F is; at 60 s the last rush sleeps are in, and what is left clears at up to 50,000 a second. For F = 85,000: 255,000 changes, 4,250 a second to spare. Round 2's 9 s was a different count: seconds in which more new changes were asked for than the rate. The 255,000 are asked for within about 2 s, and chance adds a few seconds more, but the lanes then hold them until the spare room has cleared them, and that count left out what waits. Counted with it, the same run gives 57 s, and five random runs 54 to 60. The sum holds for any F, so it holds when part of a team's rush goes in at once. The 9 s was no safe figure under its own count either: other random runs gave 13 s, over the 10 s limit. Not named by NFR2, but at the edge: a million sleeps every minute at a lasting peak ask for exactly the rate, so nothing ever catches up. In 300 s of it, demand stayed over the rate for 58 s at most with the 85,000 case repeated, but with the million split evenly it started EC4's first stage after 150 s | assumed |
| More than NFR1 and NFR2 name still starts EC4 | Same script. 8,000 starts a second: demand passes the rate from the first second, so the first stage starts at 90 s. Until then (8,000 × 43 - 265,000) × 90 = 7.1 million changes are owed late, by teams over their shares; most aren't asked for yet, and about 170,000 wait in lanes, one for each run held up. Then each team's starts go in up to its share. Rerun for checkpoint 12 with that rule, for 600 s, in the script of the lost-zone rows with no zone lost, refused starts given up, retried after 1 to 10 s or retried within 20 ms, three random runs of each: 27 runs. Teams over their shares had 1.00 to 1.03 times their share's worth of starts let in, and in the first stage no start of a team within its share was refused. With one or two teams flooding, demand was back under the rate after 147 to 169 s, and the first stage returned 90 s later, for as long as they flooded. With 99 equal teams all asking 1.3 times their shares, the first stage stayed on to the end of the runs. No work of teams within their shares waited over 90 ms, so the second stage never began. The rule before, no start for a team over its share, cleared demand sooner, in 55 to 109 s with a flood of one or two teams, though not within 502 s with two teams retrying within 20 ms, and with the 99 teams doing so it let work within shares wait up to 390 ms. 25,000 sleeps ending every second on top of the peak, 1.5 million a minute, start the first stage after about 165 s. A slow store starts it at once, and an engine short of room for work within shares after 10 s, so 90 s is only for floods that hurt nobody else: shares add up to 99% at most, so lasting demand over the rate always has a team over its share, and lanes make that team wait. The 10 s is NFR5's allowance; the 90 s is the staff engineer's choice, on the row above | assumed |
| The tally says when a team over its share is within it again, and never marks a team for a flood or a repayment | By steps. Each second the tally is T = max(0, last T + changes that joined - share): what would wait had the team got exactly its share. Over 100 ms' worth of share, it is over; then T is cut to what does wait. What the engine recorded isn't in T, so neither a flood nor a repayment can raise it. A team asking for less than its share has T fall each second by the difference, so the mark ends: at once if spare room has cleared its lanes, else once its own excess would have cleared at its share. A team that asked for x shares too much and is back at u of its share is marked for about x ÷ (1 - u) seconds under a lasting flood. What waits beyond T is what the flood took, and is owed, even to a marked team. Checked by a script in this session: 51 machines, 10 ms steps, a lasting flood, a team with a 1% share on one machine, random arrivals. At 0.95% of the engine's changes, after borrowing half as much again for 8 s until the flood: marked for those 8 s, then late in no second, in three runs. At 0.8%, after 2 s at twice that under the flood: x = 1.2, marked for 7 s, and late for the same 7. The rule before, over until its lane is empty, kept the mark while any change waited | assumed |
| The mark needs some memory, and 100 ms of slack is enough | Measured under the rule before checkpoint 12, which refused such a team every start; under the new one the worst wait was 90 ms (two rows up). Judged by each second alone, a team refused its starts at 90 s asks for less than its share at once, while its own late work still waits. That work then counts as late within a share: up to 730 ms, for 23 s in a row with 99 teams of 1% at 8,000 starts a second, and the second stage would refuse everyone's starts after 10 s of it, against EC4's order. With the tally's 100 ms the same run gives 110 ms at worst. With 200 ms of slack it gave 210 ms, over NFR2's 200 for 6 s in a row, so the slack is half of NFR2's. It also keeps chance from marking a team: 1% is 2,650 changes a second, give or take 51, or 2%, against 10%. A team of 0.1% varies by 6%, so chance can mark it now and then for a second, which costs it nothing unless EC4 is on: what it is owed doesn't depend on the mark | assumed |
| A team's sleeps that fit its share end on time wherever they lie, because the allocator adds them up | By steps. Whether they fit is a sum over the team, and an owner sees only its own part: 500 sleeps of a 1% team put about 10 on each of 51 machines, 30 changes against 52 of share there, and chance pushes some machines over. Owners know every sleep's time in advance, so each reports next second's by team, as it does planned starts. The allocator answers with one number a team, the part that fits, and each owner lets in that part of its own. Its share is split by where its sleeps come due as well as by where its lanes wait, so a machine that had nothing of the team's has its rate in time. Other work is last second's changes that no ended sleep caused, so steady sleeps aren't counted twice. A sleep set too late to be in the report follows the same number; to set it took changes of the team's own, so such sleeps can't make a rush. Same script, the flood on, the other work 0.2% of the engine's changes: with 500 sleeps in one second, 500 in every second, or 680 (97% of its share), on one machine or spread at random, none was over 1 s late, and the 99th percentile was 0.32 to 0.67 s, before the 100 ms for clock skew. Each owner judging its own part alone made 13% of the 500 late, 19% in round 3's sum. A team at 97% on average passes its share in some seconds by chance, and then the part over it, 2% of its sleeps in one run, waits for room or its turn in the minute | assumed |
| A new allocator loses no tally | The tallies go out to every owner with the rates, so a new allocator collects them from any owner that has the latest, with what has joined since. Until it does, the last rates and parts stand, within NFR4's minute | inferred |
| After an outage no tally needs correcting for the share it took | A team at 95% whose work was held up brings back up to 35 × 0.95 ÷ 3 = 11 seconds' worth of its share, so it is marked as over its share while it catches up. With the credit of checkpoint 8 taken out and starts paced (the script of the next rows), such teams were marked until 98 to 135 s after the loss, up to 238 s with a million sleeps. A mark costs a team something only while EC4 is on or its lanes wait. Without a flood neither held: EC4's first stage ended when the partitions were back, 35 s, its second never began, in any run, and starts were refused as long as with the credit, until 93 to 98 s. Beside an endless flood the credit made it worse: with a million sleeps and every partition stopped, the 95% team waited up to 1,330 ms with it and 920 ms without, in the same six runs | assumed |
| Without pacing starts, a lost zone breaks NFR4 as amended, for planned starts | By steps. A third of the partitions stop for 35 s. The runs held up there bring one change each, a few thousand. The refused starts bring all of theirs: 5,000 ÷ 3 × 35 = 58,333 starts × 43 = 2.5 million changes, against 265,000 - 215,000 = 50,000 a second to spare, so 50 s, or 85 s from the loss. Checked by a script in this session, rerun for checkpoint 10 without the pacing and without the credit: the engine as one machine of 265,000 changes a second, 10 ms steps, NFR1's peak, 43 changes in a row a run, turns answered in 50 ms, steps in 50 to 150 ms, 50 ms to 2 s, or 1 to 9 s, every refused start retried within 20 ms or after 1 to 10 s, waits as each second's 99th percentile, teams at 80% and 95% of their shares. What NFR4 now allows is met with one zone lost, in 144 runs: steps and turns waited up to 520 ms, or 920 ms with a million sleeps, and not over 200 ms after 132 s; the million ended in 57 to 109 s; other sleeps, 500 ending every second, last in lanes that hold the retries' work, were up to 26 s late, which NFR4 allows since its third amendment; callers' starts were refused until 143 s at most. Two things break it. (1) Planned starts, once they are over about 37% of the peak: they get what callers leave of 5,000 a second, or 2,000, which at the peak is only what comes due, so those held during the loss never drain. At 40% they were still about 9 s late, and at 60% 15 s, when the runs ended 310 s after the loss. (2) With every partition stopped for 20 s, a million sleeps due in those 20 s took up to 156 s, past the two minutes. So the pacing stays | assumed |
| Starts let in only as fast as lanes can carry all their changes keep a lost zone inside NFR4 | From an outage until a second in which almost no start is refused, or 3 minutes after the loss, the allocator splits the rate, less 3% for chance and the sleeps going in next second, over the teams that ask for starts, as lanes are split, by share and then what is left to those that want it. It counts a start as all the changes of its team's average run, as it does planned starts, and planned starts share this rate, not the 5,000 a second. An owner that has just loaded a partition refuses starts until it has rates made since the outage began. Same script, rerun for checkpoint 10 without the credit. A zone lost for 35 s, all three step times, both retry gaps (the 20 ms one is also how a planned start waits), three random runs each: nothing within shares waited over 170 ms, demand never stayed over the rate for more than 1 s, starts were refused until 93 to 98 s after the loss, and 500 sleeps ending every second were on time from the first minute on. With every partition stopped for 20 s and a third for 35 s, as when the store takes all of its 20 s: up to 280 ms, at 21 s, inside NFR4's minute, demand over the rate for up to 44 s, and starts refused until 120 to 127 s. With a team flooding at four times its share without end, one zone lost: nothing within shares late, and some starts of teams at 95% refused until 139 to 144 s, their retries having asked for more than their shares. Rerun for checkpoint 12 with EC4's first stage changed, 282 runs with and without floods and a million sleeps: without a flood, the same figures within a few seconds. To clear the retries within a minute instead would take 2.5 million ÷ 25 s = 100,000 a second to spare, 315,000 in all, so 19% more machines and store nodes. The model takes the engine as one machine: how the rate splits by machine is measured in Task 2's drill. Workers lost with the zone are the teams' own to replace (LLD1) | assumed |
| A million sleeps beside a lost zone keep starts refused for longer, but inside NFR4's 3 minutes | By steps. The refused starts bring 58,333 × 43 = 2.5 million changes and the sleeps 3 million, and 265,000 × 0.97 - 215,000 = 42,000 a second is to spare: 5.5 million ÷ 42,000 = 131 s, so 166 s after the loss if all of it waits for the zone to be back, plus a caller's gap. Sleeps due while the zone is gone take less, since the lanes then have room. Same script, 126 runs, with sleeps as the design has them: the part that fits a team's share at once, the rest over a minute, last in their lane, 3 changes each. A partition's sleeps that came due while it was stopped are reported as due when it is back. Sleeps due 0 to 175 s after the loss, split by share, all from a team at 95% of its share, or all from an idle team, with all three step times and both retry gaps: starts were refused until 94 to 179 s, the longest with steps of 1 to 9 s. Nothing within shares waited over 170 ms in the first minute, or 210 ms after it, where NFR4 allows a second until the third. Demand stayed over the rate for at most 74 s in a row, under EC4's 90. The starts' part of the rate leaves out the sleeps going in: without that, in checkpoint 9's runs, work within shares was late until 130 to 143 s, by up to 370 ms. And the repayment takes only what a team recorded over its share: when it could take a whole share, a team at 95%, over its share only by its own paced sleeps, was late by up to 990 ms until 126 s | assumed |
| A million sleeps end within 75 s beside a lost zone, 79 s when every partition stopped, inside the two minutes NFR4 gives any sleep | Same runs. With steps of 1 to 9 s, a run's 43 changes take about 55 s to come, so starts let in before the sleeps came due still fill the lanes, and sleeps go last. Beside an endless flood as well, up to 95 s. A million due 120 or 150 s after the loss took 61 to 65 s in three runs, so the last ended after the third minute; NFR4 is read as covering every sleep due inside its 3 minutes | assumed |
| After an outage, ordinary sleeps can be up to 29 s late, inside the two minutes NFR4 gives them | Same script, 500 sleeps ending every second. With one zone lost, those due 60 s or more after the loss were at most 0.2 s late; beside a million of another team's, 1.0 s. With every partition stopped for the store's whole 20 s and steps of up to 2 s, those due 60 to 87 s after the loss ended up to 25 s late, in four random runs; with other step times at most 0.6 s. With a million of another team's as well, up to 19 s, due up to 117 s after; for the team at 95%, in one run for checkpoint 12, up to 29 s, due up to 198 s after, the last of them past NFR4's 3 minutes (the next row's (1)). By steps: until the lanes have caught up, sleeps go last in theirs. Beside an endless flood they can be late past NFR4's 3 minutes: the next row | assumed |
| Some work can still be late, and some starts refused, once the rule on starts ends at 3 minutes | Same script. These are the two known misses that Failure Modes names, (1) and (2 with 3); each needs a second rare event beside the loss, and the staff engineer accepted them rather than add a rule. Retries take a team at 95% over its share, so NFR5 promises it nothing while they last, but the outage caused them, so (2) and (3) are counted as misses of NFR5, not excused by it. With one zone lost and no endless flood it doesn't happen: no start was left at 3 minutes, and nothing was late after. (1) A million sleeps when every partition had stopped for 20 s: 7,000 to 16,000 starts were left at 3 minutes. Callers' made that team late for 2 to 12 s, by up to 390 ms, and in one run its ordinary sleeps due up to 198 s after the loss were up to 18 s late once past the third minute. Planned ones go back to what callers leave of 5,000 a second, so where planned starts are 40% of the peak or more they stay about 16,000 ÷ 5,000 = 3 s late until it ebbs. (2) and (3) are rerun for checkpoint 12, with starts held to shares in EC4's first stage. (2) An endless flood of four times a team's share: with a million sleeps, the team at 95%, asking for 1.0 to 1.2 times its share, was late until 240 s at the latest, by up to 560 ms, and none of its starts was refused past 3 minutes; with every partition stopped, it was late until 182 s, by up to 210 ms, and starts were refused until 189 s. (3) That flood with both: late until 316 s at the latest, by up to 800 ms, before 358 s and 1,250 ms, and starts were refused until 288 s, longer with heavier floods: the row on starts held to their share has those. There a team at 95% was late until 240 s, and in one run for 9 s more when the first stage ended, at 629 s, and one at 99% until 836 s, by up to 1,160 ms, or, in the worst, until 3,095 s, since the starts left go in at once when the first stage ends. Beside a flood more is asked than NFR1 names, so these refusals are EC4's. That team's ordinary sleeps, 500 ending every second, in 18 more runs of 620 s, also with the new rule: with every partition stopped or a million sleeps of the other teams, up to 54 s late, and still over 1 s late when due up to 309 s after the loss; with both, up to 84 s late, and over 1 s late when due until 350 to 364 s, where before they were late until the runs stopped with the shortest steps. Beside a flooding team with half of all shares, one run of 2,400 s, they were up to 102 s late, and under 10 s late once due 6 minutes after the loss. A team at 80% of its share was never late past 3 minutes | assumed |
| The rule on starts ends 3 minutes after the loss, and a schedule held by it starts only its latest time | NFR4 allows no more. Beside an endless flood some start is always refused, so the other end, a second with almost none refused, would never come. The loss is the first second in which some partition couldn't commit: every owner holds the last rates and the second they were made for, so a new allocator can date it. After that only EC4 refuses, in its order. Times held after an outage count as missed while the engine was down, so EC5 starts the latest one | inferred |
| The second stage can't start together with the first | It needs 10 s of the first stage before it, and work within shares, by the tally, late at the end of them; the two would otherwise start on the same 10 s of lateness. EC4 refuses starts within shares only after those of teams over theirs | inferred |
| 100,000 planned starts alone take at most 50 s; callers past 3,000 a second may be refused meanwhile | NFR2: 100,000 ÷ 2,000 = 50 s; NFR1's 5,000 - 2,000 = 3,000. With other planned starts due as well, the rush takes at most 60 s while all starts stay within 5,000 a second: with callers at c and others planning x a second, c + x + 100,000 ÷ 60 ≤ 5,000 leaves it 5,000 - c - x ≥ 1,667 a second. The rush is paced, so with callers at 3,000 or fewer it stays inside NFR1's 5,000 and EC4 doesn't begin. More than 5,000 in all is more than NFR1 names, so the refusals are EC4's, in its order: teams over their share first | inferred |
| In overload, no team's starts can push other teams' work past 200 ms, planned ones included | Each team's starts, callers' and planned together, bring at most its share of changes, so nothing it starts takes room another team's share needs. That replaces the floor of 2,000 planned starts a second, which was only for teams within their shares: served to one over its share, it was 2,000 × 43 = 86,000 changes a second, 32% of the 265,000 rate. Same script as the next rows, 8,000 starts a second of which 40% planned, one run of 400 s for each mix: no planned start of a team within its share was left waiting, and nothing within shares was late. What waits is late, not lost, under EC4's exception to NFR2; of a schedule's waiting times only the latest starts (EC5) | assumed |
| Held to their share instead of refused, a team's starts stop being refused while the flood goes on | By steps. Under the rule before, a team at 95% of its share whose refused starts came back was over its share, so all its starts were refused; when the mark lifted, all came back and set it again. Now what its share leaves beside its new starts goes to the ones that wait: b seconds' worth of its share, at use u, are gone in b ÷ (1 - u) seconds, or sooner if the first stage ends, when all go in at once. Same script as the lost-zone rows, a million sleeps, every partition stopped and an endless flood, a team at 95%. The four cases of checkpoint 11, 1,820 s each: its refusals ended 273 to 288 s after the loss, with retries after 1 to 10 s or within 20 ms alike, and didn't come back in the 1,500 s left. 30 more runs of 620 s: 288 s at the latest. Before, 316 s, about 820 s, and not in 1,820 s. With other floods the first stage stays on longer: a flood of ten times the flooding team's share, 502 and 508 s; a flooding team with half of all shares, 617 s, both in runs of 1,820 s, or 634 s with ordinary sleeps added. The worst tried, runs of 3,620 s with a flooding team holding 58% of all shares and asking for 20 times that: 1,139 s, and 2,933 s for a team at 99%, whose last hundredth has to carry it all. 58 seconds' worth waited at 3 minutes, and 58 ÷ 0.05 = 1,168 s, so the sum holds. Meanwhile a refused start that is retried waits about as long as those ahead of it, about a minute on average at 95%, not until the end. An owner can't see its team's sum, so the allocator, which hears of the callers' starts asked for, would send each owner the part to let in, as it does for sleeps. With that part a second old, two runs of 920 s: refusals stopped at about 290 s, came back when the first stage did, and ended at 505 and 512 s | assumed |
| A share's worth of starts is counted over 10 s, or chance would refuse small teams | A team at 0.1% has 265 ÷ 43 = 6 starts a second. Same script, no loss, an endless flood, teams of 0.1%, 1% and 10% at 80, 95 and 99% of their shares, 600 s: counted over 0.1 s, a 0.1% team at 80% had 0.4 refusals for each start let in, and a 1% team at 95% 0.1; over 1 s, still 0.01 and none; over 10 s, none for any of the nine, in four runs. Under the rule before, a team within its share had none either. The cost: a team can start 10 s' worth of its share at once, which waits in its own lane. A new allocator that doesn't know the last 10 s allows that once more | assumed |
| With a store much slower than sized, the second stage decides, as it did before | Same script, no loss, the store at 90, 75 or 60% of the rate for 300 s, three floods, both retry gaps, one run each. At 90% nothing within shares was late and the second stage never began, under either rule. At 75 and 60% it did, under both, for 181 to 279 s with the new rule and 200 to 287 s with the old: shares are counted of 265,000 changes a second, which such a store doesn't record. Counting them of what it does record shortened that to between 10 and 111 s in the four runs with a mild flood, and changed little in the others. Not adopted: it would be one more rule | assumed |
| Every open run has a `work` row or is waiting for a message that can still come | By cases, over this RFC's rules. A planned run has START. A run with a turn due or out, finishing or stuck, has TURN. A superseded step keeps STEP, or records "outcome unknown" and adds TURN. The commit that takes a turn's answer adds its STEP and SLEEP rows, or TURN if something was recorded meanwhile, or ends the run; an answer that leaves none of these and no wait for a message is refused, and its TURN stays, so after three tries the run is listed as stuck (EC3). A message can't come once the run finishes (FR4) or is past four fifths (EC2): any commit that would leave such a run waiting with no message kept for it records the wait as closed, with or without a limit, and adds TURN. A run crosses four fifths only by a change of its own, so that commit applies the rule. A program that waits again and again gets a closed wait each time, each of which counts towards EC2's limit, where the run fails, so the loop ends | inferred |
| A slow background scan can find a run that breaks this, with no new column or index | It reads a run and its `work` rows in one snapshot; only a run with no row has its history read, for a wait not yet met, and counts as stranded if it refuses messages. One pass a day over 7 days of runs and the open ones: (100 million × 7 + 50 million) ÷ 86,400 = 8,700 runs a second, against 690,000 rows written. NFR1's load is assumed | assumed |
| One team's rush of planned starts doesn't delay those of a team within its share | By steps. A team's due starts need d × k changes, k being its runs' average, 43 for NFR1's. Divide by its share s. Within its share, d × k ≤ s × 265,000, so the quotient is at most 265,000; a rush is over it. Least first puts every team within its share before every rush, whatever a run's length. The grant is what callers leave of 5,000, so it covers all of those teams while callers and they stay within NFR1's 5,000. Judging by the worst second in the last 60 keeps a rush behind until its last start, since it is done in 60 s. Checked by a script in this session, second by second, a grant of the greater of 2,000 and 5,000 less callers. Callers at 3,000/s; a 10% team planning 400/s, 600/s, or 1,500/s of one-step runs (7 changes); the rush 100,000 from one 90% team, or 11,111 from each of nine 10% teams: none of the 10% team's starts late. The round 0 rule, up to a share of the grant, gave that team 200/s. The rush was done in 60 s with callers at 2,933, all 5,000 used | inferred |
| 34 engine machines carry the peak, 51 with a zone lost, 204 at four times | 265,000/s × 1 ms = 265 cores; 16-core machines half busy give 8 each: 265 ÷ 8 = 33.1; 34 × 3/2 = 51, 17 a zone; × 4 = 204, about 5 partitions each. The 1 ms, all of a change's processor time with its matching, reports and replies, is none yet: Task 3 measures it. 10 GB of waiting items over 34 machines is 0.3 GB each | assumed |
| One queue is held to 20,000 hand-outs a second, and its team is alerted at 16,000 | The limit is NFR5's: past it, no team is promised NFR2. 20,000 × 4/5 = 16,000. That a home can carry it is assumed: 0.1 ms of processor to match a poll with an offer, with no store write, is two of 16 cores; none yet, Task 3 measures it. NFR1's 105,000 a second then need six queues or more; a queue of ten-step runs carries 20,000 ÷ 21 = 950 starts a second. The home enforces it, so more polls or offers wait there and take no more of the machine, which other teams' partitions share. A run's turns stay in the queue it was started in, so a split moves only new starts | assumed |
| One team's hot or unserved queue never stops other teams' starts | By steps. A hand-out joins its team's lane only when the queue's home claims it for a waiting poll, and a home claims at most 20,000 a second. Work past that, in a queue nobody polls, or of a team at share zero, whose hand-outs aren't claimed, is in no lane. EC4's stages, slow commits apart, and the allocator's repayment read only what waits in lanes, so that work starts neither stage and is owed no changes, as NFR5 has it | inferred |
| No step expires until 60 s after its run is back | NFR4. The limit in force is the later of the step's own and 60 s after the partition loaded, so a step 5 s from its limit at the loss gets the whole minute, and one with an hour left keeps its hour | inferred |
| Limiting requests is not enough, since accepted work makes more work | Uber, "Cadence Multi-Tenant Task Processing", search excerpt on 12/30/26 only; the page is unreachable from this session | assumed |
| An engine can run with a partition count fixed at creation, and with a generation number as its fence | Temporal, History Service, https://github.com/temporalio/temporal/blob/3d5633b060526deb3c357ed5158a7518b1004c45/docs/architecture/history-service.md, read 12/30/26. Precedent that it works, not the reason for it | observed |
| A durable queue fed by an outbox row would lose nothing, but would save no commit | An outbox row written in the history's transaction is the `work` row, so a crash strands nothing, and the earlier reason, that queue and history can disagree, holds only without one. FR3 (a never-retry step handed out and not heard from is "outcome unknown") and NFR3 (a replaced owner hands out nothing) need the hand-out committed under the epoch before a worker gets it, so each item crosses the queue and comes back to its owner. That is NFR1's 105,000 copies a second, with their relay, on top of the same rows. What it buys, a queue spread over many brokers, is only for queues past NFR5's 20,000 a second | inferred |
| An engine can keep its state in its own replicated log, one leader per partition | Camunda, Partitions, https://github.com/camunda/camunda-docs/blob/c84c76943457a1357f66a0fd7d29a0d4081dc851/docs/components/zeebe/technical-concepts/partitions.md, read 12/30/26 | observed |
| A turn may take 10 s | none yet; this RFC's choice, which Task 4 tests with real programs | assumed |

## Revision log

- R0: first draft. Deep dives: Run Owner and Fair Dispatch.
- C1: the four corrections, with no requirement broken. (1) One `TURN` a run: Run Owner (One turn at a time, Finishing, Cons), the hand-out sequence, the `work` table, the FINISHING state. (2) Planned starts at 2,000 a second as a floor, up to what callers leave of 5,000, shared out by team: Fair Dispatch (Planned starts, Overload, the allocator's drawing), Metrics. EC4 still holds them all when work within shares waits 200 ms, as its row says. (3) API: what a turn's answer carries, with two additions, the last change it saw and a mismatch (EC1); `409` for a different program. (4) Schedules: times in a caller's pause never start. The note on long steps is in Steps. The replaced options are in Alternatives Considered (a turn per result, a flat 2,000) and in the Appendix (catching up after a caller's pause). Evidence: five rows added, one extended. To keep the budget, with no change of meaning: the allocator's text sketch became a drawing, the no-reply rule, the repeated offers and the 35 s sum moved into the sequence diagrams, keys are written `p/team/run/part`, saved memory moved to the Appendix's minor rivals, and wording was trimmed in Estimates, API, Data model, Run Owner, Fair Dispatch, Programs, Alternatives, Open Questions and the Appendix. Cut from the body: that every open run has a `work` row or awaits a message (it follows from the one-turn rule), the 14 s under fixed local shares and the published 256 nodes (both still in Evidence).
- C2: the two sentences, with no requirement broken. (1) In EC4's first stage, planned starts of teams over their share wait too, and the 2,000 floor serves only teams within theirs; the second stage is as it was. Fair Dispatch: Overload, the allocator's drawing, and Cons, which names the cost. (2) Run Owner says again that every open run has a `work` row or is waiting for a message, under Nothing stranded, and Failure Modes and Observability counts the runs that break it, with an alert at one. One consequence added: a turn's answer that would break it gets `400`, since a program that asks for nothing would otherwise strand its own run. Evidence: three rows added, one extended. To keep the budget, with no change of meaning, wording was trimmed in API, Data model (which now says how a library reruns a program, moved from Programs), Run Owner (dividing partitions by hashing moved into its sequence diagram), Planned starts, Programs, Schedules and Alternatives.
- R1: all six accepted. R1-1: planned starts go to the teams that need least of their share first (Fair Dispatch: Planned starts, the allocator's drawing). R1-2: teams at share zero split a reserved 1%, so shares add up to 99% at most (API, Fair Dispatch). R1-3: once messages are refused, a wait with none left ends as closed (Run Owner: Nothing stranded). R1-4: the 60 s is a floor from the run's return (Run Owner: Takeover). R1-5: 51 engine machines, and a queue held to 20,000 hand-outs a second (Estimates, Failure Modes and Observability). R1-6: four Evidence rows reworked and relabelled, five added, LLD2 cited (Overview); beyond the objection, two lane rules added in the allocator's drawing, because NFR5's claim failed for teams near their share and for small ones. To keep the budget, with no change of meaning: the 10 s wait after a store outage moved into the first sequence diagram, how starts and takeovers are shared out is said only in the diagrams, the flat 2,000 moved to the Appendix's minor rivals, and wording was trimmed in Background, Estimates, Run Owner, Fair Dispatch, Schedules, Alternatives and the Appendix. changes confirmed: R1-1, R1-2, R1-3
- C4: the two corrections and the amendment of 12/30/26, with no requirement broken. Amendment: the NFR5 row, verbatim. (1) Only waits in a lane count: Fair Dispatch (Overload, both stages; the allocator's drawing, for the reports, the split by machine and the repayment, which is now at most the shortfall and at most what waits in lanes). The hand-out sequence says what puts work in a lane: a claim for a waiting poll, at most 20,000 a second a queue. One consequence spelled out: hand-outs of a team at share zero aren't claimed, so they are in no lane either. (2) The limit shows before it bites: Metrics (hand-outs a second by queue, its team alerted at 16,000, four fifths of 20,000), Failure Modes (NFR5 cited, runs already started finish on the old queue), and the Overview, which now names the limit. The option not taken, several homes for a queue, is in the Appendix's minor rivals. Evidence: one row added, two extended. To keep the budget, with no change of meaning: who a queue's home is, that it holds polls in memory, and that rates lag a second are said only in the diagrams, as is the order of planned starts; wording was trimmed in Problem Statement, Run Owner (Fencing, One turn at a time, Nothing stranded), Fair Dispatch, Alternatives and the Appendix, which also loses 1.5 TB a node (still in Evidence).
- R2: all three accepted. R2-1: a rush of ended sleeps enters lanes over a minute, last in each lane, and demand must pass the rate for 10 s to start EC4 (Fair Dispatch: Overload, Sleeps, the allocator's drawing). R2-2: the durable queue is argued with an outbox row, and killed by the hand-out's own commit (Alternatives Considered). R2-3: the gaps double to a minute (Programs). Evidence: three rows added. To keep the budget, with no change of meaning: the reserved 1% and what fills it are said only in the allocator's drawing, the replay cost moved into the first sequence diagram, a turn per result moved to the Appendix's minor rivals, and wording was trimmed in Run Owner (Fencing), Fair Dispatch (Planned starts, Sleeps) and Failure Modes. changes confirmed: R2-1
- C6: the one rule, with no requirement broken. EC4's first stage has three triggers: slow commits, at once; work within shares late in its lane for 10 s; demand in lanes over the rate for 90 s. The second stage needs work within shares still waiting 200 ms in its lane 10 s after the first began. Fair Dispatch: Overload, Sleeps, Cons, which names the 90 s of late work, and the allocator's drawing, which says that demand counts what still waits. The 9 s of R2 counted only what was newly asked for in a second, not what still waited; with it, the same run gives 57 s, and the staff engineer's 60 s holds. No load NFR1 and NFR2 name started EC4 in the rerun, and no work within shares waited. One rule added, because the rerun failed without it: a team over its share counts so until its lane empties, or a refused team's own late work would pass for work within a share and start the second stage (allocator's drawing). The replaced clock is in the Appendix's minor rivals. Evidence: two rows reworked, one reworded, three added. To keep the budget, with no change of meaning: that leases last 10 s is said only in the first sequence diagram, that rushes of sleeps enter evenly only in the allocator's drawing, that the count of stranded runs is a background scan only in Evidence, and wording was trimmed in the Overview, Run Owner (One turn at a time, Nothing stranded), Fair Dispatch, Schedules, Alternatives and the Appendix.
- R3: both accepted. R3-1: whether a team is over its share is judged by a tally, what would wait in its lanes had it got exactly its share, and what waits beyond the tally is owed to it, marked or not (Fair Dispatch: the allocator's drawing, the line under it). R3-2: the allocator adds up each team's sleeps due next second and tells every owner what part goes in at once; the rest, not the whole second's, go in over the minute (Fair Dispatch: the allocator's drawing, Sleeps). Evidence: one row replaced, three added, four reworked after rerunning the five cases and the overload cases; one result got worse, a million sleeps every minute at a lasting peak, which NFR2 doesn't name, can start EC4. To keep the budget, with no change of meaning: that callers past 3,000 starts a second may get 503 in a rush is said only in the allocator's drawing, the 10 GB of waiting items only in Evidence, and wording was trimmed in Estimates, Overload, Sleeps and Schedules. changes confirmed: R3-1, R3-2
- C8: the credit, with one conflict. A team's tally is credited with the share it couldn't use on partitions that couldn't commit, may fall below zero by it, and loses it a minute after they are back (Fair Dispatch: the allocator's drawing). Modelled as asked, a lost zone at peak with 35 s stopped: no team within its share is marked 60 s after the loss. But work within shares was still over 200 ms late until 75 to 82 s, against NFR4, when every team is within its share, steps take up to 2 s and callers retry every start refused meanwhile. The credit neither causes nor cures it. One rule added, because the model failed without it: from an outage until no start is refused, starts go in only as fast as lanes can carry all the changes they will cause (Fair Dispatch: After an outage, the allocator's drawing). With it nothing within shares is late, and starts are refused until about 95 s after the loss, or 126 s if every partition stops while the store recovers; that rests on reading retries on top of NFR1's 5,000 a second as EC4's "more than NFR1 names". The Overview now says a loss can cost some starts two minutes. The staff engineer has not seen the added rule. Evidence: three rows added, one reworked. To keep the budget, with no change of meaning: when a team over its share rejoins, and that planned starts go behind teams within share, are said only in the allocator's drawing, that a build is recorded every turn is cut from Open Question 3, "without overload" from Sleeps is said only in Evidence, and some rates are written "/s".
- C9: ruling (b) and the amendment of 12/31/26, with one small conflict. Amendment: the NFR4 row, verbatim. After an outage cites NFR4 and says up to 3 minutes from the loss, after which only EC4 refuses; the Overview says three (Overview, Fair Dispatch: After an outage, the allocator's drawing). Schedules held this way start only their latest time (Schedules). Task 2's drill measures how the rate splits by machine (Work Breakdown). A million sleeps beside a lost zone, modelled: starts are refused until 107 to 179 s after the loss, and no other work within shares is late past the first minute. It needed two changes to the allocator's drawing: the starts' part of the rate leaves out the sleeps going in, and the repayment takes only what others recorded over their shares. The staff engineer has not seen either. Conflict with NFR2: sleeps due after the first minute can take 74 s when steps take 1 to 9 s (Sleeps now says 75 s after an outage). Ending the rule at 3 minutes has a cost, said in the drawing: beside an endless flood, with the sleeps or with every partition stopped, the retries left make their own team, then over its share, late for about a minute. The option not taken, 19% more machines, is in the Appendix's minor rivals. Evidence: four rows added, two reworked. To keep the budget, with no change of meaning: that a dead worker shows only at the limit, and that new machines take released partitions, are said only in the sequence diagrams, and wording was trimmed in Finishing, Overload, Planned starts, Alternatives and the Appendix.
- C10: the second amendment of 12/31/26, the credit dropped, and the pacing of starts kept by D10's own fallback, because the rerun without it misses the amended row. Amendment: the NFR4 row, verbatim. The rerun without the pacing or the credit, no flood: one lost zone meets the row for steps, turns, callers' starts and the million sleeps, but sleeps other than a million, due 60 to 86 s after the loss, end up to 26 s late, and planned starts never catch up at a lasting peak once they are over about 37% of it; with every partition stopped as well, a million sleeps take up to 156 s, not two minutes. So "After an outage" stays with the rule that leaves out the sleeps going in, and no rule was added. The credit is gone (Fair Dispatch: the allocator's drawing). With the pacing and no credit, a lost zone without an endless flood meets the row in every run. Conflicts with NFR4 that remain: when every partition stops for 20 s, ordinary sleeps up to 25 s late, until about 2 minutes after the loss (Failure Modes), and with a million sleeps too, 7,000 to 16,000 starts left at 3 minutes; beside an endless flood with a million sleeps or every partition stopped, a team at 95% of its share, over it by its own retries, late until 240 s, and with both until 358 s, its starts then refused under EC4 until 292 s or for as long as the flood lasts (the allocator's drawing now says 3 minutes more, not one). Sections: Requirements, Overview, Fair Dispatch (After an outage, Sleeps, the drawing), Failure Modes, Appendix. Evidence: six rows reworked, one added. The options not taken, unpaced retries and the credit, are in the Appendix's minor rivals. To keep the budget, with no change of meaning: that the last rates stand without an allocator is said only in the drawing, "from the loss" only there too, two minor rivals are cut (a flat 2,000 planned starts, still in Evidence, and catching up after a caller's pause, still in C1), and wording was trimmed in the Overview.
- C11: the third amendment of 12/31/26 and the two known misses; no rule added or changed. Amendment: the NFR4 row, verbatim; any sleep may be two minutes late for 3 minutes after a loss (Sleeps), so ordinary sleeps up to 25 s late when every partition stops are no longer a miss. Failure Modes names both misses in place of the sleeps line, the Overview says that a loss rarely costs more than three minutes, and After an outage gives the reason the pacing stays: planned starts catch up. One figure in D11 doesn't hold: starts refused for up to 10 minutes was where checkpoint 10's longest run stopped, not where the refusals ended. Runs of 30 minutes, beside an endless flood with every partition stopped and a million sleeps, end them after 316 to 820 s, or not at all while the flood lasts when callers retry at once; and in 18 more runs that team's ordinary sleeps are up to 90 s late, past the third minute. So Failure Modes says while the flood lasts. Work late for up to 6 minutes holds. Sections: Requirements, Overview, Run Owner, Fair Dispatch, Failure Modes, Appendix. Evidence: four rows reworked. To keep the budget, with no change of meaning: that no step expires until 60 s after its run is back is said only in the first sequence diagram, that 100,000 planned starts take 50 s, that a flood delays a team within share about 2 s and that sleeps that fit a share end on time only in the allocator's drawing, and wording was trimmed in Estimates.
- C12: EC4's first stage changed, with no rule added. It no longer refuses every start of a team over its share: each team's starts, callers' and planned, go in up to what its share can carry of all the changes they will cause, beside its sleeps going in, and only the excess is refused or held (Fair Dispatch: Overload, the allocator's drawing). The 2,000 planned starts a second for teams within share are gone from the first stage, since the share now bounds planned starts too; the second stage is as it was. One detail the correction didn't give: the share's worth is counted over 10 s, because over a second or less chance refused teams of 0.1% that were within their shares. Rerun, and the refusals end while the flood goes on: for the team at 95% beside an endless flood, with every partition stopped and a million sleeps, 288 s after the loss at the latest, with retries every 20 ms too, in 34 runs, four of them 1,820 s long. With heavier floods they end later: 502 to 634 s, and 1,139 s in the worst tried, or 2,933 s for a team at 99%. 8,000 starts a second: no start of a team within its share refused, nothing within shares over 90 ms late, no second stage, but demand takes 147 to 169 s to fall back under the rate, not 55 to 109. What stays late is marked as the known miss, now for a team at 95% of its share: 5 minutes, 6 with both, some starts refused for up to 20 (Failure Modes). One figure got worse: with every partition stopped and the flood, but no million, that team's starts are refused until 189 s, 9 s past NFR4's 3 minutes, where before they were let in and its work was late. The option replaced is in the Appendix's minor rivals. Evidence: five rows reworked, one replaced, three added. To keep the budget, with no change of meaning: the credit for an outage is cut from the minor rivals (still in Evidence), and one rival's wording was trimmed.

## Objection responses

### Round 1

- **R1-1: accepted.** The grant's size stays: what callers leave of 5,000, at least 2,000. What changes is who gets it. It was split by share of the grant, so 10% of 2,000 was 200 a second. Now teams go in order of the changes their due starts will cause over their share, least first, judged by their worst second in the last 60. A team within its share always ranks before one that rushes, so the 400 a second all go on time with callers at 3,000. Counting changes, not starts, keeps this true for short runs. Fair Dispatch: Planned starts, the allocator's drawing. Evidence: "One team's rush of planned starts".
- **R1-2: accepted.** Shares now add up to 99% at most, and teams at zero split the reserved 1% in turn, so what FR5 still accepts from them commits even when every other lane is full. Their hand-outs and planned starts stay held. API (share), Fair Dispatch (the drawing and the line under it). Evidence: "A team at share zero".
- **R1-3: accepted.** Once a run's messages are refused, a wait with none left ends at once and is recorded as closed, which readies a turn. The same hole existed past four fifths of EC2's limit, where messages are refused too, so the rule covers both. The invariant now says "a message that can still come", and the background scan counts a finishing run that breaks it. Run Owner: Nothing stranded. Evidence: "Every open run" and the scan's row.
- **R1-4: accepted.** No step out expires until 60 s after its run is back: a floor, not an addition. Run Owner: Takeover.
- **R1-5: accepted.** Estimates sizes the engine: 34 machines at the peak, 51 to survive a zone, from an assumed 1 ms of processor a change. A queue's home is held to 20,000 hand-outs a second, so a larger queue delays its own team and not the others on that machine, and its team splits it. Estimates, Failure Modes and Observability. Both costs are marked assumed, and Task 3 measures them.
- **R1-6: accepted.** The four rows now show their inputs and steps: the epoch, the one-turn rule and the planned starts are argued step by step and labelled inferred, and NFR5's row is labelled assumed, since its rate is. Working NFR5's out showed the claim was wrong, not only unkept: 4 s held for a team using 80% of its share, but one using 95% was late for 14 s, past NFR5's 10. A small team, with little work on any one machine, was late for as long as the flood lasted. Two rules in the allocator's drawing close this: a team within its share is repaid the next second what it fell short of, by those that went over, and such a team gets at least one change each 10 ms on every machine. The claim is now about 2 s for any use of the share. LLD2 is cited in the Overview.

### Round 2

- **R2-1: accepted.** The million put 1,000,000 changes into lanes in one second, against the 50,000 a second that Estimates sized. Now each owner lets a rush in over the minute NFR2 gives it. Sleeps that fit their team's share still end at once, so a quiet team's are on time whatever others do. Sleeps go last in their lane, so a team at its share keeps its steps and turns on time through its own rush. The load NFR1 and NFR2 name then asks for at most 265,000 changes a second, the rate itself. Since that leaves no margin for a second's noise, the first stage now needs 10 s of it; slow commits still start it at once. Fair Dispatch: Overload, Sleeps, the allocator's drawing. Evidence: "A million sleeps ending at the full hour" and "More than NFR1 and NFR2 name".
- **R2-2: accepted.** The old reason fell to an outbox. The rival now has one, and its real advantage, a hot queue spread over brokers. What rules it out: the outbox row is our `work` row, and the owner still commits each hand-out before a worker gets it (FR3), so the queue adds 105,000 copies a second and saves no commit. Alternatives Considered. Evidence: "A durable queue fed by an outbox row".
- **R2-3: accepted.** The gaps double to a minute, until a success. Programs.

### Round 3

- **R3-1: accepted.** The mark now follows a tally the allocator keeps for each team: last second's, plus what joined its lanes, less its share. Over 100 ms' worth of share, the team is over; the tally is then cut to what really waits. It holds only what the team asked for, so a flood or a repayment can't raise it. A busy team that is back within its share loses the mark at once if spare room has cleared its lanes, and otherwise once its share would have cleared its own excess. What waits beyond the tally is owed to it, marked or not, so a team at 95% or 99% of its share is late for 2 s in my rerun with 51 machines. Fair Dispatch: the allocator's drawing, the line under it. Evidence: "The tally says when", "The mark needs some memory".
- **R3-2: accepted.** An owner compares nothing. It reports the sleeps due next second by team, the allocator adds them up against the team's share, and every owner lets in the same part of its own at once: all of it for a team within its share, wherever its sleeps lie. The team's share is also split by where they come due. A rush now has its fitting part on time and only the rest spread over the minute; the 60 s sum behind EC4's clock holds for any such part. Fair Dispatch: the allocator's drawing, Sleeps. Evidence: "A team's sleeps that fit its share".
