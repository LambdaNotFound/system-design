# Scoping record: Job Scheduler

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered
Covered: 12/30/26
Decomposed: 12/30/26
Reader test: 12/30/26
Swept: 12/30/26
Humanized: 12/30/26
Final check: 12/30/26, capped after two runs

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: starting, steps, waiting, messages, code changes, reading a run, the boundary | done |
| 2 | Scale, failure and correctness: the peak, timers, one owner, what a step may do twice, noisy teams | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: backend teams, their workers, operators | FR1 to FR5 |
| Done means | settled: a check for each function (round 1) | FR1 to FR5 |
| Scale | settled: 5,000 starts a second, 10 steps a run, 50 million open, and four times that later (2.1) | NFR1 |
| Failure behavior | settled: a machine, a zone, a paused owner, a worker, the store behind, bad code (2.4, 2.5, 2.9, 2.11, 3.2 to 3.5) | NFR3, NFR4, EC1, EC3, EC4 |
| Correctness bar | settled: one history for each run, one result for each step, nothing acknowledged lost (2.5, 2.10) | FR3, NFR3, NFR4 |
| Existing state | collapsed: greenfield | |
| Blast radius | collapsed: greenfield; the callers are teams' services, their workers, and operators | |
| Operations | collapsed: left to the RFC: wait for a worker by queue, stuck runs, lateness of sleeps, share used by team | |
| Imposed constraints | settled: workers belong to the teams, not a hosted product, replay in the same order, one region (F4, 2.3) | LLD1 to LLD4 |
| The boundary | settled (round 1) | `Out of scope:` line |
| The null option | settled: a jobs table, a poller and a queue | Problem Statement |

Left to the design, by the answer that says so:

- the number of partitions may be fixed, if it is sized for four times the load (2.1)
- the code version is recorded with every turn from the first day, so runs can be pinned to one later (2.12)
- a hand-over is recorded before it is made, and reads for a run without an owner are refused until it has one (2.5, 3.4)
- a caller reaches only its own team's runs (3.10)
- a step with an oversized payload fails and isn't retried; at most 1,000 unread messages (2.7)
- at a share of zero, sleeps still end and are recorded, and their turns wait (3.3)

## Evidence

This environment's network blocks most hosts. The persona fetched [1], [2], [3] and part of [6] and saw the other pages as search excerpts; the lead opened none, so every claim that rests on them is assumed. In this repo, `concepts/optimistic-concurrency-control.md` and `concepts/two-phase-commit.md` cover version checks and committing across stores.

- [1] Temporal, architecture overview. https://raw.githubusercontent.com/temporalio/temporal/main/docs/architecture/README.md. Read.
- [2] Temporal, History Service. https://raw.githubusercontent.com/temporalio/temporal/main/docs/architecture/history-service.md. Read.
- [3] Temporal, workflow lifecycle. https://raw.githubusercontent.com/temporalio/temporal/main/docs/architecture/workflow-lifecycle.md. Read.
- [4] Uber, "Announcing Cadence 1.0". https://www.uber.com/blog/announcing-cadence/. Search excerpt only; the host is blocked here.
- [5] Uber, "Cadence Multi-Tenant Task Processing". https://www.uber.com/au/en/blog/cadence-multi-tenant-task-processing/. Search excerpt only.
- [6] Temporal, server default limits. https://raw.githubusercontent.com/temporalio/temporal/main/common/dynamicconfig/constants.go. Read the first half, which holds the limits cited.

| Claim | Source | Label |
| --- | --- | --- |
| 12 billion executions and 270 billion actions a month: 4,600 starts and 104,000 actions a second | [4]; arithmetic | assumed |
| 100 million runs a day, 5,000 starts a second at peak, 10 steps a run, 50 million open at once | the persona's guesses | assumed |
| A run of one step takes 7 durable writes and 11 events; N steps in a row take 4N+3 and 6N+5 | [3], the persona's fetch; its extension | assumed |
| 10 steps make 43 writes and 65 events, so 215,000 writes a second at peak | arithmetic on the two rows above | assumed |
| 65 events of 500 bytes and 22 payloads of 1 KB are 54.5 KB a run, 5.45 TB a day, 114 TB for 7 days in three copies | the persona's guesses of 500 bytes and 1 KB; arithmetic (2.1) | assumed |
| 10 steps need 11 program turns, so 105,000 steps and turns a second at peak | arithmetic (round 3) | assumed |
| At 5 ms a commit, one lock advances 200 times a second, so 215,000 writes need at least 1,075 partitions | the persona's guess of 5 ms; arithmetic | assumed |
| Steps must be safe to repeat, or marked never to retry | [1], the persona's fetch | assumed |
| Work already accepted makes more work in the background, so limiting requests isn't enough | [5] | assumed |
| Temporal stops a run at 51,200 events or 50 MiB | [6], the persona's fetch | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| Will teams keep old code paths for sleepers of up to a year (2.12)? | the staff engineer | yes, assumed; if not, runs are pinned to a code version |
| What is the load (2.1)? | the staff engineer | 5,000 starts a second, assumed; at a tenth only the number of partitions shrinks |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| job-scheduler | all | design | none | `/new-design job-scheduler` |

## Reader test

12/30/26, a fresh reader with eight questions. It would build the right system. To the staff engineer as C7 to C12: lent capacity against NFR2, teams within their share when the store is behind, messages kept by a run that fails at its limit, what a stuck queue does after one success, where the extra minute starts, and whether a program that never reads its messages can finish. Wording: the million sleeps, 5,000 in all, what "stuck" covers, a missed schedule while the last run goes on, a repeated message. Left to the design: how a deliberate code change is marked, late answers, growing gaps, how a schedule is changed.

12/30/26, first final check. It would build the right system. To the staff engineer as C13 to C18: the runs of a schedule against the rule for a repeated ID, what a pause and a failure break besides the rows they name, a step that crashes its worker, the average payload, what a share is a percentage of, and messages during a run's own restart. Wording: when a message's name is forgotten, what "stuck" and "unserved" mean, a schedule that waits behind a slow store. Left to the design: how a crash is noticed, how a schedule is made and changed, how a deliberate code change is marked, how fresh the lists are.

12/30/26, second final check, the last the skill allows. It would build the right system and found no flat contradiction. To the staff engineer as C19 to C23, with no reader after that: more planned starts in one second than the peak carries, what a team with a share of zero may still do, a program that asks to finish with messages unseen, a stuck run and its schedule, and when EC4 applies. Wording: exceptions to NFR2 in FR5 and EC5, FR2's "any crash", a start planned for later that comes due during a pause. Left to the design: the window a share is measured over, how a deliberate code change is marked, how long a turn may take, who creates a queue, the largest number of parallel steps.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | NFR1, NFR2 | "Up to 50,000 a second" covers less than half of the 105,000 steps and turns a second at peak | | the number is dropped (round 3) | 12/30/26 |
| C2 | NFR4, FR3 | One more minute for a time limit breaks the limit | | an exception to FR3, for steps only (3.2) | 12/30/26 |
| C3 | FR5, FR1, FR2 | A share of zero refuses starts and hands out nothing | | named as an exception to both (3.3) | 12/30/26 |
| C4 | NFR2, NFR5 | A million sleeps of one team end at once | the minute; or the share | the share (3.6) | 12/30/26 |
| C5 | FR4 | A run ended at once may leave accepted messages unseen | | said in FR4 (3.7) | 12/30/26 |
| C6 | EC2 | A program that never ends dies at the limit | | it restarts itself under the same ID (3.1) | 12/30/26 |
| C7 | NFR5, NFR2 | Lent capacity comes back within 10 seconds, not 200 ms | | the 10 seconds are named | 12/30/26 |
| C8 | EC4, NFR5 | Teams within their share are refused too when the store is behind | name it; or never refuse them | named: they are refused last | 12/30/26 |
| C9 | EC2, FR4 | A run that fails at its limit holds unseen messages | | they stay marked in its history | 12/30/26 |
| C10 | EC3 | Releasing all stuck runs after one success may crash 2,997 workers | release all; or one at a time without gaps | one at a time, gaps up to a minute, which reverses part of 2.9 | 12/30/26 |
| C11 | NFR4, FR3 | A limit that ran out early in an outage leaves a worker no time | from the old limit; or from recovery | no limit runs out until a minute after the run is back | 12/30/26 |
| C12 | FR4 | A program that never reads its messages could never finish | | seen means handed over, and new ones are refused once it asks to finish | 12/30/26 |
| C13 | FR1, EC5 | One ID for a schedule means one run a week | | each due time makes its own run, named by the schedule and the time | 12/30/26 |
| C14 | FR5, NFR4, EC1 | A pause, a failure and growing gaps break more rows than they name | | named; EC1's gaps grow to 10 minutes | 12/30/26 |
| C15 | FR3, EC3 | Which rule tries a step again that crashes its worker | | FR3's; EC3 is about program turns | 12/30/26 |
| C16 | NFR1 | Only the largest payload was given | | 1 KB on average, a guess | 12/30/26 |
| C17 | NFR5 | A share of what is recorded now, or of what can be | | of what can be | 12/30/26 |
| C18 | FR4, EC2 | Messages while a run restarts itself | | not refused | 12/30/26 |
| C19 | NFR2, NFR1 | More planned starts in one second than the peak carries | as long as the peak needs; or a limit | 100,000 within a minute, and beyond that EC4 | 12/30/26 |
| C20 | FR5 | What a team with a share of zero may still do | | every call but a start; steps, turns and planned starts wait | 12/30/26 |
| C21 | FR4 | A program asks to finish with messages unseen | | it may still work on them, and new ones are refused until it ends or restarts | 12/30/26 |
| C22 | EC5, EC1, EC3 | A stuck run stops its schedule | accept; or let the schedule go on | accepted: otherwise stuck runs pile up and all run after the fix | 12/30/26 |
| C23 | EC4, NFR1 | EC4 had no trigger | | more than NFR1 and NFR2 name, or a store slower than it should be | 12/30/26 |

## Humanizer

12/30/26, by the lead, with no humanizer skill in the session. The rows are the staff engineer's final wording, pasted unchanged; the Problem Statement was read again and not changed.
