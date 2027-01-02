# Requirement doc: Rate Limiter

Status: signed-off 12/30/26
Signed by: a persona, at the user's request; the user has not read or approved this doc
Slug: rate-limiter
Route: design
Scoping record: design_docs/rate-limiter/scoping-record.md

## Problem Statement

One client of a large company's public API can take the capacity that everyone else needs: 400,000 requests a second, the size of an attack [Cloudflare has reported](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/), would add 80% to a peak of 500,000 in the busiest region (assumed). A client's requests land on any of about 100 gateway servers there, so if each server counts alone, a limit of 100 a minute lets 10,000 through (inferred). The teams behind the API need one limit per client across all the servers, kept by a limiter that can't take the API down itself. Out of scope: shedding total load; network-level attacks; password guessing; limits on concurrent requests; requests that cost different amounts; billing and quotas longer than an hour; one limit across regions; calls between internal services.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Each rule allows a client N matching requests per window W: one is rejected only if, for some rule, more than N arrived in the last W, counting it; at most N + N×t/W pass in any time t, and rejections use up no allowance. |
| FR2 | Using the identity that the existing gateway has checked, each request counts against one client: the user it acts for, else the third-party account that owns its API key, else the caller's own IPv4 address or IPv6 block. |
| FR3 | Operators can set rules for users, accounts or addresses, with W from 1 second to 1 hour, on one endpoint or all together, and another N for named clients; a fixed rule, 1,000 a second over all endpoints, covers every client, named or not (assumed). |
| FR4 | An operator can add, change or remove a rule in one named region without a deploy, in force there within 60 seconds, and can first run it in watch-only mode, which records what it would have rejected and rejects nothing. |
| FR5 | A rejected client gets a 429 naming the limit it hit and a wait in whole seconds, at most W, after which the same request passes unless the client got another through meanwhile or a rule changed. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** At peak the busiest region checks 500,000 requests a second from 10 million clients active in an hour, each request against 3 of 1,000 rules, the fixed one included, on about 100 gateway servers (assumed). |
| NFR2 | **Latency.** At that peak the check adds, in the gateway server, at most 5 ms to 99% of requests in any minute, and no request waits for it longer than 20 ms (assumed). |
| NFR3 | **Accuracy.** As an exception to FR1, a client that sends more than its limit may get 10% more through than FR1 allows, or one request if that is more, including what NFR4 lets through (assumed). |
| NFR4 | **Failure.** When the limiter can't answer within 20 ms, the request passes, as an exception to FR1 that counts toward NFR3's 10%, unless the client is over its limit on the count that its gateway server keeps itself, or that server has been told so. |
| NFR5 | **One failure at a time.** At NFR1's peak, every row holds during any one of EC1 to EC3, but for the exceptions it names; whatever else fails in the limiter, FR1's "rejected only if", NFR2's 20 ms and NFR4 still hold, though NFR3 may not. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | One client sends 400,000 requests a second on top of NFR1's peak: NFR3 still holds for it, and NFR2's 5 ms for all other clients, measured without its requests. |
| EC2 | A machine or zone that holds counts fails, dead or too slow: as an exception to FR1's maximum, FR5, NFR2's 5 ms and NFR3, NFR4 applies to its clients for at most 10 seconds (assumed), and then their counts restart from zero at most once. |
| EC3 | A rule that can't be applied arrives, or the place where rules are kept is down: every gateway server, one just started included, goes on with the last rules that worked, as an exception to FR4. |
| EC4 | A client ignores its waits and sends more than N requests in every window W: its rule still passes at least half of N per window on average, unless another rule rejects them. |

## Amendment 12/30/26

Made by the persona that signed this doc, at the user's request, during the design loop and before any approval. The user has not read or approved it.

**FR5.** The row now reads:

| ID | Requirement |
| --- | --- |
| FR5 | A rejected client gets a 429 naming the limit it hit and a wait in whole seconds, at most the longest W of the rules the request matches, after which the same request passes unless the client got another through meanwhile or a rule changed. |

Why: a request matches several rules, each with its own W, and the row was written with one in mind. A wait that covers all of them can be longer than the window of the limit that the 429 names. Example: a server that has a client's 1,000 a second closed can't know how full the client's 30 a minute is, so it tells 2 seconds, by when both rules have freed a request.

## Amendment 12/31/26

Made by the persona that signed this doc, at the user's request, during the design loop and before any approval. The user has not read or approved it.

**EC2.** The row now reads:

| ID | Edge case |
| --- | --- |
| EC2 | A machine or zone that holds counts fails, dead or too slow, or an operator restarts, replaces or adds such machines, one at a time and at most once an hour for any client: as an exception to FR1's maximum, FR5, NFR2's 5 ms and NFR3, NFR4 applies to its clients for at most 10 seconds (assumed), and then their counts restart from zero at most once. |

Why: restarting, replacing or adding a count machine empties its counts just as a failure does, and no row allowed that. Example: a client on 100 an hour can get 200 in the hour in which its machine is restarted. No good client is refused, and planned work gives no client a second fresh allowance within the hour.

## Amendment 01/01/27 (after approval)

Made by the user, 01/01/27: "Amend NFR5", choosing to allow one bounded restart per bad rule after review V1 check 2 escalated. The wording below is Claude's, written on that decision.

**NFR5.** The row now reads:

| ID | Requirement |
| --- | --- |
| NFR5 | **One failure at a time.** At NFR1's peak, every row holds during any one of EC1 to EC3, but for the exceptions it names; whatever else fails in the limiter, FR1's "rejected only if", NFR2's 20 ms and NFR4 still hold, though NFR3 may not, except that a rule whose fault shows only after its trial may fail the requests in flight on each server it crashes, or take every server down at once for one restart (assumed), before the change is stopped without an operator. |

Why: the limiter runs inside each gateway process, so a crash in a rule fails the requests that process holds. A fault that every server meets at the same moment, such as one set off a fixed time after a rule set loads, restarts all of them together, and the API is down for that one restart. The design stops such a change with no operator when the fault marks a rule and crashed processes restart on their own host, so that outage is bounded; a memory kill, a fault in the build and hosts replaced at each crash still loop until an operator acts, and stay against this row. Running rules in a process of their own would remove it, at the cost of a local hop on every request.

## Amendment 01/01/27 (after approval), second

Made by the user, 01/01/27: "Correct that sentence", and then "Add the amendment", so that the Problem Statement agrees with NFR5 as amended above. The wording below is Claude's, on that decision.

**Problem Statement.** Its sentence "The teams behind the API need one limit per client across all the servers, kept by a limiter that can't take the API down itself." now reads:

The teams behind the API need one limit per client across all the servers, kept by a limiter that can't take the API down itself, except for one restart of every server when a rule's fault shows only after its trial (NFR5).

Why: the amended NFR5 lets such a fault take every server down at once for one restart before the change is stopped without an operator, and the Problem Statement still said the limiter could never take the API down. The exception allows no more than NFR5 does.
