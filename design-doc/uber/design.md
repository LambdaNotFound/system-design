# RFC: Uber

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Nothing runs today. Riders want a car now; drivers want short empty drives. The obvious version sends the nearest free driver and marks them busy on accepting.

## Problem Statement

For the 15 seconds a driver decides, nothing records who was asked: two riders can get one driver. The forcing question is how to record a promise before anyone hears it, and still offer good pairs within 5 seconds.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A rider can request a ride with a pickup, a drop-off and an accepted fare, one unfinished ride at a time, and see how long it has been looking; after 5 minutes it stops, once any open offer ends. |
| FR2 | Riders waiting together get free drivers, meaning those FR3 and NFR4 allow to be offered the ride, within a 10-minute drive: when drivers are short the longest-waiting riders are chosen first, and those chosen are paired so that the total drive, as known then, is within 5% of the least possible (assumed). |
| FR3 | A driver can go online and, except during a ride, offline; online with no ride, they get one offer at a time, showing pickup, drop-off, fare and drive time, which is missed if their phone doesn't confirm it within 3 seconds or they don't answer within 15 more; the system never swaps an accepted driver for a better one, a ride never returns to a driver who declined, missed or left it, three misses in a row take a driver offline, and a driver whose ride ended or moved on without their tap, after pickup or while they were silent, gets no offer until they confirm the car is empty (assumed). |
| FR4 | The driver moves a ride through arrived, on the ride and finished; before pickup the rider can cancel, the driver can leave, which restarts the 5 minutes of looking but keeps the ride's place in line, or the driver can end it as a no-show after 5 minutes within 200 m of the pickup; after pickup the rider can end it at any time (assumed). |
| FR5 | From acceptance to drop-off the rider sees the car and an arrival time; apart from what an offer shows, only the rider and the current driver can read a ride. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale and isolation.** All rows hold at 1,000 requests a second with 2 million drivers online, the biggest city having 70,000 drivers and 35 requests a second, and neither a crowd nor a failure in one city slows another (assumed). |
| NFR2 | **Offer speed.** 99% of offers go out within 5 seconds of the ride waiting, its driver being free and the two being known to be in reach, whichever came last (assumed). |
| NFR3 | **One promise.** By the server's record, whatever fails, a driver is promised to at most one ride at any moment and a ride to at most one driver, where a promise is an accepted ride or an open offer, counted from before it is sent. |
| NFR4 | **Freshness.** A driver silent for 10 seconds gets no new offer until they report; while both phones are connected, 99% of positions shown are at most 10 seconds old, and of ride states 5 (assumed). |
| NFR5 | **Surviving a failure.** Losing any machine or zone undoes nothing a rider or driver did that was confirmed to them, and whatever it served works again within 1 minute, until when only NFR3, EC1 and FR5's limit on who can read a ride hold there; open offers it held end without counting as misses, their rides keep their place in line, and a driver's run of misses may restart, as an exception to FR3 (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | An accept arrives late, twice, or as the rider cancels, or a request is repeated: the server picks one order, and every phone and retry hears the same answer. |
| EC2 | A driver is silent for 3 minutes after accepting: before pickup the rider can also send the ride looking for another driver, as if the silent one had left, and otherwise it stays as it is until 6 hours of silence end it, as an exception to FR4 (assumed). |
| EC3 | The travel-time service is slow or down: after 1 second matching and offers use drive times estimated from distance, and the rider sees the car without an arrival time, as an exception to FR2, FR3 and FR5 (assumed). |
| EC4 | The closest free driver is across a city's line: that driver isn't offered the ride, as an exception to FR2. |
| EC5 | 3,000 riders ask in one place within 5 minutes, with 200 drivers in reach: the longest-waiting get drivers as they come free, the rest stop looking as in FR1, and NFR2 holds (assumed). |

### Out of Scope

- Surge pricing, payments, payouts, tips: the fare is an input (LLD1).
- Shared, scheduled and multi-stop rides, food, airport queues, more car classes: other problems.
- Route-finding, mid-ride drop-off changes, ratings, chat, calls, safety, vetting, fraud, fake GPS.
- Operators' and support's tools; ride and position history.
- Losing a whole region.

## Estimates

All rest on assumptions.

- **Positions.** 2,000,000 drivers / 4 s = 500,000 reports/s, 17,500/s in the biggest city. So positions stay in memory. One core solves that city's round in 3 ms, 9 ms at twice the size (Appendix), so one process holds it.
- **Transactions.** 8 a ride × 1,000/s = 8,000/s; at 2 ms of CPU, 16 cores. So one database serves every city.
- **Travel times.** 1,000 requests/s / 70% acceptance × 49 lookups (Appendix) = 70,000/s. Arrival times for 870 rides/s × 1,200 s = 1,044,000 riders every 30 s add 35,000/s, so phones count down between refreshes.

## Proposed Solution

### Overview

This RFC defines a dispatch service in one region: one process per city, its dispatcher, pairs riders and drivers every 2 seconds and records each offer in a three-zone database before sending it. It assumes quiet city edges and a fast travel-time service (Open Questions).

*Diagram: phones, gateways, one dispatcher per city across three zones, CockroachDB, and the travel-time and fare services; positions flow up, offers and states down.*

The deep dives are the Promise, where NFR3 meets crashes, and the Matching Round, where FR2's 5% meets NFR2's 5 seconds.

### API

A repeated command gets its stored outcome (EC1). A ride the caller may not read is `404` (FR5); a city without a dispatcher, `503`.

- `POST /v1/rides`, `key`, `pickup`, `dropoff`, `fare_id`: `201`; `409` naming an unfinished ride (FR1); `422` for an expired fare or no city.
- `GET /v1/rides/{id}`: state, fare, looking since, car, arrival time.
- `POST /v1/rides/{id}/{move}`: `cancel`, `end` (FR4), or `look-again` naming the silent driver's promise (EC2); `409` in the wrong state.
- `PUT /v1/driver`: `online` with `change`, a number the phone raises each time, or `car_empty` naming its promise; returns the current state. A `change` not above the last seen does nothing, nor does `car_empty` for another promise (EC1). Offline is `409` during a ride and declines an open offer (FR3).
- `POST /v1/promises/{id}/{move}`: `confirm`, `accept`, `decline`, `leave`, `arrived`, `start`, `finish`, `no-show`; `410` once it ended another way.
- Streams: positions up; the full state down on every change and every 4 s, healing lost messages (NFR4); an arrival time until drop-off (FR5).

### Data model and storage

Access patterns: change a ride with its driver (NFR3), find a rider's unfinished ride (FR1), load a city (NFR5).

```mermaid
erDiagram
    rides ||--o{ promises : "offered as"
    drivers ||--o{ promises : "made to"
    cities ||--o{ rides : "index on unfinished"
    cities ||--o{ drivers : "index on online"
    cities ||--|| leases : "held under"
    rides {
        string ride_id PK "carries its city; rows kept 7 days (assumed)"
        uuid rider_id "unique while unfinished; unique with key"
        uuid key "from the phone"
        int city_id FK
        json trip "pickup, drop-off, fare"
        string state
        time requested_at "place in line, never changes"
        time looking_since "restarts when a driver leaves"
    }
    promises {
        string promise_id PK "carries its city"
        string ride_id FK "unique while OPEN or ACCEPTED"
        uuid driver_id FK "unique while OPEN or ACCEPTED"
        string outcome "OPEN, ACCEPTED, or how it ended"
        int near_seconds "this driver, within 200 m since arrived"
    }
    drivers {
        uuid driver_id PK
        int city_id FK "fixed during a live promise"
        int session "latest sign-in"
        bool online
        int last_change "highest seen, refused or not; 0 at sign-in"
        string empty_owed_for "promise whose car is not confirmed empty"
        int misses "in a row"
        time silent_since
    }
    cities {
        int city_id PK
        int epoch "raised by each new owner"
    }
    leases {
        int city_id PK
        string owner
        int renewals "raised every 3 s"
    }
```

Commits must reach two zones (NFR5), and drivers crossing a city's line force transactions across cities. So the store is CockroachDB, a SQL database replicated across three zones.

The ride's states:

```mermaid
stateDiagram-v2
    [*] --> LOOKING
    LOOKING --> OFFERED: offer
    OFFERED --> LOOKING: declined, missed or withdrawn
    LOOKING --> NO_DRIVER: 5 minutes, no open offer
    OFFERED --> ON_THE_WAY: accept
    ON_THE_WAY --> ARRIVED: arrived
    ON_THE_WAY --> LOOKING: driver leaves,<br/>or rider looks again
    ARRIVED --> LOOKING: driver leaves,<br/>or rider looks again
    ARRIVED --> NO_SHOW: no-show
    ARRIVED --> ON_RIDE: start
    ON_RIDE --> FINISHED: finish
    ON_RIDE --> RIDER_ENDED: rider ends it
    note right of LOOKING: The rider can cancel until ON_RIDE,<br/>which ends the ride as CANCELLED
    note right of ON_RIDE: 6 hours of driver silence end<br/>an accepted ride as EXPIRED
```

### Gateways and positions

Gateways hold phones' connections. A driver's messages go to the city that owns them, `city_id`, wherever they are; a request, to its pickup's city, along lines operators draw (EC4); a command, to the city in its ID. The phone keeps its city, since reading the store on every reconnect would flood it after a zone loss:

```mermaid
sequenceDiagram
    participant D as Driver
    participant G as Gateway
    participant A as Owning dispatcher
    participant B as New city's dispatcher
    participant S as Store
    D->>G: reconnect, with my city
    opt that city's dispatcher, once loaded, says "not mine"
        G->>S: read the driver's city_id
        S-->>G: the owning city, whose dispatcher loads the driver
    end
    D->>G: position, across the line
    G->>A: position
    alt live promise
        Note over A: keeps the driver, and the rider sees the car
    else none
        Note over A: stops offering them rides
        A-->>G: no longer mine, try the new city
        G->>B: position
        B->>S: one transaction: my epoch is current,<br/>no live promise, set city_id
        S-->>B: committed
        B-->>G: mine
        G-->>D: your city is now the new one
    end
```

Dispatchers index free drivers in map cells. A **free** driver is online, has no live promise, owes no empty-car confirmation, and reported within 10 s (NFR4). A new sign-in raises `session`, refusing the older phone, mid-ride too.

### The Promise

A promise is live from before it is sent until it ends, and unique indexes over live promises, on `ride_id` and on `driver_id`, let no second one commit, whatever a dispatcher believes (NFR3).

```mermaid
sequenceDiagram
    participant R as Rider
    participant X as Dispatcher, through a gateway
    participant S as Store
    participant D as Driver
    R->>X: POST /v1/rides
    X->>X: read the fare from the fare service
    X->>S: insert ride LOOKING
    X-->>R: 201, looking
    Note over X: next round, at most 2 s later
    X->>S: one transaction: my epoch is current, ride LOOKING,<br/>driver online, in my city, owes no confirmation, insert promise OPEN
    S-->>X: committed in two zones
    alt driver heard from within 10 s
        X->>D: offer: pickup, drop-off, fare, drive time
        D->>X: confirm, within 3 s
        Note over X: starts the 15 s
        alt accepts within 15 s
            D->>X: accept
            X->>S: promise ACCEPTED, ride ON_THE_WAY, misses = 0
            S-->>X: committed
            X-->>D: 200, the ride is yours
            X-->>R: driver on the way, car, arrival time
        else declines
            D->>X: decline
            X->>S: promise DECLINED, ride LOOKING, misses = 0
        else no confirm or no answer
            X->>S: promise MISSED, ride LOOKING, misses + 1,<br/>and offline at the third
        end
    else silent
        X->>S: promise WITHDRAWN, ride LOOKING
    end
```

One thread per dispatcher orders commands and timers: one clock judges a late accept, and of accept and cancel the second meets the first's outcome (EC1). An unanswered commit is read back before the ride's next step.

**Takeover.** An owner renews its lease every 3 s and stops serving, reads included (FR5), 10 s after its last renewal. A standby that sees none for 15 s, on its own clock, raises `epoch`, refusing the old owner's writes, then withdraws open offers without a miss.

```mermaid
sequenceDiagram
    participant D as Driver
    participant A as Old dispatcher
    participant S as Store
    participant B as New dispatcher
    A->>S: insert promise 7 OPEN
    A->>D: offer 7
    Note over A: pauses or dies
    B->>S: no renewal for 15 s: epoch + 1
    B->>S: OPEN promises become WITHDRAWN, rides LOOKING
    B->>S: load drivers, unfinished rides, their promises
    D->>B: accept 7, late
    B-->>D: 410 GONE
    A->>S: accept or expire 7, old epoch
    S-->>A: refused
    Note over B: drivers report within 4 s, then the first round
```

**Silence.** After 30 s without a report during a ride, `silent_since` is stored, so a takeover keeps the clock. At 3 minutes `look-again` opens; at 6 hours the ride ends (EC2). A ride that ends or moves on without the driver's tap, after pickup or during silence, puts its promise in `empty_owed_for` (FR3).

**Pros:** NFR3 needs no lease, timer or synchronized clock. **Cons:** each offer waits for a two-zone commit.

### The Matching Round

The steps of a round:

```mermaid
flowchart TB
    G["Every 2 s: gather LOOKING rides,<br/>oldest request first, and free drivers"] --> P
    P["Step 1. Price each pair<br/>looked up: its drive time<br/>not yet: its floor, the straight line at the city's top speed<br/>impossible: over 10 minutes, or a driver who declined, missed or left the ride"] --> S
    S["Step 2. Solve: add rides one at a time,<br/>each by its cheapest augmenting path; with none, the ride waits.<br/>Stop when every free driver is taken"] --> L
    L["Step 3. Look up in one call: the solution's pairs,<br/>8, 16, 32... more near drivers for those rides,<br/>and a few for the next-oldest rides"] --> C
    C{"Step 4. Real total at most<br/>1.05 × step 2's total?"}
    C -->|yes| O["Step 5. Offer every pair"]
    C -->|no| T{"1 s spent on lookups?"}
    T -->|no| P
    T -->|"yes (EC3)"| E["Price the rest by distance estimate,<br/>solve once more"] --> O
```

**Oldest first.** An augmenting path re-pairs riders already in and drops none, so a ride waits only if serving it would drop an older one (FR2).

**Within 5%.** Floors never exceed real times, so step 2's total is at most the least possible.

**Within 5 seconds.** Waiting 2 s + lookups 1 s + solving 0.3 s + commit and send 0.5 s (assumed) = 3.8 s (NFR2).

**Crowds.** Work follows free drivers, not waiting riders, and pickups within 100 m share lookups (EC5). Each city's calls to the store and the travel-time service are capped (NFR1).

**Pros:** near-least driving, nobody starved. **Cons:** up to 2 s more per request, and the 5% needs a true top speed.

### Rides

For a no-show, the promise's `near_seconds` adds up time near the pickup, saved each minute (FR4).

## Alternatives Considered

### Gateways and positions

**Chosen:** Drivers report to the city that owns them.

- **Route by position.** Pro: no city to go stale, no extra step at a border. Con: a driver crossing a line mid-ride reports to a city that can't claim them, and the rider loses the car (FR5).

### The Promise

**Chosen:** One row per promise in CockroachDB, with unique indexes on live rows.

- **An expiring lock per driver in Redis, an in-memory store.** Pro: under a millisecond, and crashes clean themselves up. Con: an asynchronous failover can forget a lock and promise the driver twice (NFR3).
- **PostgreSQL with a synchronous standby.** Pro: the same indexes, cheaper commits. Con: failover, and fencing the old primary, must be built (NFR5).

### The Matching Round

**Chosen:** Two-second rounds, oldest riders first, looking up only the pairs the answer needs.

- **Nearest free driver at once.** Pro: no wait. Con: rider 1 is 2 minutes from car A and 3 from B, rider 2 is 3 and 9: in turn they total 11, together 6 (FR2).
- **The 20 nearest drivers per ride.** Pro: one call of fixed size. Con: 100 riders at one door share 20 drivers, and 80 wait beside free ones (NFR2).

## Failure Modes and Observability

Five failure modes matter:

- **A machine or zone dies.** Its cities stop for about 39 s (Appendix, NFR5); phones reconnect, spread over 10 s. A crashing dispatcher, with its own resource limits, stops only its city (NFR1).
- **The store is slow or down.** Writes time out after 1 s; if that lasts, leases lapse and every city stops.
- **Travel times are slow or down.** Estimates take over (EC3). Losing fares or sign-in stops only new rides or sign-ins.
- **Pairs quietly get worse.** An exact solver replays recorded rounds daily to check the 5%.
- **The region is lost.** Every city stops. Distant phones pay longer round trips, which 5- and 10-second limits absorb (assumed).

Metrics that track:

- Offer delay p99, acceptance and waiting riders, by city.
- Age of positions, states and leases.
- Drivers owing an empty-car confirmation; overlapping promises.

## Open Questions

1. **Do drivers accept 70% of offers?** Current design: assumed. Below 55%, three tries match under 91%; asking several at once would amend NFR3.
2. **Do cities have quiet edges?** Current design: assumed. If not, neighbours merge.
3. **Can the travel-time service take 105,000 lookups/s, answering a call in 90 ms?** Current design: assumed. If not, estimates decide pairs at peak.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Promise | Tables, offers, epochs (FR3, NFR3, EC1). | **CockroachDB** (external, three zones) |
| 2 | Matching Round | Solver, lookups, replay (FR2, NFR2, EC3, EC5). | **Travel-time service** (external, load test) |
| 3 | Dispatcher | Leases, takeover, timers, city claims (NFR1, NFR5, EC4). | Task 1 |
| 4 | Gateways | Connections, routing, positions (NFR4). | Task 3 |
| 5 | Rides | Requests, moves, silence (FR1, FR4, FR5, EC2). | Tasks 3, 4 |

## Appendix

**Simulated rounds.** A 40 km square city, drive time 0.5 minutes + distance × (1 + 1.2 × lognormal(0, 0.4)) minutes/km, a floor of 1 minute/km, five runs each on one 2.1 GHz core:

| Rides waiting | Free drivers | Median lookups per pair | Most calls | Median solving |
| --- | --- | --- | --- | --- |
| 100 | 28,000 (biggest city) | 49 | 4 | 3 ms |
| 200 | 56,000 (doubled) | 75 | 5 | 9 ms |
| 3,000 | 70 (short of drivers) | 41 | 10 | 4 ms |
| 6,000 | 70 | 44 | 11 | 6 ms |
| 3,000 in one place | 200 | 35 | 6 | 211 ms |
| 2,100 (after a lost minute) | 28,000 | 50 | 5 | 73 ms |
| 3,000 (after one, short) | 500 | 189 | 47 | 951 ms |

In 300 small cities an exact solver served the same riders every time, and totals were within 4.9% of its own.

**Transactions a ride.** 1 request + 1.43 offers + 0.43 refusals or misses + accept, arrived, start and finish + about 1 for silence and no-show time = 8.

**Takeover, biggest city.**

- The store's own failover 10 s (assumed) + 15 s watching + 1 s epoch and withdrawals.
- Loading 70,000 drivers and 36,500 rides: 3 s (assumed).
- One report from each driver: 4 s.
- The first round, which may pass its 1 s: 47 calls × 0.1 s + 1.2 s = 6 s.
- Total 39 s.

## References

- [CockroachDB: Partial Indexes](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/partial-indexes.md), unique indexes over a subset of rows.
- [CockroachDB: Replication Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/replication-layer.md), majority writes and lease failover within a few seconds.
- [CockroachDB: Transaction Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/transaction-layer.md), `SERIALIZABLE` isolation and its retries.
- [CockroachDB: Common Errors](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/common-errors.md), the ambiguous commit that must be read back.
- [Yelp](../yelp/rfc.md), finding things in map cells.
- [Optimistic concurrency control](../../concepts/optimistic-concurrency-control.md), the guarded writes a promise uses.
- *Designing Data-Intensive Applications*, chapter 8, fencing tokens, which `epoch` is.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| 1,000 requests/s, 2,000,000 drivers, a biggest city of 70,000 drivers and 35 requests/s | NFR1, tagged `(assumed)` | assumed |
| 500,000 reports/s; 17,500/s in the biggest city | NFR1: 2,000,000 / 4 s and 70,000 / 4 s; the 4 s interval is this design's, so that one lost report leaves a position 8 s old, inside NFR4's 10 s | assumed |
| 70% of offers are accepted; 870 rides/s; a ride takes 20 minutes | `design-doc/uber/scoping.md` Evidence, the staff engineer's guesses; none yet, measure acceptance by city from the first day | assumed |
| Three tries match 97% at 70% acceptance, under 91% at 55% | 1 - 0.3^3 = 97.3%; 1 - 0.45^3 = 90.9% | inferred |
| 8 transactions a ride, 8,000/s, 16 cores | Appendix, from the 70% above; 2 ms of CPU a transaction has no source yet, measure in Task 1 | assumed |
| 70,000 matching lookups/s and 35,000 arrival-time lookups/s | 1,000 / 0.7 × 49; 870 × 1,200 / 30 = 34,800; the 49 is from the simulation below | assumed |
| The round's solver serves exactly the riders the oldest-first rule names, within 5% of the least total | A C++ simulation run 12/30/26 (`sim4.cpp`, not committed): 300 random cities of 5 to 64 rides and drivers, 4 to 25 km across, against an exact Hungarian solver over every true drive time: 0 served sets differ, worst total ratio 1.0488, mean 1.0029 | observed |
| Lookups, calls and solving times in the Appendix table | The same program, medians and maxima of five runs per row on one core of an Intel Xeon at 2.10 GHz | observed |
| Real cities behave like the simulated one | The pace (0.5 minutes + distance × (1 + 1.2 × lognormal(0, 0.4)) minutes/km), the uniform scatter and the 40 km square are invented; 28,000 free is 40% of 70,000. None yet: replay recorded rounds in Task 2 | assumed |
| Adding a ride by an augmenting path keeps every matched ride matched, and the total least for the riders in | The path alternates unmatched and matched pairs, so each ride on it ends with a driver; the shortest such path keeps the matching least-cost (the Hungarian method, from memory); agrees with the 300 cases above | inferred |
| The total is within 5% of the least possible | Each price is at most the pair's true drive time, so step 2's total V is at most the least total OPT, and the round stops only at a real total of at most 1.05 V. The riders are right too: any set servable on true times is servable at floor prices, and the final set is servable on true times | inferred |
| The city's top speed is a true ceiling on straight-line speed | none yet; the daily replay in Failure Modes measures it | assumed |
| Offers leave within 3.8 s | 2 + 1 + 0.3 + 0.5; solving from the Appendix (0.211 s for the crowd); committing and sending have no source yet, measure in Task 3 | assumed |
| Rider 1 at 2 and 3 minutes, rider 2 at 3 and 9: in turn 2 + 9 = 11, together 3 + 3 = 6 | `design-doc/uber/scoping-interview.md`, the frame's dump | inferred |
| CockroachDB enforces uniqueness over a subset of rows | `partial-indexes.md` at the pinned commit, "Unique partial indexes", read 12/30/26 | observed |
| A write needs a majority of replicas; a dead node's leases move within a few seconds | `replication-layer.md` at the pinned commit, read 12/30/26 | observed |
| The store recovers from a lost zone within 10 s | The same page says a few seconds; 10 s is this design's margin. None yet: a zone-loss drill in Task 1 | assumed |
| `SERIALIZABLE` holds whatever the clock skew, and makes a transaction fail rather than commit over a changed read, so a raised `epoch` refuses the old owner | `transaction-layer.md` at the pinned commit, read 12/30/26 | observed |
| A commit can end with an unknown result, to be handled by a retry that is safe | `common-errors.md` at the pinned commit, "result is ambiguous", read 12/30/26 | observed |
| Redis replicates asynchronously, so a failover can lose an acknowledged lock | From memory; redis.io was unreachable on 12/30/26 | assumed |
| PostgreSQL has partial unique indexes and synchronous standbys, and no built-in failover | From memory; postgresql.org was unreachable on 12/30/26 | assumed |
| A standby that watches 15 s never serves beside the old owner | The owner stops 10 s after its last renewal by its own clock, so clocks may differ in value and need only run at about the same rate; an owner paused between the check and a send can still send one stale message, and its writes are refused by `epoch` | inferred |
| Routing by `city_id` keeps a live ride with one dispatcher across a border | A promise is offered only by the driver's own city, and the claim's transaction fails while a promise is live, so `city_id` can't change under it; positions follow `city_id`, so the ride's dispatcher keeps hearing the driver. Routed by position, the ride's dispatcher would hear silence, and EC2's 3 minutes would run | inferred |
| A lost or refused claim strands nobody | The old dispatcher has dropped the driver, so the next report gets "not mine", the gateway reads `city_id`, and the city the store names loads the row; whichever dispatcher is wrong about owning a driver, its offer's transaction checks `city_id` | inferred |
| Reading the store on every reconnect would flood it after a zone loss | 2,000,000 drivers (NFR1) / 3 zones / 10 s = 67,000 reads/s, beside 8,000 transactions/s; an even spread of phones over the zones has no source | assumed |
| A repeated `PUT /v1/driver` undoes nothing newer | `change` only rises within a session, sign-in resets it as it raises `session`, and a refused change counts as seen, so a late offline can't land after the ride ends. A promise ends once, and its driver gets no other until they confirm, so `empty_owed_for` holds at most one promise and an old `car_empty` can't match a newer one | inferred |
| `near_seconds` is per driver | FR4's 5 minutes are the current driver's wait; a ride that looks again gets a new promise, which starts at 0 | inferred |
| One region is enough | No FR, NFR or EC needs two, and losing a region is out of scope; decided at checkpoint 1 (`design-doc/uber/loop.md`, D1) | inferred |
| Distant phones' longer round trips fit NFR2's 5 s and NFR4's 5 and 10 s | none yet; measure round trips by city in Task 4 | assumed |
| Takeover takes 39 s | Appendix; loading 106,500 rows in 3 s and 0.1 s a call have no source yet, measure in Task 3 | assumed |
| Fencing tokens | *Designing Data-Intensive Applications*, chapter 8, from memory | assumed |
| Uber moved dispatch from an available, eventually consistent store to transactions | Uber's "Building Uber's Fulfillment Platform" as search excerpts only (uber.com refused on 12/30/26); precedent, not a reason used in the body | assumed |

## Revision log

- R0: first draft.
- C1: revised to checkpoint 1. Overview: one region. API: `PUT /v1/driver` numbers each online change and names the promise `car_empty` answers. Data model: `near_seconds` moved from `rides` to `promises`; `drivers` gains `last_change`, and `empty_owed_for` replaces `must_confirm_empty`; ride and promise IDs carry their city; the two unique indexes are now stated on `promises` in the drawing instead of as SQL, with nothing about them changed. Gateways and positions: drivers routed by `city_id`, the phone's city as a hint, the store read only on "not mine", and a sequence diagram of the handover. Promise (Silence) and Rides: the renamed columns. Alternatives: routing by position, now rejected. Failure Modes: losing the region. Open Questions: the region question closed. Evidence: seven rows. Shortened to fit the budget, meaning kept: Estimates, API streams, Takeover, Alternatives (Redis), Failure Modes, Open Questions 1 and 3, Work Breakdown 1. No conflict with a requirement.

## Objection responses
