# RFC: Job Scheduler

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Backend teams build programs from a jobs table, poller and queue.

## Problem Statement

A crash between saving state and queueing the next step strands a run. The forcing question is how to record progress together with the work it causes while 50 million runs sleep.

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
| EC5 | A scheduled time that comes while the schedule's last run is still going or stuck is skipped and recorded, and of the times missed while the engine was down, the team was paused or starts waited under NFR4 or EC4 only the latest starts, once, unless that run is still going or stuck, as an exception to FR1 and NFR2. |

### Out of Scope

- Placement by CPU, scaling workers: teams' job (LLD1).
- Child runs: steps start runs.
- Holidays, time zones: schedules use UTC.
- Graph editor, undo logic, library insides beyond replay, arbitrary search, web console, querying program memory, rewinding, step priorities, payload encryption, region loss.

## Estimates

On NFR1's assumed load:

- **Changes.** (1 start + 4 × 10 steps + 2 to end) × 5,000/s = 215,000/s; a million sleeps × 3 ÷ 60 s add 50,000: 265,000/s.
- **Partitions.** 1,024, fixed, take 260 changes/s each, 1,040 at four times: 10 per 10 ms commit (assumed).
- **Store.** 108 rows a run × 5,000/s + 150,000 for sleeps = 690,000 rows/s: 52 nodes at a benchmark's 13,300, 78 to survive a zone.
- **Machines.** 265,000/s × 1 ms (assumed) = 265 cores: 34 half-busy 16-core machines, 51 to survive a zone.

## Proposed Solution

### Overview

This RFC defines our engine (LLD2): one store transaction, through one machine at a time, records each change and the work it causes. If the store recovers in 20 s, losing a machine or zone costs up to a minute, some sleeps two, starts three, sometimes more. Steps may repeat; a queue past 20,000 hand-outs/s runs late (NFR5).

Owners commit every change:

```mermaid
flowchart TB
  callers(["Callers"]):::external
  workers(["Teams' workers"]):::external

  subgraph region [Region, three zones]
    api("API servers")
    homes("Queue homes<br/>hold waiting polls")
    owners("Partition owners ×51<br/>one owns each run")
    allocator("Allocator<br/>one of the owners")
    db[("CockroachDB<br/>a copy in every zone")]:::store
  end

  callers -->|starts, messages| api
  workers <-->|polls, results| api
  api -->|polls| homes
  api <==>|starts, work, results| owners
  homes <-->|offers, claims| owners
  owners <-.->|demand, rates| allocator
  owners ==>|commits| db
  api -->|reads| db

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** engine. **Green:** store. **Thick:** changes. **Dashed:** shares.

Deep dives: Run Owner (one history through pauses), Fair Dispatch (speed through floods).

### API

Sign-in limits callers to their team (LLD4).

- `PUT /runs/{id}`: program, queue, input, `start_at` (FR1). Repeats return the run; `409` if program or input differs.
- `PUT /runs/{id}/messages/{name}`: `409` once finishing, ended or at four fifths (EC2). `POST /runs/{id}/cancel`, `/end` (FR4). Repeats change nothing.
- `GET /runs/{id}`, `/history?part&after` (FR5): from the store (NFR3), 100 changes a page. `/stuck?after`, `/unserved?after`: from memory.
- `PUT`, `GET`, `DELETE /schedules/{id}`: cron, a start's fields, `paused`.
- `PUT /teams/{team}/share` (operators): `409` past 99% in all.
- Workers: `POST /queues/{queue}/poll` waits for work; `POST /turns/{token}`, `/steps/{token}` answer. Repeats get the first reply, superseded tries `409`.
- A turn's answer: the last change seen; steps (queue, input, time limit, retry policy or never), sleeps, waits (limit optional), named changes; finish, fail or restart with its input; or a mismatch (EC1).

Errors: `400`, `404`, `413` over 256 KB (a step fails, unretried), `429` at share zero, `503`.

### Data model and storage

Access patterns: advance, read or expire a run; load a partition. Tables, keys first:

```text
partitions  p; epoch, owner
runs        p/team/run/part; start_hash, program, queue, status, stuck,
            size, expires_at (indexed)
history     p/team/run/part/n; one change's events, payloads
work        p/team/run/part/item; kind: TURN, STEP,
            SLEEP (or wait limit), START, FIRE;
            state: WAITING, READY, OUT; queue, due, attempt, last_error
```

`p` hashes team and ID, so no transaction leaves a partition (LLD4). In a `TURN`, a worker's library reruns the program, reusing recorded results (FR2, LLD1).

CockroachDB, a SQL database, keeps a copy per zone, commits by majority (NFR4) and spreads onto added nodes (NFR1).

### Run Owner

A partition's owner makes every change:

```text
commit, for many runs:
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

**One turn at a time.** A run has at most one `TURN` row (FR2). A result, ended sleep, message or cancel readies one. While it's out, others are only recorded; the commit that ends it readies one for all.

**Finishing.** A finish that missed something refuses messages and readies another turn; otherwise the run ends (FR4). A restart carries over messages and a cancel; failure or `/end` marks them in history (EC2).

**Nothing stranded.** Every open run has a `work` row or awaits a message that can still come; an answer breaking this gets `400`. Once messages are refused, a wait with none left closes.

**Pros:** no second queue. **Cons:** one slow commit delays its partition; a result may wait a turn's 10 s.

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
    alt no result by the limit, hand-out lost included (FR3)
        O->>S: this try is superseded: STEP is READY after the policy's delay,<br/>same key, or, marked never to retry, result is "outcome unknown"
        Note over W,O: a dead worker shows only here,<br/>so split long work into short steps
    else
        W->>O: result, token
        O->>S: epoch is mine? add result, drop STEP, add TURN if the run has none
        S-->>O: committed
        O-->>W: recorded
    end
    alt TURN was added
        O->>H: offer: the program's turn
    else the run has one
        Note over O: if READY, it will carry the result<br/>if OUT, its answer's commit readies the next
    end
```

Owners keep a lane per team:

```mermaid
flowchart TD
    R["Every owner, each second:<br/>changes joined, recorded<br/>and waiting, by team;<br/>starts asked for;<br/>starts and sleeps due next"]
    A["Allocator,<br/>partition 0's owner"]
    C["Changes:<br/>shares, split by machine,<br/>and repayment"]
    P["Starts: what fits.<br/>Planned: what callers leave<br/>of 5,000/s, at least 2,000,<br/>least charge for share first.<br/>In a rush, callers past<br/>3,000/s may get 503"]
    S["Sleeps:<br/>the part to let in now"]
    L["Each commit, from lanes:<br/>1. every team, to its share,<br/>and one each 10 ms if<br/>it is within its share<br/>2. the rest, by share<br/>3. with room left,<br/>sleeps not let in yet"]
    Z["Share 0: hand-outs and<br/>planned starts stay;<br/>all else shares<br/>a reserved 1%"]
    R --> A
    A -->|"tally: what would wait<br/>had a team just its share;<br/>past 100 ms' worth,<br/>it is over"| C
    A -->|"charges, lane<br/>waits left out,<br/>over 10 s"| P
    A --> S
    C -->|"last ones stand until<br/>a new allocator has<br/>the tallies"| L
    P --> L
    S --> L
    Z --> L
```

**Floods** delay a team within its share about 2 s (NFR5): what they took is repaid from what others recorded over their shares.

**A start's charge** is the changes its team's runs make, on average, in their first minute. A team's starts, planned included, fit while their charges stay within its share, less what its older runs record and their sleeps going in.

**Overload (EC4).** While commits are slow, work within shares waits 200 ms in its lane for 10 s, or demand in lanes passes the rate for 90 s, starts that don't fit are refused or wait. If work within shares still waits 10 s in, nothing starts.

**After an outage.** Until none is refused, or 3 minutes after the loss, starts go in as lanes can carry their charges, split as lanes are (NFR4).

**Sleeps.** Owners time 50 million in memory, 100 ms late for clock skew (LLD4). What fits a team's share goes in at once, the rest over a minute (NFR2).

**Pros:** queues can't disagree with histories. **Cons:** teams over their share may accumulate late work for 90 s, then lose scheduled runs (EC5).

### Programs

A history mismatch stops the run (LLD3), retried per EC1; `changed(name)` records the path taken.

Turns have 10 s, and a warning past four fifths (EC2). After three unanswered, the queue's home tries stuck runs singly (EC3).

### Schedules

A scheduled run's ID is `schedule@time`; `p` hashes only what precedes `@`, barred from callers' IDs. One commit checks the last run and starts or records a skip. Of missed times, only the latest starts (EC5); a caller's pause never catches up.

## Alternatives Considered

### Run Owner

**Chosen:** One owner per partition, its commits checking an epoch.

- **No owner, a version check per run.** Pro: no takeovers. Con: all machines collide on 105,000 hand-outs/s (NFR2).

### Fair Dispatch

**Chosen:** Ready work stays with its run; lanes by share.

- **A durable queue, like Kafka, fed by an outbox row.** Pro: spreads a hot queue past 20,000/s. Con: that row is the `work` row, and each hand-out is recorded first (FR3), so 105,000 copies/s save no commit.

### Store

**Chosen:** CockroachDB, one key prefix per partition.

- **Our own replicated log per partition.** Pro: one append a change, not 2.5 rows. Con: replication, snapshots and moves to build.

## Failure Modes and Observability

Four failure modes matter:

- **A machine dies or pauses.** Its partitions await takeover.
- **The store slows or loses a zone.** EC4 begins, or calls get `503` until majorities re-form. The usual zone loss stops every partition for up to 20 s. Two known misses (NFR4, NFR5): with a million sleeps ending too, 88,000 starts may outlast 3 minutes, making work up to 1.4 s late; beside an endless flood, a team at 95% of its share is late for up to 6 minutes, its starts refused for up to 20, longer nearer its full share or, in waves with no end seen in two hours, work up to 12 s late, if its runs all sleep equally long; one at 80% runs up to 2.3 s late. Way out: move part of the flooding team's share to the late team (one modelled run: over in 17 minutes).
- **A bad deploy.** Runs get stuck, not failed.
- **One queue outgrows its home.** Only its team is late (NFR5). New starts name a new queue; started runs finish on the old.

Metrics that track:

- Lateness by share of hand-outs, sleeps, planned starts; takeover, commit time; refused starts; stuck runs.
- Hand-outs/s by queue: alert its team at 16,000.
- Stranded runs: alert at one.

## Open Questions

1. **Does the store recover in 20 s, commit in 10 ms at peak, and reach 312 nodes?** Current design: assumed. If not, NFR4 fails, partitions double, or two clusters share them.
2. **Will teams keep old code paths for a year?** Current design: assumed. If not, runs pin a build.
3. **Is the load real?** Current design: assumed. If lower, fewer machines.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Run Owner | Commits, takeover (FR1 to FR4, NFR3, EC2). | none |
| 2 | Store drill | Zone loss at peak, its way out, rates by machine (NFR1, NFR4, NFR5). | Task 1, Task 3 |
| 3 | Fair Dispatch | Lanes, overload, sleeps (NFR2, NFR5, EC4). | Task 1 |
| 4 | Library | Replay (FR2, EC1, EC3). | Task 3 |
| 5 | Schedules, reads | Firing, lists, expiry (FR1, FR5, EC5). | Task 3, **sign-in service** (external, teams) |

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

- PostgreSQL, many primaries: familiar, but needs partition moves built (NFR1).
- Fixed team limits: no allocator, but idle capacity wasted (NFR5).
- Several homes per queue: no limit, but forwarded polls.
- No start refused past a minute, but 19% more machines (NFR4).
- Unpaced outage retries: simpler, but planned starts stay late (NFR4).
- Charging starts their whole run: covers later work, but refuses sleepers' teams (EC4).
- EC4 after 10 s: less late work, but a million sleeps start it.
- Turn per result: no waits, conflicting answers (FR2).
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

