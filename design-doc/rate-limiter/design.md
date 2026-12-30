# RFC: Rate Limiter

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

A company's public API sits behind about 100 gateway servers in its busiest region. Nothing limits how much one client sends.

## Problem Statement

One client can add 400,000 requests a second to a peak of 500,000. If servers count alone, a limit of 100 lets 10,000 through. The forcing question is how to share one count per client, within milliseconds, without its failure becoming the API's.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Each rule allows a client N matching requests per window W: one is rejected only if, for some rule, more than N arrived in the last W, counting it; at most N + N×t/W pass in any time t, and rejections use up no allowance. |
| FR2 | Using the identity that the existing gateway has checked, each request counts against one client: the user it acts for, else the third-party account that owns its API key, else the caller's own IPv4 address or IPv6 block. |
| FR3 | Operators can set rules for users, accounts or addresses, with W from 1 second to 1 hour, on one endpoint or all together, and another N for named clients; a fixed rule, 1,000 a second over all endpoints, covers every client, named or not (assumed). |
| FR4 | An operator can add, change or remove a rule in one named region without a deploy, in force there within 60 seconds, and can first run it in watch-only mode, which records what it would have rejected and rejects nothing. |
| FR5 | A rejected client gets a 429 naming the limit it hit and a wait in whole seconds, at most W, after which the same request passes unless the client got another through meanwhile or a rule changed. |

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

- Shedding total load: something behind the gateway must.
- Network-level attacks, password guessing: other defenses.
- Limits on concurrent requests, or by cost.
- Billing, quotas over an hour: durable counts.
- One limit across regions: too slow (NFR2).
- Internal calls: they skip the gateway.

## Estimates

All rest on assumed inputs.

- **Asks.** One message, an ask, covers a request's three rules: 500,000/s (NFR1). At 50,000/s a machine that needs 10; 15 take 33,300/s each.
- **Memory.** 10 million × 300 B = 3 GB: asks set the count.
- **Time.** A round trip between zones is 2 ms; behind another ask, 4, inside NFR2's 5. A second ask at 8 ms returns by 12, inside 20.
- **Overshoot.** The 25 ms grace below adds 2.6% at 1-second windows; a client at 100N, with 1% × 1% of asks missing both answers, adds 100N × 0.01% = 1%. NFR3 allows 10%.

## Proposed Solution

### Overview

This RFC adds a limiter to each gateway server that asks one in-memory count per client, and passes requests unanswered after 20 ms. NFR3 fails if a flood's first ask is lost twice (Open Question 1); NFR2 rests on unmeasured round trips (Open Question 2).

*Diagram: clients; 100 gateway servers, limiter inside; asks (thick) to 15 count machines, each with a replica and watcher in another zone; rules service, Postgres; rule sets reaching servers through count machines.*

Deep dives: the Gateway Check, where floods could switch limits off, and the Shared Count, where good clients could be refused.

### API

Callers see `429`, `Retry-After` in seconds, and `{"rule", "limit", "window_s"}`; if two rules refuse, the longer wait (FR5). Operators call one region (FR4):

- `PUT /v1/rules/{id}` `{kind, endpoint, n, window_s, mode, named}`: safe to repeat. `kind`: user, account or address; `endpoint`: one or `*`; `mode`: `enforce` or `watch`; `named`: other Ns by client. `400`: invalid; `403`: the fixed rule; `409`: changed since read.
- `DELETE /v1/rules/{id}`: `204`, even if gone.
- `GET /v1/rules?after={id}`: 100 a page.

### Data model and storage

Requests update one client's counts; servers read all rules; operators edit one.

```text
counts, key = client ("u:71", "a:9", "4:203.0.113.7", "6:<block>")
  per rule:  version, n, window
             used, used_at      the bucket
             since, arrivals    refused too
rules         rule_id PK, kind, endpoint, n, window_s, mode, version
named_limits  (rule_id, client) PK, n
rule_changes  version PK, rule_id, who, at, change
```

Counts live in Valkey, an in-memory key-value store (NFR2) that runs one command at a time. The key picks the machine, so a client's counts change together. Rules live in Postgres, a relational database.

### Client Identity

The gateway's checked caller: user, else third-party account, else IPv4 address or IPv6 /64 block (FR2).

### Gateway Check

A library in the gateway handles each request:

```text
1. closed?  a matched rule is closed here: refuse.
2. ask      join the client's next ask; one is in flight per client.
3. 8 ms     no answer: resend on another connection. Same id, so the
            machine counts it once.
4. 20 ms    after arrival: refuse if an earlier refusal's proof holds or
            this server's own count is over; else pass (NFR4).
```

The own count is a bucket of N, started by the first lost answer.

**A flood can't overload its machine (EC1).** A refusal closes the rule on that server until the next unit is free. At 1,000 a second that is 1 ms, too soon for 100 servers, so rules above 10 a second close for 100 ms, given proof: once N have arrived since some moment, the client is over until W after it. That leaves 100 servers × 10 = 1,000 asks/s plus those that pass: 1,800 in simulation, 5% of a machine's load.

```mermaid
sequenceDiagram
    participant C as Client
    participant G as Gateway server
    participant M as Count machine
    C->>G: request 1
    G-xM: ask 7, request 1, lost on the way
    C->>G: requests 2 to 5
    Note over G: they wait for the next ask
    G->>M: ask 7 again at 8 ms
    M-->>G: request 1 passes
    G-->>C: response to request 1
    G->>M: ask 8, requests 2 to 5
    M-->>G: 2 and 3 pass, 4 and 5 refused, rule closed
    G-->>C: responses to 2 and 3, 429 for 4 and 5
    C->>G: request 6
    G-->>C: 429 from memory, no ask
```

**Pros:** lost answers never refuse good clients. **Cons:** they can let N through per server.

### Shared Count

A stored function, which Valkey runs uninterrupted, decides each ask:

```rust
fn decide(ask: Ask) -> Vec<Decision>;  // one per request
enum Decision { Pass, Refuse(Vec<Refusal>) }
struct Refusal { rule: RuleId, wait: Duration, proof: Duration }
```

**The rule.** `used` drains N per V, which is W minus 25 ms, never below zero. A request passes if every rule it matches has room, and only then adds 1 to each, so refusals spend nothing (FR1). `watch` rules only record (FR4).

**No good client is refused.** `used` never exceeds N, and V drains at most N, so a refusal means at least N passed within V. Asks over 20 ms old are dropped, so those N arrived within W, and this request makes more. The other 5 ms covers clock error; replies carry the machine's clock.

**No client gets far over.** It gets N, then N per V, even if it never stops (EC4). A unit frees within W/N, so no wait exceeds W (FR5).

**Pros:** two numbers, whatever N is. **Cons:** an idle client can get almost 2N at first (FR1).

### Count Takeover

Each machine copies changes to a replica in another zone, where a watcher asks the primary ten times a second. If half go unanswered for 3 s, dead or slow, the replica takes over: 2 s for most primaries to agree and 1 s for servers to learn make 6 of EC2's 10. The old machine returns as a replica, so no client has two counts.

### Rule Delivery

```mermaid
sequenceDiagram
    participant O as Operator
    participant R as Rules service
    participant T as Trial gateway server
    participant M as Every count machine
    participant G as Other gateway servers
    O->>R: PUT rule
    R->>R: save the rule and who changed it in Postgres
    R-->>O: 200, version 42
    R->>T: rule set 42
    T-->>R: applied, serving for 10 s
    R->>M: publish 42, keep 41 as previous
    G->>M: poll every 5 s
    M-->>G: rule set 42
    G->>G: apply, or keep 41 and report
```

A change takes 25 s (FR4) and reopens closed rules. One the trial server can't apply is never published. Servers starting while Postgres is down get the last good set from count machines (EC3).

## Alternatives Considered

### Counting rule

**Chosen:** A bucket that drains N per window, with 25 ms of grace.

- **A log of request times.** Pro: never more than N in any window. Con: 29 MB for one client at 3.6 million an hour, trimmed while others wait (NFR2).
- **Two counters, the last window's weighted.** Pro: least memory. Con: assumes even spacing; refused good clients in simulation (FR1).
- **A counter per calendar window.** Pro: simplest. Con: two windows' N pass at once (NFR3).

### Where the check runs

**Chosen:** A library in each gateway server, asking a shared count.

- **A separate limiter service.** Pro: fits any gateway. Con: a second trip, so 4 ms before queueing (NFR2).
- **Servers borrow shares of N.** Pro: few trips. Con: unused shares strand on other servers, refusing good clients (FR1).

### Count store

**Chosen:** Valkey, 15 primaries with replicas, split by client.

- **Our own in-memory service.** Pro: ordinary code. Con: we build replication and takeover (EC2).
- **A replicated database.** Pro: durable counts. Con: each check waits for a second zone (NFR2).

## Failure Modes and Observability

Four failure modes matter:

- **A count machine or zone dies or slows.** Until takeover, each server allows its own N. Watch unanswered asks per machine.
- **All count machines are unreachable.** The fixed rule holds a client to 100,000/s. Alert on own-count decisions.
- **The address is our load balancer's.** Signed-out callers share one limit. Alert when 429s jump.
- **A valid rule is far too low.** Run `watch` first; alert on its 429s.

Metrics that track:

- Time added (p99, maximum), second asks, rule version per server.

## Open Questions

1. **Can NFR3 hold in a flood's first 20 ms?** A server missing both answers passes 80 requests on a limit of 100, as NFR4 requires. Current design: assumed rare. Otherwise NFR3 loosens.
2. **Is a round trip 2 ms at p99, and does a machine answer 50,000 asks/s?** Current design: assumed. If not, 1-second windows go, or machines are added.
3. **Is /64 the right IPv6 block?** Current design: assumed. A /56 holds 256 limits.
4. **Are NFR1's load and FR3's 1,000 right?** Current design: assumed. More needs more machines.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Shared Count | The function (FR1, FR5, EC4). | none |
| 2 | Load test | Rates, trips (NFR1, NFR2). | Task 1 |
| 3 | Gateway Check | Closing, own counts (NFR3, NFR4, EC1). | Task 1 |
| 4 | Count Takeover | Kill, slow (NFR5, EC2). | Task 1 |
| 5 | Rule Delivery | API (FR3, FR4, EC3). | Task 3 |
| 6 | Client Identity | Keys, behind the real balancer (FR2). | **Gateway team** (external, identity) |

## Appendix

**Arithmetic behind the bounds.**

- Grace: 1 ÷ (1 − 0.025) = 1.026 at W = 1 s; 1.0004 at 1 minute.
- One zone lost: 10 of 15 primaries remain, enough to agree; each still takes 33,300/s. 67 gateway servers take 7,500/s each, against 10,000 (assumed).
- EC2's worst client: 100 servers × (1,000 + 10 s × 1,000/s) = 1.1 million in 10 s.
- Flood start: 400,000/s ÷ 100 servers × 20 ms = 80 requests waiting on each. Past 400 servers, each sees under 1,000/s, and its own count misses the flood.
- A flood of new addresses: 400,000/s × 300 B = 120 MB/s. Past a cap, machines stop recording new addresses and servers count them alone; users and accounts keep their counts.
- Rule change: 5 s to the trial server + 10 s trial + 5 s publishing + 5 s poll = 25 s.
- Request log: 1,000/s × 3,600 s × 8 B = 29 MB.

**What an ask carries, and what a server keeps per rule and client.**

```rust
struct Ask { id: AskId, client: ClientKey, answer_by: MachineTime,
             requests: Vec<Vec<RuleLimit>> }
enum RuleState {
    Open,
    Closed { until: Instant, over_until: Instant },  // the proof
}
```

Both instants run from the ask's sending, so they end early; the wait told to the client runs from the answer, so it is never short.

**A changed limit.** Lowering N scales `used` down in proportion; raising it keeps `used`; a new W starts from zero. Doing the reverse refused good clients in simulation.

**Count Takeover.** A machine is taken over at most once in 10 minutes without an operator. Servers stop waiting for one that misses half its asks.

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
| The same, run as a whole protocol: 0 wrong refusals and 0 broken waits | A simulation run for this design, 12/30/26: 100 gateway servers, one count machine, one-way delay 0.2 ms plus an exponential mean of 0.3 ms, 5% or 10% of messages up to 30 ms slower, up to 2% lost. "Wrong" means that at the moment of refusal no matched rule had more than N arrivals in the last W, refused included. Clients inside their limits, with bursts of N at a window's edge, on 1,000/s, 10/s, and 10/s with 100/min at once: 0 refused of about 238,000. Bursts over the limit: 0 wrong of about 303,000 refusals, and at most 1.088 times FR1's bound or one request over it. FR5: 740 refused requests sent again after their wait, with nothing passed in between: all passed | observed |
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
| Not simulated | More than one count machine, a takeover with a replica that lags, the 10-minute rule, servers that stop waiting, `watch` rules, a full memory, real clock drift, three rules at once, and the limiter's own processing time. The network delays are made up, so its latencies are no evidence for NFR2 | observed |
| 3 GB of counts, 200 MB on each of 15 machines | NFR1: 10 million clients × 3 rules × 100 B (the size is assumed, from `design-doc/rate-limiter/scoping.md`) = 3 GB, doubled by the replicas; ÷ 15 = 200 MB | assumed |
| Each request's three rules share one record on one machine | FR2: each request counts against one client; NFR1: 3 rules a request | inferred |
| 50,000 asks/s a machine | Valkey's benchmark page shows 74,239 SET/s without pipelining and 403,063 with it, https://valkey.io/topics/benchmark/, read 12/30/26. No figure for a stored function of this size: none yet, Task 2 measures it | assumed |
| A function runs as one step and blocks all other clients meanwhile | https://valkey.io/topics/functions-intro/, read 12/30/26 | observed |
| A replica can take over without its primary, if most primaries agree; the election waits 0.5 to 1 s; an old primary becomes a replica; a primary cut off from most stops taking writes; replication is asynchronous | https://valkey.io/topics/cluster-spec/ and https://valkey.io/commands/cluster-failover/, read 12/30/26 | observed |
| Takeover ends in 6 s | 3 s of watching, 2 s to agree (1 s of election delay from the specification, 1 s for votes, assumed), 1 s for servers to learn the address (assumed). None yet; Task 4 measures it | assumed |
| The watcher is needed | The specification's failure detection reacts to a node that is not reachable; EC2 also covers one that answers too slowly | inferred |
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

## Objection responses

None yet.
