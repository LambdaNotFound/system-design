# RFC: Uber

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Nothing runs today. The obvious version sends each rider the nearest free driver, marked busy on accepting.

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
- Operators' and support's tools; ride and position history; losing a whole region.

## Estimates

All rest on assumptions.

- **Positions.** 2,000,000 drivers / 4 s = 500,000 reports/s, 17,500/s in the biggest city, so kept in memory. One core solves that city's round in 6 ms (Appendix): one process holds it.
- **Transactions.** 8 a ride × 1,000/s = 8,000/s; at 2 ms of CPU, 16 cores, so one database serves all.
- **Travel times.** 1,000 requests/s / 70% acceptance × 170 lookups (Appendix) = 243,000/s. Arrival times every 30 s add 35,000/s, so phones count down between.

## Proposed Solution

### Overview

This RFC defines a dispatch service in one region: each city's dispatcher pairs riders and drivers every 2 seconds and records each offer in a three-zone database before sending it. It assumes quiet city edges and a fast travel-time service (Open Questions).

Phones reach their city's dispatcher through gateways:

```mermaid
flowchart TB
  phones(["Riders' and drivers' phones"]):::external

  subgraph region [Region, zones A B C]
    gateways("Gateways ×N<br/>in every zone")
    dispatchers("Dispatchers<br/>one per city,<br/>spread over the zones")
    db[("CockroachDB<br/>a copy in every zone")]:::store
  end

  travel["Travel-time service"]:::external
  fares["Fare service"]:::external

  phones <==>|positions, offers, states| gateways
  gateways <==>|by city| dispatchers
  dispatchers ==>|every offer, before it is sent| db
  dispatchers -.->|city's lease| db
  dispatchers <-->|pairs, drive times| travel
  fares -->|the ride's fare| dispatchers

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers. **Green:** store. **Gray:** external. **Thick:** positions, offers. **Thin:** lookups. **Dashed:** lease.

The deep dives: the Promise, where NFR3 meets crashes, and the Matching Round, where FR2 meets NFR2.

### API

Gateways check each call's signed token from the sign-in service (LLD1): a user and a rising sign-in number. A repeated command gets its stored outcome (EC1). A ride the caller may not read is `404` (FR5); a city without a dispatcher, `503`.

- `POST /v1/rides`, `key`, `pickup`, `dropoff`, `fare_id`: `201`; `409` naming an unfinished ride (FR1); `422` for an expired fare or no city.
- `GET /v1/rides/{id}`: state, fare, looking since, car, arrival time.
- `POST /v1/rides/{id}/{move}`: `cancel`, `end` (FR4), or `look-again` naming the silent driver's promise (EC2); `409` in the wrong state.
- `PUT /v1/driver`: `online` with `change`, a number the phone raises each time, or `car_empty` naming its promise; returns the current state. A `change` not above the last seen, or `car_empty` for another promise, does nothing (EC1). Offline is `409` during a ride and declines an open offer (FR3).
- `POST /v1/promises/{id}/{move}`: `confirm`, `accept`, `decline`, `leave`, `arrived`, `start`, `finish`, `no-show` (FR4); `410` once it ended another way.
- Streams: positions up; full state down on every change and every 4 s (NFR4); arrival time until drop-off (FR5).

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
        int near_seconds "this driver, within 200 m since arrived; saved each minute; no-show needs 300"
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

Commits must reach two zones (NFR5); border crossings need cross-city transactions. So the store is CockroachDB, a SQL database replicated across three zones.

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
    note right of ON_RIDE: 6 hours of driver silence end<br/>an accepted ride as EXPIRED (EC2)
    note left of ON_THE_WAY: The rider can look again only after<br/>3 minutes of driver silence (EC2)
```

### Gateways and positions

Gateways send a driver's messages to `city_id`, the city that owns them; a request to its pickup's city, along lines operators draw (EC4); a command to the city in its ID. The phone keeps its city, sparing the store a flood after a zone loss:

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

Dispatchers index free drivers in map cells. A **free** driver is online, has no live promise or unconfirmed empty car, and reported within 10 s (NFR4). A higher sign-in number raises `session`, refusing the older phone, even mid-ride.

### The Promise

A promise is live from before it is sent until it ends, and unique indexes over live promises, on `ride_id` and on `driver_id`, let no second one commit (NFR3).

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

One thread per dispatcher orders commands and timers: one clock judges a late accept, and the later of accept and cancel gets the first's outcome (EC1). An unanswered commit is read back before the ride's next step.

**Takeover.** An owner renews its lease every 3 s and stops serving, reads included (FR5), 10 s after its last renewal. A standby takes over after seeing none for 15 s, counting only while the store answers. So after a store pause owners come back first: one whose `epoch` still stands renews, withdraws open offers without a miss and resumes.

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
    B->>S: OPEN promises become WITHDRAWN,<br/>not misses, and their rides LOOKING
    B->>S: load drivers, unfinished rides, their promises
    D->>B: accept 7, late
    B-->>D: 410 GONE
    A->>S: accept or expire 7, old epoch
    S-->>A: refused
    Note over B: drivers report within 4 s, then the first round
```

**Silence.** `silent_since` is stored after 30 s without a report, so a takeover keeps EC2's clock. A ride ending or moving on without the driver's tap, after pickup or during silence, puts its promise in `empty_owed_for` (FR3).

**Pros:** NFR3 needs no lease, timer or synchronized clock. **Cons:** each offer waits for a two-zone commit.

### The Matching Round

```mermaid
flowchart TB
    G["Every 2 s: gather LOOKING rides,<br/>oldest request first, and free drivers"] --> P
    P["Step 1. Price each pair<br/>looked up: its drive time<br/>not yet: an estimate from distance<br/>barred: over 10 minutes by drive time or floor,<br/>or a driver who declined, missed or left the ride"] --> S
    S["Step 2. Solve: add rides one at a time,<br/>each by its cheapest augmenting path; with none, the ride waits.<br/>Stop when every free driver is taken"] --> C
    C{"Step 3. Is every pair in the answer looked up,<br/>and no other able to beat it by over 5%?"}
    C -->|yes| O["Offer every pair"]
    C -->|no| T{"1 s spent on lookups,<br/>and calls slower than 100 ms?"}
    T -->|no| L["Step 4. Look up in one call: the answer's pairs,<br/>all that could beat it by over 5%,<br/>and, when drivers are short, those of the next-oldest rides"]
    L --> P
    T -->|"yes (EC3)"| E["Bar estimates over 10 minutes,<br/>solve once more"] --> O
```

**Oldest first.** An augmenting path re-pairs riders already in and drops none, so a ride waits only if serving it would drop an older one (FR2).

**Within 5%.** A pair's floor is its straight line at 140 km/h, the highest national default speed limit. The solver splits its total into bids, one per matched ride and driver; no looked-up pair costs less than its two bids. Others are looked up until 1.05 × each remaining floor reaches its pair's bids. Then every pair costs at least its bids / 1.05, and any pairing the total / 1.05.

**Within 5 seconds.** Waiting 2 s, solving 0.3 s, committing and sending 0.5 s (assumed) leave 2.2 s, or 22 calls of 100 ms. Of simulated rounds, 99% needed 2, or 10 in a shortage (NFR2). The first round after a takeover or store pause uses estimates (NFR5).

**Crowds.** Work follows free drivers, not waiting riders (EC5). Each city's store and travel-time calls are capped (NFR1).

**Pros:** near-least driving, nobody starved. **Cons:** up to 2 s waiting, 170 lookups a pair, trust in a top speed.

## Alternatives Considered

### Gateways and positions

**Chosen:** Drivers report to the city that owns them.

- **Route by position.** Pro: no stale city, no border step. Con: across a line mid-ride, the new city can't claim the driver, and the rider loses the car (FR5).

### The Promise

**Chosen:** One row per promise in CockroachDB, uniquely indexed while live.

- **An expiring lock per driver in Redis, an in-memory store.** Pro: under a millisecond, self-cleaning. Con: asynchronous failover can forget a lock and promise the driver twice (NFR3).
- **PostgreSQL with synchronous standbys and Patroni, a failover tool.** Pro: the same indexes and transactions on one 16-core primary, with cheaper commits. Con: that machine's loss stops every city for 20 to 30 s; CockroachDB pauses only rows a machine led.

### The Matching Round

**Chosen:** Two-second rounds, oldest riders first, looking up only pairs that matter.

- **Nearest free driver at once.** Pro: no wait. Con: rider 1 is 2 and 3 minutes from cars A and B, rider 2 is 3 and 9: 11 in turn, 6 together (FR2).

## Failure Modes and Observability

Five failure modes matter:

- **A machine or zone dies.** Its cities stop for 35 s (Appendix, NFR5); phones reconnect over 10 s. A lost zone holds other cities' writes for up to 10 s, and may stop their dispatchers for the last 3. A crashing dispatcher stops only its city (NFR1).
- **The store is slow or down.** Writes time out after 1 s; if it lasts, every city stops.
- **Travel times are slow or down.** Estimates take over (EC3). Losing fares or sign-in stops only new rides or sign-ins.
- **Pairs quietly get worse.** An exact solver replays recorded rounds daily, checking the 5% and 140 km/h.
- **The region is lost.** Every city stops. Distant phones pay longer round trips, within NFR2 and NFR4 (assumed).

Metrics that track:

- Offer delay p99, acceptance and waiting riders, by city.
- Age of positions, states and leases; unconfirmed empty cars; overlapping promises.

## Open Questions

1. **Do drivers accept 70% of offers?** Current design: assumed. Below 55%, asking several at once would amend NFR3.
2. **Do cities have quiet edges?** Current design: assumed. If not, neighbours merge.
3. **Can the travel-time service take 278,000 lookups/s, 17,000 in one 100 ms call?** Current design: assumed, if cars set off in 30 s. A 60 s start needs 430 lookups a pair; 90 s, 800, or 1.1 million/s. If it can't, floors use the fastest road near each pickup: at 60 km/h, 32, or 156 at 90 s; motorways need more.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Promise | Tables, offers, epochs (FR3, NFR3, EC1). | **CockroachDB** (external, three zones) |
| 2 | Matching Round | Solver, lookups, replay (FR2, NFR2, EC3, EC5). | **Travel-time service** (external, load test) |
| 3 | Dispatcher | Leases, takeover, timers, city claims (NFR1, NFR5, EC4). | Task 1 |
| 4 | Gateways and rides | Routing, positions, moves, silence (FR1, FR4, FR5, NFR4, EC2). | Task 3 |

## Appendix

**Simulated rounds.** A 40 km square city, drive time 0.5 minutes + distance × (0.43 + 1.8 × lognormal(0, 0.4)) minutes/km, a floor of 0.43 minutes/km (140 km/h), every pickup exact, on one 2.1 GHz core; medians of 101 runs, 99th percentiles of 1,000:

| Rides waiting | Free drivers | Median lookups per pair | 99th percentile calls | Median solving |
| --- | --- | --- | --- | --- |
| 100 | 28,000 (biggest city) | 170 | 2 | 6 ms |
| 200 | 56,000 (doubled) | 271 | 2 | 18 ms |
| 700 | 70 (short of drivers) | 110 | 10 | 7 ms |
| 3,000 | 70 | 114 | 10 | 7 ms |
| 6,000 | 70 | 109 | 9 | 7 ms |
| 3,000 in one place | 200 | 276 | 2 | 105 ms |

In 1,000 small cities an exact solver served the same riders every time, with totals within 0.01%.

**A rejected round: the 20 nearest drivers per ride.** One call of fixed size, but 100 riders at one door share 20 drivers, and 80 wait beside free ones (NFR2).

**Arrival times.** 870 rides/s × 1,200 s = 1,044,000 riders / 30 s = 35,000/s.

**Transactions a ride.** 1 request + 1.43 offers + 0.43 refusals or misses + accept, arrived, start and finish + about 1 for silence and no-show time = 8.

**Takeover, biggest city.**

- The store's own failover 10 s (assumed) + 15 s watching + 1 s epoch and withdrawals.
- Loading 70,000 drivers and 36,500 rides: 3 s (assumed).
- One report from each driver: 4 s.
- The first round, on estimates: 2 s (assumed).
- Total 35 s.

## References

- [CockroachDB: Partial Indexes](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/partial-indexes.md), unique indexes over a subset of rows.
- [CockroachDB: Replication Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/replication-layer.md), majority writes and lease failover within a few seconds.
- [CockroachDB: Transaction Layer](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/architecture/transaction-layer.md), `SERIALIZABLE` isolation and its retries.
- [CockroachDB: Common Errors](https://github.com/cockroachdb/docs/blob/27e64c5d4481a3c888f8f1f61c540fcba37e0594/src/current/v25.4/common-errors.md), the ambiguous commit that must be read back.
- [OpenStreetMap: default speed limits](https://github.com/westnordost/osm-legal-default-speeds/blob/13cd3c43520b7f4c5691800d23d1c48d090169b7/demo/src/jsMain/resources/legal_default_speeds.json), whose highest national limit is 140 km/h.
- [Valhalla: `astarheuristic.h`](https://github.com/valhalla/valhalla/blob/c6452269c9af2b6124738912051b098b302f76d9/valhalla/thor/astarheuristic.h), a route finder that also bounds drive times by distance at a top speed.
- [Patroni: Dynamic Configuration](https://github.com/patroni/patroni/blob/223a82a38e88c58d812d298394dda8dfa4286285/docs/dynamic_configuration.rst), the 30 s wait before a failover.
- [PostgreSQL: Failover](https://github.com/postgres/postgres/blob/c2d4d393e6d3dd0745c7c54867dc5537508ef7de/doc/src/sgml/high-availability.sgml), which is left to outside tools.
- [Yelp](../yelp/rfc.md), finding things in map cells.
- [Optimistic concurrency control](../../concepts/optimistic-concurrency-control.md), the guarded writes a promise uses.
- *Designing Data-Intensive Applications*, chapter 8, fencing tokens, which `epoch` is.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| 1,000 requests/s, 2,000,000 drivers, a biggest city of 70,000 drivers and 35 requests/s | NFR1, tagged `(assumed)` | assumed |
| 500,000 reports/s; 17,500/s in the biggest city | NFR1: 2,000,000 / 4 s and 70,000 / 4 s; the 4 s interval is this design's, so that one lost report leaves a position 8 s old, inside NFR4's 10 s | assumed |
| 70% of offers are accepted; 870 rides/s; a ride takes 20 minutes | `design_docs/uber/scoping-record.md` Evidence, the staff engineer's guesses; none yet, measure acceptance by city from the first day | assumed |
| Three tries match 97% at 70% acceptance, under 91% at 55% | 1 - 0.3^3 = 97.3%; 1 - 0.45^3 = 90.9% | inferred |
| 8 transactions a ride, 8,000/s, 16 cores | Appendix, from the 70% above; 2 ms of CPU a transaction has no source yet, measure in Task 1 | assumed |
| 243,000 matching lookups/s and 35,000 arrival-time lookups/s, 278,000 together | 1,000 / 0.7 × 170 = 242,857; 870 × 1,200 / 30 = 34,800; the 170 is the biggest city's, from the simulation below, where thinner cities need fewer (53 with 2,000 drivers free), and it rests on the 30 s start below | assumed |
| The round's solver serves exactly the riders the oldest-first rule names, within 5% of the least total | A C++ simulation run 12/30/26 (`sim8.cpp`, not committed): 1,000 random cities of 5 to 64 rides and drivers, 4 to 25 km across, a 140 km/h floor, every pickup looked up exactly, against an exact Hungarian solver over every true drive time: 0 served sets differ, worst total ratio 1.0000 | observed |
| Lookups, calls and solving times in the Appendix table | The same program, medians of 101 runs per row on one core of an Intel Xeon at 2.10 GHz, and 99th percentiles of calls over 1,000 runs per row, run again on 12/30/26 (a second seed gave the same six). With slower roads (1 + 1.2 × lognormal(0, 0.4) minutes/km) under the same floor: 166 lookups a pair, at most 12 calls. With estimates 40% too low, 21 runs: 2 calls in a normal round | observed |
| Real cities behave like the simulated one | The pace, the uniform scatter and the 40 km square are invented, and each pair draws its own pace; 28,000 free is 40% of 70,000. None yet: replay recorded rounds in Task 2 | assumed |
| Adding a ride by an augmenting path keeps every matched ride matched, and the total least for the riders in | The path alternates unmatched and matched pairs, so each ride on it ends with a driver; the shortest such path keeps the matching least-cost (the Hungarian method, from memory); agrees with the 1,000 cases above | inferred |
| The total is within 5% of the least possible | The bids are the Hungarian method's dual prices: u for each matched ride, v ≤ 0 for each matched driver, 0 for a driver left free, with u + v at most a looked-up pair's time and equal to it on the answer's pairs, so they sum to the total T. For a pair not looked up, time ≥ floor ≥ (u + v) / 1.05. So any pairing of the same rides costs at least (sum of u + sum of v) / 1.05 = T / 1.05. The riders are right too: a ride is left out only when no path exists even with every unlooked pair under a 10-minute floor allowed, and every ride kept has a looked-up pair | inferred |
| 140 km/h is the highest national default speed limit (Poland, Bulgaria, Kazakhstan) | `legal_default_speeds.json` at the pinned commit, OpenStreetMap data of 02/04/26, every numeric car limit compared, read 12/30/26 | observed |
| No straight-line drive beats 140 km/h | The limit above; roads with no limit, such as parts of the German motorways (from memory), and speeding could beat it over a whole drive. None yet: the daily replay in Failure Modes measures it | assumed |
| Lookups a pair grow with the time a car takes to set off: 29, 171, 432 and 804 at 0, 30, 60 and 90 s; at a 60 km/h floor 5, 32, 83 and 156 | The biggest city's row with only the start changed, 101 runs each, medians, 12/30/26. The floor leaves the start out, so a longer start widens the ring of drivers that could still win. 1,000 / 0.7 × 800 = 1,143,000/s; one call holds 100 rides × 170 = 17,000 pairs, or 80,000 at 90 s. In a shortage the start matters little: 142 lookups a pair and 10 calls at the 99th percentile at 90 s (700 rides, 70 drivers, 300 runs) | observed |
| Cars set off in 30 s | Invented for the simulation. None yet: read it off the travel-time service's answers for short drives, in Task 2's load test | assumed |
| The fastest road near the pickup is a sound floor | A drive from distance L must cross the circle of radius L around the pickup from edge to centre, so it takes at least L at the speed of the fastest road inside that circle; the road speeds would need a map, and a motorway inside the circle leaves the floor near 140 km/h | inferred |
| 22 calls of 100 ms fit in NFR2's 5 s, and 99% of simulated rounds need at most 10 | 5 - 2 - 0.3 - 0.5 = 2.2 s; 99% of rounds solve in at most 0.22 s, the slowest row being the 3,000 rides in one place; committing, sending and the 100 ms a call have no source yet, measure in Tasks 2 and 3. Over 11 shortage sizes, 1,000 rounds each on four seeds, the 99th percentile was 5 to 10 calls and the worst round of any run 47; the bar-raiser saw a 99th percentile of 11. At most 2 rounds in 1,000 needed more than 22: such a round goes on and is late, which NFR2's 1% allows | assumed |
| The first round after a takeover or a store pause may use estimates | NFR5: only NFR3, EC1 and FR5's limit on readers hold within the minute; 2,100 waiting rides × 176 lookups = 370,000 in one round of the biggest city, against 17,000 in a normal one | inferred |
| Rider 1 at 2 and 3 minutes, rider 2 at 3 and 9: in turn 2 + 9 = 11, together 3 + 3 = 6 | `design_docs/uber/scoping-interview.md`, the frame's dump | inferred |
| CockroachDB enforces uniqueness over a subset of rows | `partial-indexes.md` at the pinned commit, "Unique partial indexes", read 12/30/26 | observed |
| A write needs a majority of replicas; a dead node's leases move within a few seconds, and only the rows whose leases it held wait | `replication-layer.md` at the pinned commit, read 12/30/26 | observed |
| The store recovers from a lost zone within 10 s | The same page says a few seconds; 10 s is this design's margin. None yet: a zone-loss drill in Task 1 | assumed |
| `SERIALIZABLE` holds whatever the clock skew, and makes a transaction fail rather than commit over a changed read, so a raised `epoch` refuses the old owner | `transaction-layer.md` at the pinned commit, read 12/30/26 | observed |
| A commit can end with an unknown result, to be handled by a retry that is safe | `common-errors.md` at the pinned commit, "result is ambiguous", read 12/30/26 | observed |
| Redis replicates asynchronously, so a failover can lose an acknowledged lock | From memory; redis.io was unreachable on 12/30/26 | assumed |
| PostgreSQL has partial unique indexes and synchronous standbys, and leaves failover to outside tools | `indices.sgml` ("Setting up a Partial Unique Index") and `high-availability.sgml` ("does not provide the system software required to identify a failure") at the pinned commit, read 12/30/26 | observed |
| Patroni promotes only a standby that holds every confirmed commit, and waits 30 s by default, at least 20 s, before a failover | `replication_modes.rst` (`synchronous_mode`) and `dynamic_configuration.rst` (`ttl`) at the pinned commit, read 12/30/26. With a takeover's other 25 s that is 55 s or 45 s, inside NFR5's minute, so PostgreSQL meets the row; what decides is that one machine's loss stops every city | observed; the sums inferred |
| An owner in a healthy zone stops for about 3 s when a zone is lost, and resumes | Its last renewal is at most 3 s old, so it stops 7 s after the loss at the earliest, and the store is back at 10 s. Until `epoch` is raised nobody else writes the city's rides, so its memory is right once unanswered commits are read back; the renewal checks `epoch`, so owner and standby can't both win. The standby counts only time in which the store answered it, so a pause alone never starts a takeover | inferred |
| A standby that watches 15 s never serves beside the old owner | The owner stops 10 s after its last renewal by its own clock, so clocks may differ in value and need only run at about the same rate; an owner paused between the check and a send can still send one stale message, and its writes are refused by `epoch` | inferred |
| Routing by `city_id` keeps a live ride with one dispatcher across a border | A promise is offered only by the driver's own city, and the claim's transaction fails while a promise is live, so `city_id` can't change under it; positions follow `city_id`, so the ride's dispatcher keeps hearing the driver. Routed by position, the ride's dispatcher would hear silence, and EC2's 3 minutes would run | inferred |
| A lost or refused claim strands nobody | The old dispatcher has dropped the driver, so the next report gets "not mine", the gateway reads `city_id`, and the city the store names loads the row; whichever dispatcher is wrong about owning a driver, its offer's transaction checks `city_id` | inferred |
| Reading the store on every reconnect would flood it after a zone loss | 2,000,000 drivers (NFR1) / 3 zones / 10 s = 67,000 reads/s, beside 8,000 transactions/s; an even spread of phones over the zones has no source | assumed |
| A repeated `PUT /v1/driver` undoes nothing newer | `change` only rises within a session, sign-in resets it as it raises `session`, and a refused change counts as seen, so a late offline can't land after the ride ends. A promise ends once, and its driver gets no other until they confirm, so `empty_owed_for` holds at most one promise and an old `car_empty` can't match a newer one | inferred |
| `near_seconds` is per driver | FR4's 5 minutes are the current driver's wait; a ride that looks again gets a new promise, which starts at 0 | inferred |
| One region is enough | No FR, NFR or EC needs two, and losing a region is out of scope; decided at checkpoint 1 (`design_docs/uber/decisions.md`, D1) | inferred |
| Distant phones' longer round trips fit NFR2's 5 s and NFR4's 5 and 10 s | none yet; measure round trips by city in Task 4 | assumed |
| Takeover takes 35 s | Appendix: 10 + 15 + 1 + 3 + 4 + 2; loading 106,500 rows in 3 s and committing the first round's offers in 2 s have no source yet, measure in Task 3 | assumed |
| The caller's identity needs no call to the sign-in service | LLD1 gives sign-in; a signed token that carries the user and a rising sign-in number is this design's assumption about it. None yet: confirm in Task 4 | assumed |
| Fencing tokens | *Designing Data-Intensive Applications*, chapter 8, from memory | assumed |
| Uber moved dispatch from an available, eventually consistent store to transactions | Uber's "Building Uber's Fulfillment Platform" as search excerpts only (uber.com refused on 12/30/26); precedent, not a reason used in the body | assumed |

## Revision log

- R0: first draft.
- C1: revised to checkpoint 1. Overview: one region. API: `PUT /v1/driver` numbers each online change and names the promise `car_empty` answers. Data model: `near_seconds` moved from `rides` to `promises`; `drivers` gains `last_change`, and `empty_owed_for` replaces `must_confirm_empty`; ride and promise IDs carry their city; the two unique indexes are now stated on `promises` in the drawing instead of as SQL, with nothing about them changed. Gateways and positions: drivers routed by `city_id`, the phone's city as a hint, the store read only on "not mine", and a sequence diagram of the handover. Promise (Silence) and Rides: the renamed columns. Alternatives: routing by position, now rejected. Failure Modes: losing the region. Open Questions: the region question closed. Evidence: seven rows. Shortened to fit the budget, meaning kept: Estimates, API streams, Takeover, Alternatives (Redis), Failure Modes, Open Questions 1 and 3, Work Breakdown 1. No conflict with a requirement.
- R1: answered R1-1 to R1-6, all accepted. Matching Round: a sourced 140 km/h floor, one call for every pair that could still matter, the 5% proven from the solver's dual prices, exact pickups, estimates only for a slow service or the first round after an outage. Promise (Takeover): owners resume after a store pause. API and Gateways: sign-in tokens. Alternatives: PostgreSQL with Patroni; the 20-nearest round moved to the Appendix. Estimates, Failure Modes, Open Question 3, Appendix and References follow. Shortened to fit the budget, meaning kept: Background, Overview, Data model, Gateways, Silence (EC2's times now in the state diagram), Rides (now a note on `near_seconds`), Alternatives, Metrics, Open Question 1, Work Breakdown (Tasks 4 and 5 merged). No endpoint, entity, key, index, storage choice or request flow changed.
- R2: answered R2-1 to R2-3, all accepted. Open Question 3: the 30 s start, what 60 and 90 s cost, the size of a call, the fallback's reach. Estimates: the doubled city's solving time now only in the Appendix. Matching Round and Appendix table: 99th percentiles of 1,000 runs in place of the worst of 101. Alternatives: what decides against PostgreSQL. Evidence follows. Shortened to fit the budget, meaning kept: Failure Modes, Alternatives (PostgreSQL's pro), Matching Round (first round after an outage). No API, data model or request flow changed.
- editorial: adopted
- diagram: embedded (Mermaid, from diagrams/architecture.md); 1,500 of 1,500 words. Edited: Overview, the `*Diagram:` line only.

## Objection responses

### Round 1

- **R1-1: accepted.** The floor is now a straight line at 140 km/h, the highest national default speed limit in OpenStreetMap's data (References), above the 100 km/h tested. The round was simulated again with roads that can reach that speed: 170 lookups a pair in the biggest city, 243,000/s, and 278,000/s with arrival times. Estimates, the Appendix table and Open Question 3 are resized, and the question now falls back to a tighter floor instead of estimates.
- **R1-2: accepted.** Step 4 now looks up, in one call, every pair that could still beat the answer by over 5%, in place of batches of 8, 16, 32. A normal round takes 2 calls and the worst of 303 rounds short of drivers 18, where 22 fit in NFR2's 5 s. Estimates replace lookups only when 1 s has gone and calls run slower than 100 ms, which is EC3's slow service, or in the first round after an outage, which NFR5's minute excuses. That round no longer looks anything up, so the 47-call row and its 6 s are gone; a takeover takes 35 s.
- **R1-3: accepted.** Pickups no longer share lookups, so every price is the pair's own drive time. The simulator's snapping is removed too, and the 5% proof and the table come from exact pickups.
- **R1-4: accepted.** The Promise (Takeover) says that a standby counts only time in which the store answers, so after a store pause the owner whose `epoch` still stands renews first, withdraws open offers without a miss and resumes. Failure Modes says that a lost zone also holds other cities' writes for up to 10 s and may stop their dispatchers for the last 3.
- **R1-5: accepted.** PostgreSQL is now steel-manned with Patroni, one 16-core primary, cross-city transactions and cheaper commits. What decides is the stop: losing one machine stops every city for 30 s by default, which leaves 5 s of NFR5's minute after a takeover's other 25 s. CockroachDB stays.
- **R1-6: accepted.** The API opens with the sign-in service's signed token (LLD1), which names the user that `404` checks (FR5) and carries the number that raises `session`.

### Round 2

- **R2-1: accepted.** Rerun, and your numbers hold: 171, 432 and 804 lookups a pair at starts of 30, 60 and 90 s. Open Question 3 now names the 30 s start as an assumption, gives the load at 60 and 90 s, the 17,000 pairs in one call, and the fallback's reach: 32 lookups at a 60 km/h floor, or 156 at 90 s, which is back within the 170 the design is sized for. It also says that the fallback saves less near motorways. The Overview already names the fast travel-time service as an assumption and points to the Open Questions.
- **R2-2: accepted.** The Matching Round and the Appendix table give the 99th percentile over 1,000 runs a row: 2 calls, or 10 in a shortage, where 22 fit. Rounds past 22 were at most 2 in 1,000, inside NFR2's 1%; Evidence records the worst.
- **R2-3: accepted.** The con now names what decides: one machine's loss stops every city, for 20 to 30 s depending on Patroni's wait, where CockroachDB pauses only the rows that machine led. The leftover-seconds argument is gone, and Evidence says that PostgreSQL would meet NFR5.
