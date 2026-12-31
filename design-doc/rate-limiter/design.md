# RFC: Rate Limiter

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

About 100 gateway servers front a public API. Nothing limits a client.

## Problem Statement

One client can add 400,000 requests a second to a peak of 500,000. If servers count alone, a limit of 100 lets 10,000 through. The forcing question is how to share one count without its failure becoming the API's.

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
| NFR5 | **One failure at a time.** At NFR1's peak, every row holds during any one of EC1 to EC3, but for the exceptions it names; whatever else fails in the limiter, FR1's "rejected only if", NFR2's 20 ms and NFR4 still hold, though NFR3 may not. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | One client sends 400,000 requests a second on top of NFR1's peak: NFR3 still holds for it, and NFR2's 5 ms for all other clients, measured without its requests. |
| EC2 | A machine or zone that holds counts fails, dead or too slow: as an exception to FR1's maximum, FR5, NFR2's 5 ms and NFR3, NFR4 applies to its clients for at most 10 seconds (assumed), and then their counts restart from zero at most once. |
| EC3 | A rule that can't be applied arrives, or the place where rules are kept is down: every gateway server, one just started included, goes on with the last rules that worked, as an exception to FR4. |
| EC4 | A client ignores its waits and sends more than N requests in every window W: its rule still passes at least half of N per window on average, unless another rule rejects them. |

## Out of Scope

- Shedding total load: behind the gateway.
- Network attacks, password guessing: other defenses.
- Limits by concurrency or cost, billing, longer quotas.
- One limit across regions: too slow (NFR2).
- Internal calls: they skip the gateway.

## Estimates

All assumed.

- **Asks.** One message, an ask, covers a request's three rules: 500,000/s (NFR1) need 10 machines at 50,000/s; 15 take 33,300 each. Standbys make 30.
- **Memory.** 10 million × 4 rows × 100 B = 4 GB: asks set the machine count.
- **Time.** A round trip between zones is 2 ms, 4 behind another ask (NFR2); a second ask at 8 ms returns by 12.

## Proposed Solution

### Overview

This RFC adds a limiter to each gateway server. It asks one in-memory count per client and, unanswered after 20 ms, uses its own. A second failure can let a client over its limit (NFR5); a rule whose fault shows late can crash every server until undone; NFR2 and EC1 rest on unmeasured times.

*Diagram: clients; gateway servers, limiter inside; 15 count machines, standbys and watchers in other zones; rules service, Postgres; rules through count machines.*

Deep dives: the Gateway Check, which floods could switch off, and the Shared Count, which could refuse good clients.

### API

Callers see `429`, `Retry-After` and `{"rule", "limit", "window_s"}`, so ids are public (FR5). Operators call one region (FR4):

- `PUT /v1/rules/{id}`: the rule, named clients' Ns, and `base`, the version edited (none to create); returns `version`. `400`: can't be applied, why; `403`: the fixed rule; `409`: stale `base`, or changed `kind` or `endpoint`.
- `DELETE /v1/rules/{id}?base=`: `204`, even if gone; `403` and `409` as above.
- `GET /v1/rules?after=`: each rule's last saved text, version and `state`; 100 a page.
- `GET /v1/changes?before=`: every edit, newest first: who, what, and `state`: `trying` (servers missing), `stopped` (why), `in_force` or `replaced`.

Repeating a rule's latest edit, same `base`, returns its first answer.

### Data model and storage

Requests update one client's counts; servers read all rules.

```mermaid
erDiagram
    COUNT {
        string client PK "u:71, a:9, 4:203.0.113.7 or 6:block"
        string rule_id PK "one more row counts all it asks"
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
        int in_force "the version all get, but for a trial's few"
        int before "in force before that; none after an undo"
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
        string given_to "the few trying it"
        string reason "servers missing, or why it was stopped and what else was on trial"
    }
    RULE ||--o{ NAMED_LIMIT : "other Ns"
    RULE ||--o{ RULE_CHANGE : "history"
    RULE ||--o{ COUNT : "one per client"
```

Counts and answers live in Valkey, an in-memory key-value store (NFR2). The client picks the machine, so both change in one step. Rules live in Postgres, a relational database.

### Client Identity

The gateway's checked caller (FR2); an IPv6 block is a /64. People behind one IPv4 address share a limit; a many-user app has no total.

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
    Note over G,M: no second asks while half go unanswered within 100 ms:<br/>they would make 66,600/s, over the machine's 50,000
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

The own count, a bucket of N started by the first lost answer, refuses no good client but lets each server pass N (NFR4).

**A flood can't overload its machine (EC1).** A refusal closes its rule on that server until a unit frees, or for ten units, 100 ms at least, while there is proof that the client is over the fixed rule: 1,000 requests, refused or not, in the last second; the 429 names that rule. Only 1,000 units a second can pass, so any flood makes about ten times that: at most 10,100 asks/s in simulation, 87% of a machine with others' 33,300.

**Every wait covers every rule (FR5).** The shared count tells the exact wait, other refusals at least the longest W/N of the request's rules, by when each has freed a unit. Proof lasts under a second, so no pause outlasts a wait.

### Shared Count

A function that Valkey runs uninterrupted decides each ask:

```rust
fn decide(ask: Ask) -> Vec<Decision>;
enum Decision { Pass { would_refuse: Vec<RuleId> }, Refuse(Vec<Refusal>) }
```

**The rule.** `used` drains N per V, which is W minus 25 ms and 0.1%. A request passes if every rule it matches has room, and only then adds 1 to each, so refusals spend nothing (FR1) and a relentless client still gets N per V (EC4). `watch` rules only fill `would_refuse` (FR4).

**No good client is refused.** `used` never exceeds N, so a refusal means at least N passed within V. Asks over 20 ms old are dropped, so those N arrived within W; this request makes more. No two clocks need agree: a server reads its machine's clock from replies as if they took no time, so errors only drop asks early. A machine that took over, restarted or saw its clock step back counts from zero. The other 5 ms and 0.1% cover slow clocks.

**Two rule versions at once.** A count judges by the newest it has seen, so a change carries it over once (NFR3): a lower N scales `used` down, a higher one keeps it, a new window starts from zero. A stopped text would stay in busy clients' counts, so the old one returns ranked above it.

### Count Takeover

Each machine has a standby in another zone, where a watcher judges it by servers' waits (EC2):

```mermaid
sequenceDiagram
    participant G as Gateway servers
    participant W as Watcher, beside the standby
    participant B as Standby
    participant P as Other primaries
    participant A as Old primary
    G->>W: every second: share of asks to the old primary unanswered after 5 ms, and after 20 ms
    Note over W: 10% late or 0.2% unanswered, seen from two zones,<br/>in any 3 s of the past hour as primary,<br/>so repeated stalls count: a dead machine is noticed by 4 s.<br/>Seen from one zone, it is a slow link: alert only (NFR5)
    Note over W: one machine alone breaks NFR2 at<br/>1% ÷ its 6.7% of requests = 15% late, and NFR3,<br/>in simulation, at 0.5% unanswered
    W->>B: take over
    B->>P: ask for votes
    Note over B,P: a primary votes once a round,<br/>and a lost round costs 4 s,<br/>so a dead zone's five<br/>standbys ask 0.2 s apart
    P-->>B: most agree, by 6 s
    B-->>G: new address, by 7 s (EC2 allows 10)
    Note over B: counts restart from zero:<br/>one fresh allowance per client
    A->>B: returns as the standby, so no client has two counts
```

### Rule Delivery

```mermaid
sequenceDiagram
    participant O as Operator
    participant R as Rules service
    participant M as Every count machine
    participant G as Every gateway server
    loop every 5 s, and when a process starts, also while Postgres is down (EC3)
        G->>M: process id, versions in use,<br/>a goodbye before a planned shutdown
        M-->>G: the text in force, or, for a few processes, one on trial
        M-->>R: who took which text, uses it,<br/>or couldn't apply it and kept the old one
        R->>M: all texts in force or on trial,<br/>so a restarted machine has them
    end
    O->>R: PUT or DELETE, base 41
    R->>R: apply it with the gateway's own library,<br/>and check a made-up request
    alt that fails
        R-->>O: 400, with the reason, nothing saved
    else it is an undo: a delete, or the text in force now or just before
        R-->>O: saved as version 42
        R->>M: 42 is the text in force
    else any other change
        R-->>O: saved as version 42
        R->>M: 42 on trial, for a few processes,<br/>the same few for all changes then on trial
        alt the few still reporting, at least one per gateway build, have used 42 for 10 s
            R->>M: 42 is the text in force
        else one can't apply 42, or, after taking it, is silent for 10 s<br/>while others in its zone report (NFR5)
            R->>M: 42 is stopped, and the text in force goes out again,<br/>ranked above 42 and below any later edit
        end
    end
```

**A rule that crashes servers stops at a few (EC3):** one process per zone and gateway build, three to six. Restarted, they get the text in force.

**An undo takes 10 s, even in a crash loop (FR4):** it skips the trial, so crashes can't stop it. If the old text fails on a newer build, delete the rule. Other changes take 35 s.

## Alternatives Considered

### Counting rule

**Chosen:** A bucket that drains N per window, a little early.

- **A log of request times.** Pro: never over N. Con: 3.6 million × 8 B = 29 MB for one client, trimmed while others wait (NFR2).
- **Calendar windows, or two weighted ones.** Pro: least memory. Con: the first pass 2N at once (NFR3); the second refuse good clients (FR1).

### Where the check runs

**Chosen:** A library in each gateway server.

- **A separate limiter service.** Pro: fits any gateway. Con: a second trip, 4 ms before queueing (NFR2).
- **Servers borrow shares of N.** Pro: few trips. Con: stranded shares refuse good clients (FR1).

### Count store

**Chosen:** Valkey, 15 machines with a standby each, split by client.

- **Shared empty spares.** Pro: 24 machines, not 30: three a zone cover a lost zone's five. Con: servers that disagree on a client's machine split its count (NFR3); Valkey votes only on a machine's own replica.
- **A replicated database.** Pro: durable counts. Con: each check waits for a second zone (NFR2).

## Failure Modes and Observability

Five failure modes matter:

- **A count machine or zone dies or slows.** Until the standby is back, another failure needs an operator. Blips on all machines restart every count (NFR5). Alert on late asks.
- **Servers count alone.** No count machine is reachable, or, for new addresses only, count memory is full: a client gets up to 100 times its limit. Alert on own-count refusals and filling memory.
- **Both asks are lost as a flood starts.** A server passes the 80 requests waiting: rare (Appendix), and a second failure (NFR5), not the flood's doing.
- **The address is our load balancer's.** Signed-out callers share one limit. Alert when 429s jump.
- **A valid rule is far too low.** Run `watch` first.

Metrics that track:

- Per rule: refused and `would_refuse` requests, roughly how many clients (FR4).
- Time added, second asks, rule versions; alert on a `stopped` change.

## Open Questions

1. **Is a round trip 2 ms at p99, and an ask 20 µs of a machine's time, plus 5 for each further endpoint in it?** Current design: assumed. If not, 1-second windows go, or machines are added; at 10 µs, a flood over many endpoints can break NFR3 as it starts, whatever the machines.
2. **Are NFR1's load, FR3's 1,000 and a /64 block right?** Current design: assumed. More needs machines; a /56 holds 256 limits.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Shared Count | Function, versions (FR1, FR5, EC4). | none |
| 2 | Load test | Rates, trips, a flood over 1,000 endpoints (NFR1, NFR2, EC1, EC4). | Task 1 |
| 3 | Gateway Check | Closing, waits (NFR3, NFR4, EC1). | Task 1 |
| 4 | Count Takeover | Kill a machine, a zone; slow on and off, or from one zone; step clocks (NFR5, EC2). | Task 1 |
| 5 | Rule Delivery | API; crash one build; deploy mid-trial; undo in a crash loop (FR3, FR4, EC3). | Task 3 |
| 6 | Client Identity | Behind the real balancer (FR2). | **Gateway team** (external, identity) |

## Appendix

**Arithmetic.**

- Overshoot: the early drain makes 1 ÷ (1 − 0.026) = 1.027 at W = 1 s; at 100N, 1% × 1% of asks missing both answers add 100N × 0.01% = 1%, of NFR3's 10%.
- One zone lost: 10 of 15 primaries can still agree; 67 gateway servers take 7,500/s each, of 10,000 (assumed).
- Flood start: 400,000/s ÷ 100 servers × 20 ms = 80 requests waiting on each. With 1 message in 1,000 lost, 0 of 400 simulated starts broke NFR3 (under about 1 in 130); with 1 in 100, 28 did, at worst 3.0 times the bound.
- New addresses in a flood: 400,000/s × 400 B = 160 MB/s, 11 a machine: 1 GB fills in 94 s.
- Rule change: 5 s to publish + 5 to poll = 10, an undo; others + 10 of traffic + 5 to collect + 10 for the rest = 35. A silent zone adds 10; a build that is new or loses its few by 25 s starts over: 25 + 35 = 60.
- Late asks: the ten worst reports are ignored, so one dead link moves nothing.

**Asks and refusals.**

```rust
struct Ask { id: AskId, client: ClientKey, answer_by: MachineTime,  // from replies
             requests: Vec<(Vec<RuleLimit>, u32)> }  // same rules: sent once, with how many
struct RuleLimit { rule: RuleId, version: Version,  // 42 < 42 stopped < 43
                   n: u32, window: Duration, mode: Mode }
struct Refusal { rule: RuleId, version: Version, wait: Duration, pause: Duration }
```

Every answer says how long proof lasts. Closings and proofs run from the ask's sending, so end early; the wait runs from the answer, so is never short. Servers ignore a closing older than their rule.

## References

- [Valkey: Cluster specification](https://valkey.io/topics/cluster-spec/), how machines agree on a takeover and an old primary returns.
- [Valkey: CLUSTER FAILOVER](https://valkey.io/commands/cluster-failover/), a takeover that doesn't need the primary.
- [Valkey: Functions](https://valkey.io/topics/functions-intro/), the uninterrupted step the count relies on.
- [Valkey: Benchmark](https://valkey.io/topics/benchmark/), the rates behind 50,000 asks/s.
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
| The start of a flood holds NFR3 only while a further endpoint costs a machine 5 µs or less | Same simulation, 12 starts a case over 1, 50, 98, 400 and 998 endpoints: at 2.5 and 5 µs 0 of 120 broke NFR3; at 10 µs 13 of 60, at worst 3.9 times the bound. The cost is assumed; Task 2 measures it | observed |
| A cap alone, or longer pauses alone, is not enough | Same simulation. A cap of 5,000 asked requests/s that closes the client: 252 a second passed where the fixed rule allows 1,000, which breaks EC4. Pauses without the cap: starts over 400 endpoints broke NFR3, 14,860 requests passed unanswered. Pauses backed by each rule's own proof: 617 of 899 requests sent again after their wait were refused, which breaks FR5 | observed |
| Over the fixed rule is a sound reason to refuse on any endpoint | FR1: a request is rejected only if, for some rule, more than N arrived in the last W, and the fixed rule matches every request. Refusing above 10,000 asked requests/s needs a count of 1,000 that drains 10,000/s to be full, so 1,000 arrived within 0.1 s and the client stays over for 0.9 s more, longer than the 100 ms | inferred |
| A pause needs its proof | Same simulation, two bursts that end just over 1,000/s, then one request 50 to 95 ms after the last refusal: 17 of 271 refused, all rightly; without proof all 271, 171 of them wrongly | observed |
| Every wait is long enough with the new pauses | Same simulation, no loss, refusals from memory and from the shared count, three pairs of rules and 60 flooded endpoints: 0 of 979 requests sent again after their wait were refused, and no wait was over the longest W | observed |
| EC4 with the new pauses | Same simulation, ten floods of 1.05 to 500 times the limit, over 100 servers and over 1: lowest average 0.86 N (1/s), all others at least 1.0 N | observed |
| Refusals are sound whatever clocks say | Same simulation, bursts of N at a window's edge. Servers' clocks up to 1,000 s off: 0 of 110,646 good requests refused. A takeover of 0.5 s with the new clock 1 s or 50 ms behind, 5 ms behind, or 1 s ahead, counts from zero: 0 of 352,000 refused; with copied counts, 19,905 at 1 s behind and 416 at 50 ms. This confirms R1-3. Bursts over the limit: 0 wrong of 304,446 refusals | observed |
| 0.1% covers a clock that runs slow | Same simulation, a machine's clock 500 parts in a million slow, 1,000 an hour at the window's edge: 0 of 18,000 refused, 9 without the 0.1%. That clocks stay within that rate is assumed; Task 4 measures it | observed |
| A server whose first clock reading came over a slow link must still get a better one | Same simulation: when late asks were dropped without a reply, such a server passed requests unanswered until its next reading. So a dropped ask is answered with the machine's time, and the best reading of the last 10 s counts | observed |
| A server that loses both asks as a flood starts breaks NFR3 on a small limit | Same simulation, 400 starts at 400,000/s a case. On 100/min: 0 at 0.1% message loss, 28 at 1%, the worst at 3.0 times the bound. Spread over 50 endpoints of 10/s: 1 at 0.1%, 62 at 1%, the worst 2.8 times | observed |
| Rule changes that reach all servers within 5 s, as round 1 had them, refuse nobody wrongly | The round 1 simulation, every server changing at its own moment within 5 s, N of 100 to 50, 50 to 100, 100 to 10, W of 60 to 10 s and back, and three changes 3 s apart, 80 runs each: 0 wrong of 138,437 refusals, 0 of 66,010 good requests refused, one carry-over a change, and every count ended on the text saved last | observed |
| A machine that keeps stalling briefly is moved | A simulation of an hour of reports, 30 runs a case: silent 2 s in every 20 is moved by 21 s, 1 s in every 12 by 25 s, 1 s in every 300 by 601 s, 0.1 s a minute by 121 s, each after at most 3 bad seconds; the old line, 3 in 20 s, moved none of them. Not moved in any run: 1% late with 0.01% unanswered, 0.04% unanswered with 6 dead links, a slow link seen from one zone, and 1 s twice an hour, whose 2 s stay inside EC2's 10 | observed |
| A text that crashes servers stops at the first few, whatever the gateway build, and a lost zone stops no good text | A simulation for checkpoint 4, 12/30/26, of the rollout alone, when silence still stopped a text after the first few had passed it: 100 servers, 3 zones, polls every 5 s, the rules service collecting and publishing every 5 s, 300 runs a case, 150 with a zone or a count machine lost. Texts that crash every server 0, 2 or 8 s after it takes them, or only the old build of a half-done deploy: stopped in all 1,200 runs, by 25.2 s, at most 3 servers crashed, none twice. Sent to all at once: all 100 crashed, 76 down together. A good text: in force everywhere by 25.2 s, also with half a deploy; with a zone lost 2 to 36 s after the save marked by 30.2 s, with both by 34.2 s, with a count machine dead for 7 s by 30 s; never stopped. If silence of a whole zone counted, a zone lost at 15 s stopped 150 of 150 | observed |
| An undo sent like any other change is stopped by the crashes it should end | P35, reproduced. A simulation for checkpoint 5, 12/30/26, of the rollout alone: 100 servers, 3 zones, polls every 5 s and at start, the rules service collecting and publishing every 5 s, a crashed server back after 3 s, 300 runs a case. The text in force crashes a server 0.5, 5, 12, 20 or 60 s after it takes it, or at random every 5, 20 or 300 s on average. Checkpoint 4's text stopped the undo in all 2,100 runs of the first seven, and in 290 of 300 of the last | observed |
| An undo sent to all as the text in force ends the crashes within 10 s | Same simulation, same eight cases, and 20 s with a zone lost 3 s after the save: every server on the undo in all 2,700 runs, the last by 9.9 s, marked `in_force` by 20.2 s. By arithmetic 5 s to publish + 5 to poll = 10. A server that starts takes it at once, unless it polls just before the publish | observed |
| A crash on the old text doesn't stop another change either, if only silence after a process took the new text counts | Same simulation, a new text that isn't an undo, tried on a few while the text in force crashes servers 12, 20 or 60 s after they take it, or at random every 20 or 300 s: none of 1,500 stopped, in force by 35.3 s. If any silence counts, 614 of 1,500 were stopped. When servers live 5 s or less, no process reaches its ten seconds, so the change waits and isn't stopped: the operator undoes the crashing text first. A change to another rule meets the same crashes after it is taken, and can be stopped | observed |
| Not watching for silence once the few have passed a text removes a step, and lets through some faults that watching all servers caught | Same simulation. Crashes 0, 2 or 8 s after taking the text, or at random every 5 s: stopped in all 1,200 runs, by 25.3 s, at most 3 servers crashed. At 12 and 20 s: never stopped; checkpoint 4's second watch, over all servers, stopped 300 and 12 of 300. At random every 30 s: 197 of 300 stopped, against 300; every 100 s: 92, against 299, but by then up to 53 servers had crashed. In checkpoint 4's own simulation, where a server reports a new text as in use one poll sooner, that watch caught less: 9 of 300 at 12 s, 199 at every 30 s. What passes crashes servers until it is undone, which a persona accepted at checkpoint 5 once an undo works | observed |
| A deploy during a trial can't pass a text untried, if every build now running needs a process that used it for ten seconds | Same simulation, a deploy of 0.2, 1, 5 or 20 servers a second that starts 0 to 30 s after the save, 300 runs a case. A text that crashes both builds: stopped in all 1,200 runs, at most 6 servers crashed; when a trial whose few had all left counted as passed, as in checkpoint 4's text, 24 of 300 passed with a deploy of 20 a second begun just before the save, and up to 100 servers crashed. A good text: in force by 50.5 s at worst. A text that crashes the new build only passes when the deploy begins after the trial: that build then starts on a text already in force, which its own deploy has to notice | observed |
| A change is in force within 35 s, 45 when a zone is lost, 60 when a build appears or loses its few late | 5 s to publish + 5 to poll + 10 of traffic + 5 to collect + 5 to publish + 5 to poll = 35; the count machine says when a process took the text, so checkpoint 4's 5 s for a first report are gone. A zone counts as silent after 10 s. A trial that starts again at 25 s ends by 25 + 35 = 60, FR4's limit; one that starts again twice would miss it. Simulated: a good text in force by 25.2 s, 30.2 with a zone lost. The 5 s to publish and to collect are this design's choice | inferred |
| Unrelated crashes stop few good changes | At one crash a server a day (assumed), only the few on trial count: 6 processes × 25 s ÷ 86,400 s = 0.17% of changes; when all 100 were watched for 30 s it was 100 × 30 ÷ 86,400 = 3.5% | assumed |
| The counts refuse nobody wrongly through an undo, while servers keep crashing | The counting simulation, for checkpoint 5: 42 taken by a few, then all; every server crashes 5 to 35 s after it takes it, its memory lost, the undo saved 60 s after 42, with about 148 crashes a run, or 12 s after, while only the few try it, with one every other run. N of 100 to 50, 50 to 100, 100 to 1, 100 to 1,000, W of 60 to 10 s and back, each undone, 40 runs a case, 1% loss: 0 wrong refusals, 0 of 123,736 good requests refused (FR1), one carry-over a change, every count ended on the undo's text. A client sending 10/s got through at most 0.83 of one allowance plus the looser rate during the change, and afterwards at least 0.93 of N a window (EC4). A flood of 100/s on 100 a minute through 42 and its undo: at most 1.06 times FR1's bound (NFR3) | observed |
| An undo's text may be older than a gateway build now running | It worked on the builds of its time. The rules service applies it with its own library first, but no real traffic has tried it on a newer build. If it crashes that build, a delete, which carries no text, reaches all within 10 s. After an undo there is no text just before, so putting the crashing text back goes through a trial again | inferred |
| A longer mix of two texts refuses nobody wrongly | The counting simulation of round 1, with three first servers on the new text within 10 s and the rest at 35 to 40 s, 60 runs a case, N of 100 to 50, 50 to 100, 100 to 10, 100 to 1, W of 60 to 10 s and back, 1% loss: 0 wrong refusals, 0 of 72,104 good requests refused, one carry-over a change, every count ended on the new text. Waits told while both texts were in use, 100 to 10/min beside 1 in 20 s: 0 of 142 refused again | observed |
| A stopped text must be outranked by the old one | Same runs, the first servers crashing up to 10 s after they take the text, their memory lost. With the old text sent again above the stopped one: 0 wrong, 0 of 72,104 good requests refused, two carry-overs at most, no request judged by the stopped text once the old one was back, and what a client sending 10/s got through during the change stayed under one allowance plus the rate of the looser text (at most 0.89 of it). Without it, a client that never pauses stayed on the stopped limit to the end of the run, in 55 or 56 of 60: 0.49 of its N after 100 to 50, 0.01 after 100 to 1, which breaks EC4. 200 runs of 2 to 5 random edits 3 to 60 s apart, a third of them crashing: 0 wrong of 163,171 refusals, 0 of 8,978 good requests refused, every count ended on the last text in force; without it, 60 runs ended wrong | observed |
| The N = 1 rule's excess in those runs comes from lost or late answers, not from versions | Same simulation, 1/min flooded at 10/s: up to 3.39 times the bound with 1% loss and 5% slow messages and no rule change at all; with none lost or slow, no excess, with or without the change | observed |
| "Refused whole" is already decided before any endpoint is looked at | The round 1 simulation's code: a request over the cap costs nothing for its endpoint. So that order is no cure at 10 µs, where the up to 1,000 requests judged before the cap make the cost: 1,000 × 10 µs = 10 ms. No cure is tested; Task 2 decides whether one is needed | inferred |
| Two spread floods on one machine are too much for it | 33,300 + 2 × 10,100 = 53,500 asks/s, over the assumed 50,000. EC1 is one client, so no row breaks; the machine turns slow, moves, and the standby meets the same load | inferred |
| Remembered answers stay few | 33,300 asks/s × 25 ms = 830 a machine | inferred |
| Shared spares need 24 machines | A lost zone takes 5 of 15 machines and a third of the spares; two zones' spares must be 5 or more, so 3 a zone, 9 in all; 15 + 9 = 24 | inferred |
| Only a machine's own replica can be voted in for it | "A replica starts an election when" its primary is in FAIL state, and all replicas of that primary may stand, https://valkey.io/topics/cluster-spec/, section Replica election and promotion, read 12/30/26. The replica copies data as a side effect, which this design ignores | observed |
| 4 GB of counts, 267 MB on each of 15 machines | NFR1: 10 million clients × 4 rows (3 rules, and one for all a client asks) × 100 B (the size is assumed, from `design-doc/rate-limiter/scoping.md`) = 4 GB; ÷ 15 = 267 MB | assumed |
| 50,000 asks/s a machine, so 20 µs an ask, and 5 µs for a further endpoint | Valkey's benchmark page shows 74,239 SET/s without pipelining and 403,063 with it, https://valkey.io/topics/benchmark/, read 12/30/26: 13 µs against 2.5, so most of a command's cost is its message. No figure for a stored function of this size: none yet, Task 2 measures it | assumed |
| Not tested | More than one count machine in the counting simulation, a real election, a version change during a takeover, a full memory, a clock that steps back while a machine runs (it takes the same path as a takeover), a flood during a takeover with the new pauses, the rules service's restarts and its Postgres transactions, several changes on trial at once, count machines that disagree on what to hand out or lose the record of who took a text, a rules service that restarts between steps, a stopped create, a delete during a crash loop in the counts, FR5's waits during an undo (a rule changed, which FR5 exempts), the extra load on the servers still up in a crash loop, an old text that fails on a newer build, a change to a named client's N alone, the rollout and the counts in one simulation, `watch` with the new pauses, a machine slightly slow for one zone only, the estimate of distinct clients, real clocks, and the limiter's own processing time. The network delays and the costs of an ask are made up, so its latencies are no evidence for NFR2 | observed |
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
| One machine breaks NFR2 at 15% late, or when fully slow for 3 seconds in 20, and NFR3 at 0.5% unanswered | 1 ÷ 15 = 6.7%; 1% ÷ 6.7% = 15%; 3 ÷ 20 = 15%, and 2 in 20 is 6.7% × 10% = 0.67% of requests, inside NFR2's 1%. Same simulation, asks that miss both answers at random, seven floods of 10 to 400 times their limit: NFR3 held at 0.2%, and broke in some intervals at 0.5% on 10/s and 1,000/s, at most 1.63 times the bound | observed |
| The watcher's lines fire on a slow machine or zone, and not on a normal machine or a slow link | A simulation of reports only, for checkpoint 2: 100 servers in 3 zones, 333 asks/s each to 15 machines, the ten worst reports left out, 200 runs of 60 s a case. A dead machine, 12% late, slow 2 seconds of 3, slow 1 second of 6, a dead zone, and a zone slow in and out: the right machines moved every time, none wrongly; a dead one after 3 bad seconds. 1% late, ten servers with dead links, and a slow link between two zones: none moved. Unanswered, 2,000 runs: 0.5% always fired, 0.04% never, also with 6 dead links. The old line, 3 s running over all servers, missed 2 seconds of 3 and moved 10 sound machines for the slow link | observed |
| Five replicas that ask for votes at the same moment lose rounds; 0.2 s apart they don't | The specification: a primary votes once an epoch, and a lost election is tried again after at least 4 s, https://valkey.io/topics/cluster-spec/, read 12/30/26. The source: a requested takeover skips the random delay, https://github.com/valkey-io/valkey/blob/4fbab5740bfef66918d6c2950dd2b3b4e07815a2/src/cluster_legacy.c#L4585, read 12/30/26. A simulation of votes only, 10 primaries left, 5,000 runs: at the same moment some election failed every time, 0.2 s apart never, the last won after 0.8 s | observed |
| Second asks can keep a machine slow for good | A queue simulation, 33,300 asks/s, 20 µs an ask, late asks costing the same: after a pause of 8, 20, 50 or 200 ms requests were still unanswered 5 s later, when it ended; when servers that missed half of at least 10 asks in 100 ms sent no second ones, the last was 92, 127, 221 and 667 ms after the pause began | observed |
| A count holds one kind of request, because an id's endpoint never changes | A simulation for checkpoint 2, the one above with endpoints, removals and a changed window told from the count's own window. D4's case: 10 exports, then one search: refused when the endpoint is edited in place, passed with a new id. 600 random runs a case: edited in place, 678 wrong refusals of 29,793, and 226 of 93,175 good requests refused; a new id beside the removed one: 0 of 24,116, and 0 good refused. An id deleted and made again 5 s later with the same endpoint, with N the same or halved, or W a sixth or six times as long: 0 wrong, 0 good refused, at most one carry-over | observed |
| `watch` counts as if in force and refuses nothing | Same simulation, 50/min in `watch` beside 100/min enforced: 0 refused, 2,006 recorded; the same rule enforced refuses 2,006 | observed |
| Each request's three rules share one record on one machine | FR2: each request counts against one client; NFR1: 3 rules a request | inferred |
| A function runs as one step and blocks all other clients meanwhile | https://valkey.io/topics/functions-intro/, read 12/30/26 | observed |
| A replica can take over without its primary, if most primaries agree; the election waits 0.5 to 1 s; an old primary becomes a replica; a primary cut off from most stops taking writes; replication is asynchronous | https://valkey.io/topics/cluster-spec/ and https://valkey.io/commands/cluster-failover/, read 12/30/26 | observed |
| Takeover ends in 7 s | 3 bad seconds and up to 1 s to line up with the reports, 2 s to agree (up to 0.8 s of turns for a dead zone's five replicas, the rest for votes, assumed), 1 s for servers to learn the address (assumed). None yet; Task 4 measures it | assumed |
| The watcher is needed, and judges by the servers' waits | The specification's failure detection reacts to a node that is not reachable; EC2 also covers one that answers too slowly, which only the servers that wait can tell | inferred |
| About 2 ms for a round trip between zones | Azure "strives to achieve" less than about 2 ms, https://learn.microsoft.com/en-us/azure/reliability/availability-zones-overview, read 12/30/26. It is a target, not a p99, and for one cloud. None yet; Task 2 measures it | assumed |
| The second ask uses another connection | A TCP sender should wait at least 1 s before resending a lost packet, RFC 6298 rule 2.4, https://www.rfc-editor.org/rfc/rfc6298.html, read 12/30/26, so a resend on the same connection could wait behind it | inferred |
| Two misses in a row are 0.01% | NFR2 allows 1% of checks over 5 ms, so at most 1% of asks miss 8 ms; 1% × 1% if they are independent, which a busy machine or link would break | assumed |
| Past 400 servers own counts stop helping | EC1: 400,000/s ÷ 400 = 1,000/s a server, the fixed rule | inferred |
| Counts per region, the fixed 1,000/s, 100 servers at 10,000/s each, 100 B a count | `design-doc/rate-limiter/scoping.md`, Evidence and Open questions | assumed |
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

## Objection responses

### Round 1

- R1-1 | accepted | Reproduced, and worse than stated: the flooding client also broke NFR3. A refused rule now stays closed for ten of its units while there is proof that the client is over the fixed rule, so retries follow the 1,000 units a second that can pass, not the number of endpoints. A client asking about over 10,000 requests a second is refused whole for 100 ms, which covers a flood's start. Requests with the same rules travel once, with how many. Simulated over 1 to 998 endpoints: at most 10,100 asks/s. It holds while a further endpoint costs a machine 5 µs or less, now in Open Question 1 (Gateway Check, Appendix).
- R1-2 | accepted | A machine moves after 3 bad seconds in the past hour as primary, not in 20 s, so 2 s in every 20 moves it by 21 s. What it leaves, 2 bad seconds an hour, is inside EC2's 10 s (Count Takeover).
- R1-3 | accepted | No two clocks are compared. Counts restart from zero at a takeover, as EC2 allows, a restart or a step back; a server reads its machine's clock never too high; and a further 0.1% covers clocks that run slow, which 5 ms did not over an hour's window (Shared Count, `run` in the data model).
- R1-4 | accepted | Estimates state 30 machines. Copying no longer wins: counts restart from zero. The standby is there because Valkey's vote, which keeps one owner for each client, picks only a machine's own replica; shared empty spares are the rival, with 24 machines (Estimates, Count store).
- R1-5 | accepted | Cut, with `held`, the republished versions and the solo retries. The rules service applies each rule with the gateway's library before saving it, and each server falls back rule by rule. What only a trial would catch is in Evidence (API, Rule Delivery).
- R1-6 | accepted | Named with its alert, in one mode with unreachable machines, since both leave servers counting alone (Failure Modes, Appendix).
