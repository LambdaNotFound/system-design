# Counting alone vs failing closed for Rate Limiter

Design: [rate-limiter](../design_docs/rate-limiter/rfc.md) · Compared with: Hello Interview's [Distributed Rate Limiter](https://www.hellointerview.com/learn/system-design/problem-breakdowns/distributed-rate-limiter) · Reviewed in: rounds 1 to 5 ([ledger](../design_docs/rate-limiter/review-ledger.md)) · Decided: 12/30/26, counting alone, by a persona in the user's place

## Mostly the same design

Both put the check in the API gateway, keep the counts in an in-memory store, give each client to one machine, use a bucket that refills steadily, decide in one uninterrupted step, answer `429`, and send new rules to the gateways. Someone who knows one can present the other. They part over one question.

## The question

About 100 gateway servers share the counts. A count machine dies, and until its copy takes over, some requests can't be checked. Do they pass?

## The answers

| While one of 24 count machines is out | A normal client on it | A client flooding with 400,000 requests/s |
| --- | --- | --- |
| **Fail closed:** refuse | Refused. About 4% of traffic, 20,800 requests/s, 208,000 over the 10 seconds EC2 allows | Stopped |
| **Fail open:** let pass | Passes | Passes in full, next to a peak of 500,000 |
| **Count alone:** each gateway server keeps its own count | Passes | Held to its limit at each server, at most 100 times the limit in all. Servers that already know it is over the limit go on refusing |

Hello Interview rates closed and open as equally good and picks closed for a social network. Its reason is sound: the store tends to fail during a rush, exactly when letting everything pass would take down what lies behind.

This design's NFR4 asks for the third: an unanswered check passes, unless the server's own count says no.

## Why counting alone

- **The limiter must not be the outage.** Failing closed turns the loss of one machine into errors for clients who did nothing wrong. FR1 allows a refusal only if the client really was over its limit, and NFR5 keeps that in force even when two things fail.
- **Open and unguarded is too much.** One flood would almost double the peak.
- **It costs little.** The server needs a count in memory only for the clients whose checks went unanswered.

Its weakness is plain arithmetic: a limit of 100 may let 10,000 through if the client reaches every server. Ten seconds of that is acceptable for protecting a service. It isn't for money, or for password attempts.

**Slow is the harder failure.** A dead machine is noticed at once. One that answers in 30 ms is worse, because every request waits for it. So a request waits at most 20 ms (NFR2) and then uses the server's own count, and a machine that is often late is replaced as if it were dead. Reviews found two blocking flaws in the line that decides this: one machine stalling in short bursts (R1-2), and a whole zone a little slow (R2-1).

## When failing closed is better

- Each request that passes does harm by itself: payments, sign-in attempts, paid calls to others.
- What lies behind has no protection of its own and would fall over.
- Attackers could cause the failure on purpose to remove the limit.

The choice can differ by rule. A limiter that fails closed for `/login` and counts alone for `/timeline` is a good answer, and neither design spells it out.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Load | 1 million requests/s, 10 Redis machines | 500,000/s in the busiest region, three rules each, 24 machines in pairs across zones |
| Reply | `429` with the limit, what is left and when it resets | `429` with the limit that was hit and a wait after which the same request passes (FR5) |
| A client that floods | A blocklist after repeated refusals, and protection in front of the gateway | The gateway closes the rule for a moment and stops asking, so a flood costs its count machine about ten checks for each request that passes |
| New rules | Pushed, for example through ZooKeeper, or polled every 30 seconds | Tried on a few servers first and then everywhere, in 35 seconds, since a bad rule could crash every gateway at once |
| Watch-only rules | Not covered | Record what they would refuse (FR4) |

The headers with the remaining allowance are a core requirement at Hello Interview. This design sends nothing until a client is refused. Adding them is cheap and worth saying.

## In an interview

Follow Hello Interview's order: who is the client, which algorithm, where the counts live, how to split them. At "what if Redis is down?", name open and closed with one example each. Then offer the third answer and its weakness in one sentence: "Each gateway counts alone, so the worst case is the limit times the number of gateways."

## Check your understanding

1. The load balancer sends each client always to the same gateway server. What does that do to the worst case of counting alone, and what new problem does it bring?
2. The copy that takes over starts every count from zero. How much can a client gain, and how often?
3. A limit of 5 password attempts a minute, on 100 servers. Which answer, and what do users see during a failure?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/rate-limiter/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own arithmetic:** 4% and 20,800 requests/s (500,000 ÷ 24), 208,000 (times 10 s).
