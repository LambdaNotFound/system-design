# Requirement doc: Job Scheduler

Status: signed-off 12/30/26
Slug: job-scheduler
Route: design
Scoping record: design_docs/job-scheduler/scoping-record.md

## Problem Statement

Backend teams run programs of many steps that wait for seconds or months and must finish although any machine may die on the way: about 5,000 start a second at peak, and 50 million are open at once, nearly all asleep (assumed). The obvious version is a jobs table, a poller and a queue: it saves the state and then queues the next step, so a crash between the two strands the run for good, and in the other order a worker runs a step the table never heard of. A worker that was only paused writes over the one that replaced it, and each program is rebuilt by hand out of status columns. Out of scope: a graph editor; placing work on machines by free CPU; calendars with holidays and time zones; searching runs by arbitrary fields; child runs; undo logic; rewinding a run; questions to a running program's memory; step priorities; a web console; scaling workers; encrypting payloads; the language libraries' insides beyond the replay rule; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can start a program now or later under an ID it picks, where a repeated start gets the same run, through any restarts of itself, until 7 days after it ended, or is refused if its program or input differs, and can set, pause and delete a schedule, where each due time makes its own run, named by the schedule and the time (assumed). |
| FR2 | A program in ordinary code can call steps in a row or in parallel, sleep for up to a year and wait for messages, and after any crash goes on from what was recorded, never repeating a step whose result was (assumed). |
| FR3 | A step has a time limit and a retry policy, runs at least once with the same key on every try, or at most once if marked never to retry, and has one result recorded unless its run ends first, which is "outcome unknown" if a never-retry step was handed out and not heard from. |
| FR4 | A caller can send a run messages, each refused or kept once by the name its sender gives it, remembered for 7 days from then, and handed to the program in order before it finishes, ask it to cancel, which lets it clean up, or end it at once; once the program asks to finish, new messages are refused until it ends or restarts itself, though it may still do work for those it is then handed, and a run that fails or is ended at once leaves its unseen ones marked in its history (assumed). |
| FR5 | A team can read a run's state and history until 7 days after it ended, or after each part ended if it restarted itself, and list its runs stuck by EC1 or EC3 and its queues with work waiting and no worker asking, and an operator can set each team's share, where zero refuses new starts and holds back steps, turns and planned starts, but takes every other call and records sleeps as they end, as an exception to FR1 to FR4 and NFR2 (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** All rows hold at a peak of 5,000 starts a second, scheduled ones included, and 100 million a day, with 10 steps a run on average, 50 million runs open and payloads of 1 KB on average and at most 256 KB, and the engine grows to four times that by adding machines without stopping (assumed). |
| NFR2 | **Speed.** 99% of steps and program turns reach a waiting worker within 200 ms of being recorded as ready; by the engine's clock no sleep ends early and no start planned for later or by a schedule happens early, and 99% are at most 1 second late, or all within a minute when a million sleeps end or 100,000 planned starts come due in the same second, though one team's rush never delays another team's (assumed). |
| NFR3 | **One history.** One machine at a time extends a run's history: one that was replaced while paused or cut off records nothing, confirms nothing and hands out no work, and a read by ID shows every acknowledged change. |
| NFR4 | **Surviving a failure.** Losing any machine or zone loses nothing acknowledged, and at peak everything works again within 1 minute, until when calls may be refused and work may wait, as an exception to FR1 to FR5, NFR2 and NFR5, and no step's time limit runs out until a minute after its run is back, as an exception to FR3 (assumed). |
| NFR5 | **Fairness.** Only a team within its share, a percentage of the changes the engine can record, is promised NFR2, whatever the others do, and others may use what it leaves idle, except that NFR2 may fail it for up to 10 seconds while it takes that back (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | New code doesn't match a run's history: the run stops, is listed as stuck, tries again with gaps that grow to 10 minutes, as an exception to FR2 and NFR2, and goes on once the code is fixed, while code changed on purpose leaves each run on the path it first took (assumed). |
| EC2 | A run nears 5,000 steps, sleeps and messages or 50 MB of history: at four fifths it is warned and new messages are refused, and at the limit it fails, as an exception to FR2, unless it has restarted itself under the same ID with a fresh history and its unseen messages (assumed). |
| EC3 | A run's turn crashes its worker or gets no answer three times in a row: the run is listed as stuck, and a queue's runs stuck this way are tried one at a time, longest untried first, with gaps that grow to a minute after failures and vanish after a success, as an exception to FR2 and NFR2 (assumed). |
| EC4 | More is asked than NFR1 and NFR2 name, or the store is slower than it should be: new starts are refused, those of teams over their share first and the rest only after them, planned starts wait, and open runs go on, as an exception to FR1, NFR2 and NFR5. |
| EC5 | A scheduled time that comes while the schedule's last run is still going or stuck is skipped and recorded, and of the times missed while the engine was down, the team was paused or starts waited under EC4 only the latest starts, once, unless that run is still going or stuck, as an exception to FR1 and NFR2. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The engine never runs the developers' code: their own workers ask it for work. |
| LLD2 | The answer isn't Cadence, Temporal or a hosted workflow service. |
| LLD3 | A program must ask for the same things in the same order when it is run again on its history; that is the developer's duty, and the engine stops a run that breaks it. |
| LLD4 | One region with three zones, engine clocks within 100 ms of each other, no transaction across the whole store, and an existing sign-in service that says which team a caller is in (assumed). |

## Amendment 12/30/26

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**NFR5.** It now reads:

| ID | Requirement |
| --- | --- |
| NFR5 | **Fairness.** Only a team within its share, a percentage of the changes the engine can record, is promised NFR2, whatever the others do, and only for the first 20,000 steps and program turns a second in any one queue, a limit that adding machines doesn't raise; others may use what it leaves idle, except that NFR2 may fail it for up to 10 seconds while it takes that back (assumed). |

Why: a queue has one home machine, so a team within its share that puts more than that in one queue is late until it splits the queue. Lifting the limit would mean passing workers' requests between machines, to help only a team that puts about a fifth of the engine's hand-outs in one queue.

## Amendment 12/31/26

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**NFR4.** It now reads:

| ID | Requirement |
| --- | --- |
| NFR4 | **Surviving a failure.** Losing any machine or zone loses nothing acknowledged, and at peak everything works again within 1 minute, until when calls may be refused and work may wait, except that starts may be refused, and planned ones wait, for up to 3 minutes, both as an exception to FR1 to FR5, NFR2 and NFR5, and no step's time limit runs out until a minute after its run is back, as an exception to FR3 (assumed). |

Why: the starts refused while a lost zone recovers are all asked for again at once, and at peak the engine has too little spare room to take them within a minute without making running work late. Refusing starts for longer costs callers a retry; taking them within the minute would cost about a fifth more machines all year.

## Amendment 12/31/26, second

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it. It replaces the amendment above.

**NFR4.** It now reads:

| ID | Requirement |
| --- | --- |
| NFR4 | **Surviving a failure.** Losing any machine or zone loses nothing acknowledged, and at peak everything works again within 1 minute, until when calls may be refused and work may wait, except that for up to 3 minutes starts may be refused, planned ones wait, steps and turns take up to 1 second to reach a worker, and a million sleeps up to 2 minutes to end, all as an exception to FR1 to FR5, NFR2 and NFR5, and no step's time limit runs out until a minute after its run is back, as an exception to FR3 (assumed). |

Why: keeping every step on time from the second minute on needed one more rule in the allocator for each case modelled. Work that is half a second late just after a zone is lost is an annoyance, not a failure, so the promise is weaker for two more minutes and the allocator is simpler.

## Amendment 12/31/26, third

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it. It replaces the two amendments of NFR4 above.

**NFR4.** It now reads:

| ID | Requirement |
| --- | --- |
| NFR4 | **Surviving a failure.** Losing any machine or zone loses nothing acknowledged, and at peak everything works again within 1 minute, until when calls may be refused and work may wait, except that for up to 3 minutes starts may be refused, planned ones wait, steps and turns take up to 1 second to reach a worker, and sleeps end up to 2 minutes late, all as an exception to FR1 to FR5, NFR2 and NFR5, and no step's time limit runs out until a minute after its run is back, as an exception to FR3 (assumed). |

Why: the second amendment gave the extra time only to a million sleeps ending together, but ordinary sleeps are held up by the same loss and deserve the same slack.

## Amendment 12/31/26, fourth

Made by the staff engineer, on the user's delegation, during the design loop and before any approval; the user has not read it.

**EC5.** It now reads:

| ID | Edge case |
| --- | --- |
| EC5 | A scheduled time that comes while the schedule's last run is still going or stuck is skipped and recorded, and of the times missed while the engine was down, the team was paused or starts waited under NFR4 or EC4 only the latest starts, once, unless that run is still going or stuck, as an exception to FR1 and NFR2. |

Why: since the amendments of NFR4, starts may also wait for up to 3 minutes after a loss, and the times a schedule misses then should be treated like those missed while the engine was down.
