# RFC: Rate Limiter

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

About 100 gateway servers front a public API in its busiest region. Nothing limits a client.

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
- Limits by concurrency or cost, billing, longer quotas: other systems.
- One limit across regions: too slow (NFR2).
- Internal calls: they skip the gateway.

## Estimates

All assumed.

- **Asks.** One message, an ask, covers a request's three rules: 500,000/s (NFR1) need 10 machines at 50,000/s; 15 take 33,300/s each.
- **Memory.** 10 million × 300 B = 3 GB: asks set the machine count.
- **Time.** A round trip between zones is 2 ms; behind another ask, 4, inside NFR2's 5. A second ask at 8 ms returns by 12.

## Proposed Solution

### Overview

This RFC adds a limiter to each gateway server that asks one in-memory count per client and, unanswered after 20 ms, uses its own count. A second failure can let a client over its limit (NFR5), and NFR2 rests on unmeasured round trips.

*Diagram: clients; gateway servers, limiter inside; 15 count machines, replicas and watchers in other zones; rules service, Postgres; rule sets sent through count machines.*

Deep dives: the Gateway Check, which floods could switch off, and the Shared Count, which could refuse good clients.

### API

Callers see `429`, `Retry-After`, and `{"rule", "limit", "window_s"}`, so ids are public; of two refusals, the longer wait (FR5). Operators call one region (FR4):

- `PUT /v1/rules/{id}`: the rule, its named clients' Ns, and `base`, the version edited (none to create); returns `version`. `400`: invalid; `403`: the fixed rule; `409`: stale `base`, the rule exists, or a changed `kind` or `endpoint`.
- `DELETE /v1/rules/{id}?base=`: `204`, even if gone; `403` and `409` as above.
- `GET /v1/rules?after=`: each rule's last saved text, version and `state`; 100 a page.
- `GET /v1/changes?before=`: every edit, newest first: who, what, and `state`: `trying` (servers still missing), `in_force` (none missing), `held` (why) or `replaced` (by a newer edit).

Repeating a rule's latest edit, same `base`, returns its first answer.

### Data model and storage

Requests update one client's counts; second asks reread an answer; servers read every rule.

```mermaid
erDiagram
    COUNT {
        string client PK "u:71, a:9, 4:203.0.113.7 or 6:block"
        string rule_id PK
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
        string endpoint "one, or all, fixed for the id"
        int n
        int window_s
        enum mode "enforce or watch"
        int version "in the order saved"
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
        enum state "trying, in_force, held or replaced"
        string reason
    }
    RULE ||--o{ NAMED_LIMIT : "other Ns"
    RULE ||--o{ RULE_CHANGE : "history"
    RULE ||--o{ COUNT : "one per client"
```

Counts and answers live in Valkey, an in-memory key-value store (NFR2). The client picks the machine, so both change, and are copied, together. Rules live in Postgres, a relational database.

### Client Identity

The gateway's checked caller: user, else third-party account, else IPv4 address or IPv6 /64 block (FR2). People behind one IPv4 address share its limit; a many-user app has no total.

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
        G-->>C: responses to 2 and 3, 429 for 4 and 5
        C->>G: request 6
        G-->>C: 429 from memory, no ask
    else no answer
        G-->>C: 429 if an earlier refusal's proof holds or<br/>this server's own count is over, else pass
    end
```

The own count, a bucket of N started by the first lost answer, refuses no good client but lets each server pass N (NFR4).

**A flood can't overload its machine (EC1).** A refusal closes the rule on that server until a unit frees, or, above 10 a second, for 100 ms given proof: once N have arrived since some moment, the client is over until W after it. That leaves 100 servers × 10 = 1,000 asks/s plus those that pass: 1,800 in simulation, 5% of a machine's load.

**Every wait covers every rule (FR5).** The shared count knows the exact wait. Other refusals tell at least the longest W/N of the request's rules, by when each has freed a unit.

### Shared Count

A function that Valkey runs uninterrupted decides each ask:

```rust
fn decide(ask: Ask) -> Vec<Decision>;
enum Decision { Pass { would_refuse: Vec<RuleId> }, Refuse(Vec<Refusal>) }
```

**The rule.** `used` drains N per V, which is W minus 25 ms. A request passes if every rule it matches has room, and only then adds 1 to each, so refusals spend nothing (FR1) and a relentless client still gets N per V (EC4). The cost: almost 2N in a first window. `watch` rules only fill `would_refuse` (FR4).

**No good client is refused.** `used` never exceeds N, so a refusal means at least N passed within V. Asks over 20 ms old are dropped, so those N arrived within W, and this request makes more. The other 5 ms covers clock error, a takeover's included.

**Two rule versions at once.** Servers mix them for 20 s. A count judges by the newest it has seen, so it is carried over once (NFR3): a lower N scales `used` down, a higher one keeps it, a new window starts from zero. An id's `kind` and `endpoint` never change, even after a delete, so a count holds one kind of request (FR1). The cost: a limit on trial binds the trial server's clients everywhere.

### Count Takeover

Each machine copies changes to a replica in another zone, where a watcher judges it by servers' waits (EC2):

```mermaid
sequenceDiagram
    participant G as Gateway servers
    participant W as Watcher, beside the replica
    participant B as Replica
    participant P as Other primaries
    participant A as Old primary
    G->>W: every second: share of asks to the old primary unanswered after 5 ms, and after 20 ms
    Note over W: 10% late or 0.2% unanswered, seen from two zones,<br/>in 3 of the last 20 s: a dead machine is noticed by 4 s
    W->>B: take over
    B->>P: ask for votes
    Note over B,P: a primary votes once a round,<br/>and a lost round costs 4 s,<br/>so a dead zone's five<br/>replicas ask 0.2 s apart
    P-->>B: most agree, by 6 s
    B-->>G: new address, by 7 s (EC2 allows 10)
    A->>B: returns as a replica, so no client has two counts
    Note over W: no second takeover until it has copied them
```

One machine breaks NFR2 at 1% ÷ its 6.7% of requests = 15% late, or 3 slow seconds in 20, and NFR3, in simulation, at 0.5% unanswered. Trouble seen from one zone is a slow link (NFR5): alert, move nothing.

### Rule Delivery

```mermaid
sequenceDiagram
    participant O as Operator
    participant R as Rules service
    participant T as Trial gateway server
    participant M as Every count machine
    participant G as Other gateway servers
    O->>R: PUT rule, base 41
    R->>R: save change 42 as trying, in Postgres
    R-->>O: 200, version 42
    R->>T: rule set 42
    alt the trial server applies it and serves for 10 s
        T-->>R: applied
        R->>M: publish 42, keep 41 as previous
        G->>M: poll every 5 s, with the version in use
        M-->>G: rule set 42
        G->>G: apply and reopen closed rules, or keep 41
        M-->>R: 42 in use on every server
        R->>R: mark 42 in_force
    else it fails there, and alone on another server
        R->>R: mark 42 held, with the reason
        alt no newer edit of this rule is saved
            R->>M: publish the old text as version 43
        else one is
            Note over R: that edit goes on trial: until it lands,<br/>25 s later, 42 stays in the counts it reached
        end
    end
```

A change takes 25 s, or 40 behind a running trial (FR4); later ones share the next. After a failed or silent trial, each change is tried alone, so a held one stops no other. The old text gets its version in the transaction that finds no newer edit, so the edit saved last always wins in the counts. A restarted rules service resumes `trying` changes. Servers starting without Postgres get the last good set from count machines (EC3).

## Alternatives Considered

### Counting rule

**Chosen:** A bucket that drains N per window, with 25 ms of grace.

- **Each ask judged by its own rule version.** Pro: a trial stays on one server. Con: each switch rescales the count: halving 100 a minute let 363 through in 10 s, not 117 (FR1).
- **Endpoints editable in place.** Pro: one id for good. Con: mid-change, on 10 a minute, 10 exports can get a first search refused (FR1).
- **A log of request times.** Pro: never over N. Con: 3.6 million × 8 B = 29 MB for one client, trimmed while others wait (NFR2).
- **Calendar windows, or two weighted ones.** Pro: least memory. Con: the first pass 2N at once (NFR3); the second refuse good clients (FR1).

### Where the check runs

**Chosen:** A library in each gateway server.

- **A separate limiter service.** Pro: fits any gateway. Con: a second trip, 4 ms before queueing (NFR2).
- **Servers borrow shares of N.** Pro: few trips. Con: stranded shares refuse good clients (FR1).

### Count store

**Chosen:** Valkey, 15 primaries with replicas, split by client.

- **A replicated database.** Pro: durable counts. Con: each check waits for a second zone (NFR2).

## Failure Modes and Observability

Five failure modes matter:

- **A count machine or zone dies or slows.** Until takeover, each server allows N. A second failure before the counts are copied back needs an operator. Alert on late asks.
- **All count machines are unreachable.** The fixed rule holds a client to 100,000/s. Alert on own-count refusals.
- **Both asks are lost as a flood starts.** A server passes the 80 requests waiting, on a limit of 100. That is rare (Appendix) and a second failure, where NFR5 lets NFR3 go: the flood's own 1,800 asks/s slow no machine.
- **The address is our load balancer's.** Signed-out callers share one limit. Alert when 429s jump.
- **A valid rule is far too low.** Run `watch` first.

Metrics that track:

- Per rule, refused and `would_refuse` requests, and roughly how many clients (FR4).
- Time added, second asks, rule versions.

## Open Questions

1. **Is a round trip 2 ms at p99, and does a machine answer 50,000 asks/s?** Current design: assumed. If not, 1-second windows go, or machines are added.
2. **Are NFR1's load, FR3's 1,000 and a /64 block right?** Current design: assumed. More needs machines; a /56 holds 256 limits.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Shared Count | Function, versions (FR1, FR5, EC4). | none |
| 2 | Load test | Rates, trips, pauses (NFR1, NFR2). | Task 1 |
| 3 | Gateway Check | Closing, waits (NFR3, NFR4, EC1). | Task 1 |
| 4 | Count Takeover | Kill a machine, a zone; slow on and off; skew clocks (NFR5, EC2). | Task 1 |
| 5 | Rule Delivery | API, trials (FR3, FR4, EC3). | Task 3 |
| 6 | Client Identity | Behind the real balancer (FR2). | **Gateway team** (external, identity) |

## Appendix

**Arithmetic behind the bounds.**

- Overshoot: grace makes 1 ÷ (1 − 0.025) = 1.026 at W = 1 s; at 100N, 1% × 1% of asks missing both answers add 100N × 0.01% = 1%. NFR3 allows 10%.
- One zone lost: 10 of 15 primaries remain, enough to agree; 67 gateway servers take 7,500/s each, against 10,000 (assumed).
- Flood start: 400,000/s ÷ 100 servers × 20 ms = 80 requests waiting on each. With 1 message in 1,000 lost, 0 of 400 simulated starts broke NFR3, so under about 1 in 130; with 1 in 100, 30 did (1 in 13), at worst 2.0 times the bound.
- Remembered answers: 33,300/s × 25 ms = 830 a machine.
- New addresses in a flood: 400,000/s × 300 B = 120 MB/s. Past a cap, servers count new ones alone; other counts stay.
- Rule change: 5 s to the trial server + 10 s trial + 5 s publishing + 5 s poll = 25 s; 15 more behind a running trial, 15 more if a trial server dies: 55 s.
- Late asks: 10% leaves room for requests queued behind one. The ten worst reports are left out: one dead link moves no machine.

**What an ask and a refusal carry.**

```rust
struct Ask { id: AskId, client: ClientKey, answer_by: MachineTime,  // from replies
             requests: Vec<Vec<RuleLimit>> }
struct RuleLimit { rule: RuleId, version: u64, n: u32, window: Duration, mode: Mode }
struct Refusal { rule: RuleId, version: u64, wait: Duration, proof: Duration }
```

Closings and proofs run from the ask's sending, so they end early; the wait told runs from the answer, so it is never short. Servers ignore a closing older than their rule.

## References

- [Valkey: Cluster specification](https://valkey.io/topics/cluster-spec/), how machines agree on a takeover and an old primary returns.
- [Valkey: CLUSTER FAILOVER](https://valkey.io/commands/cluster-failover/), a takeover that doesn't need the primary.
- [Valkey: Functions](https://valkey.io/topics/functions-intro/), the uninterrupted step the count relies on.
- [Valkey: Benchmark](https://valkey.io/topics/benchmark/), the rates behind 50,000 asks/s.
- [Azure: Availability zones](https://learn.microsoft.com/en-us/azure/reliability/availability-zones-overview), one cloud's 2 ms target between zones.
- [Cloudflare: Counting things](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/), the two-counter estimate and remembered verdicts.
- [Google Cloud incident, June 12, 2025](https://status.cloud.google.com/incidents/ow5i3PPK96RduMcb1SsW), why rules go to a trial server first.
- [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585.html), status 429.
- [RFC 6177](https://www.rfc-editor.org/rfc/rfc6177.html), the IPv6 blocks sites are given.
- *System Design Interview*, vol. 1, the rate limiter chapter, the usual counting rules.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The count rule never refuses a request unless more than N arrived in the last W, and gives at most N + N×t/(W − 25 ms) from answered asks | The two proofs in Shared Count, where V = W − 25 ms, from FR1 and NFR2's 20 ms: a refusal at T needs `used` > N − 1; `used` rises only by passes and drains at most N in W − 25 ms from at most N; an ask is applied at most 20 ms after arrival plus 5 ms of clock error | inferred |
| The same, run as a whole protocol: 0 wrong refusals and 0 broken waits | The first simulation, run for round 0, 12/30/26: 100 gateway servers, one count machine, one-way delay 0.2 ms plus an exponential mean of 0.3 ms, 5% or 10% of messages up to 30 ms slower, up to 2% lost. "Wrong" means that at the moment of refusal no matched rule had more than N arrivals in the last W, refused included. Clients inside their limits, with bursts of N at a window's edge, on 1,000/s, 10/s, and 10/s with 100/min at once: 0 refused of about 238,000. Bursts over the limit: 0 wrong of about 303,000 refusals, and at most 1.088 times FR1's bound or one request over it. FR5: 740 refused requests sent again after their wait, with nothing passed in between: all passed | observed |
| The 25 ms of grace is needed | Same simulation, 60 runs of 12 bursts of 1,000 on one server, rule 1,000/s, 10% of messages slow: with the grace 0 of 720,000 refused, also when asks are accepted 5 ms late; without it 595 good requests refused | observed |
| The 100 ms pause needs its proof | Same simulation, a client 3% to 8% over 1,000/s that goes silent after a refusal and sends one request 85 to 97 ms later: with proof 0 of 167 refused, without it 165 of 165 | observed |
| Refusals must not spend another rule's allowance | Same simulation, 10/s on search with 90% of a 200/s flood, and 1,000/min on everything: 101% of the second limit passes; if refused requests are charged, 21%, which breaks EC4 | observed |
| A client that never stops keeps at least half of N per window on average | Same simulation, floods of 1.05 to 400 times the limit on 1,000/s, 10 times on 10/s, 5 times on 1/s, 1.1 times on 100/min, and two rules at once: the lowest average was 0.85 N (1/s), all others 1.0 N or more. Single windows of the 1/s rule could be empty; EC4 speaks of the average | observed |
| 400,000 requests/s become about 1,800 asks/s, and pass at most 1.021 times FR1's bound | Same simulation, fixed rule, 5 s, and 5 runs of 2 s with 0.1% loss: 1,710 to 1,782 asks/s. Without the pause, 100,000 requests/s made 50,000 asks/s. The highest rate seen with it was 2,070, at 10,000 requests/s. 1,800 ÷ 33,300 = 5.4% | observed |
| A server that loses both asks at a flood's start breaks NFR3 on a small limit | Same simulation, 400 flood starts at 400,000/s on 100/min: at 0.1% message loss 0 went over 10%; at 1% loss 30 did, the worst at 2.0 times the bound. Arithmetic in the Appendix | observed |
| Once a server holds proof, a lost answer passes nothing | Same simulation: 5,000 requests/s for 10 minutes on 100/min, 1% loss: 0 passed unanswered, 41 refused at step 4 | observed |
| Outage behavior | Same simulation, machine silent for 6 s, then counts from zero: 0 wrong refusals and no wait over 20 ms. A flood of 100,000/s that starts during the outage on 100/min passed 10,900, the most NFR4 allows: 100 servers × (100 + 9 refilled in 5.5 s) = 10,900 | observed |
| Carry-over when N changes | A second simulation, one bucket, no delays, 400 runs per case, 100 to 50, 50 to 100, 100 to 10, 100 to 1,000: scale down and keep up gave 0 wrong refusals; keeping `used` when lowering gave 13; scaling it when raising gave 210 and 1,182. Changing W was not simulated; an empty bucket can't refuse wrongly | observed |
| The two-counter estimate refuses good clients; calendar windows let 78% more than N through at once | A third simulation, one machine, no delays, N = 100, W = 1 s, 200 runs of random bursts: the estimate refused wrongly 30,877 times in 358,054 requests; calendar windows went 78.5 over; the bucket and the log 0 and 0 | observed |
| A second ask must find the first one's answer | The checkpoint-1 simulation, a rewrite of the first one run 12/30/26 with the same made-up delays, remembered answers kept until `answer_by`: good clients on 1,000/s, and on 10/s, 100/min and 1,000/s at once, 2% of messages lost: 0 refused of 110,646 requests, with 4,873 second copies answered from memory. With answers forgotten, 993 good requests refused. D1's case, 100 at once to one server on 100/min, 5% lost, 2,000 runs: 0 refused, against 6,918 | observed |
| The revised protocol still refuses nobody wrongly | Same simulation, bursts over the limit on 1,000/s, on three rules at once, on 1/s, and on 5 per 2 s with 10/s, clocks up to 5 ms off: 0 wrong of 305,128 refusals. EC1 again at 400,000/s with 0.1% loss: 1,721 asks/s and 1.02 times FR1's bound. EC4 again: lowest average 0.86 N (1/s), all others 0.998 N or more | observed |
| Newest version wins: one carry-over a change, no wrong refusals | Same simulation, one trial server from the start, the others 15 to 20 s later. 100/min halved under a flood of 200/s: 8.7 passed in the 10 s trial, against 363 if each ask applies its own version, where FR1 allows 100 + 100 × 10 ÷ 60 = 117; window 60 to 30 s: 132 against 1,231. Changes of N 100 to 50, 50 to 100, 100 to 10, and of W 60 to 10 s and back, published and held back, 60 runs each: at most one carry-over a change (two when held back), 0 wrong refusals, 0 of 72,506 requests refused of clients inside the smaller limit | observed |
| A held rule needs a newer version of its old text | Same simulation, 100/min to 50 held back: without it the count passes 50 a minute from then on, with it 100 | observed |
| A wait from memory or the own count covers every matched rule | Same simulation: a refused client goes silent and asks again after its wait. No loss, refusals from memory and from the shared count, 3 pairs of rules: 0 of 1,299 refused again; if only the closed rule's wait is told, 11 of 249 on 1/min with 100/h. Waits from the own count and from a proof arise only after lost answers: at 20% loss, 60 of 860 were refused again, each because the retry itself got no answer while an old proof held, a second failure (NFR5) | observed |
| A wait is at most the longest W among the request's rules, as FR5 now asks (Amendment 12/30/26) | W/N is at most W in each rule, and W is whole seconds, so rounding up stays inside it. It can exceed the W of the rule named: 1,000/s closed, beside 30 a minute, tells 2 s | inferred |
| One machine breaks NFR2 at 15% late, or when fully slow for 3 seconds in 20, and NFR3 at 0.5% unanswered | 1 ÷ 15 = 6.7%; 1% ÷ 6.7% = 15%; 3 ÷ 20 = 15%, and 2 in 20 is 6.7% × 10% = 0.67% of requests, inside NFR2's 1%. Same simulation, asks that miss both answers at random, seven floods of 10 to 400 times their limit: NFR3 held at 0.2%, and broke in some intervals at 0.5% on 10/s and 1,000/s, at most 1.63 times the bound | observed |
| The watcher's lines fire on a slow machine or zone, and not on a normal machine or a slow link | A simulation of reports only, for checkpoint 2: 100 servers in 3 zones, 333 asks/s each to 15 machines, the ten worst reports left out, 200 runs of 60 s a case. A dead machine, 12% late, slow 2 seconds of 3, slow 1 second of 6, a dead zone, and a zone slow in and out: the right machines moved every time, none wrongly; a dead one after 3 bad seconds. 1% late, ten servers with dead links, and a slow link between two zones: none moved. Unanswered, 2,000 runs: 0.5% always fired, 0.04% never, also with 6 dead links. The old line, 3 s running over all servers, missed 2 seconds of 3 and moved 10 sound machines for the slow link | observed |
| Holding back whenever most machines look slow would break EC2 | Same simulation, a zone slow in and out: its own servers see all 15 machines late, so all 15 cross the line and the 5 slow ones would stay. Two zones' servers see only those 5 late | observed |
| Five replicas that ask for votes at the same moment lose rounds; 0.2 s apart they don't | The specification: a primary votes once an epoch, and a lost election is tried again after at least 4 s, https://valkey.io/topics/cluster-spec/, read 12/30/26. The source: a requested takeover skips the random delay, https://github.com/valkey-io/valkey/blob/4fbab5740bfef66918d6c2950dd2b3b4e07815a2/src/cluster_legacy.c#L4585, read 12/30/26. A simulation of votes only, 10 primaries left, 5,000 runs: at the same moment some election failed every time, 0.2 s apart never, the last won after 0.8 s | observed |
| Second asks can keep a machine slow for good | A queue simulation, 33,300 asks/s, 20 µs an ask, late asks costing the same: after a pause of 8, 20, 50 or 200 ms requests were still unanswered 5 s later, when it ended; when servers that missed half of at least 10 asks in 100 ms sent no second ones, the last was 92, 127, 221 and 667 ms after the pause began | observed |
| 5 ms covers a takeover's clocks if server error and machine difference together stay inside it | Same simulation, a replica 50 ms behind in copying, server clocks up to 2.5 ms off, good clients: new clock 0 or 2.5 ms either way: 0 of 360,000 refused; 20 ms behind, 14 refused; 50 ms behind, 189. That real clocks stay inside 5 ms is assumed; Task 4 measures it | observed |
| A count holds one kind of request, because an id's endpoint never changes | A simulation for checkpoint 2, the one above with endpoints, removals and a changed window told from the count's own window. D4's case: 10 exports, then one search: refused when the endpoint is edited in place, passed with a new id. 600 random runs a case: edited in place, 678 wrong refusals of 29,793, and 226 of 93,175 good requests refused; a new id beside the removed one: 0 of 24,116, and 0 good refused. An id deleted and made again 5 s later with the same endpoint, with N the same or halved, or W a sixth or six times as long: 0 wrong, 0 good refused, at most one carry-over | observed |
| The edit saved last always wins in the counts, and `in_force` says so | Same simulation behind a model of the rules service (trials, changes tried alone, publishing, polls): 400 runs, 1,577 random edits, 522 held. With the old text put back only if no newer edit is saved: 0 of 877 versions shown `in_force` were overruled in a count, and every count ended on the right text; when the old text was always put back, 10 of 939 and 60 counts were wrong. 0 wrong of 279,551 refusals, 0 of 64,551 good requests refused | observed |
| The version rules keep NFR3, EC4 and FR5 | Same model, 150 floods through 1 to 4 edits: once the last is in force, never over FR1's bound, a client over its limit averages at least 0.99 N a window, and 380 requests sent again after their wait all passed | observed |
| `watch` counts as if in force and refuses nothing | Same simulation, 50/min in `watch` beside 100/min enforced: 0 refused, 2,006 recorded; the same rule enforced refuses 2,006 | observed |
| Not tested | More than one count machine, a real election, a version change during a takeover, a full memory, the rules service's restarts, its Postgres transactions and two edits at the same instant (the model saves edits one by one), a changed `kind` (refused like a changed endpoint), a change to a named client's N alone, a machine slow for fewer than 3 seconds in 20, whose clients live on NFR4 in those seconds, the estimate of distinct clients, real clocks, and the limiter's own processing time. The network delays are made up, so its latencies are no evidence for NFR2 | observed |
| 3 GB of counts, 200 MB on each of 15 machines | NFR1: 10 million clients × 3 rules × 100 B (the size is assumed, from `design-doc/rate-limiter/scoping.md`) = 3 GB, doubled by the replicas; ÷ 15 = 200 MB | assumed |
| Each request's three rules share one record on one machine | FR2: each request counts against one client; NFR1: 3 rules a request | inferred |
| 50,000 asks/s a machine | Valkey's benchmark page shows 74,239 SET/s without pipelining and 403,063 with it, https://valkey.io/topics/benchmark/, read 12/30/26. No figure for a stored function of this size: none yet, Task 2 measures it | assumed |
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

## Objection responses

None yet.
