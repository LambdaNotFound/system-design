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

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The count rule never refuses a request unless more than N arrived in the last W, and gives at most N + N×t/V from answered asks, V = W − 25 ms − 0.1% of W | The proofs in Shared Count, from FR1 and NFR2's 20 ms: a refusal at T needs `used` > N − 1; `used` rises only by passes and drains at most N in V from at most N; an ask is applied at most 20 ms after arrival, plus 5 ms and 0.1% for clocks that run slow | inferred |
| A flood over many endpoints broke the design as it stood in round 1 | The round 1 simulation, 12/30/26: the protocol rewritten with a machine that serves one ask at a time beside 33,300 asks/s of other clients, 20 µs an ask and 5 µs for each further endpoint in it, clocks up to 1,000 s apart, delays made up as before. 400,000 requests/s over 50 endpoints of 10/s: 29,100 asks/s, and the flooding client itself got 5,318 a second through on limits that add up to 500, because its asks went unanswered. This confirms R1-1 and is worse than it says | observed |
| Pauses of ten units, backed by proof for the fixed rule, hold NFR2, NFR3 and EC4 however many endpoints are flooded | Same simulation, 6 s a case, at 400,000, 50,000 and 5,000 requests/s over 1, 8, 20, 50, 98, 100, 400, 800 and 998 endpoints with limits of 1/s, 10/s, 100/s and 60 a minute, some beside 400 or 2,000 requests/s to an endpoint without a limit: at most 10,109 asks/s (998 endpoints, 50,000 requests/s), 0 wrong refusals, NFR3 held in all 15 cases, and the fixed rule passed at least 518 a second, or all that the endpoint limits allow. Others' asks late on that machine: at most 1.73%, which is 1.73% × 6.7% = 0.12% of all requests. (33,300 + 10,100) ÷ 50,000 = 87% | observed |
| The pauses hold at 24 machines, also when an ask costs more than assumed | The round 2 simulation, 12/31/26: the round 1 one beside 20,800 asks/s of other clients, the same 15 floods, 6 s a case. At 20 µs an ask: at most 10,180 asks/s, NFR3 held in all, 0 wrong refusals, others' asks late on that machine at most 0.21% (0.4% in the worst second). At 30 µs: NFR3 held in all, late at most 5.9%, which is 5.9% × 4.2% = 0.25% of all requests | observed |
| An ask may cost 32 µs before a flood fills its machine; with 15 machines it was 23 | 1 s ÷ (20,800 + 10,100) = 32 µs; 1 s ÷ (33,300 + 10,100) = 23 µs. At 20 µs the flooded machine is 62% busy, against 87% | inferred |
| A flood's start holds NFR3 up to 25 µs an ask, or 7.5 µs a further endpoint; past that, more machines help | The round 2 simulation, 30 starts each over 50, 98, 400 and 998 endpoints, 0.1% of messages lost, starts out of 120 that broke NFR3. 24 machines: 0 at 20 µs an ask with 5 or 7.5 a further endpoint, 0 at 25 with 5, 3 at 30 with 5, 6 at 20 with 10, at worst 1.97 times the bound; the last breaks none of 120 when no message is lost, so it takes a lost message and the queue together. At 20 with 10: 29 with 15 machines, 6 with 24, 1 with 36, 0 with 48. At 30 with 5: 1 with 36, 1 with 48, about what two lost messages alone cause. This confirms R2-2: round 1's "whatever the machines" was wrong | observed |
| A cap alone, or longer pauses alone, is not enough | Same simulation. A cap of 5,000 asked requests/s that closes the client: 252 a second passed where the fixed rule allows 1,000, which breaks EC4. Pauses without the cap: starts over 400 endpoints broke NFR3, 14,860 requests passed unanswered. Pauses backed by each rule's own proof: 617 of 899 requests sent again after their wait were refused, which breaks FR5 | observed |
| Over the fixed rule is a sound reason to refuse on any endpoint | FR1: a request is rejected only if, for some rule, more than N arrived in the last W, and the fixed rule matches every request. Refusing above 10,000 asked requests/s needs a count of 1,000 that drains 10,000/s to be full, so 1,000 arrived within 0.1 s and the client stays over for 0.9 s more, longer than the 100 ms | inferred |
| A pause needs its proof | Same simulation, two bursts that end just over 1,000/s, then one request 50 to 95 ms after the last refusal: 17 of 271 refused, all rightly; without proof all 271, 171 of them wrongly | observed |
| Every wait is long enough with the new pauses | Same simulation, no loss, refusals from memory and from the shared count, three pairs of rules and 60 flooded endpoints: 0 of 979 requests sent again after their wait were refused, and no wait was over the longest W | observed |
| EC4 with the new pauses | Same simulation, ten floods of 1.05 to 500 times the limit, over 100 servers and over 1: lowest average 0.86 N (1/s), all others at least 1.0 N | observed |
| Refusals are sound whatever clocks say | Same simulation, bursts of N at a window's edge. Servers' clocks up to 1,000 s off: 0 of 110,646 good requests refused. A takeover of 0.5 s with the new clock 1 s or 50 ms behind, 5 ms behind, or 1 s ahead, counts from zero: 0 of 352,000 refused; with copied counts, 19,905 at 1 s behind and 416 at 50 ms. This confirms R1-3. Bursts over the limit: 0 wrong of 304,446 refusals | observed |
| 0.1% covers a clock that runs slow | Same simulation, a machine's clock 500 parts in a million slow, 1,000 an hour at the window's edge: 0 of 18,000 refused, 9 without the 0.1%. That clocks stay within that rate is assumed; Task 4 measures it | observed |
| A server whose first clock reading came over a slow link must still get a better one | Same simulation: when late asks were dropped without a reply, such a server passed requests unanswered until its next reading. So a dropped ask is answered with the machine's time, and the best reading of the last 10 s counts | observed |
| A server that loses both asks as a flood starts breaks NFR3 on a small limit | Same simulation, 400 starts at 400,000/s a case. On 100/min: 0 at 0.1% message loss, which puts it under about 1 in 130, 28 at 1%, the worst at 3.0 times the bound. Spread over 50 endpoints of 10/s: 1 at 0.1%, 62 at 1%, the worst 2.8 times | observed |
| Rule changes that reach all servers within 5 s, as round 1 had them, refuse nobody wrongly | The round 1 simulation, every server changing at its own moment within 5 s, N of 100 to 50, 50 to 100, 100 to 10, W of 60 to 10 s and back, and three changes 3 s apart, 80 runs each: 0 wrong of 138,437 refusals, 0 of 66,010 good requests refused, one carry-over a change, and every count ended on the text saved last | observed |
| A machine that keeps stalling briefly is moved | A simulation of an hour of reports, 30 runs a case: silent 2 s in every 20 is moved by 21 s, 1 s in every 12 by 25 s, 1 s in every 300 by 601 s, 0.1 s a minute by 121 s, each after at most 3 bad seconds; the old line, 3 in 20 s, moved none of them. Not moved in any run: 1% late with 0.01% unanswered, 0.04% unanswered with 6 dead links, a slow link seen from one zone, and 1 s twice an hour, whose 2 s stay inside EC2's 10 | observed |
| A set that crashes or hangs servers stops at the first few, whatever the build, also when a crashed server is replaced | A simulation for checkpoint 6, 12/31/26, of the rollout alone: 100 servers, 3 zones, a server asks every 5 s and before it serves, the rules service collects every 5 s and publishes every 5 s on separate timers, a crashed server is back after 3 s, 300 runs a case. A crash 0, 2 or 8 s after a server takes the set, a crash at once with a zone lost, a server replaced 60 s later by one that knows nothing, a hang at once or after 8 s, a rule that can't be applied, by all or by one build, and a crash of only the old or only the new build of a half-done deploy: stopped in all 3,300 runs, at the first look after 45 s, so by 50.1 s, with at most 3 servers crashed or hung. When the machine that hands out the set dies in the trial, and the next one knows only what was published: stopped in all 300, at most 6 crashed. If a missing yes doesn't hold the set back, all servers took it in all 300 | observed |
| A fault the trial catches fails requests on the few, against NFR5 as amended | The row above: at most 3 servers crashed or hung, 6 when the machine that hands out the set dies, and at most 6 in a deploy (the deploy row below). A restarted process gets the set in force (Rule Delivery), so each crashes once. Each crash fails the requests in flight there, and a crashed server passes nothing, so NFR4 breaks for them; Amendment 01/01/27 excuses only "a rule whose fault shows only after its trial", so these stay against NFR5, named, not closed. A process of its own for rules would close it. A3.1-1 | inferred |
| A good set is in force for all within 60 s (FR4), also with a zone or a count machine lost | Same simulation: by 30.0 s, also in a half-done deploy; with a zone lost 2 to 30 s after the save by 35.4 s; with the count machine that hands it out dead by 30.3 s; none stopped in 4,500 runs | observed |
| An undo with a trial ends a crash loop within 60 s | Same simulation. The set in force crashes a server 0.5, 5 or 20 s after it takes it, or at random every 5, 20 or 300 s, and a server is back after 3, 10, 15, 20 or 25 s: every server on the undo in all 9,000 runs, by 35.4 s, none stopped; with a zone lost as well, all 600 by 35.4 s. When a restart takes 30 s, over the 20 s of room, 41 of 300 undos were stopped in the 0.5 s loop, and the operator has to save again. A server that crashes on the old set before it asks holds no place among the first, so it counts against nothing | observed |
| A process that starts has to ask again before it serves, and may then be one of the first | Same simulation: if starting processes get only the set in force, an undo was stopped in 300 of 300 runs of the 0.5 s loop, since no process lives to its next ask. A process loads the set in force first, and keeps it when the new one can't be applied. It is handed the set on trial only while no server of its zone and build has had it | observed |
| One first server per zone and build, not per zone with the builds spread over them | With one per zone, the only server that tries a build can be in the zone that is lost. Then either that build takes the set untried, or a good set is stopped. With one per zone and build, another zone still has one. The price is 6 first servers, not 3, during a deploy | inferred |
| A deploy that overlaps a trial often stops a good set, and passes none untried by a build that is running | Same simulation, a deploy of 0.2, 1, 5 or 20 servers a second that starts 0 to 30 s after the save. A good set: stopped in 5, 24, 94 and 126 of 300, else in force by 48.9 s. A set that crashes both builds: stopped in all 1,200, at most 6 servers crashed. A set that crashes only the new build passes when the deploy starts after the trial, in 680 of 1,200 runs: that build then starts on a set already in force, which its own deploy has to notice | observed |
| A fault that shows after the first servers' 10 s passes the trial, and without a skip crashes servers until it is undone | Same simulation: at 12 and 20 s, passed in all 600 runs, up to 79 of 100 servers down at once; at random every 30 s, 107 of 300 passed; every 5 s, 1 of 300. V1-1 | observed |
| With the skip, a late fault crashes each server at most once and is stopped with no operator, if crashed processes restart on their host | A simulation for V1-1, 01/01/27, of the time after a set is in force, rerun for V1.1-1 the same day with skips that end 2 minutes after the mark: 100 servers take it over 5 s, ask every 5 s and at start, the rules service collects and publishes every 5 s on separate timers, a stop on three servers' skips in a minute, 300 runs a case. A fault 0.5, 12 or 20 s after a process takes the set, or at random every 5, 30 or 300 s, restarts of 3, 10, 20 or 30 s, and hangs that end the process after 1 s: stopped in all 300 of every case, at most one crash a server; all servers on the old text by 18 to 98 s from the set's start, the longest for rare hangs with 30 s restarts; the old text reached every marked server at most 64.4 s after its mark, so no skip ended first. Caught panics: no crash, all on the old text by 40 s. Half the crashed hosts replaced: stopped in all, at most 2 crashes a server. All replaced: never stopped, up to 10 crashes a server in 300 s, as without the skip. The pass-1 run, with skips that never end, gave the same but 93 s and 3 crashes. The rules service and counts were not modelled, only the rollout. Script: /tmp/v1sim2/sim3.py, outside the repository | observed |
| A timed late fault downs nearly every server at once | Same rerun, the most servers down at the same moment: a fault 0.5, 12 or 20 s after taking the set, all 100 with restarts of 10, 20 or 30 s, 78 with 3 s; at random every 5 s, 92 to 100, or 53 with 3 s. Servers take the set within 5 s of each other, so a fault a fixed time later strikes them within 5 s, and a restart longer than that overlaps them all. A fault set off by a kind of request that starts at one moment and reaches every server is the same case, inferred, not simulated. Each crash fails the requests in flight there. Amendment 01/01/27 to NFR5 allows both, the failed requests and the one restart, since each server crashes once before the stop (the row above), and the brief's Problem Statement, amended 01/01/27, excepts that one restart. V1.1-2, A3, A4 | observed |
| A rule fault too rare to mark three servers in a minute takes longer to stop and crashes servers again after their skips end | Same rerun, an hour, 100 runs a case, restarts of 10 or 30 s. At random every 1,200 or 3,000 s a server: stopped in all, by a median of 45 to 120 s, at most 2 crashes a server. Every 6,000 s: stopped in all, median 266 to 286 s, 7 crashes an hour, at most 3 a server. Every 30,000 s: stopped in 10 of 100 within the hour, 12 crashes an hour, at most 3 a server. Skips that never end gave the same stops and rates but one crash a server, at the cost of V1.1-1. A stop of four servers, tried to make false stops rarer, stopped every 6,000 s only at a median of 902 s, 21 crashes an hour, so three stays. Every crash alerts. Script: /tmp/v1sim2/rare.py | observed |
| Skips that never end lose the fixed rule | At 33 unrelated crashes a day naming it over 100 servers (the row on unrelated crashes), a server is marked 0.33 times a day: 1 − e^(−0.33 × 3) = 63% of servers within three days, 90% within a week. Its version never changes, so each would skip it for good, and the flood defense (Gateway Check) with it, which breaks EC1. This confirms V1.1-1 | inferred |
| The fixed rule is never marked | Its text is set by FR3 and the API refuses an edit to it (`403`), so no rule set changes it, and evaluating it reads no other rule. A fault there comes from the build or from a request, not from a set, so marking it would only switch off EC1's defense. Such a fault loops until a deploy undoes it, as any fault in the build does. A fault in code spanning a request's rules marks the rules of that request that came in a set, and marks nothing when the fixed rule is its only one | inferred |
| A caught panic contains only an unwinding panic; the default build unwinds | "This function *only* catches unwinding panics, not those that abort the process", https://doc.rust-lang.org/std/panic/fn.catch_unwind.html; the panic strategy is chosen with `-C panic`, and "The default for most targets is `unwind`", https://doc.rust-lang.org/reference/panic.html. Both read 01/01/27. That the gateway keeps the default is assumed | observed |
| The failing thread can mark its rule, but a kill from outside can't be caught | A signal from "a specific machine-language instruction that triggered a hardware exception (e.g., SIGSEGV ...)" is thread-directed, and "SIGKILL and SIGSTOP cannot be caught, blocked, or ignored", https://man7.org/linux/man-pages/man7/signal.7.html, read 01/01/27. So a handler on the failing thread names its rule; a memory kill, which is SIGKILL, names none, and its crash loop still waits for an undo. A hang is marked by time instead: at a second, not 20 ms, so that a thread a busy server delays is not taken for one. A thread can't be stopped from outside without ending the process, so the watcher that marks it then ends the process, and the next one skips the rule; the held requests wait that second, over NFR2's 20 ms, and fail with the process (V1.1-3), read as requests in flight that amended NFR5 lets a crash fail (A3). A memory kill's loop, a replaced host's and a fault in the build are not stopped without an operator, so they stay outside that exception. That an abort or a stack overflow reaches such a handler, that a mapped page outlives the process, and that no busy server holds a thread a second, is assumed; Task 5 | inferred |
| Crashed processes restart on their host | That the gateway's platform does so is assumed. Where it replaces the host, the next process has no mark, so only the trial and the operator's undo remain, as before V1-1 (the row above) | assumed |
| Unrelated crashes rarely stop a good change | At one crash a server a day (assumed) and a rule in at most a third of a request's rule time, 100 ÷ 3 = 33 crashes a day name that rule; three in a minute: 33 × (33 ÷ 1,440)² ÷ 2 = 0.009 a day, one in 112 days, an alert and a save again. Since V1.1-4 a crash in code spanning a request's rules marks each of them, so a rule in nearly every request can be named by every crash in the limiter, 100 a day at worst: 100 × (100 ÷ 1,440)² ÷ 2 = 0.24 a day, one in four days. The real share is between the two; Task 5 measures how often crashes land in the limiter at all. One server's unrelated crash skips a rule there for 2 minutes, with an alert: 33 × 2 ÷ 1,440 = 4.6% of the time one server skips a given rule, 14% at the worst 100 a day. A flood then gets that server's share past it, about 1% of what the fixed rule passes, which breaks NFR3 for a small limit: a second failure beside EC1 (NFR5). The fixed rule is never skipped, so the flood defense holds | assumed |
| A request that faults every text of a rule is not contained | It is a fault in the build, set off by a client, not by a set: each stop puts back an older text, a new version, which the request faults again, so servers crash once a version until a deploy. The pass-1 row said such a rule "stays skipped"; that was wrong even then, since a put-back is a new version. Without the skip it crashed servers without end too. Not simulated | inferred |
| A change is in force within 35 s, and never later than 55 | 5 s to publish + 5 to ask + 10 of use + 5 to collect + 5 to publish + 5 to ask = 35. The time limit runs from the save: 45 + 5 + 5 = 55, inside FR4's 60. A zone lost just before its yes, at 20 s, counts as silent after 10 s and is seen within 5 more: 35, inside 45. The 5 s steps and the 45 s are this design's choice | inferred |
| A change refused because another is on trial can wait 50 s | A trial ends at the first look after 45 s, so by 45 + 5 = 50; the change then takes its own 35. FR4's time is read as running from the save. Adding such a change to the next set would save it at once and break FR4: 50 + 35 = 85 s | inferred |
| Unrelated crashes stop few good changes | At one crash a server a day (assumed), only the first servers count, and only until their yes: 6 × 10 s ÷ 86,400 s = 0.07% of changes | assumed |
| A longer mix of two texts refuses nobody wrongly | The counting simulation of round 1, with three first servers on the new text within 10 s and the rest at 35 to 40 s, 60 runs a case, N of 100 to 50, 50 to 100, 100 to 10, 100 to 1, W of 60 to 10 s and back, 1% loss: 0 wrong refusals, 0 of 72,104 good requests refused, one carry-over a change, every count ended on the new text. Waits told while both texts were in use, 100 to 10/min beside 1 in 20 s: 0 of 142 refused again | observed |
| A stopped text must be outranked by the old one | Same runs, the first servers crashing up to 10 s after they take the text, their memory lost. With the old text sent again above the stopped one: 0 wrong, 0 of 72,104 good requests refused, two carry-overs at most, no request judged by the stopped text once the old one was back, and what a client sending 10/s got through during the change stayed under one allowance plus the rate of the looser text (at most 0.89 of it). Without it, a client that never pauses stayed on the stopped limit to the end of the run, in 55 or 56 of 60: 0.49 of its N after 100 to 50, 0.01 after 100 to 1, which breaks EC4. 200 runs of 2 to 5 random edits 3 to 60 s apart, a third of them crashing: 0 wrong of 163,171 refusals, 0 of 8,978 good requests refused, every count ended on the last text in force; without it, 60 runs ended wrong | observed |
| The N = 1 rule's excess in those runs comes from lost or late answers, not from versions | Same simulation, 1/min flooded at 10/s: up to 3.39 times the bound with 1% loss and 5% slow messages and no rule change at all; with none lost or slow, no excess, with or without the change | observed |
| "Refused whole" is already decided before any endpoint is looked at | The round 1 simulation's code: a request over the cap costs nothing for its endpoint. So that order is no cure at 10 µs, where the up to 1,000 requests judged before the cap make the cost: 1,000 × 10 µs = 10 ms. No cure is tested; Task 2 decides whether one is needed | inferred |
| Two spread floods on one machine leave it no margin | 20,800 + 2 × 10,100 = 41,000 asks/s, 82% of the assumed 50,000, but over what 25 µs an ask allows. EC1 is one client, so no row breaks | inferred |
| Remembered answers stay few | 20,800 asks/s × 25 ms = 520 a machine | inferred |
| Standbys on the partner need 24 machines, standbys of their own 48, shared empty spares 36 | A process decides on one core: 62% busy at most (30,900 × 20 µs), so a second core is free for the partner's standby. A lost zone takes 8 of 24 machines and a third of the spares; two zones' spares must be 8 or more, so 4 a zone, 12 in all; 24 + 12 = 36. Spares were the rival until this pass, for being fewer; now they are more, and only a machine's own replica can be voted in | inferred |
| One Valkey process decides on one core, and several may share a machine | "Valkey primarily operates as a single-threaded server from the POV of commands execution ... users should consider running multiple Valkey instances in parallel", https://valkey.io/topics/benchmark/; "You can also start multiple instances of Valkey in the same box and combine them into a cluster", https://valkey.io/topics/faq/; I/O threads are off by default, the sample configuration at https://github.com/valkey-io/valkey/blob/4fbab5740bfef66918d6c2950dd2b3b4e07815a2/valkey.conf#L1317. All read 12/31/26 | observed |
| A standby is not idle: it copies its primary's writes | A script's effects are replicated, https://valkey.io/topics/lua-api/, read 12/31/26; that a function's are too is inferred. Two writes an ask at 2.5 µs each (the benchmark's figure for 16 in one message) = 5 µs × 20,800 = 10% of its core, 15% under a flood. Its copy takes 167 MB more | assumed |
| What losing one machine takes, with standbys on the partner | One primary, 1/24 = 4.2% of clients, and the partner's standby, whose loss costs no client anything until a second failure. The partner then runs two primaries on two cores, 42% busy each, one at 62% under a flood (EC1). When it holds two and dies, both go back to the first machine: 8.3% of clients, still one takeover of at most 7 s | inferred |
| What losing one zone takes | 8 primaries, a third of clients, and 8 standbys. Twelve pairs, four between each two zones, so the eight takeovers fall on eight different machines, four in each other zone, and no machine holds more than two. 16 of 24 primaries are left to vote, 13 needed. The eight other machines keep one primary each. Eight primaries have no standby until the zone is back: a second failure (NFR5). The same as with standbys on machines of their own | inferred |
| With 12 primaries in one zone, losing that zone ends the voting | 24 ÷ 2 + 1 = 13 needed, 12 left; a replica needs votes "from the majority of primaries", and primaries that can't reach most of the others stop taking writes, https://valkey.io/topics/cluster-spec/, read 12/31/26. So the other half of the counts stops as well, and an operator has to force the takeovers. This held before this pass, with 48 machines too, and wasn't named. All clients are then on servers' own counts, up to 100 times a limit, until the operator has acted; good clients are still not refused. After a lost zone the exposure lasts as long as the zone is away, and then until one primary from each other zone has moved home, which leaves 11 and 11, and 13 to vote whichever goes. If one zone's go first it takes 5. Counted for every order of the moves, 12/31/26. Two moves of 5 minutes each (assumed) = 10 minutes; under the one-hour rule alone it was up to an hour more | inferred |
| Elections hold for up to 11 primaries lost at once, asked for 0.2 s apart | The simulation of votes, rerun 12/31/26 with 24 primaries, 13 votes needed, 2,000 runs a case: 2, 8, 9, 10 and 11 lost: no lost round, the last won after 0.2, 1.4, 1.6, 1.8 and 2.0 s. 12 lost: never won. The turns count the primaries that the zone holds now, not its first eight | observed |
| A slow machine that holds two primaries moves before it breaks NFR2 | The simulation of reports, 12/31/26, zones holding 12, 12 and 0, 60 runs of 60 s a case: 5% late, 0.88% of all requests: never; 5.5%, 0.92%: both moved in all, by 26 s; 6% and more by 3 s; at a normal 0.5% never | observed |
| Only a machine's own replica can be voted in for it | "A replica starts an election when" its primary is in FAIL state, and all replicas of that primary may stand, https://valkey.io/topics/cluster-spec/, section Replica election and promotion, read 12/30/26. The replica copies data as a side effect, which this design ignores | observed |
| 4 GB of counts, 167 MB a primary | NFR1: 10 million clients × 4 rows (3 rules, and one for all a client asks) × 100 B (the size is assumed, from `design_docs/rate-limiter/scoping-record.md`) = 4 GB; ÷ 24 = 167 MB | assumed |
| 20 µs an ask, and 5 µs for a further endpoint | No published figure for a function like this one was found on 12/31/26, and none was measured here. The estimate: a script of five commands (two `HSET`, two `EXPIRE`, one `PING`), executed, not loaded, 176,460 a second, 5.7 µs each, on Redis 7.2.3, one thread, a Linux machine, 10 to a message, https://github.com/redis/redis/issues/10981#issuecomment-1806737187. An ask runs about as many commands, on more data: read the client's record, write it, write the answer, let both expire. Its message comes on its own: 13.5 µs for a SET alone less 2.5 µs with 16 to a message = 11 µs, https://valkey.io/topics/benchmark/. 5.7 + 11 = 16.7, which leaves 3.3 for the logic, a guess. The two figures come from two machines. Valkey 7.2.4 is a fork of Redis 7.2.4, https://valkey.io/topics/migration/. All read 12/31/26. The figure used until round 3, 69,881 a second for "a script that does one SET", is for `SCRIPT LOAD`, which doesn't run the script, https://valkey.io/commands/script-load/ (R3-1). Task 2 measures the real function before the machines are bought | assumed |
| What a wrong 20 µs costs | The flooded machine stays 62% busy (30,900 × 20 µs) if there are 500,000 ÷ (0.62 ÷ cost − 10,100) machines: 24 at 20 µs, 34 at 25, 48 at 30, 93 at 40. At 0.62 ÷ 10,100 = 61 µs no number is enough, because the flood alone, on its one machine, takes all of that. So the 24 hold as they are up to 25 µs, a quarter over the estimate, and more machines cover it up to about twice the estimate. The flood starts at 30 µs were simulated with 36 and 48 machines (the row above on a flood's start) | inferred |
| Not tested | The takeover limit together with votes, reports or counts, the news between partners, the two early moves home in a run with counts, the cost of an ask, two primaries on one machine, whose cores share memory, a network card and the kernel's work (that they don't slow each other is assumed, Task 2), a standby copying under load, the tool for planned work and adding a machine, more than one count machine in the counting simulation, a real election, a version change during a takeover, a full memory, a clock that steps back while a machine runs (it takes the same path as a takeover), a flood during a takeover with the new pauses, the watchers and the counts in one simulation, a slow zone in the middle of a flood, a zone that is slow while 12 primaries sit in it, a normal day that is really over 0.5% late, adding machines, the rules service's restarts, also in the middle of a trial, and its Postgres transactions, Postgres down during a trial, count machines that disagree on what to hand out, the counts while an undo has its trial and servers crash (how versions rank hasn't changed), a stopped create, a delete during a crash loop in the counts, FR5's waits during an undo (a rule changed, which FR5 exempts), the extra load on the servers still up in a crash loop, crashes that one kind of request sets off, but for the 0.5 s loop, a hang of only the part that serves requests, a change to a named client's N alone, the rollout and the counts in one simulation, `watch` with the new pauses, a machine slightly slow for one zone only, the estimate of distinct clients, real clocks, one crash marking two rules of a request (a good one may then be stopped beside the bad one), a fault set off by a kind of request after the trial, how long a server's unrelated crashes leave a rule skipped in a real fleet, and the limiter's own processing time. The network delays and the costs of an ask are made up, so its latencies are no evidence for NFR2 | observed |
| The first draft's rule, run as a whole protocol: 0 wrong refusals and 0 broken waits | The first simulation, run for round 0, 12/30/26: 100 gateway servers, one count machine, one-way delay 0.2 ms plus an exponential mean of 0.3 ms, 5% or 10% of messages up to 30 ms slower, up to 2% lost. "Wrong" means that at the moment of refusal no matched rule had more than N arrivals in the last W, refused included. Clients inside their limits, with bursts of N at a window's edge, on 1,000/s, 10/s, and 10/s with 100/min at once: 0 refused of about 238,000. Bursts over the limit: 0 wrong of about 303,000 refusals, and at most 1.088 times FR1's bound or one request over it. FR5: 740 refused requests sent again after their wait, with nothing passed in between: all passed | observed |
| The 25 ms of grace is needed | Same simulation, 60 runs of 12 bursts of 1,000 on one server, rule 1,000/s, 10% of messages slow: with the grace 0 of 720,000 refused, also when asks are accepted 5 ms late; without it 595 good requests refused | observed |
| Refusals must not spend another rule's allowance | Same simulation, 10/s on search with 90% of a 200/s flood, and 1,000/min on everything: 101% of the second limit passes; if refused requests are charged, 21%, which breaks EC4 | observed |
| A client that never stops keeps at least half of N per window on average | Same simulation, floods of 1.05 to 400 times the limit on 1,000/s, 10 times on 10/s, 5 times on 1/s, 1.1 times on 100/min, and two rules at once: the lowest average was 0.85 N (1/s), all others 1.0 N or more. Single windows of the 1/s rule could be empty; EC4 speaks of the average | observed |
| Once a server holds proof, a lost answer passes nothing | Same simulation: 5,000 requests/s for 10 minutes on 100/min, 1% loss: 0 passed unanswered, 41 refused at step 4 | observed |
| Outage behavior | Same simulation, machine silent for 6 s, then counts from zero: 0 wrong refusals and no wait over 20 ms. A flood of 100,000/s that starts during the outage on 100/min passed 10,900, the most NFR4 allows: 100 servers × (100 + 9 refilled in 5.5 s) = 10,900 | observed |
| Carry-over when N changes | A second simulation, one bucket, no delays, 400 runs per case, 100 to 50, 50 to 100, 100 to 10, 100 to 1,000: scale down and keep up gave 0 wrong refusals; keeping `used` when lowering gave 13; scaling it when raising gave 210 and 1,182. Changing W was not simulated; an empty bucket can't refuse wrongly | observed |
| The two-counter estimate refuses good clients; calendar windows let 78% more than N through at once | A third simulation, one machine, no delays, N = 100, W = 1 s, 200 runs of random bursts: the estimate refused wrongly 30,877 times in 358,054 requests; calendar windows went 78.5 over; the bucket and the log 0 and 0 | observed |
| A second ask must find the first one's answer | The checkpoint-1 simulation, a rewrite of the first one run 12/30/26 with the same made-up delays, remembered answers kept until `answer_by`: good clients on 1,000/s, and on 10/s, 100/min and 1,000/s at once, 2% of messages lost: 0 refused of 110,646 requests, with 4,873 second copies answered from memory. With answers forgotten, 993 good requests refused. D1's case, 100 at once to one server on 100/min, 5% lost, 2,000 runs: 0 refused, against 6,918 | observed |
| The revised protocol still refuses nobody wrongly | Same simulation, bursts over the limit on 1,000/s, on three rules at once, on 1/s, and on 5 per 2 s with 10/s, clocks up to 5 ms off: 0 wrong of 305,128 refusals. EC1 again at 400,000/s with 0.1% loss: 1,721 asks/s and 1.02 times FR1's bound. EC4 again: lowest average 0.86 N (1/s), all others 0.998 N or more | observed |
| Newest version wins: one carry-over a change, no wrong refusals | The checkpoint-1 simulation, with the trial server that round 1 removed: one trial server from the start, the others 15 to 20 s later. 100/min halved under a flood of 200/s: 8.7 passed in the 10 s trial, against 363 if each ask applies its own version, where FR1 allows 100 + 100 × 10 ÷ 60 = 117; window 60 to 30 s: 132 against 1,231. Changes of N 100 to 50, 50 to 100, 100 to 10, and of W 60 to 10 s and back, published and held back, 60 runs each: at most one carry-over a change (two when held back), 0 wrong refusals, 0 of 72,506 requests refused of clients inside the smaller limit | observed |
| A wait from memory or the own count covers every matched rule | Same simulation: a refused client goes silent and asks again after its wait. No loss, refusals from memory and from the shared count, 3 pairs of rules: 0 of 1,299 refused again; if only the closed rule's wait is told, 11 of 249 on 1/min with 100/h. Waits from the own count and from a proof arise only after lost answers: at 20% loss, 60 of 860 were refused again, each because the retry itself got no answer while an old proof held, a second failure (NFR5) | observed |
| A wait is at most the longest W among the request's rules, as FR5 now asks (Amendment 12/30/26) | W/N is at most W in each rule, and W is whole seconds, so rounding up stays inside it. It can exceed the W of the rule named: 1,000/s closed, beside 30 a minute, tells 2 s | inferred |
| One machine breaks NFR3 at 0.5% unanswered | The round 1 simulation, asks that miss both answers at random, seven floods of 10 to 400 times their limit: NFR3 held at 0.2%, and broke in some intervals at 0.5% on 10/s and 1,000/s, at most 1.63 times the bound. It is a matter of one client's machine, so the number of machines doesn't change it | observed |
| The watchers move a slow machine or zone about when NFR2 breaks, and nothing on a normal day | A simulation of reports only, 12/31/26: 100 servers in 3 zones, 208 asks/s each to 24 machines, 8 a zone, the ten worst reports for each machine left out, 60 runs of 60 s a case; others 0.5% late. A zone 1.9% late, 0.97% of all requests: never moved; 2.0%, 1.00%: moved in all, by 13 s; 2.1% by 4 s; 2.2% to 12% by 3 s. One machine alone at 11%, 0.94%: never; 12%, 0.98%: in all, by 16 s; 13% and more by 3 s. A zone 8% late, also on the way in and out, or 0.5% to 6% late by machine: each machine over 1% moved, by 3 s. A dead machine or zone by 3 s. The old line, 10% late, moved no zone between 2% and 8%, which confirms R2-1 | observed |
| Slowness that follows the clients no longer bounces their counts | A simulation of takeovers alone, second by second, 12/31/26, two partners, two hours. Slow on whichever machine is primary: 515 takeovers in an hour as it stood, 1 with the limit; silent 2 s in every 20: 90 and 1; slow 5 s a minute: 60 and 1. This confirms R3-2. One machine slow, silent now and then, or dead: 1 takeover in both, at the same second. A slow machine whose partner dies 20 minutes later still moves. The limit binds only takeovers for slowness, so a machine that turns slow after a dead partner or after planned work moves as before | observed |
| What the limit costs | If the partner turns slow for a reason of its own within the hour, its new clients stay on it for the rest of the hour, unless an operator moves them: a second failure (NFR5). FR1's "rejected only if", NFR2's 20 ms and NFR4 still hold; NFR3 and the 5 ms may not: with every ask to it late, 1 ÷ 24 = 4.2% of requests are, against 1%. The operator's move is a takeover like any other and zeroes counts less than an hour old, so the tool's one-hour rule excepts it. EC2 allows it: it is the operator's first in the hour, unless planned work touched those counts too. The watcher, which holds the move back, is what alerts. If load slows both partners, moving again wouldn't help and would give a fresh allowance each time; it takes more machines, or a cheaper ask. A crash that follows its clients is not limited: each one still moves them, with a fresh allowance, because leaving a dead machine would put them on servers' own counts, up to 100 times a limit. Two machines have then failed (NFR5) | inferred |
| Overload and death can be told apart | A machine with a queue of over 20 ms answers late, with its clock's time, and a dead one not at all. So "no reply at all for 3 s" is silence however late, seen from two zones like the rest. A loss of the news between partners costs one more takeover | inferred |
| Repeated stalls still move a machine, a zone too, and trouble elsewhere doesn't | Same simulation. A machine silent 2 s in every 20, and a zone 8% late 2 s in every 20: moved by 21 s; a zone fully late but answered 1 s a minute, in runs of an hour: by 121 s. Not moved, runs of an hour: 0.5% late, 1% late everywhere, a zone 1.5% late, a link between two zones 60% late, ten servers with dead links, all machines silent once for 1 or 2 s. Not moved, runs of a minute: all machines 2.5% or 12% late, a zone 8% late for one other zone only (1.35% of all requests, which breaks NFR2; the alert covers it, Task 4). Moved, all 24: all machines silent for 1 s three times | observed |
| The 0.6% holds however many primaries a zone has | After a lost zone is back, the other two hold 12 primaries each. The line counts a zone's late asks as a share of all asks, so it doesn't change; the zone then moves at 0.6% ÷ (12/24) = 1.2% late, still over the 1% a machine needs. On a normal day such a zone is at 0.5% × 12/24 = 0.25% | inferred |
| A flood doesn't move its own machine | At 20 µs an ask its worst second was 0.8% late; it takes 12% there. At 30 µs a start's worst second was 7.6%: 7.6% × 30,900 ÷ 510,100 + 0.5% × 7/24 = 0.61%, on the line, but for one second a start and three move it | inferred |
| If a slow zone's gateway servers are slow too, their requests stay late after the takeover | The counts leave the zone, the servers don't: at 8% late in and out, a third of requests keep waiting. The load balancer in front has to drain such a zone; the limiter can't. How late such a zone can be: 5 of 9 asks go to it, from it or both, so 5/9 × 1.4% + 4/9 × 0.5% = 1.0% of all requests, and at 1.8% it is 1.22%, which confirms R3-4. The simulation of reports, 12/31/26, 60 runs of 60 s a case: late in and out at 1.4%, 1.6% and 1.8%, nothing moved; at 2.0% the zone's eight moved in all, by 13 s. With its gateways drained: 1.8% late is 0.93% of all, 2.0% is 1.00%, neither moved; 2.2% moved in all, by 4 s | inferred |
| Eight replicas that ask for votes at the same moment lose rounds; 0.2 s apart they don't | The specification: a primary votes once an epoch, and a lost election is tried again after at least 4 s, https://valkey.io/topics/cluster-spec/, read 12/30/26. The source: a requested takeover skips the random delay, https://github.com/valkey-io/valkey/blob/4fbab5740bfef66918d6c2950dd2b3b4e07815a2/src/cluster_legacy.c#L4585, read 12/30/26. A simulation of votes only, 12/31/26, 16 primaries left of 24, 2,000 runs: at the same moment some election failed every time, 0.2 s apart never, the last won after 1.4 s | observed |
| Second asks can keep a machine slow for good once an ask costs 24 µs | 1 s ÷ (2 × 20,800) = 24 µs. A queue simulation, 12/31/26, 20,800 asks/s, late asks costing the same. At 25 and 30 µs, after a pause of 20, 50 or 200 ms requests were still unanswered 5 s later, when it ended; when servers that missed half of at least 10 asks in 100 ms sent no second ones, the last was at most 570 ms after the pause began. At 20 µs a pause of 200 ms cleared after 1,104 ms without that rule, 360 ms with it | observed |
| A count holds one kind of request, because an id's endpoint never changes | A simulation for checkpoint 2, the one above with endpoints, removals and a changed window told from the count's own window. D4's case: 10 exports, then one search: refused when the endpoint is edited in place, passed with a new id. 600 random runs a case: edited in place, 678 wrong refusals of 29,793, and 226 of 93,175 good requests refused; a new id beside the removed one: 0 of 24,116, and 0 good refused. An id deleted and made again 5 s later with the same endpoint, with N the same or halved, or W a sixth or six times as long: 0 wrong, 0 good refused, at most one carry-over | observed |
| `watch` counts as if in force and refuses nothing | Same simulation, 50/min in `watch` beside 100/min enforced: 0 refused, 2,006 recorded; the same rule enforced refuses 2,006 | observed |
| Each request's three rules share one record on one machine | FR2: each request counts against one client; NFR1: 3 rules a request | inferred |
| A function runs as one step and blocks all other clients meanwhile | https://valkey.io/topics/functions-intro/, read 12/30/26 | observed |
| A replica can take over without its primary, if most primaries agree; the election waits 0.5 to 1 s; an old primary becomes a replica; a primary cut off from most stops taking writes; replication is asynchronous | https://valkey.io/topics/cluster-spec/ and https://valkey.io/commands/cluster-failover/, read 12/30/26 | observed |
| Takeover ends in 7 s | 3 bad seconds and up to 1 s to line up with the reports, 2 s to agree (up to 1.4 s of turns for a dead zone's eight replicas, the rest for votes, assumed), 1 s for servers to learn the address (assumed). None yet; Task 4 measures it | assumed |
| The watcher is needed, and judges by the servers' waits | The specification's failure detection reacts to a node that is not reachable; EC2 also covers one that answers too slowly, which only the servers that wait can tell | inferred |
| About 2 ms for a round trip between zones | Azure "strives to achieve" less than about 2 ms, https://learn.microsoft.com/en-us/azure/reliability/availability-zones-overview, read 12/30/26. It is a target, not a p99, and for one cloud. None yet; Task 2 measures it | assumed |
| The second ask uses another connection | A TCP sender should wait at least 1 s before resending a lost packet, RFC 6298 rule 2.4, https://www.rfc-editor.org/rfc/rfc6298.html, read 12/30/26, so a resend on the same connection could wait behind it | inferred |
| Two misses in a row are 0.01% | NFR2 allows 1% of checks over 5 ms, so at most 1% of asks miss 8 ms; 1% × 1% if they are independent, which a busy machine or link would break | assumed |
| Past 400 servers own counts stop helping | EC1: 400,000/s ÷ 400 = 1,000/s a server, the fixed rule | inferred |
| Counts per region, the fixed 1,000/s, 100 servers at 10,000/s each, 100 B a count | `design_docs/rate-limiter/scoping-record.md`, Evidence and Open questions | assumed |
| Planned work restarts counts from zero, as EC2 allows since Amendment 12/31/26; copied counts would mend most of it, not all | Without the amendment 100 more an hour was over NFR3's 10. The round 2 simulation, a handover of 15 ms, clocks 1 s behind to 1 s ahead, 20 runs a case. From zero: 3 N offered in one window, 2.96 to 2.99 N passed, FR1 allows 2. Copied, times shifted by the clocks' difference as read over a round trip: 2.00 to 2.03 N passed, 0 of 352,000 good requests refused; without the shift, 416 to 19,865 of 80,000 refused with the clock behind on 1,000/s. Not solved: a client that floods while a handover leaves asks unanswered | observed |
| Planned work gives no client two fresh allowances in an hour, and can still restart every machine | The tool zeroes only counts that have run an hour, whether a failure or planned work began the run, and W is at most an hour (FR3), so no window holds two planned restarts. A move off a slow partner within the hour is excepted, as a second failure (the row on what the limit costs), and so are the two moves that end a lost zone's exposure (P47): 2 of 24 sets of counts, 8.3% of clients, may get a second fresh allowance within the hour, one from the failure and one from planned work. EC2 allows each, since its hour binds what operators do, and they run one after the other. An added machine takes clients from the others under the same rule. A schedule of steps, 12/31/26, 5 minutes each (assumed): all 24 machines restarted and all primaries home in 235 minutes, 2 zeroings a client, never 12 primaries in a zone, never three on a machine; without the limit of 11 a zone, 180 minutes and up to 16 in one | observed |
| Valkey can hand a machine's keys to its replica without losing a write; a new function needs no restart | https://valkey.io/commands/cluster-failover/, read 12/31/26: the primary stops processing, the replica catches up, then takes over. https://valkey.io/topics/functions-intro/, read 12/31/26: `REPLACE` overwrites a library in one operation; that it leaves the counts alone is inferred, since the page doesn't say. Round 2 names a new function among what zeroes counts; only one that changes the rows' form would | inferred |
| Beside a flood, a small limit can pass under half of N | Round 2's review simulated a 1/s rule asked 1.05 times a second beside a 400,000/s flood: 0.24 N passes, because the fixed rule's rejections close it on each server for ten units. Not rerun here. EC4 excepts what another rule rejects | inferred |
| Cloudflare estimates with two counters, assumes a constant rate in the last period, and remembers verdicts on each server | https://blog.cloudflare.com/counting-things-a-lot-of-different-things/, read 12/30/26 | observed |
| Handing out shares strands what a node doesn't use | `concepts/optimistic-concurrency-control.md:66` | observed |
| A policy with blank fields, replicated worldwide in seconds, crashed Google's quota checks | https://status.cloud.google.com/incidents/ow5i3PPK96RduMcb1SsW, read 12/30/26 | observed |
| 429 means too many requests and may carry `Retry-After`, a whole number of seconds | https://www.rfc-editor.org/rfc/rfc6585.html and https://www.rfc-editor.org/rfc/rfc9110.html section 10.2.3, read 12/30/26 | observed |
| Sites are given at least one /64 and usually more, /56 for example | https://www.rfc-editor.org/rfc/rfc6177.html, read 12/30/26 | observed |

## Revision log

- R0: first draft.
- C1: corrected to D1 and D2. Blocking points: P1, a second ask reads a remembered answer (Data model, Gateway Check, Appendix); P2, the newest rule version wins and a held one is replaced by a newer version (Shared Count, Rule Delivery, Alternatives Considered); P3, a machine is judged by the asks that servers saw go late, at 10% late or 0.2% unanswered for 3 s (Count Takeover, Appendix); P4, `base` on every edit (API, Data model); P5, change states, trials one by one after a failure, resumed after a restart (API, Data model, Rule Delivery); P6, waits that cover every matched rule (Gateway Check); P7, `would_refuse` and its metric (Shared Count, Failure Modes). D2: a flood's double loss is a named second failure with its size (Failure Modes, Appendix); the Overview's "NFR3 fails if" and Open Question 1 are gone. Also taken: P8, P9, P10, P11, P13, P14, P15, P16; P12 asked for no change. Estimates, Open Questions, Work Breakdown and Evidence follow. The data model became a diagram, and the deep dives' pros and cons became sentences, for length. Conflict, partly open: P6 against FR5. A wait told from memory can be longer than the W of the rule the 429 names, never longer than the longest W among the request's rules.
- C2: corrected to D4, and to D5's amendment. Blocking points: P17, an id's `kind` and `endpoint` never change, even after a delete, so `fresh_from` is gone and a count compares its own window (API, Data model, Shared Count, Alternatives Considered, Appendix); P18, the old text is put back only in a transaction that finds no newer edit of the rule, and an edit overtaken by a newer one is `replaced` (API, Data model, Rule Delivery). FR5's row carries the amended text (Requirements), which closes C1's conflict of P6 with FR5. Also taken: P19 in another form, trouble must be seen from two zones, since holding back when most machines look slow would leave a slow zone in place (Count Takeover); P20, a dead zone's replicas ask in turn (Count Takeover); P21, 3 bad seconds in 20 (Count Takeover); P20 and P21 in Task 4 (Work Breakdown); P22 and P23 (API). Left: P24, which asked for no text. For length, the second-ask limit moved into the Gateway Check's diagram and sentences were tightened in Out of Scope, Estimates, Overview, Gateway Check, Shared Count, Count Takeover, Alternatives Considered and Failure Modes. Evidence follows. Conflicts with a requirement: none.
- R1: all six objections accepted. R1-1: pauses of ten units backed by proof for the fixed rule, a cap at a flood's start, and like requests sent as a number (Gateway Check, Data model, Open Questions, Appendix). R1-2: 3 bad seconds in an hour (Count Takeover); this also closes note P25 and, by counting a machine's seconds as primary, P28. R1-3: no two clocks compared, counts from zero after a takeover, 0.1% for slow clocks (Shared Count, Data model, Count Takeover). R1-4: 30 machines stated, shared empty spares as the rival (Estimates, Count store). R1-5: the trial server, `held` and republished versions are cut, so a change takes 10 s, not 25, and note P27 falls away (API, Data model, Rule Delivery, Alternatives Considered, Appendix). R1-6: servers that count alone, one mode with unreachable machines (Failure Modes, Appendix). P26 went into Task 4 (Work Breakdown). For length, the rival "endpoints editable in place" left Alternatives Considered; its reason is in the data model and its test in Evidence. Conflicts with a requirement: none. changes confirmed: R1-1, R1-2, R1-3, R1-5
- C4: corrected to D8. Blocking point P29: a text goes first to one process per zone and gateway build, to every running process only after ten seconds of traffic on each, and a starting process gets the text in force; when one of them goes silent while its zone reports, or can't apply the text, the old text goes out again ranked above it (Overview, Rule Delivery, Shared Count, API, Data model, Appendix, Work Breakdown). That last part is new to P29: without it, clients the first servers touched keep the stopped limit, the hole P2 named. No new `state`; two columns, `given_to` and `in_force`, let the rules service resume. A change takes 40 s, not 10. The replaced option, every server at once, is named with its gain and cost in Rule Delivery, since Alternatives Considered is at its three groups. R1-5 stands: no trial server, no `held`, no version put back as an edit. Also taken: P30, named (Failure Modes); P31 in part, more machines don't help (Open Questions), with no fallback, because the one suggested is already in the design; P33 (Work Breakdown); P34, 4 GB, and a 429 in a pause names the fixed rule (Estimates, Gateway Check, Appendix). Left: P32, in Evidence only. For length, the arithmetic behind the takeover lines moved into its diagram (Count Takeover), and sentences were tightened in Client Identity, Failure Modes and Appendix. Conflicts with a requirement: none.
- C5: corrected to D10. Blocking point P35: an undo, which is a delete or the text in force now or just before, becomes the text in force at once, starting processes included, and nothing stops it, so it takes 10 s; for any other change only silence after a process took the new text counts, so a crash on the old one doesn't stop it (Overview, Data model, Rule Delivery, Appendix, Work Breakdown). To make room, a step is cut: once the few have used a text for ten seconds it is the text in force for all, and is no longer watched for silence, so there are two ways to hand out a text, not three. The cut has a cost, in Evidence: faults that show after the ten seconds, or that crash a server at random every 30 s or more, were often stopped by watching all servers, after up to 53 had crashed, and now wait for the operator's undo. A server that can't apply a text after the trial keeps its old one and is named under `trying`. One new column, `before`; `given_to` holds only the few. A change takes 35 s, not 40. Also taken: P36, the reason names what else was on trial (Data model); P37, a build whose few have left, or a new one, gets new ones, since the simulation passed a crashing text untried without it (Rule Delivery, Appendix, Work Breakdown); P38, an alert (Failure Modes), and with only the few watched it is rarer; P39, `stopped` is a state of its own (API, Data model). Left: none. The replaced option, an undo tried like any change, is in Rule Delivery and Evidence, since Alternatives Considered is at its three groups. For length, wording only was tightened in Background, Estimates, API, Client Identity, Gateway Check, Shared Count, Alternatives Considered, Failure Modes, Open Questions and Appendix. Conflicts with a requirement: none.
- C6: corrected to D12: Rule Delivery is replaced by a simpler one. A new rule set goes first to one server per zone and gateway build, and to the rest once each has said that it served with it for 10 s; without all of them within 45 s the change is `stopped`, and its rule's old text goes out again, ranked as before (Rule Delivery, Data model, Failure Modes, Work Breakdown, Appendix, Evidence). One change is on trial at a time, and another is refused with `409` (API). Gone: `before`, `given_to`, goodbyes, the silence rule for single processes, the undo that skips the trial, and the sentence on an old text that fails on a newer build. The replaced option, an undo without a trial, is named with its gain and cost in Rule Delivery, since Alternatives Considered is at its three groups. Readings taken where points of D12 clash: (1) a starting process loads the set in force, then asks before it serves, and is handed the set on trial if no server of its zone and build has had it (point 2 against point 4 and P40); (2) one first server per zone and build, up to six in a deploy, not one per zone with the builds among them (point 1's builds against its silent zone); (3) a change saved during a trial is refused, not queued, since queued it could take 85 s (point 5 against FR4). P40 is in Task 5. For length, wording only was tightened in Out of Scope, API, Failure Modes, Open Questions and Appendix; the change states are now explained in the data model alone, and the 1 in 130 moved to Evidence. Conflicts with a requirement: none if FR4's 60 s run from the save; an undo first refused because of another change's trial can take 50 + 35 = 85 s from the first try.
- R2: all six objections accepted. R2-1: one line for a machine and a zone, late asks to a zone's machines at 0.6% of all asks, replaces 10% late on one machine; it also ends the restart of all counts when every machine is late but answers (Count Takeover, Work Breakdown). R2-2: 24 machines and 24 standbys, not 15 and 15, so an ask may cost 32 µs, not 23, before a flood fills its machine; a client's counts share one record; more machines do help (Estimates, Overview, Data model, Gateway Check, Count store, Open Questions, Appendix). R2-3: both named, with what the operator does (Rule Delivery). R2-4: the reason a check alone loses is in the diagram, and the undo without a trial went with it (Rule Delivery). R2-5: Open Question 3, and named in the Overview. R2-6: qualified (Shared Count). Also taken: P41 with R2-3; P42, at least one yes (Rule Delivery); P43, the `409` says which (API). For length, wording only was tightened in Overview, Gateway Check, Shared Count, Failure Modes, Open Questions and Work Breakdown, and why no pause outlasts a wait moved to the Appendix. Evidence follows. Conflicts with a requirement: planned work against NFR3, open for the persona, since EC2 excuses only failures. changes confirmed: R2-1, R2-2
- C8: confirmed at checkpoint 8 (D15); carries Amendment 12/31/26 (D16). EC2's row is the amended text (Requirements). Open Question 3 and "planned restarts zero counts" are gone (Open Questions, Overview). Count Takeover carries the limit: one machine at a time, and only counts that have run an hour. Found while writing that clause, and older than it: with 12 of the 24 primaries in one zone, losing that zone leaves no majority to vote, so planned work never makes such a zone, and after a lost zone another failure needs an operator until enough primaries have moved home (Count Takeover, Failure Modes). Notes: P44 taken, the load balancer drains a slow zone's gateways (Failure Modes). P45 taken: machines pair up across zones and each hosts the other's standby on a second core, so 24 machines, not 48; standbys on machines of their own are the rival now, in place of shared empty spares, which would be 36 (Overview, Estimates, Count Takeover, Count store, Open Questions, Work Breakdown, Appendix, References). P46 taken: rule ids are public (API). For length, why a stopped text must be outranked moved into Rule Delivery's diagram, that the own count lets each server pass N is said in Failure Modes alone, and wording was tightened in API, Gateway Check, Shared Count and Work Breakdown. Evidence follows. Conflicts with a requirement: none.
- R3: all four objections accepted. R3-1: the 20 µs an ask is stated as unmeasured, rebuilt from a script that was executed, with what a wrong figure costs in machines (Estimates, Open Questions, Appendix, References). R3-2: slowness moves the same counts at most once an hour, silence always (Count Takeover). R3-3: the effect and the length of the exposure after a lost zone, shortened by taking note P47, two moves home without the one-hour wait (Failure Modes, Count Takeover). R3-4: qualified (Count Takeover). For length, that the ten worst reports are ignored moved from the Appendix into Count Takeover's diagram, "save it again" into Rule Delivery's, and wording was tightened in Estimates, Count Takeover, Rule Delivery and Failure Modes. Evidence follows. Conflicts with a requirement: none. changes confirmed: R3-2
- R4: both objections accepted. R4-1, with note P48: what clients get while a slow partner is held in place, the way out, and an alert that covers held moves (Failure Modes); the hold is stated beside the limit, and the tool for planned work excepts a move off a slow partner, since its one-hour rule would have forbidden the way out (Count Takeover). R4-2: marked assumed (Failure Modes). For length, wording only was tightened in Overview, Shared Count, Count Takeover, Rule Delivery and Alternatives Considered; that each machine hosts its partner's standby and watcher is now said by the Count Takeover diagram and the Overview alone. Evidence follows. Conflicts with a requirement: none.
- editorial: adopted
- diagram: embedded (Mermaid, from diagrams/architecture.md), 1,495 of 1,500 words
- V1.1: V1-1 accepted. A rule that faults after its trial now fails alone: a panic in it is caught, any other fault or a hang of a second marks the failing thread's rule in memory that outlives the process, the process or the next one on that host skips that version, refusing nothing (NFR4), and three servers' skips in a minute stop the change by the stopped path, with no operator (Rule Delivery, its diagram; `in_force` in the Data model; Overview; Work Breakdown Task 5; Evidence). What still crash-loops is named: a host replaced at each crash, and running out of memory, which marks no rule (Overview, Evidence). For length, the Rule Delivery heading and Task 5 were tightened; 1,500 of 1,500 words. Conflicts with a requirement: none. changes confirmed: V1-1
- V1.2: V1.1-1, V1.1-2, V1.1-3 and V1.1-4 accepted. V1.1-1: a skip ends 2 minutes after its mark or when its version changes, and the fixed rule is never marked, so EC1's flood defense is never skipped. V1.1-2: a fault that every server meets at once downs all 100 for one restart, named with NFR4 and NFR5. V1.1-3: a hang ends the process, over NFR2's 20 ms. V1.1-4: a fault in code spanning a request's rules marks each of its rules from a set, and none when the fixed rule is its only one. Sections: Overview; Rule Delivery, its diagram, into which the line on starting with the set in force moved for length; Evidence. 1,500 of 1,500 words. Conflicts with a requirement: NFR5, which keeps NFR4 whatever fails in the limiter, breaks for the requests in flight at each crash, and for the region while every server restarts at once; named, not closed. changes confirmed: V1.1-1, V1.1-3, V1.1-4
- A3.1: NFR5's row carries Amendment 01/01/27 (after approval) verbatim (Requirements). The sentences that named the region's one-restart outage and the failed requests in flight as against NFR4 and NFR5 now name them as NFR5 allows (Overview; Rule Delivery, its diagram's notes on a hang and on a timed fault). The Overview now names a memory kill's loop, a fault in the build and hosts replaced at each crash as against NFR5, since none is stopped without an operator. Reading taken: a hang's requests, held its second before the process ends, are requests in flight that the crash fails. Evidence follows, in the rows on a timed late fault and on what a failing thread can mark. Open Questions: none closed or opened. 1,500 of 1,500 words. Conflicts with a requirement: NFR5 as amended, for a memory kill, a fault in the build and replaced hosts, which loop until an undo or a deploy; named, not closed, as before the amendment. The brief's Problem Statement, "a limiter that can't take the API down itself", is not amended and conflicts with NFR5 as amended; the RFC's Problem Statement speaks of the count's failure and is unchanged.
- A3.2: A3.1-1 accepted. A fault the trial catches crashes or hangs the few on trial, 3 to 6, each once, and fails their requests in flight; amended NFR5 excuses only faults after the trial, so this is named against NFR5 (Overview; Rule Delivery, a note in its diagram's stopped branch; Evidence, a new row under the trial row). For length, the Overview's sentence on NFR5 was tightened in place: "clients over limits" for "a client over its limit", and the loops until undone named as memory kills, build faults and replaced hosts. Open Questions: none closed or opened. 1,500 of 1,500 words. Conflicts with a requirement: NFR5 as amended, for trial crashes, and, as in A3.1, for a memory kill, a fault in the build and replaced hosts; named, not closed. The brief's Problem Statement still conflicts with NFR5 as amended.
- A4.1: the RFC's Problem Statement now expands the amended brief sentence (Amendment 01/01/27 (after approval), second): its forcing question names the limiter, not only its count, and excepts one restart per post-trial rule fault, citing NFR5; its first two sentences were tightened in place for length, same numbers (Problem Statement). Evidence follows, in the row on a timed late fault, which said the brief's Problem Statement was unamended. No requirement row changes; Open Questions: none closed or opened. 1,500 of 1,500 words. Conflicts with a requirement: the Problem Statement conflict named in A3.1 and A3.2 is closed. As before, memory kills, build faults, replaced hosts and trial crashes stay against NFR5, and so against the Problem Statement's exception; named in the Overview, not closed.

## Objection responses

### Round 1

- R1-1 | accepted | Reproduced, and worse than stated: the flooding client also broke NFR3. A refused rule now stays closed for ten of its units while there is proof that the client is over the fixed rule, so retries follow the 1,000 units a second that can pass, not the number of endpoints. A client asking about over 10,000 requests a second is refused whole for 100 ms, which covers a flood's start. Requests with the same rules travel once, with how many. Simulated over 1 to 998 endpoints: at most 10,100 asks/s. It holds while a further endpoint costs a machine 5 µs or less, now in Open Question 1 (Gateway Check, Appendix).
- R1-2 | accepted | A machine moves after 3 bad seconds in the past hour as primary, not in 20 s, so 2 s in every 20 moves it by 21 s. What it leaves, 2 bad seconds an hour, is inside EC2's 10 s (Count Takeover).
- R1-3 | accepted | No two clocks are compared. Counts restart from zero at a takeover, as EC2 allows, a restart or a step back; a server reads its machine's clock never too high; and a further 0.1% covers clocks that run slow, which 5 ms did not over an hour's window (Shared Count, `run` in the data model).
- R1-4 | accepted | Estimates state 30 machines. Copying no longer wins: counts restart from zero. The standby is there because Valkey's vote, which keeps one owner for each client, picks only a machine's own replica; shared empty spares are the rival, with 24 machines (Estimates, Count store).
- R1-5 | accepted | Cut, with `held`, the republished versions and the solo retries. The rules service applies each rule with the gateway's library before saving it, and each server falls back rule by rule. What only a trial would catch is in Evidence (API, Rule Delivery).
- R1-6 | accepted | Named with its alert, in one mode with unreachable machines, since both leave servers counting alone (Failure Modes, Appendix).

### Round 2

- R2-1 | accepted | Confirmed: the old line moved no zone between 2% and 8% late. A machine now has a bad second when late asks to its zone's machines, together, reach 0.6% of all asks and it is over 1% late itself. That is NFR2's 1% less what the other two zones use on a normal day, so it holds for one machine (12% late) and for a zone (2%), whatever the number of machines. Simulated: both move about where all requests reach 1% late; a normal hour, a slow link and a short blip on all machines move nothing (Count Takeover).
- R2-2 | accepted | 24 machines take 20,800 asks/s each, so an ask may cost 1 s ÷ 30,900 = 32 µs, not 23, before a flood fills its machine. The benchmark's script figure and two more steps give 19 µs if a client's counts are one record, which the data model now says. A flood's start held NFR3 at 25 µs and broke it in 3 of 120 at 30. "Whatever the machines" is gone: at 10 µs an endpoint, 29 of 120 starts broke with 15 machines, 6 with 24, 0 with 48 (Estimates, Data model, Open Questions).
- R2-3 | accepted | Rule Delivery names the 85 s and the 2% to 42%, and says to save again or pause the deploy.
- R2-4 | accepted | The check runs one made-up request, so it misses a rule that crashes on real ones; sent to all in 10 s, that rule takes every server down (EC3). It stands in Rule Delivery's diagram, beside the check.
- R2-5 | accepted | Open Question 3, with the way out: copied counts, times shifted to the new clock, which held in a small simulation. Not built in, because servers still count alone while the machines change over, so it doesn't close NFR3 by itself. A new function should not restart anything (Evidence).
- R2-6 | accepted | "But for what the fixed rule rejects" (Shared Count).

### Round 3

- R3-1 | accepted | The 14.3 µs was for loading a script, not running it. No published figure for a function like this one was found, and the RFC now says that the 20 µs is unmeasured. It is built from a five-command script that was executed (5.7 µs) and a message's own cost (11 µs), which leaves 3 for the logic. The margin: the 24 machines hold up to 25 µs, and 30 takes 48; Task 2 measures it first (Estimates, Open Questions, Appendix, References, Evidence).
- R3-2 | accepted | Slowness moves the same counts at most once an hour; only 3 s without any reply moves them again within it. A load that slowed both partners made 515 takeovers in a simulated hour, now 1. What it costs is in Evidence: a partner that turns slow on its own within the hour waits for an operator (Count Takeover).
- R3-3 | accepted | Failure Modes says what is lost, every client on servers' own counts until an operator acts, and for how long: while the zone is away and about 10 minutes more. The hour is gone (P47): one primary from each other zone moves home without waiting for it (Count Takeover, Failure Modes).
- R3-4 | accepted | Qualified: if the zone's gateway servers are as late, NFR2 breaks from 1.4%, until the load balancer drains them (Count Takeover).

### Round 4

- R4-1 | accepted | Clients held on a slow partner are late or counted by each server alone. An operator moves them back or, if load slows both partners, adds machines, because moving such a load only hands out fresh allowances. The alert covers held moves as well as late asks. The tool for planned work had to except this move from its one-hour rule. It takes a second failure (NFR5), and no good client is refused meanwhile (Failure Modes, Count Takeover, Evidence).
- R4-2 | accepted | "About 10 minutes (assumed)" (Failure Modes).

### Review 1

- V1-1 | accepted | Confirmed on its merits, not rebutted with D10's reading: EC3 was scoped to include a rule that crashes the service that uses it (scoping interview, the EC3 answer, citing Google's incident), NFR5 keeps NFR4 whatever fails in the limiter, and a crashed server passes nothing. The fix puts containment under the trial, as the review asked: a panic in a rule is caught; an abort, a fault or a hang marks the failing thread's rule in memory that outlives the process; that process or the next one on its host skips the version, refusing nothing; three servers' skips in a minute stop the change through the path that already stops a failed trial, so new and replaced servers get the old text. Simulated for V1-1: stopped in every case, at most one crash a server, all servers on the old text within 18 to 93 s; caught panics crash nothing. Two limits stay and are named: a platform that replaces every crashed host leaves no mark, and running out of memory marks no rule; both still wait for an undo (Rule Delivery, Data model, Overview, Work Breakdown, Evidence).

### Review 1 check 1

- V1.1-1 | accepted | Confirmed: at 33 marks a day over 100 servers, 63% of servers are marked within three days, and the fixed rule's version never changes, so its skip never ends. Two changes. A skip ends 2 minutes after its mark, or when its version changes; that outlasts the stop, which reached every marked server within 65 s in the rerun, with at most one crash a server in every fast case. The fixed rule is never marked, since no set can change its text, so EC1's flood defense is never skipped. The costs are named: an unrelated crash skips a rule on one server for 2 minutes and lets that server's share of a flood past it, a second failure (NFR5); a fault too rare to mark three servers in a minute now crashes a server up to 3 times in an hour rather than once (Rule Delivery's diagram, Evidence).
- V1.1-2 | accepted | Named with its size and the rows it breaks: a timed fault downs all 100 servers at once for one restart of 10 to 30 s, 78 with 3 s restarts, as may one set off by requests every server sees; the API is down, against NFR4 and NFR5 (Overview, Rule Delivery's diagram, Evidence). Naming it doesn't close it: NFR5 keeps NFR4 whatever fails in the limiter, and a crash fails the requests in flight. Closing it needs the limiter in a process of its own, beside the gateway's, or an amended NFR5, which is the lead's to put to the user.
- V1.1-3 | accepted | A hang now ends the process once it is marked, since a held thread can't be freed; the requests it holds wait that second and fail, over NFR2's 20 ms and against NFR4 (Rule Delivery's diagram, Evidence). Simulated as a crash 1 s late: at most one crash a server, as for other faults.
- V1.1-4 | accepted | A fault in code spanning a request's rules, its ask or its wait, marks each of that request's rules that came in a set; with only the fixed rule it marks nothing, as a fault in the build. The cost is named in Evidence: if every unrelated crash landed in that code, a rule in nearly every request would see a false stop about once in four days, against once in 112 (Rule Delivery's diagram, Evidence).

### Amendment A3 check 1

- A3.1-1 | accepted | Confirmed: the trial crashes or hangs at most 3 servers, 6 in a deploy or when the machine handing out the set dies, each once, since a restarted process gets the set in force; their requests in flight fail, and amended NFR5 excuses only a fault that shows after the trial. Named against NFR5, not closed, since only a process of its own for rules would close it; a Brief correction goes to the lead (Overview; Rule Delivery, its diagram's stopped branch; Evidence).
