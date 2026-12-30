# Scoping record: Job Scheduler

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: starting, steps, waiting, messages, code changes, reading a run, the boundary | done |
| 2 | Scale, failure and correctness: the peak, timers, one owner, what a step may do twice, noisy teams | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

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
| 65 events of 500 bytes are 32.5 KB a run, 3.25 TB a day, 68 TB for 7 days in three copies | the persona's guess of 500 bytes; arithmetic | assumed |
| At 5 ms a commit, one lock advances 200 times a second, so 215,000 writes need at least 1,075 partitions | the persona's guess of 5 ms; arithmetic | assumed |
| Steps must be safe to repeat, or marked never to retry | [1], the persona's fetch | assumed |
| Work already accepted makes more work in the background, so limiting requests isn't enough | [5] | assumed |
| Temporal stops a run at 51,200 events or 50 MiB | [6], the persona's fetch | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
