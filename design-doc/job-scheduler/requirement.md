# Requirement doc: Job Scheduler

Status: draft
Slug: job-scheduler
Route: undecided
Scoping record: design-doc/job-scheduler/scoping.md

## Problem Statement

Backend teams run programs of many steps that wait for seconds or months and must finish although any machine may die on the way: about 5,000 start a second at peak, and 50 million are open at once, nearly all asleep (assumed). The obvious version is a jobs table, a poller and a queue: it saves the state and then queues the next step, so a crash between the two strands the run for good, and in the other order a worker runs a step the table never heard of. A worker that was only paused writes over the one that replaced it, and each program is rebuilt by hand out of status columns. Out of scope: a graph editor; placing work on machines by free CPU; calendars with holidays and time zones; searching runs by arbitrary fields; child runs; undo logic; rewinding a run; questions to a running program's memory; step priorities; a web console; scaling workers; encrypting payloads; the language libraries' insides beyond the replay rule; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can start a program under an ID it picks, now, later or on a schedule, and a repeated start gets the same run until 7 days after it ended (assumed). |
| FR2 | A program in ordinary code can call steps in a row or in parallel, sleep for up to a year and wait for messages, and after any crash goes on from what was recorded, without running again a step whose result was. |
| FR3 | A step has a time limit and a retry policy, runs at least once with the same key on every try, or at most once if marked never to retry, and has one result recorded. |
| FR4 | A caller can send a run messages, each kept once and seen in order or refused, ask it to cancel, which lets it clean up, or end it at once. |
| FR5 | A team can read a run's state and history until 7 days after it ended and list its stuck runs and unserved queues with the reason, and an operator can set each team's share, down to zero (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |

## Edge Cases

| ID | Edge case |
| --- | --- |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The engine never runs the developers' code: their own workers ask it for work. |
| LLD2 | The answer isn't Cadence, Temporal or a hosted workflow service. |
| LLD3 | A program must ask for the same things in the same order when it is run again on its history; that is the developer's duty, and the engine stops a run that breaks it. |
| LLD4 | One region with three zones, no transaction across the whole store, and sign-in as an existing service. |
