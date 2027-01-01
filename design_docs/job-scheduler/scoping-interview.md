# Scoping interview: Job Scheduler

Scoping record: design_docs/job-scheduler/scoping-record.md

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

## Round 1 of 3: Problem and core behavior

> The restatement is right. "Waking it on time" is a promise about never early and a bounded lateness, not the exact second.

### 1.1
Question: The boundary: what is out, and is there anything to add or bring back?
Default: out are a graph editor; placing work on machines by free CPU; calendars with holidays; searching runs by arbitrary fields; child runs; undo logic; questions to a running program's memory; step priorities; a web console; scaling workers; encrypting payloads; the language libraries' insides beyond the replay rule; losing the region.
Asked: 12/30/26
Answer: "Accepted. Child runs stay out because a step can start a run, using its stable key as the ID. Add to the out list: rewinding a run to an earlier point, changing a run's input after it starts, and time zones (schedules are in UTC)." (12/30/26)

### 1.2
Question: What does a start take and return, and for how long does a repeated start find the first run?
Default: an ID the caller picks, the program's name and its input, now, later or on a schedule; a repeat gets the same run.
Asked: 12/30/26
Answer: "Accepted. IDs are unique per team. A repeated start gets the same run while it is open and for 7 days after it ends (guess), even if it failed. After that the ID is free. To run it again sooner, pick a new ID. The same ID with a different program or input is refused, because it is a caller's bug. A scheduled run's ID is the schedule's ID plus the scheduled time." (12/30/26)

### 1.3
Question: What may a program do, and what is it forbidden?
Default: call steps in a row or in parallel, sleep up to a year, wait for a message; it may not read a clock, a random number or the network except through the engine.
Asked: 12/30/26
Answer: "Accepted, plus loops and branches, and any wait may have a time limit. The engine can't police the clock rule. It can only check that a resumed program asks for the same things in the same order, so word it as the developer's duty." (12/30/26)

### 1.4
Question: What is promised about how often a step runs, and what does the called service get to tell a repeat?
Default: at least once, its result recorded once, with a stable key; a step marked never to retry runs at most once.
Asked: 12/30/26
Answer: "Accepted. Every retry of a step carries the same key. A result from an attempt the engine has given up on is refused. When a worker vanishes during a never-retry step, the program is told "outcome unknown", not "failed", because the charge may have happened." (12/30/26)

### 1.5
Question: Which time limits and retry rules does a step have, and what happens when it runs out of tries?
Default: a time limit, a retry policy, a sign of life from long steps; the program gets the failure and decides.
Asked: 12/30/26
Answer: "Accepted. The time limit per attempt is mandatory. An overall limit, which includes time spent waiting for a worker, is optional. A step can also say "don't retry this error"." (12/30/26)

### 1.6
Question: Messages and cancelling: what is promised about order, repeats, and a message to a run that is ending?
Default: kept once, in the order received, seen or refused, never swallowed.
Asked: 12/30/26
Answer: "Default accepted. Each message carries a sender's ID, so a resend counts once. Cancelling is a request: the program sees it and may run clean-up steps. The engine can't stop a running step. It tells the step at its next sign of life, and a step that sends none runs on. There is also a forced end for broken programs: immediate, no clean-up, later results refused." (12/30/26)

### 1.7
Question: A schedule: what happens when the last run is still going, or the engine was down at the time?
Default: skipped; and run once late, not once for each missed time.
Asked: 12/30/26
Answer: "Accepted. The late run is for the latest missed time only, and is skipped if the previous run is still going. Skipped times are recorded. A schedule can be paused and deleted." (12/30/26)

### 1.8
Question: New code doesn't match a running program's past.
Default: the run stops, says so, and goes on after a fix.
Asked: 12/30/26
Answer: "Accepted. The stopped run tries again by itself, less and less often, so deploying the fix is enough. To change code on purpose, the developer keeps both paths behind a named change. The first path a run takes is recorded, and it stays on that path. This costs old branches in the code until old runs end, up to a year for the longest sleepers. I prefer it to pinning runs to old workers, which would mean running old fleets for that year." (12/30/26)

### 1.9
Question: What can someone read about a run, for how long after it ends, and can they list runs?
Default: its state and full history by ID, for 7 days.
Asked: 12/30/26
Answer: "Accepted, plus one list: a team's stuck runs with the reason (code doesn't match, or it keeps crashing its worker), and its queues with work waiting and no worker. Without it, 1.8 and 1.14 fail silently. No other list." (12/30/26)

### 1.10
Question: What does an operator do that the design would change for?
Default: set each team's share, and nothing else.
Asked: 12/30/26
Answer: "Accepted. A share can be set to zero, which pauses the team's work without losing any." (12/30/26)

### 1.11
Question: Which functions stay, at most five, and what check proves each?
Asked: 12/30/26
Answer: "" (12/30/26)

> - **Start:** send one start 100 times at once and get one run. Repeat after it ends and get the same run. A schedule whose last run overlaps skips, and records the skip.
> - **Run a program:** use one with a loop, parallel steps, a sleep and a message. Kill its worker after each recorded event. It ends with the same result as an undisturbed run, and no step with a recorded result runs again.
> - **Steps:** freeze a worker past its limit, let a second attempt finish, then wake the first. One result stands, and both calls carried the same key. A never-retry step calls its service at most once.
> - **Messages and cancelling:** send messages at the moment a run finishes. Each is either in the history or refused. After a forced end, nothing more is recorded.
> - **See and control:** deploy code that doesn't match. The run appears in the list with its reason, and leaves it after the fix. Set a share to zero and back, and nothing is lost.

### 1.12
Question: How is a program written?
Options: (a) plain code, replayed against its history, must be deterministic; (b) a declared graph of states, simpler and safer, no loops.
Asked: 12/30/26
Answer: "(a), and I impose it: ordinary code with loops and branches, and the determinism rule as its price. Put the code in a functional row and the rule in the preferences. This narrows what I said in the frame: the RFC no longer chooses whether developers write plain code, but it should still argue replay against saving the program's state. Cost: a class of bugs a declared graph can't have." (12/30/26)

### 1.13
Question: A program that never ends, or a history that grows past the limit.
Options: (a) it must restart itself with carried state, and is stopped at the limit; (b) the engine trims the history by itself.
Asked: 12/30/26
Answer: "(a). The engine can't know which history a program still needs. The restart is atomic, keeps the ID, and carries unread messages over. Cost: developers must write the restart. One who forgets is warned well before the limit, then the run ends as failed." (12/30/26)

### 1.14
Question: No worker has asked for a team's work for a day.
Options: (a) the work waits, for as long as its own time limits allow; (b) it fails after a while.
Asked: 12/30/26
Answer: "(a). An absent worker is usually a bad deploy, and failing a day's runs turns it into data repair. Cost: a mistyped queue name waits forever unless someone reads the list in 1.9." (12/30/26)

## Round 2 of 3: Scale, failure and correctness

> I read the draft. Two losses:
> - FR3 should say that a never-retry step whose worker vanished comes back as "outcome unknown", not failed.
> - 1.8's rule needs an edge case: a run stays on the code path it first took.
>
> Five NFR rows: scale and limits (2.1, 2.7); speed (2.2, 2.3); failure (2.4, 2.10); one history (2.5); fairness (2.6, 2.8, 2.11). All numbers are guesses.

### 2.1
Question: Which scale numbers are requirements, which does the design derive, and is there growth to hold?
Default: 5,000 starts a second at peak, 10 steps a run, 50 million runs open.
Asked: 12/30/26
Answer: "Requirements: 5,000 starts a second at peak, 100 million a day, 10 steps a run on average, 50 million open, and growth to four times that by adding machines, without stopping. The design derives writes, partitions and storage. A fixed partition count is allowed if it's sized for the growth." (12/30/26)

> I correct my 68 TB, which left out payloads. With 22 payloads of 1 KB, a run is 54.5 KB: 5.45 TB a day × 7 days × 3 copies = about 114 TB.

### 2.2
Question: How soon does a ready step reach a waiting worker?
Default: 99% within 200 ms.
Asked: 12/30/26
Answer: "Accepted, for steps and for a program's next turn, measured from being recorded as ready. It holds up to 50,000 ready steps a second. Beyond that, work waits by share." (12/30/26)

### 2.3
Question: How late may a timer be, alone and when a million are due at once?
Default: never early; 99% at most 1 second late, and a million due together all within a minute.
Asked: 12/30/26
Answer: "Accepted. The engine's clock decides, never a worker's. A sleep of N seconds lasts at least N real seconds, whichever machine wakes it. Assume engine clocks agree within 100 ms and make the design absorb that. Of the million, at most 100,000 are scheduled starts: a million starts in a minute is 16,667 a second, over three times 2.1's peak." (12/30/26)

### 2.4
Question: Losing a machine or a zone: how long does a run stand still, and what may be lost?
Default: nothing acknowledged is lost, and work goes on within 1 minute.
Asked: 12/30/26
Answer: "Accepted, at peak load, as an exception to 2.2 and 2.3. Running steps carry on, and workers resend results until answered. A time limit that runs out while the engine is away gets one more minute. Otherwise every long step looks dead at once and is retried together. Cost: a worker that really died is noticed a minute later." (12/30/26)

### 2.5
Question: An engine machine is only paused or cut off, and wakes: what must be impossible?
Default: two owners writing one run's history.
Asked: 12/30/26
Answer: "Accepted. Test: freeze the owner after its checks but before its write, let another take over and advance the run, then wake it. The write must be refused and the history must be one unbroken sequence. The old owner may confirm nothing and may hand out no work: a hand-over is recorded first, or a never-retry step could run twice. It may not answer reads by ID from memory either, because those must show every acknowledged change." (12/30/26)

### 2.6
Question: One team queues 10 million steps: what is promised to the others?
Default: 2.2 and 2.3 still hold for a team within its share.
Asked: 12/30/26
Answer: "Accepted. With a 10% share, that team gets 5,000 steps a second, so its 10 million take about 33 minutes. That is its own problem." (12/30/26)

### 2.7
Question: What limits do a run, a payload, a queue and a team have?
Default: 5,000 steps a run, 256 KB a payload.
Asked: 12/30/26
Answer: "I change this one: 5,000 steps at 256 KB each way is 2.56 GB, which nobody can replay. The limit is 5,000 steps, sleeps and messages together, or 50 MB of history, whichever comes first." (12/30/26)

> - **Oversized payload:** the start or message is refused. A step with one fails and isn't retried.
> - **At four fifths of the limit:** the program is warned, and new messages are refused, so a sender can't kill a run.
> - **At the limit:** the run ends as failed.
> - **Unread messages:** at most 1,000, then refused.
>
> Put the first sentence in the row and the behaviour in an edge case.

### 2.8
Question: How is a team's share counted, and may a team use what others leave idle?
Default: yes, until they want it back.
Asked: 12/30/26
Answer: "Accepted. Count recorded changes, because writes are what runs out and steps alone miss timers and messages. The operator sets a percentage, and lent capacity returns within 10 seconds. At zero, starts are refused and nothing is handed out, but results and messages are still recorded." (12/30/26)

### 2.9
Question: A run crashes its worker every time: what keeps it from taking the team's workers down in turn?
Asked: 12/30/26
Answer: "Both. The library catches ordinary errors, but only the engine survives a worker's death. After three failed turns in a row, the run is stuck. A queue's stuck runs are then tried one at a time, with growing gaps up to 10 minutes. Once one succeeds, the rest are released. Without "one at a time", 1,000 bad runs retried every 10 minutes still crash 1.7 workers a second." (12/30/26)

### 2.10
Question: What may be lost for good, and what may be out of date for a moment?
Asked: 12/30/26
Answer: "Nothing acknowledged is lost, except by the 7-day expiry. Reads by ID are current. FR5's list may be a minute old." (12/30/26)

### 2.11
Question: The store can't keep up.
Options: (a) refuse new starts and let open runs go on; (b) slow everything alike.
Asked: 12/30/26
Answer: "(a), starting with teams over their share. Scheduled starts wait instead of being refused. Cost: callers must retry, which the caller-chosen ID makes safe." (12/30/26)

### 2.12
Question: A schedule and a million timers fall on the same full hour.
Options: (a) all wait their turn within a stated lateness; (b) starts on a schedule are spread over some minutes.
Asked: 12/30/26
Answer: "(a). Spreading silently changes the time a developer asked for. Cost: at the full hour, a 5-second sleep may last a minute longer." (12/30/26)

> **Least sure: 1.8**, keeping old and new code paths side by side. Teams may not keep that discipline for sleepers of up to a year. If I'm wrong, runs must be pinned to a code version. Queues would then be split by version, the engine would route by it, and teams would keep old workers running. A cheap hedge: record the code version with every turn from the first day, so pinning can be added without touching old histories. The load is also invented, but at a tenth of it only the partition count shrinks.

## Round 3 of 3: Trade-offs and walk-back

> I read the whole doc. I'm correcting it, not confirming it yet; I sign when I have read the file with these changes in.
>
> **A mistake of mine:** NFR2's "up to 50,000 a second" counts steps only. A 10-step run also takes 11 program turns, so NFR1's peak makes 5,000 × 21 = 105,000 steps and turns a second. As written, NFR2 covers less than half the promised load. Drop the number; NFR1's "all rows hold" covers it.

### 3.1
Question: A program that never ends restarts itself with carried state under the same ID: which row says so?
Asked: 12/30/26
Answer: "EC2. FR2 is long enough. Cost: the restart shows up only beside the limit that makes it necessary." (12/30/26)

### 3.2
Question: One more minute for time limits that ran out: is it an exception to FR3, and does it hold for a program's own waits too?
Asked: 12/30/26
Answer: "An exception to FR3, for steps only. Sleeps and a program's own waits keep their times. Cost: a wait may run out although a sender was trying during the outage." (12/30/26)

### 3.3
Question: A share of zero refuses starts and hands out nothing: is that an exception to FR1 and FR2, and what about the team's timers?
Asked: 12/30/26
Answer: "An exception to both. Sleeps still end and are recorded, and their turns wait. Time limits keep running, so a step whose overall limit includes waiting may fail. Missed scheduled starts follow EC5: only the latest runs. Cost: a pause isn't invisible to programs." (12/30/26)

### 3.4
Question: Reads show every acknowledged change: also for a run whose machine or zone was just lost?
Asked: 12/30/26
Answer: "Refused until the run has a new owner. A stale answer would break NFR3 just when people act on what they read. Cost: up to a minute blind on those runs. No new wording needed." (12/30/26)

### 3.5
Question: A never-retry step and a hand-over to a worker that never got it: did it run?
Asked: 12/30/26
Answer: "Yes. The engine can't tell "never arrived" from "ran and died". Cost: some false alarms, which the program settles by asking the called service." (12/30/26)

### 3.6
Question: A million sleeps end in the same second, all of one team over its share: NFR2's minute, or NFR5's share?
Asked: 12/30/26
Answer: "The share wins. A million sleeps in a minute, at three writes each, is 50,000 writes a second, about 23% of the 215,000 peak. Cost: a small team's full-hour sleeps end later than a minute." (12/30/26)

### 3.7
Question: Which five edge cases earn a row?
Asked: 12/30/26
Answer: "No swap: FR5 and FR4 cover those three. But FR4 has a hole. An accepted message could go unseen when the run is ended at once, so the row must say so." (12/30/26)

### 3.8
Question: Every row: keep, reword or cut.
Asked: 12/30/26
Answer: "" (12/30/26)

> | ID | Verdict | Wording |
> | --- | --- | --- |
> | Problem | keep | |
> | FR1 | keep | |
> | FR2 | reword | A program in ordinary code can call steps in a row or in parallel, sleep for up to a year and wait for messages, and after any crash goes on from what was recorded, never repeating a step whose result was (assumed). |
> | FR3 | reword | A step has a time limit and a retry policy, runs at least once with the same key on every try, or at most once if marked never to retry, and has one result recorded, which is "outcome unknown" if a never-retry step was handed out and not heard from. |
> | FR4 | reword | A caller can send a run messages, each refused or kept once and seen in order before the program finishes, ask it to cancel, which lets it clean up, or end it at once, unseen messages included. |
> | FR5 | reword | A team can read a run's state and history until 7 days after it ended and list its stuck runs and unserved queues with the reason, and an operator can set each team's share, where zero pauses its starts and work, as an exception to FR1 and FR2 (assumed). |
> | NFR1 | reword | All rows hold at a peak of 5,000 starts a second, scheduled ones included, and 100 million a day, with 10 steps a run on average, 50 million runs open and payloads up to 256 KB, and the engine grows to four times that by adding machines without stopping (assumed). |
> | NFR2 | reword | 99% of steps and program turns reach a waiting worker within 200 ms of being recorded as ready; by the engine's clock no sleep ends early, and 99% end at most 1 second late, or all within a minute when a million end in the same second (assumed). |
> | NFR3 | reword | One machine at a time extends a run's history: one that was replaced while paused or cut off records nothing, confirms nothing and hands out no work, and a read by ID shows every acknowledged change. |
> | NFR4 | reword | Losing any machine or zone loses nothing acknowledged, and at peak all work goes on within 1 minute, as an exception to NFR2, with one more minute for any step's time limit that ran out meanwhile, as an exception to FR3 (assumed). |
> | NFR5 | reword | Only a team within its share, a percentage of the changes recorded, is promised NFR2, whatever the others do; what it leaves idle others may use until it wants it back, within 10 seconds (assumed). |
> | EC1 | keep | |
> | EC2 | reword | A run nears 5,000 steps, sleeps and messages or 50 MB of history: at four fifths it is warned and new messages are refused, and at the limit it fails, unless it has restarted itself under the same ID with a fresh history and its unseen messages (assumed). |
> | EC3, EC4, EC5 | keep | |
> | LLD1, LLD2, LLD3 | keep | |
> | LLD4 | reword | One region with three zones, engine clocks within 100 ms of each other, no transaction across the whole store, and an existing sign-in service that says which team a caller is in (assumed). |

### 3.9
Question: The deciding trade-offs, stated back.
Asked: 12/30/26
Answer: "" (12/30/26)

> - Workflows over cron: more to build, but a job is a one-step workflow.
> - Plain code over a declared graph: loops, paid for with determinism and version bugs.
> - Steps at least once, results recorded once: honest, but called services must drop repeats.
> - Waiting over failing: no data repair, but someone must read the stuck list.
> - Refusing starts over slowing all: accepted work finishes, and callers retry.

### 3.10
Question: Is there anything else, that nobody asked?
Asked: 12/30/26
Answer: "Two things:" (12/30/26)

> - The evidence table in `scoping-record.md` still says 68 TB; it should say 114 TB, payloads included.
> - A caller may reach only its own team's runs. LLD4 makes that possible, and the design must enforce it.

## Conflict sweep

### C7 to C12
Question: Six points a fresh reader found, each with a recommendation, and six wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All six decided, C10 b against the earlier 2.9; signed with these nine rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C7** Accept: the 10 seconds are an exception.
>
> **C8** Name NFR5. "Never refuse a team within its share" would mean keeping enough spare store for every share even while the store itself is failing. Teams within their share are refused last.
>
> **C9** Yes. A run that fails leaves its unseen messages marked in its history.
>
> **C10** (b); I change my mind. Releasing all could mean 999 × 3 = 2,997 more crashes. Cost: 10,000 repaired runs at 200 ms each (guess) take 33 minutes. I also cut the longest gap from 10 minutes to 1. At 10, one repaired run behind 999 broken ones could wait a week.
>
> **C11** From recovery, and also for limits due just after it, since a limit due 1 second after recovery has the same problem.
>
> **C12** "Seen" means handed over, read or not. Once the program asks to finish, new messages are refused, the ones already accepted are handed to it, and then it ends. A steady stream can't hold it open. Cost: a message sent while it is finishing is refused, even if the program still has work to do.
>
> **Wordings**
> - **NFR2's million:** partly. One team's million never delays another team. A full-hour million spread over many teams may make any of those sleeps a minute late.
> - **EC2:** confirmed. Retries leave only a count and the last error.
> - **EC3:** confirmed.
> - **EC5:** confirmed, and it's recorded as skipped. Times missed while a team is paused follow the same rule.
> - **FR4:** confirmed. The name is remembered for 7 days, or an endless run would keep names forever.
> - **FR1:** confirmed for the ID. But each part's history goes 7 days after that part ended, or an endless run would never expire anything.
>
> | ID | Final wording |
> | --- | --- |
> | FR1 | A caller can start a program under an ID it picks, now, later or on a schedule, and a repeated start gets the same run, through any restarts of itself, until 7 days after it ended (assumed). |
> | FR4 | A caller can send a run messages, each refused or kept once by the name its sender gives it, remembered for 7 days, and handed to the program in order before it finishes, ask it to cancel, which lets it clean up, or end it at once; once the program asks to finish new messages are refused, and a run that fails or is ended at once leaves its unseen ones marked in its history (assumed). |
> | FR5 | A team can read a run's state and history until 7 days after it ended, or after each part ended if it restarted itself, and list its stuck runs and unserved queues with the reason, and an operator can set each team's share, where zero pauses its starts and work, as an exception to FR1 and FR2 (assumed). |
> | NFR2 | **Speed.** 99% of steps and program turns reach a waiting worker within 200 ms of being recorded as ready; by the engine's clock no sleep ends early, and 99% end at most 1 second late, or all within a minute when a million end in the same second, though one team's million never delays another team's sleeps (assumed). |
> | NFR4 | **Surviving a failure.** Losing any machine or zone loses nothing acknowledged, and at peak all work goes on within 1 minute, as an exception to NFR2, and no step's time limit runs out until a minute after its run is back, as an exception to FR3 (assumed). |
> | NFR5 | **Fairness.** Only a team within its share, a percentage of the changes recorded, is promised NFR2, whatever the others do, and others may use what it leaves idle, except that NFR2 may fail it for up to 10 seconds while it takes that back (assumed). |
> | EC3 | A run crashes its worker three times in a row: it is listed as stuck, and a queue's runs stuck this way are tried one at a time, longest untried first, with gaps that grow to a minute after crashes and vanish after a success, as an exception to NFR2 (assumed). |
> | EC4 | The store can't keep up: new starts are refused, those of teams over their share first and the rest only after them, scheduled starts wait, and open runs go on, as an exception to FR1, NFR2 and NFR5. |
> | EC5 | A scheduled time that comes while the schedule's last run is still going is skipped and recorded, and of the times missed while the engine was down or the team was paused only the latest starts, once, unless that run is still going. |
>
> **Signature.** I read the doc again. With these nine rows pasted unchanged, I sign it as the staff engineer, on the user's delegation; the user hasn't read it. What I still doubt: the load is invented, and teams may not keep old code paths for a year.

### C13 to C18
Question: A contradiction and five gaps the first final check found, each with a recommendation, and four wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All six decided; planned starts added to NFR2; a repeated start with other input is refused; signed with these ten rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C13** Accept. FR1 also never said that a schedule can be paused and deleted (1.7), so I add that.
>
> **C14** Accept. NFR4 names the rows that wait but not NFR3: in that minute calls may be refused, never answered wrongly. EC1's longest gap is 10 minutes, against 1 minute in EC3. A mismatch crashes no worker, but one deploy can stop many runs: a million retried every minute is 16,667 turns a second, and every 10 minutes is 1,667. Cost: up to 10 minutes' wait after the fix.
>
> **C15** Yes, program turns only. Steps follow FR3, whose policy the developer sets. Cost: a step that kills its worker can disturb other work there until its tries run out.
>
> **C16** Accept, as a guess.
>
> **C17** The first. A share of what is recorded now would shrink when the engine is quiet.
>
> **C18** Not refused. They go to the restarted part, though EC2's refusal at four fifths holds until the restart.
>
> **Wordings**
> - **FR4:** confirmed.
> - **FR5:** both confirmed.
> - **EC4:** confirmed. Only the latest starts.
> - **FR1:** no. As I said in 1.2, a different program or input is refused. Silently returning the old run would hide a caller's bug.
>
> I also found one gap myself: NFR2 promised nothing about starts planned for later. They now get the same second as sleeps, but not the million, because NFR1 caps starts at 5,000 a second.
>
> | ID | Final wording |
> | --- | --- |
> | FR1 | A caller can start a program now or later under an ID it picks, where a repeated start gets the same run, through any restarts of itself, until 7 days after it ended, or is refused if its program or input differs, and can set, pause and delete a schedule, where each due time makes its own run, named by the schedule and the time (assumed). |
> | FR4 | A caller can send a run messages, each refused or kept once by the name its sender gives it, remembered for 7 days from then, and handed to the program in order before it finishes, ask it to cancel, which lets it clean up, or end it at once; once the program asks to finish, but not when it restarts itself, new messages are refused, and a run that fails or is ended at once leaves its unseen ones marked in its history (assumed). |
> | FR5 | A team can read a run's state and history until 7 days after it ended, or after each part ended if it restarted itself, and list its runs stuck by EC1 or EC3 and its queues with work waiting and no worker asking, and an operator can set each team's share, where zero refuses its starts and hands out none of its work, as an exception to FR1, FR2, FR3 and FR4 (assumed). |
> | NFR1 | **Scale.** All rows hold at a peak of 5,000 starts a second, scheduled ones included, and 100 million a day, with 10 steps a run on average, 50 million runs open and payloads of 1 KB on average and at most 256 KB, and the engine grows to four times that by adding machines without stopping (assumed). |
> | NFR2 | **Speed.** 99% of steps and program turns reach a waiting worker within 200 ms of being recorded as ready; by the engine's clock no sleep ends and no planned start happens early, and 99% are at most 1 second late, or all sleeps within a minute when a million end in the same second, though one team's million never delays another team's (assumed). |
> | NFR4 | **Surviving a failure.** Losing any machine or zone loses nothing acknowledged, and at peak everything works again within 1 minute, until when calls may be refused and work may wait, as an exception to FR1 to FR5, NFR2 and NFR5, and no step's time limit runs out until a minute after its run is back, as an exception to FR3 (assumed). |
> | NFR5 | **Fairness.** Only a team within its share, a percentage of the changes the engine can record, is promised NFR2, whatever the others do, and others may use what it leaves idle, except that NFR2 may fail it for up to 10 seconds while it takes that back (assumed). |
> | EC1 | New code doesn't match a run's history: the run stops, is listed as stuck, tries again with gaps that grow to 10 minutes, as an exception to NFR2, and goes on once the code is fixed, while code changed on purpose leaves each run on the path it first took (assumed). |
> | EC3 | A run's turn crashes its worker or gets no answer three times in a row: the run is listed as stuck, and a queue's runs stuck this way are tried one at a time, longest untried first, with gaps that grow to a minute after failures and vanish after a success, as an exception to NFR2 (assumed). |
> | EC5 | A scheduled time that comes while the schedule's last run is still going is skipped and recorded, and of the times missed while the engine was down, the team was paused or starts waited under EC4 only the latest starts, once, unless that run is still going, as an exception to FR1. |
>
> **Signature.** With these ten rows pasted unchanged, I sign as the staff engineer, on the user's delegation; the user hasn't read it. My doubts stand: the invented load, and old code paths kept for a year.

### C19 to C23
Question: Five gaps the second final check found, each with a recommendation or options, and four wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All five decided, C19 with 100,000 within a minute, C22 a; signed with these nine rows unchanged." (12/30/26, summed up by the lead; in full below)

> I read the pasted doc again before answering.
>
> **C19** Within a minute, for 100,000 planned starts due in the same second. That is 1,667 a second, which leaves 3,333 for everyone else. "As long as the peak needs" has no limit when callers already fill the peak, so I reject it. Anything beyond is EC4's.
>
> **C20** Every call except a start still works, and sleeps are still recorded as they end. Steps, turns and planned starts wait. NFR2 is named.
>
> **C21** Yes to both. The refusal lasts until the run ends or restarts itself. Cost: a program that starts long work while finishing takes no messages all that time.
>
> **C22** (a). With (b), a schedule that fires every minute would pile up stuck runs, and after the fix they would all run at once, which the skip rule exists to prevent. Cost: a stuck nightly run stops its schedule until someone reads the list and fixes or ends the run.
>
> **C23** Accept, but the trigger must name NFR2 as well. Otherwise the 100,000 starts that NFR2 allows would count as above the peak and get callers refused.
>
> **Wordings:** all four confirmed. A result reported after its run has ended is refused. A one-time planned start also waits out EC4; only a schedule's older missed times are dropped.
>
> | ID | Final wording |
> | --- | --- |
> | FR3 | A step has a time limit and a retry policy, runs at least once with the same key on every try, or at most once if marked never to retry, and has one result recorded unless its run ends first, which is "outcome unknown" if a never-retry step was handed out and not heard from. |
> | FR4 | A caller can send a run messages, each refused or kept once by the name its sender gives it, remembered for 7 days from then, and handed to the program in order before it finishes, ask it to cancel, which lets it clean up, or end it at once; once the program asks to finish, new messages are refused until it ends or restarts itself, though it may still do work for those it is then handed, and a run that fails or is ended at once leaves its unseen ones marked in its history (assumed). |
> | FR5 | A team can read a run's state and history until 7 days after it ended, or after each part ended if it restarted itself, and list its runs stuck by EC1 or EC3 and its queues with work waiting and no worker asking, and an operator can set each team's share, where zero refuses new starts and holds back steps, turns and planned starts, but takes every other call and records sleeps as they end, as an exception to FR1 to FR4 and NFR2 (assumed). |
> | NFR2 | **Speed.** 99% of steps and program turns reach a waiting worker within 200 ms of being recorded as ready; by the engine's clock no sleep ends early and no start planned for later or by a schedule happens early, and 99% are at most 1 second late, or all within a minute when a million sleeps end or 100,000 planned starts come due in the same second, though one team's rush never delays another team's (assumed). |
> | EC1 | New code doesn't match a run's history: the run stops, is listed as stuck, tries again with gaps that grow to 10 minutes, as an exception to FR2 and NFR2, and goes on once the code is fixed, while code changed on purpose leaves each run on the path it first took (assumed). |
> | EC2 | A run nears 5,000 steps, sleeps and messages or 50 MB of history: at four fifths it is warned and new messages are refused, and at the limit it fails, as an exception to FR2, unless it has restarted itself under the same ID with a fresh history and its unseen messages (assumed). |
> | EC3 | A run's turn crashes its worker or gets no answer three times in a row: the run is listed as stuck, and a queue's runs stuck this way are tried one at a time, longest untried first, with gaps that grow to a minute after failures and vanish after a success, as an exception to FR2 and NFR2 (assumed). |
> | EC4 | More is asked than NFR1 and NFR2 name, or the store is slower than it should be: new starts are refused, those of teams over their share first and the rest only after them, planned starts wait, and open runs go on, as an exception to FR1, NFR2 and NFR5. |
> | EC5 | A scheduled time that comes while the schedule's last run is still going or stuck is skipped and recorded, and of the times missed while the engine was down, the team was paused or starts waited under EC4 only the latest starts, once, unless that run is still going or stuck, as an exception to FR1 and NFR2. |
>
> **Signature.** I checked these rows against each other and the unchanged ones. With all nine pasted unchanged, I sign as the staff engineer, on the user's delegation; the user hasn't read it.
