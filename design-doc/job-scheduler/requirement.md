# Requirement doc: Job Scheduler

Status: draft
Slug: job-scheduler
Route: undecided
Scoping record: design-doc/job-scheduler/scoping.md

## Problem Statement

Backend teams run programs of many steps that wait for seconds or months and must finish although any machine may die on the way: about 5,000 start a second at peak, and 50 million are open at once, nearly all asleep (assumed). The obvious version is a jobs table, a poller and a queue: it saves the state and then queues the next step, so a crash between the two strands the run for good, and in the other order a worker runs a step the table never heard of. A worker that was only paused writes over the one that replaced it, and each program is rebuilt by hand out of status columns. Out of scope: draft, to settle in round 1.

## Functional Requirements

| ID | Requirement |
| --- | --- |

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
| LLD3 | One region with three zones, no transaction across the whole store, and sign-in as an existing service. |
