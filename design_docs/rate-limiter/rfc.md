# RFC: Rate Limiter

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

About 100 gateway servers front a public API. Nothing limits a client.

## Problem Statement

One client can add 400,000/s to a 500,000/s peak; per-server counts pass 100 times a limit. The forcing question is how to share one count without the limiter downing the API, except one restart per post-trial rule fault (NFR5).

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Each rule allows a client N matching requests per window W: one is rejected only if, for some rule, more than N arrived in the last W, counting it; at most N + N×t/W pass in any time t, and rejections use up no allowance. |
| FR2 | Using the identity that the existing gateway has checked, each request counts against one client: the user it acts for, else the third-party account that owns its API key, else the caller's own IPv4 address or IPv6 block. |
| FR3 | Operators can set rules for users, accounts or addresses, with W from 1 second to 1 hour, on one endpoint or all together, and another N for named clients; a fixed rule, 1,000 a second over all endpoints, covers every client, named or not (assumed). |
| FR4 | An operator can add, change or remove a rule in one named region without a deploy, in force there within 60 seconds, and can first run it in watch-only mode, which records what it would have rejected and rejects nothing. |
| FR5 | A rejected client gets a 429 naming the limit it hit and a wait in whole seconds, at most the longest W of the rules the request matches, after which the same request passes unless the client got another through meanwhile or a rule changed. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** At peak the busiest region checks 500,000 requests a second from 10 million clients active in an hour, each request against 3 of 1,000 rules, the fixed one included, on about 100 gateway servers (assumed). |
| NFR2 | **Latency.** At that peak the check adds, in the gateway server, at most 5 ms to 99% of requests in any minute, and no request waits for it longer than 20 ms (assumed). |
| NFR3 | **Accuracy.** As an exception to FR1, a client that sends more than its limit may get 10% more through than FR1 allows, or one request if that is more, including what NFR4 lets through (assumed). |
| NFR4 | **Failure.** When the limiter can't answer within 20 ms, the request passes, as an exception to FR1 that counts toward NFR3's 10%, unless the client is over its limit on the count that its gateway server keeps itself, or that server has been told so. |
| NFR5 | **One failure at a time.** At NFR1's peak, every row holds during any one of EC1 to EC3, but for the exceptions it names; whatever else fails in the limiter, FR1's "rejected only if", NFR2's 20 ms and NFR4 still hold, though NFR3 may not, except that a rule whose fault shows only after its trial may fail the requests in flight on each server it crashes, or take every server down at once for one restart (assumed), before the change is stopped without an operator. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | One client sends 400,000 requests a second on top of NFR1's peak: NFR3 still holds for it, and NFR2's 5 ms for all other clients, measured without its requests. |
| EC2 | A machine or zone that holds counts fails, dead or too slow, or an operator restarts, replaces or adds such machines, one at a time and at most once an hour for any client: as an exception to FR1's maximum, FR5, NFR2's 5 ms and NFR3, NFR4 applies to its clients for at most 10 seconds (assumed), and then their counts restart from zero at most once. |
| EC3 | A rule that can't be applied arrives, or the place where rules are kept is down: every gateway server, one just started included, goes on with the last rules that worked, as an exception to FR4. |
| EC4 | A client ignores its waits and sends more than N requests in every window W: its rule still passes at least half of N per window on average, unless another rule rejects them. |

## Out of Scope

- Shedding total load: behind the gateway.
- Network attacks, password guessing: other defenses.
- Limits by concurrency or cost, billing, longer quotas.
- One limit across regions: too slow (NFR2).
- Internal calls skip the gateway.

## Estimates

All assumed.

- **Asks.** One message, an ask, covers a request's three rules: 500,000/s (NFR1) ÷ 24 machines = 20,800/s each, and 10,100 more under a flood (EC1). An ask takes 20 µs, unmeasured (Appendix); 1 s ÷ 30,900 = 32 µs fills the one core that decides. A second holds a standby.
- **Memory.** 10 million × 4 rows × 100 B = 4 GB: asks set the machine count.
- **Time.** A round trip between zones is 2 ms, 4 behind another ask (NFR2); a second ask at 8 ms returns by 12.

## Proposed Solution

### Overview

This RFC adds a limiter to each gateway server. It asks one in-memory count per client and, after 20 ms, uses its own. A second failure can let clients over limits (NFR5); a rule fault crashes the few on trial, against NFR5, or, late, servers until stopped, together if all meet it (NFR5), or until undone, against NFR5: memory kills, build faults, replaced hosts; NFR2 and EC1 rest on unmeasured times.

Each client has one count machine:

```mermaid
flowchart TB
  clients([Clients]):::external
  operators([Operators]):::external

  subgraph region [Region, three zones]
    gateway("Gateway servers ×100,<br/>limiter library inside")
    rules("Rules service<br/>checks every edit,<br/>tries each set on<br/>a few servers first")
    subgraph counts [24 count machines]
      ma[("Machine A, zone 1<br/>A's primary, Valkey<br/>B's standby and watcher")]:::store
      more[("11 more<br/>pairs")]:::store
      mb[("Machine B, zone 2<br/>B's primary, Valkey<br/>A's standby and watcher")]:::store
    end
    pg[("Postgres<br/>rules, every edit")]:::store
  end

  clients ==>|requests| gateway
  gateway ==>|asks for A's clients,<br/>rules? every 5 s| ma
  gateway ~~~ more
  gateway ==>|asks for B's clients,<br/>rules? every 5 s| mb
  operators -->|rule edits| rules
  rules -.->|rule sets,<br/>every 5 s| ma
  rules -.->|rule sets,<br/>every 5 s| mb
  rules -->|saves| pg

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style counts fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- Blue: servers; green: stores; gray: outside.
- Thick: request path; dashed: rule sets.
- Shown: one pair of twelve.

Deep dives: the Gateway Check, which floods could switch off; the Shared Count, which could refuse good clients.

### API

Callers see `429`, `Retry-After` and `{"rule", "limit", "window_s"}` (FR5), so rule ids are public. Operators call one region (FR4):

- `PUT /v1/rules/{id}`: the rule, named clients' Ns, and `base`, the version edited (none to create); returns `version`. `400`: can't be applied, why; `403`: the fixed rule; `409`, saying which: stale `base`, changed `kind` or `endpoint`, or another change on trial.
- `DELETE /v1/rules/{id}?base=`: `204`, even if gone; `403`, `409` as above.
- `GET /v1/rules?after=`: each rule's last saved text, version, `state`; 100 a page.
- `GET /v1/changes?before=`: every edit, newest first: who, what, `state`, `reason`.

Repeating a rule's latest edit, same `base`, returns its first answer.

### Data model and storage

Requests update one client's counts; servers read all rules.

```mermaid
erDiagram
    COUNT {
        string client PK "u:71, a:9, 4:203.0.113.7 or 6:block"
        string rule_id PK "one more row counts all it asks; a client's rows are one record"
        int run "the machine's present run; a row from another is empty"
        int version "newest seen, with its n, window, mode"
        float used "the bucket, as of used_at; drained and without proof, the row goes"
        time used_at
        time since "arrivals counted from here"
        int arrivals "refused ones too"
    }
    ANSWER {
        string client PK
        string ask_id PK
        list decisions "one per request"
        time answer_by "forgotten then, later copies are dropped"
    }
    RULE {
        string rule_id PK
        enum kind "user, account or address, fixed for the id"
        string endpoint "one, or all, fixed for the id, even after a delete, so a count holds one kind of request (FR1)"
        int n
        int window_s
        enum mode "enforce or watch"
        int version "in the order saved"
        int in_force "the last version that passed its trial and wasn't stopped since; the next set is built from these"
    }
    NAMED_LIMIT {
        string rule_id PK
        string client PK
        int n
    }
    RULE_CHANGE {
        int version PK
        string rule_id
        int base "version edited"
        json body
        string who
        time at
        enum state "trying, stopped, in_force (all use it) or replaced"
        string reason "servers missing, or why it was stopped"
    }
    RULE ||--o{ NAMED_LIMIT : "other Ns"
    RULE ||--o{ RULE_CHANGE : "history"
    RULE ||--o{ COUNT : "one per client"
```

Counts and answers live in Valkey, an in-memory key-value store (NFR2). The client picks the machine, so both change in one step. Rules live in Postgres, a relational database.

### Client Identity

The client is the gateway's checked caller (FR2); an IPv6 block is a /64. People behind one IPv4 address share a limit; a many-user app has no total.

### Gateway Check

A library in the gateway sends one ask at a time per client:

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway server
    participant M as Count machine
    C->>G: request 1
    G-xM: ask 7, request 1, lost on the way
    C->>G: requests 2 to 5
    Note over G: they wait for the next ask
    G->>M: ask 7 again at 8 ms, on another connection
    Note over G,M: no second asks while half go unanswered within 100 ms:<br/>at 24 µs an ask or more, their 41,600/s would<br/>keep a stalled machine busy for good
    Note over M: had it seen ask 7, it would repeat<br/>that answer and count nothing
    M-->>G: request 1 passes
    G-->>C: response to request 1
    G->>M: ask 8, requests 2 to 5
    alt answered within 20 ms of arrival
        M-->>G: 2 and 3 pass, 4 and 5 refused, rule closed
        Note over G,M: a client that asks about over 10,000 requests/s,<br/>as when a flood starts, is refused whole for 100 ms
        G-->>C: responses to 2 and 3, 429 for 4 and 5
        C->>G: request 6
        G-->>C: 429 from memory, no ask
    else no answer
        G-->>C: 429 if an earlier refusal's proof holds or<br/>this server's own count is over, else pass
    end
```

A server's own count, a bucket of N from the first lost answer, refuses no good client (NFR4).

**A flood can't overload its machine (EC1).** A refusal closes its rule on that server until a unit frees. While the client is proven over the fixed rule (1,000 requests, refused or not, in the last second), the closing lasts ten units, 100 ms at least, and the 429 names the fixed rule. Only 1,000 units a second can pass, so any flood makes about ten asks for each (simulated).

**Every wait covers every rule (FR5).** The shared count tells the exact wait, other refusals at least the longest W/N of the request's rules, by when each frees a unit.

### Shared Count

A function Valkey runs uninterrupted decides each ask:

```rust
fn decide(ask: Ask) -> Vec<Decision>;
enum Decision { Pass { would_refuse: Vec<RuleId> }, Refuse(Vec<Refusal>) }
```

**The rule.** `used` drains N per V, which is W minus 25 ms and 0.1%. A request passes if every rule it matches has room, and only then adds 1 to each, so refusals spend nothing (FR1) and a relentless client gets N per V, but for what the fixed rule rejects (EC4). `watch` rules only fill `would_refuse` (FR4).

**No good client is refused.** `used` never exceeds N, so a refusal means at least N passed within V. Asks over 20 ms old are dropped, so those N, and this request, arrived within W. Clocks needn't agree: a server reads its machine's from replies as if they took no time, so errors only drop asks early. A machine that took over, restarted or saw its clock step back counts from zero. The other 5 ms and 0.1% cover slow clocks.

**Two rule versions at once.** A count judges by the newest it has seen, so a change carries it over once (NFR3): a lower N scales `used` down, a higher one keeps it, a new window starts from zero.

### Count Takeover

Machines pair up across zones (EC2):

```mermaid
sequenceDiagram
    participant G as Gateway servers
    participant W as Watcher, beside the standby
    participant B as Standby, on the partner
    participant P as Other primaries
    participant A as Old primary
    G->>W: every second: share of asks to each machine unanswered after 5 ms (late), and after 20 ms
    Note over W: a machine has a bad second, seen from two zones, if<br/>0.2% of its asks go unanswered, or if it is over 1% late while<br/>late asks to its zone's machines are 0.6% of all asks.<br/>3 in the past hour as primary move it, so repeated stalls<br/>count: a dead machine is noticed by 4 s
    Note over W: late as seen from one zone, a slow link, or<br/>in two zones at once: alert only (NFR5)
    Note over W: 0.6%: NFR2 allows 1%, and the other zones' 16 machines,<br/>0.5% late on a normal day, use 0.5% × 16/24 = 0.33%.<br/>0.67% is left, less what the ten worst reports hide: they<br/>are ignored, so a dead link moves nothing.<br/>So one machine alone moves at 12% late, a zone at 2%. If the<br/>zone's gateway servers are as late, NFR2 breaks from 1.4%,<br/>until the load balancer drains them.<br/>0.2%: NFR3 breaks, in simulation, at 0.5%
    W->>B: take over
    B->>P: ask for votes
    Note over B,P: a primary votes once a round,<br/>and a lost round costs 4 s,<br/>so a dead zone's eight<br/>standbys ask 0.2 s apart
    P-->>B: most agree, by 6 s
    Note over B,P: 13 of 24 must agree, so<br/>planned work never gives<br/>one zone 12. A lost zone<br/>leaves two with 12, until<br/>one from each goes home,<br/>one at a time
    B-->>G: new address, by 7 s (EC2 allows 10)
    Note over W: slowness moves the same counts once an hour,<br/>and partners tell each other when: a load that slows both<br/>would bounce them, a fresh allowance each time.<br/>So a partner that slows too holds them for the rest of the hour.<br/>No reply at all for 3 s on end always moves them
    Note over B: counts restart from zero:<br/>one fresh allowance per client
    A->>B: returns as the standby, so no client has two counts
```

**Planned work is a takeover too (EC2).** A tool restarts, replaces or adds one machine at a time. It zeroes only counts an hour old, the longest window, except in two moves after a lost zone or a move off a slow partner.

### Rule Delivery

**A few servers try each set first (EC3):**

```mermaid
sequenceDiagram
    participant O as Operator
    participant R as Rules service
    participant M as Count machines
    participant F as First to ask, for each<br/>zone and gateway build
    participant G as All other servers
    O->>R: PUT or DELETE
    R-->>O: 400 if the gateway's library can't apply it<br/>to a made-up request, else saved
    Note over R,G: without a trial a change takes 10 s, but a rule that<br/>passes this check and crashes on real requests then<br/>takes every server down. Undos get no second path
    R->>M: every 5 s: the set in force, and one on trial,<br/>which adds this change
    F->>M: rules? (every 5 s, and before a new process serves)
    M-->>F: the set on trial, only once:<br/>restarted, it gets the set in force
    F->>M: I served with it for 10 s
    M-->>R: who took it, and who said so
    alt all of them, at least one, say so within 45 s,<br/>but for a zone wholly silent
        R->>M: this is now the set in force
        G->>M: rules?
        M-->>G: the new set
    else one doesn't: a crash, a hang, a replaced server, a rule it can't apply
        R->>M: the rule's old text, ranked above the stopped one<br/>and below any later edit, since a busy count<br/>would go on with the newest it has seen
        R->>O: alert: stopped, and why. If the change was good, save it again
        Note over F: each of the few that crashed or hung did so once: its<br/>requests in flight fail, against NFR5, which excuses only<br/>a fault that shows after the trial
    end
    Note over G: later, in force: a rule's panic is caught (built to unwind,<br/>the default). Any other fault marks the failing thread's rule<br/>or, in code spanning a request's rules, each of them from a set,<br/>in memory that outlives the process. So does a thread held a<br/>second, not a busy server's delay (assumed), and the process<br/>then ends, since a held thread can't be freed: its requests<br/>wait that second and fail, in flight as NFR5 allows. Running out<br/>of memory marks none. The fixed rule came with the build,<br/>so its faults are the build's, until a deploy undoes them
    G->>M: the process, or the next one there, starting with the set in force,<br/>even with Postgres down: skipping a version marked in the last<br/>2 minutes, which then refuses nothing (NFR4), and an alert
    M-->>R: the same version skipped by three servers in a minute
    R->>M: stopped, as above, with no operator (EC3)
    Note over R,G: 2 minutes outlast the stop, which reached every marked server<br/>within 65 s. An unrelated crash in a rule lets that server's<br/>share of a flood past it for 2 minutes (NFR5). A timed fault<br/>downs all 100 servers at once for one restart of 10 to 30 s,<br/>78 with 3 s restarts, as may one set off by requests all see:<br/>the API is down for that restart, as NFR5 allows
```

**A change or undo takes 35 s, or up to 55 while servers crash and restart (FR4).** One refused during another's trial can take 85; a deploy stops 2% to 42% of good changes: pause the deploy.

## Alternatives Considered

### Counting rule

**Chosen:** A bucket that drains N per window.

- **A log of request times.** Pro: never over N. Con: 3.6 million × 8 B = 29 MB a client, trimmed while others wait (NFR2).
- **Calendar windows, or two weighted ones.** Pro: least memory. Con: the first pass 2N at once (NFR3); the second refuse good clients (FR1).

### Where the check runs

**Chosen:** A library in each gateway server.

- **A separate limiter service.** Pro: fits any gateway. Con: a second trip, 4 ms before queueing (NFR2).
- **Servers borrow shares of N.** Pro: few trips. Con: stranded shares refuse good clients (FR1).

### Count store

**Chosen:** Valkey, 24 machines paired across zones.

- **Standbys on machines of their own.** Pro: none holds two primaries. Con: 48 machines, and a lost one costs clients the same (EC2).
- **A replicated database.** Pro: durable counts. Con: each check waits for a second zone (NFR2).

## Failure Modes and Observability

Five failure modes matter:

- **A count machine or zone dies or slows.** Until the standby is back, losing the partner too leaves its clients to servers counting alone; losing a second zone, all clients, until an operator acts. That risk ends about 10 minutes (assumed) after the first zone returns. Clients held on a slow partner are late or counted alone: move them back or, if load slows both, add machines. Drain a slow zone's gateways. Three blips an hour everywhere restart all counts (NFR5). Alert on late asks and held moves.
- **Servers count alone.** With count machines unreachable or, for new addresses, full, a client gets up to 100 times its limit. Alert on own-count refusals and filling memory.
- **Both asks are lost as a flood starts.** A server passes the 80 requests waiting, a second failure (NFR5, Appendix).
- **The address is the load balancer's.** Signed-out callers share a limit. Alert when 429s jump.
- **A valid rule is far too low.** Run `watch` first.

Metrics that track:

- Per rule: refusals, `would_refuse`, roughly how many clients (FR4).
- Time added, second asks, rule versions, `stopped` changes.

## Open Questions

1. **Is a round trip 2 ms at p99, 0.5% of asks late, an ask 20 µs, also beside a second primary, plus 5 per further endpoint?** Current design: assumed. Slower trips end 1-second windows. Over 25 µs, or at 10 per endpoint, a flood can break NFR3 as it starts; 30 µs takes 48 machines.
2. **Are NFR1's load, FR3's 1,000 and a /64 block right?** Current design: assumed. More needs machines; a /56 holds 256 limits.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Shared Count | Function, versions (FR1, FR5, EC4). | none |
| 2 | Load test | Rates, trips, two primaries a machine, a flood over 1,000 endpoints (NFR1, NFR2, EC1, EC4). | Task 1 |
| 3 | Gateway Check | Closing, waits (NFR3, NFR4, EC1). | Task 1 |
| 4 | Count Takeover | Kill or slow a machine or zone, on and off, or from one zone; step clocks; planned work (NFR5, EC2). | Task 1 |
| 5 | Rule Delivery | API; failures on trial; late faults, hosts replaced; undos (FR3, FR4, EC3). | Task 3 |
| 6 | Client Identity | Behind the real balancer (FR2). | **Gateway team** (external, identity) |

## Appendix

**Arithmetic.**

- An ask: a published five-command script, 6 µs, + its message, 11, + 3 guessed = 20.
- Overshoot: the early drain makes 1 ÷ (1 − 0.026) = 1.027 at W = 1 s; at 100N, 1% × 1% of asks missing both answers add 100N × 0.01% = 1%, of NFR3's 10%.
- One zone lost: 16 of 24 primaries can still agree, 13 are needed; eight machines hold two; 67 gateway servers take 7,500/s each, of 10,000 (assumed).
- Flood start: 400,000/s ÷ 100 servers × 20 ms = 80 requests waiting on each. At 0.1% message loss, 0 of 400 simulated starts broke NFR3; at 1%, 28, at worst 3.0 times the bound.
- New addresses in a flood: 400,000/s × 400 B = 160 MB/s, 6.7 a machine: 1 GB fills in 150 s.
- Rule change: 5 s to publish + 5 to ask + 10 of use + 5 to collect = 25, + 10 for all = 35. Limit: 45 + 10 = 55; 45 − 25 = 20 to restart.

**Asks and refusals.**

```rust
struct Ask { id: AskId, client: ClientKey, answer_by: MachineTime,  // from replies
             requests: Vec<(Vec<RuleLimit>, u32)> }  // same rules: sent once, with how many
struct RuleLimit { rule: RuleId, version: Version,  // 42 < 42 stopped < 43
                   n: u32, window: Duration, mode: Mode }
struct Refusal { rule: RuleId, version: Version, wait: Duration, pause: Duration }
```

Every answer says how long proof lasts: under a second, so no pause outlasts a wait. Closings and proofs run from the ask's sending, so they end early; the wait runs from the answer, so it is never short. Servers ignore a closing older than their rule.

## References

- [Valkey: Cluster specification](https://valkey.io/topics/cluster-spec/), how machines agree on a takeover and an old primary returns.
- [Valkey: CLUSTER FAILOVER](https://valkey.io/commands/cluster-failover/), a takeover that doesn't need the primary.
- [Valkey: Functions](https://valkey.io/topics/functions-intro/), the uninterrupted step the count relies on.
- [Valkey: Benchmark](https://valkey.io/topics/benchmark/), what a message costs, and one core a process.
- [Redis issue 10981](https://github.com/redis/redis/issues/10981), a five-command script measured on the store that Valkey was forked from.
- [Azure: Availability zones](https://learn.microsoft.com/en-us/azure/reliability/availability-zones-overview), one cloud's 2 ms target between zones.
- [Cloudflare: Counting things](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/), the two-counter estimate and remembered verdicts.
- [Google Cloud incident, June 12, 2025](https://status.cloud.google.com/incidents/ow5i3PPK96RduMcb1SsW), why a rule is tried before it is saved.
- [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585.html), status 429.
- [RFC 6177](https://www.rfc-editor.org/rfc/rfc6177.html), the IPv6 blocks sites are given.
- *System Design Interview*, vol. 1, the rate limiter chapter, the usual counting rules.

