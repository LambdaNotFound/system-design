# RFC Exemplar

## Contents

- How to use this file
- The fictional RFC, in one fenced block: header block, Background,
  Terminologies, Problem Statement, Requirements (with Edge Cases,
  Out of Scope and Use cases), Estimates, Proposed Solution (Overview, API, Data
  model and storage, Delivery Log, Retry Scheduler, Replay, Example),
  Alternatives Considered, Failure Modes and Observability, Open
  Questions, Work Breakdown, Appendix, References, then the loop
  state below the marker: Evidence, Revision log, Objection responses

## How to use this file

This is one fictional RFC that shows every section of `rfc-spec.md`
in the house voice, inside the default 1,500-word budget and at the
spec's altitude: its two deep dives, the Delivery Log and the Retry
Scheduler, carry the sketches, and Replay gets a paragraph. The service,
people, code paths, pages, and numbers are invented. Use it for
shape and voice only: never cite it for a claim about any real system,
and never copy its content into a design. Where it and `rfc-spec.md`
differ, the spec wins.

Its brief had FR1 to FR3, NFR1 to NFR3, EC1 and EC2, and one Low-level Design
Preference: `LLD1`, use the existing Postgres database and add no new
infrastructure. That is why `LLD1` appears in the body with no section
of its own.

The RFC is fenced so its headings and its loop-state marker are not
read as this file's own.

````markdown
# RFC: Durable Retries for Outbound Webhooks

**Status:** Draft · **Author:** @author-example · **Related:** [RFC: Notifier Event Model](https://docs.example.com/rfcs/notifier-event-model)

| Name | Sign-off | Comments |
| --- | --- | --- |
| @reviewer-example | - [ ] approved | |
| @TBD | - [ ] approved | |

## Background

Notifier sends a webhook to every subscribed receiver when an order
event is created. Today's `send_webhook` makes one HTTP POST per
receiver, inline in the request that created the event, and only
logs a failure. A receiver down for a deploy misses every event in
that window, and support rebuilds them by hand.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Delivery** | One event sent to one receiver. An event with three receivers is three deliveries. |
| **Dead delivery** | A delivery whose retry window closed without a success. |

## Problem Statement

Notifier can't promise a receiver an event, because a delivery lives
only in the memory of the request that made it. Retrying inline would
hold the request open while the receiver is down, and a crash would
still lose it. The forcing question is how to make
each delivery outlive the request and the process that created it,
without letting one slow receiver hold up the others.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A delivery that fails with a 5xx status or a timeout is retried until it succeeds or 24 hours pass. |
| FR2 | A dead delivery is kept, and an operator can replay it. |
| FR3 | Each receiver gets its deliveries in the order the events were created. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Durability.** No accepted event loses a delivery when a Notifier process restarts. |
| NFR2 | **Isolation.** A receiver that is down delays no other receiver's deliveries. |
| NFR3 | **Scale.** Notifier sustains 20 events per second at peak, with 3 receivers per event on average (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | A Notifier process dies mid-send: the delivery is sent again, so a receiver may get it twice. |
| EC2 | An operator replays the same receiver twice: the second replay changes nothing. |

### Out of Scope

- Retrying on a 4xx status: resending the same bytes can't fix a
  rejected payload (FR1 names 5xx and timeouts only).
- Payload signing, which the Notifier Event Model RFC owns.
- Exactly-once delivery: receivers dedupe on `event_id`, so
  at-least-once is enough.

### Use cases

**Use cases:**

- A receiver is down for a short deploy: its deliveries wait, then
  arrive in order (FR1, FR3, NFR2).
- A receiver is misconfigured for two days: its deliveries go dead
  until an operator replays them (FR2).

## Estimates

Both rest on NFR3's assumed inputs, so both are assumed.

- **Delivery writes.** 20 events/s × 3 receivers = 60 delivery rows/s
  at peak, three inserts in each event's transaction, so the write
  path needs no batching and no ingest service.
- **Table size.** 60 rows/s × 86,400 s = 5,184,000 rows a day if peak
  held all day. At 200 bytes a row (assumed), about 1.04 GB a day and
  7.3 GB for 7 days of `done` rows: it fits the existing database,
  with a retention job (Task 4).

## Proposed Solution

### Overview

This RFC adds durable retries to Notifier: one `deliveries` table
that records every delivery before its first attempt, and a scheduler
that sends from it. The request path writes the delivery rows in the
event's transaction and returns, without making the POST. A receiver
outage then costs latency, not events.

*Diagram: the request path writing the event and its deliveries in
one transaction, the scheduler claiming due deliveries per receiver,
and Replay resetting dead ones.*

This section covers the API and the data model, then the parts in
data-flow order. The two deep dives are the Delivery Log, whose one
transaction carries NFR1, and the Retry Scheduler, where FR3's order
meets concurrent workers; Replay is a paragraph.

### API

- `POST /admin/receivers/{id}/replay` replays a receiver's dead
  deliveries (FR2), or returns 404 for an unknown receiver. A second
  call finds no dead deliveries and changes nothing (EC2).
- `GET /admin/receivers/{id}/deliveries?state=&after=` lists one
  receiver's deliveries, oldest first, 100 to a page; `after` takes
  the previous page's last `seq`.

The endpoints that create events keep their signatures.

### Data model and storage

Three access patterns shape the table: the scheduler claims a
receiver's lowest-`seq` due delivery, Replay finds its dead ones, and
retention deletes old `done` rows. All start from `receiver_id`, so
the table is keyed by receiver. It lives in
the existing Postgres database (LLD1), which lets a delivery commit
in its event's transaction (NFR1).

Sketch of the row and its states:

```python
class DeliveryState(Enum):
    PENDING = "pending"      # waits for next_attempt_at
    IN_FLIGHT = "in_flight"  # claimed by one scheduler worker
    DONE = "done"
    DEAD = "dead"            # FR1's 24-hour window closed

@dataclass
class Delivery:
    id: int
    event_id: str            # receivers dedupe on this
    receiver_id: int
    seq: int                 # per-receiver order (FR3)
    state: DeliveryState
    attempts: int
    created_at: datetime
    next_attempt_at: datetime
    claimed_until: datetime | None  # lease; claimable again once expired
```

`(receiver_id, seq)` is unique and carries FR3's order. A partial
index on `(receiver_id, next_attempt_at)` over `pending` rows serves
the claim.

### Delivery Log

Today's `send_webhook` keeps the delivery only in memory, so a crash
after the event commits loses it. The Delivery Log writes one
`deliveries` row per receiver in the event's own transaction (NFR1),
before any attempt, so the request path gains no network call.

```mermaid
sequenceDiagram
    participant C as Client
    participant N as Notifier
    participant DB as Postgres
    participant R as Receiver
    C->>N: create order event
    N->>DB: insert event and delivery rows, one transaction
    N-->>C: 201 Created
    N->>DB: claim the receiver's lowest-seq due delivery
    N->>R: POST webhook
    R-->>N: 2xx
    N->>DB: mark the delivery done
```

**Pros:** a delivery is durable the moment its event is, with no new
infrastructure. **Cons:** the table grows with fan-out and needs a
retention job (Task 4).

### Retry Scheduler

A loop in each Notifier process claims, sends, and records.

**Claim per receiver, not per row.** FR3 forbids sending a receiver's
`seq` 8 while its `seq` 7 is unsent, so a worker locks the receiver
before picking a delivery:

```text
Phase 1, claim:  lock one receiver row FOR UPDATE SKIP LOCKED, among
                 receivers with a due PENDING delivery and no unexpired
                 IN_FLIGHT one; mark its lowest-seq PENDING delivery
                 IN_FLIGHT, claimed_until = now + 60s; commit.
Phase 2, send:   POST with a 10s timeout.
Phase 3, record: 2xx: DONE. 5xx or timeout: PENDING, attempts + 1,
                 next_attempt_at = now + backoff(attempts).
                 Past created_at + 24h: DEAD.
```

`SKIP LOCKED` keeps two processes off the same receiver, and a down
receiver holds only its own head-of-line delivery, so the rest keep
flowing (NFR2).

**MVP choice: exponential backoff, capped at 30 minutes.** A fixed
interval either hammers a down receiver or recovers slowly from a
blip. The rival, a circuit breaker, is in Alternatives Considered.

**Error handling.** A worker that dies mid-send leaves its delivery
`in_flight` until `claimed_until` passes; then the claim takes the
receiver again and resends, which is safe because receivers dedupe on
`event_id` (EC1).

**Pros and cons.** No queue service, and restarts are safe by
construction. It costs one claim query per polling cycle per process,
and head-of-line blocking is FR3's price: a delivery that keeps
failing stalls its receiver until it goes dead.

### Replay

The replay endpoint sets a receiver's dead deliveries back to
`pending` with a fresh 24-hour window (FR2), keeping each `seq`, so
they go out in their original order.

### Example

Receiver 42 goes down at 02:00. Its `seq` 7 fails and backs off;
`seq` 8 and 9 wait behind it, while receiver 43's deliveries go out on
time. At 02:20 receiver 42 is back: `seq` 7 succeeds, and 8 and 9
follow.

## Alternatives Considered

### Delivery Log

**Chosen:** A `deliveries` row per receiver, written in the event's
own transaction.

- **A message queue, one topic per receiver.** Pro: built-in ordering
  and retries, and throughput past one database.
  Con: it is new infrastructure, which LLD1 rules out, and the event
  and the message are a dual write: a crash between them loses the
  delivery (NFR1).
- **Retry inline in the request.** Pro: no table and no scheduler.
  Con: the request stays open while the receiver is down, and a crash
  still loses the delivery (NFR1).

### Retry Scheduler

**Chosen:** A scheduler loop in each Notifier process that claims one
receiver at a time and backs off per delivery.

- **A per-receiver circuit breaker instead of backoff.** Pro: it
  stops every attempt to a dead receiver at once. Con: its state must
  be shared across processes, one more table with its own race, for a
  saving the backoff cap already bounds.

## Failure Modes and Observability

Four failure modes matter for this design; each below names the
mode, then what to measure for it.

- **A receiver stalls.** Its head-of-line delivery keeps failing and
  its queue grows, but no other receiver waits (NFR2); the queue
  drains in order once it answers.
- **The scheduler falls behind.** Due deliveries pile up across all
  receivers; adding Notifier processes adds workers.
- **Postgres is slow or down.** Events can't be created either, so no
  delivery is lost; attempts resume from the table.
- **Deliveries go dead.** FR1's window closes for a receiver, which
  nothing detects today. An operator replays them after the fix (FR2).

Metrics that track:

- `deliveries_pending` per receiver, and the age of its oldest
  pending delivery.
- `delivery_attempts_total` by status class.
- `deliveries_dead_total` per receiver.

## Open Questions

1. **Should Replay refuse deliveries older than 7 days?** An old
   payload may describe a changed order. Current design: assumed no
   age limit. If wrong, Replay gains an age filter, and retention
   keeps dead rows that long.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Delivery Log | Add `deliveries` and write its rows in the event transaction (NFR1, LLD1). | none |
| 2 | Retry Scheduler | The claim, send, and record loop, with leases and backoff (FR1, FR3, NFR2, EC1). | Task 1 |
| 3 | Replay | The replay endpoint for dead deliveries (FR2, EC2). | Task 1 |
| 4 | Retention | Delete `done` rows after 7 days (NFR3). | Task 1 |
| 5 | Metrics | The metrics above and the delivery listing. | Task 2 |

## Appendix

**Backoff schedule.** The wait before attempt n+1 is `min(2^n, 1800)`
seconds:

```text
attempts so far:  1   2   3   ...  10     11 and later
wait (s):         2   4   8   ...  1024   1800
```

## References

- [RFC: Notifier Event Model](https://docs.example.com/rfcs/notifier-event-model), the parent RFC that defines events and receivers.
- [PostgreSQL: The Locking Clause](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE), the `SKIP LOCKED` behavior the claim relies on.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| `send_webhook` makes one POST per receiver and only logs a failure | `notifier/send.py:31` | observed |
| The event insert already runs in a transaction | `notifier/events.py:58` | observed |
| Receivers dedupe on `event_id` | Receiver integration guide, https://docs.example.com/receivers/integration, read 01/15/26 | observed |
| 60 delivery rows a second at peak | NFR3: 20 events/s × 3 receivers | assumed |
| 7.3 GB for 7 days of `done` rows | 60 rows/s × 86,400 s × 200 B × 7 days; the row size is none yet, measure with `pg_column_size` after Task 1 | assumed |
| One claim query per polling cycle per process is cheap at current load | none yet; measure with `pg_stat_statements` after Task 2 | assumed |

## Revision log

- R0: first draft.
- R1: claims moved from per row to per receiver (R1-1); deliveries gained a `claimed_until` lease (R1-2).
- editorial: adopted

## Objection responses

- R1-1 | accepted | Per-row claims let `seq` 8 go out before 7; the claim now locks the receiver first.
- R1-2 | accepted | A crashed worker left its delivery `in_flight` forever; the lease makes it claimable again.
- R1-3 | rebutted | "Use a queue for throughput": no requirement asks for throughput past one database, and LLD1 rules out new infrastructure.
````
