# Scoping interview: Job Scheduler

Scoping record: design-doc/job-scheduler/scoping.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/30/26. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. Numbers in brackets are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/30/26
Answer: "Build an engine that carries a multi-step program ("workflow") to its end through crashes. A developer writes ordinary code that calls steps, waits, and sleeps for seconds or months. When any machine dies, the program resumes where it was, with every finished step's result intact." (12/30/26)

> This is Cadence/Temporal, not cron. The user named both products as the example, and a job is just a workflow with one step, so the larger thing contains the smaller; the reverse isn't true. I keep "start later" and "start on a repeating schedule" as ways to start a run, so it still answers "job scheduler".
>
> Left out: a DAG editor, batch-cluster scheduling (which machine has free CPU), and calendars with holidays.
>
> Basis: the user's words; Temporal's architecture overview [1]. Confidence: high.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/30/26
Answer: "It is for backend developers at one company, whose teams share one engine. They own the code and run it on their own workers, which poll for work. The engine never runs user code." (12/30/26)

> Also affected:
> - The on-call operator, who must find out why a run is stuck.
> - The services the steps call, which will sometimes be called twice.
> - Every other team on the engine when one team floods it.
>
> Basis: [1] for user-hosted workers; [5] for the flooding. One company rather than a public cloud is my choice. It drops billing and hostile tenants but keeps noisy ones. Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/30/26
Answer: "I would run these checks:" (12/30/26)

> 1. Kill any worker, engine machine or zone at any instant. Every accepted run still ends, no recorded result changes or disappears, and no step whose result was recorded runs again.
> 2. Freeze an engine machine for a minute, let another take its runs, then wake it. Its late writes are refused.
> 3. Make a million timers due in the same second. None fires early, and all fire within a minute (guess).
> 4. Have one team queue 10 million steps. Another team's steps still start on time.
> 5. Deploy workflow code that no longer matches a running workflow's past. The run stops and says so, and goes on after a fix. It never takes a wrong branch silently.
>
> I would refuse a doc that promises "steps run exactly once". A worker can charge a card and die before reporting it, and nothing the engine does can tell that from a crash before the charge. The honest promise: a step runs at least once and its result is recorded once, with a stable key the called service can use to drop repeats. A step marked "never retry" runs at most once.
>
> Basis: [1] says steps must be idempotent or non-retryable; the rest is my judgement. Confidence: high.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/30/26
Answer: "- No deadline." (12/30/26)

> - Must not: use Cadence, Temporal or a hosted workflow service as the answer.
> - Must not: assume one transaction across the whole store. Transactions inside one partition are fine.
> - May: use any replicated database or log as a building block. I impose no vendor.
> - Given: one region with three zones, and sign-in, which exists.
> - Surviving the loss of the region is out. It is a second design.
>
> Basis: my decision. Confidence: high; medium on one region, because a real buyer would ask for two.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/30/26
Answer: "Read Temporal's history-service page [2] first, then its workflow lifecycle page [3]. Together they give the write path. Then read Uber's post on multi-tenant task processing [5] if your network reaches it; mine doesn't. From memory, not read today: *Designing Data-Intensive Applications* on fencing tokens and event sourcing. In this repo, link `concepts/optimistic-concurrency-control.md` and `concepts/two-phase-commit.md` instead of explaining them again." (12/30/26)

> Before you read: the products have many nouns (domains, task lists, sticky queues, visibility). Don't import them. The problem needs five: run, step, history, timer, queue.
>
> Basis: pages listed below. Confidence: high.

The dump that came with it, in the persona's words:

> **Load.** Uber reports 12 billion executions and 270 billion actions a month [4, excerpt]. Over 2.592M seconds that is about 4,600 starts and 104,000 actions a second, or 22.5 actions per run. I'd design for less:
> - 100M runs a day (guess) = 1,160 a second on average, and 5,000 at peak (guess).
> - 10 steps a run (guess) = 50,000 steps a second at peak.
>
> **Writes, the number that shapes the design.** Temporal's one-step run takes 7 durable writes and 11 events [3]. Extended to N steps in a row, that is 4N+3 writes and 6N+5 events. For 10 steps: 43 writes and 65 events. At 5,000 starts a second that is 215,000 small transactions a second, so the store must be partitioned. The run is the natural key, since runs rarely touch each other.
>
> **Storage.** 65 events × 500 bytes (guess) = 32.5 KB a run, so 3.25 TB a day. Kept 7 days after a run ends and copied three times: about 68 TB. Hence retention is a requirement.
>
> **Open runs.** 50 million at once (guess), nearly all asleep, which implies an average life of about 12 hours. A sleeping run must cost a row, not a thread or a connection.
>
> **Serialization.** If a commit takes 5 ms (guess), one run can advance about 200 times a second, and so could a partition that took one lock for all its runs. At 215,000 writes that means at least 1,075 partitions, or finer locks, or batched commits. Temporal fixes its shard count at creation [2], so the first guess is permanent there. Ask whether ours is.
>
> **Why the obvious version fails.** The obvious version is a jobs table, a poller, and a queue:
> - It saves state, then enqueues the next step. A crash between the two strands the run forever. In the other order, a worker runs a step the database never heard of. This is the core bug. The next state, the history and the "to send" record must commit together, then be relayed.
> - It resumes a program by hand-written status columns, so every workflow becomes its own state machine.
> - A lease alone doesn't stop a paused owner from writing after its lease has expired. The store must check a generation number on each write.
> - The timer table isn't slow to query; an index handles that. It is hot at the "now" end, and everything piles up at the top of the hour.
>
> **How a program resumes.** Replay: rerun the code against its history, handing back recorded results until it reaches something new. The price is that workflow code must be deterministic (no clock, random or network calls except through the engine), and changing code under a running workflow is dangerous. The alternative is saving explicit state after each step, as a declared state machine. It is simpler and safer, but developers can't write a loop. I choose replay, because plain code is why people want this. The RFC should argue that choice.
>
> **Fatal:** a lost run; a run stuck with nothing left to wake it; two owners forking one history; a recorded result changed; a wrong branch taken after a deploy; one team stopping everyone.
>
> **Annoying:** a step run twice (promised, and keyed); a timer a second late; a stale list of runs; a slow history page; a few seconds' pause on failover.
>
> **The two deep dives I expect:**
> 1. One atomic advance of a run: history, state and outgoing work together, fenced against an old owner.
> 2. Timers and queues at 50 million sleepers: the top-of-hour herd, and fairness between teams. Limiting requests isn't enough, because work already accepted creates more work in the background [5, excerpt].
>
> **Functional rows I'd start with:**
> - Start a run under an ID chosen by the caller, once per ID, now, later or on a schedule.
> - Code calls steps, one after another or in parallel, sleeps up to a year (guess), and survives crashes.
> - Each step has a time limit and a retry policy, and long steps report that they are alive.
> - Send a message to a running workflow, or cancel it.
> - See a run's state and full history, by ID.
>
> **Targets I'd start with (all guesses):**
> - 99% of steps reach a waiting worker within 200 ms of being ready.
> - Timers are never early, and 99% are at most 1 second late outside the herd.
> - Losing a zone loses nothing that was acknowledged, and work resumes within 1 minute.
> - A team over its share slows only itself.
>
> **Limits.** Temporal errors at 51,200 events or 50 MiB of history, and at 2 MiB for one payload [6]. We need a cap too, since replay cost grows with history. I'd say 5,000 steps a run, about 30,000 events and 15 MB, and 256 KB per input or result (guesses). A forever-loop ends its run and starts a fresh one with carried state, in one atomic move.
>
> **Edge cases I smell:**
> - A step times out and is retried, then the first worker reports success. One result counts; the other is refused.
> - A start request is retried after a lost reply: same run, not a second one.
> - A message arrives while the workflow is deciding to finish. It must be seen or refused, never swallowed.
> - New code doesn't match the history.
> - No worker is running for a queue for a day: work waits, and nothing is lost.
> - A run whose code crashes its worker every time must not take the fleet down in turn.
> - The schedule fires while its last run is still going: skip by default.
> - The engine was down over a scheduled time: run once late, not once per missed slot.
> - Cancel races with completion: whichever is recorded first wins.
>
> **Left out, and why:** searching runs by arbitrary fields (a separate index, eventually consistent, no new idea); child workflows (a step that starts a run covers it); undo logic (it's user code); queries into live workflow memory; step priorities; a web console; worker autoscaling; encryption of payloads; the language libraries' insides, beyond the replay rule; region failover.
>
> **What I'd doubt.** Peak load and the 50 million open runs are invented. If runs average 2 steps, writes fall to 55,000 a second (11 × 5,000) and partitioning is less dramatic. The atomic advance is needed at any size, so lead with it and not with scale.
