# Scoping record: Rate Limiter

Mode: interview
Origin: scope-problem 12/29/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered
Covered: 12/30/26
Decomposed: 12/30/26
Reader test: 12/30/26
Swept: 12/30/26
Humanized: 12/30/26
Final check: 12/30/26

The interview's answers come from a persona, at the user's request on 12/29/26, and are not the user's approval. On the same day the user also left the shaping choices to the persona ("let the staff engineer persona to make a call for these design questions") and then the signing ("let the persona sign the requierments too"), so both are the persona's, made at the user's request. The persona signed on 12/30/26 (SO1, SO2). The user has not read or approved this doc. One question stays with the user: whether the core is built in Rust later.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: how far over a limit a client may go, what happens when the limiter can't answer, what a limit means, who a client is, the boundary | done |
| 2 | Scale, failure and correctness: the load, the time a check may take, the client that sends far too much, lost counts, and rule changes that go wrong | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases that make the cut, then the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system (F8) | |
| The null option | settled: one client can add 80% to the busiest region's load, and servers that count alone let 100 times a limit through (F7) | Problem Statement |
| Who it serves | settled: the backend teams, the operators who set the rules, and every client; its one caller is the gateway (F2, F8) | Problem Statement; FR3 to FR5 |
| Done means | settled: each of F3's six checks has a row | FR1, FR4, FR5, NFR2 to NFR4 |
| Scale | settled, all assumed (2.1, 3.4) | NFR1 |
| Failure behavior | settled: requests pass, each server still limits by itself, and one lost machine or zone costs at most 10 seconds (1.11, 2.5, 2.11) | NFR4, NFR5, EC2, EC3 |
| Correctness bar | settled: rejecting a good client is fatal and never happens; at most 10% over is only annoying, and so is a count lost in a crash (1.8, 1.9, 2.3, 2.4) | FR1, NFR3, EC1 |
| The boundary | settled (1.4, 1.7) | `Out of scope:` line |
| Imposed constraints | settled: a gateway that every public request passes and that knows the caller, and status 429 (F4) | Problem Statement; FR2; FR5 |
| Operations | collapsed: left to the RFC's Failure Modes, which must have an alert when the share of 429s jumps and when limits stop being shared (F8) | |
| Existing state | collapsed: no limiter today, nothing to migrate (F8) | |
| Blast radius | collapsed: the gateway is the only caller, and the backend teams, operators and clients feel what it does (F8) | |

Left to the design, by the answer that says so:

- the way of counting (1.8); a bucket and a log of request times both meet FR1, and calendar windows, the two-counter estimate and sub-windows don't
- a remaining count on responses, called approximate if there is one (1.6)
- where the counts live, how servers share them, and whether the limiter is a library or a service (F4)
- the alerts on 429s and on limits that are no longer shared (F8)
- how much grace a check gets for delays and clocks that differ; about 2% of N looks right, paid out of NFR3's 10% (2.3)
- not counting a request twice when its check is asked again (2.3)
- what a client has used when its limit is lowered mid-window; default: it counts against the new limit (2.7)
- forgetting remembered rejections when a limit is raised or a rule removed, inside FR4's 60 seconds (2.7)
- the size of an IPv6 block, and what is dropped when the space for counts is full; default: never the counts of users and accounts to make room for new addresses (2.8)
- how long a server remembers that a client is over; default: until the exact moment the next request could pass, and for longer only while it knows that more than N arrived in the last W, never past the wait it told (S5). Remembering for the whole seconds it told rejects good requests
- the first 20 ms of a flood, when 8,000 requests arrive before any server has a verdict (2.9)
- a machine that was only slow and comes back: a client must not keep two counts (2.11)
- how many regions an operator changes at once (2.12)
- asking a second time within the 20 ms when a check gets no answer, under the same identity so that it counts once (3.2); if NFR3 can't be met this way, 3.2 is the first decision to reopen
- when a server's own count starts; it may start with the trouble (3.5)
- the known limit that many people can share one IPv4 address, for the RFC to name (3.5)
- a record of who changed which rule and when (3.6)
- which limit a 429 names when two are hit; default: the one with the longer wait (reader test)
- whether one bad rule or the whole update it came in is held back (reader test)

Agreed, with no row of its own: a rule never adds up different clients (1.4); watch-only mode is the operator's choice, and it counts as if the rule were in force (1.5); the caller's IP address is never that of one of our own proxies (1.3); each server's fallback allows the full N, so it never rejects a good client (1.11); limits by plan, such as free and paid, are not in this version, and named clients are for about 1,000 partners (3.3); a third-party app that acts for many users has no limit of its own in total, and a person can hold two allowances, signed in and signed out (S5); a zone that holds both counts and rules is one failure, so EC2 and EC3 both hold through it (S5).

## Evidence

Pages were read on 12/29/26 through a tool that returns excerpts, first by the persona and then again for this record. The letters are the persona's.

- [S] [Scaling your API with rate limiters](https://stripe.com/blog/rate-limiters), Stripe
- [C] [How we built rate limiting capable of scaling to millions of domains](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/), Cloudflare
- [G] [Google Cloud incident report, June 12, 2025](https://status.cloud.google.com/incidents/ow5i3PPK96RduMcb1SsW)
- [H] [Distributed rate limiter](https://www.hellointerview.com/learn/system-design/problem-breakdowns/distributed-rate-limiter), Hello Interview
- [X] [Design a rate limiter](https://bytebytego.com/courses/system-design-interview/design-a-rate-limiter), Alex Xu's chapter online
- [P] [Feature flags recurring outages](https://posthog.com/handbook/company/post-mortems/2025-10-21-feature-flags-recurring-outages.md), PostHog
- [B] [How we scaled the GitHub API with a sharded, replicated rate limiter in Redis](https://blog.github.com/engineering/infrastructure/how-we-scaled-github-api-sharded-replicated-rate-limiter-redis/), GitHub
- [U] [Rate limits for the REST API](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api), GitHub
- [F] [An alternative approach to rate limiting](https://www.figma.com/blog/an-alternative-approach-to-rate-limiting/), Figma
- [A] [Throttle requests to your REST APIs](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-request-throttling.html), Amazon API Gateway
- [L] [Fairness in multi-tenant systems](https://builder.aws.com/content/3Eupj3d2bo4fEvlzYbICMZNhQ3B/fairness-in-multi-tenant-systems), Amazon
- [O] [Handling overload](https://sre.google/sre-book/handling-overload/), Google's SRE book
- [E] [Rate limit filter](https://www.envoyproxy.io/docs/envoy/latest/api-v3/extensions/filters/http/ratelimit/v3/rate_limit.proto), Envoy
- [R] [RFC 6585](https://www.rfc-editor.org/rfc/rfc6585.html), status code 429
- [D] [RateLimit header fields for HTTP](https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/), IETF draft 12, 11/20/26

| Claim | Source | Label |
| --- | --- | --- |
| This repo has no concept note, design or crate on limiting a client's rate. `design_docs/url-shortener/requirements.md` puts rate limiting out of scope and takes 10,000 opens a second of made-up codes as its own load (EC3), so it is an example of a service that needs one in front | `design_docs/url-shortener/requirements.md:10` | observed |
| The finished designs limit work, not clients: url-shortener ends a store read after a 40 ms deadline with `503`, and delivery-service refuses an order it can't confirm and answers `503` with `Retry-After` | `design_docs/url-shortener/rfc.md:178`, `design_docs/delivery-service/rfc.md:107` | observed |
| Handing each node a share of a count ("escrow, or reserved quotas") avoids coordinating every use, and strands what a node doesn't use | `concepts/optimistic-concurrency-control.md:66` | observed |
| `evals/fixtures/` holds small made-up rate limiter docs, for testing the skills. They are not designs and were not used here | `evals/fixtures/` | observed |
| Stripe's advice is that errors in the limiter "would fail open", and that each limiter runs in a dark launch first | [S] | observed |
| Hello Interview picks the opposite, fail closed: limiter failures often come with traffic spikes, so brief rejections beat a collapse | [H] | observed |
| A policy with blank fields, replicated worldwide within seconds, crashed the service that checks quota for Google Cloud's APIs. The report promises that it will fail open and that global data will spread in steps | [G] | observed |
| Hello Interview's bars: under 10 ms a check, 1M requests a second, 100M daily users, limits only eventually consistent across nodes; one Redis node does 50,000 to 100,000 checks a second | [H] | observed |
| Cloudflare counted 400M requests from 270,000 sources: 0.003% wrongly allowed or limited, 6% average difference between the estimated and the real rate, no source under its limit was limited, and 3 sources got through at less than 15% above it | [C] | observed |
| Cloudflare counts after the request, not before it, separately in each location, and a server remembers that a client is over its limit without asking again | [C] | observed |
| Cloudflare has seen attacks of up to 400,000 requests a second on one domain | [C] | observed |
| A limiter that took its load balancer's address for the client's answered about 97% of requests with 429 for 72 minutes. No alert watched for 429s, and customers reported it | [P] | observed |
| Counting per calendar window can let twice the limit through around the boundary | [F], [X] | observed |
| Keeping the time of every request is very accurate and takes the most memory; the two-counter estimate "only works for not-so-strict look back window" | [X] | observed |
| Pinning a client to one server is "neither scalable nor flexible" | [X] | observed |
| AWS throttles per Region and calls its limits targets, not guaranteed ceilings | [A] | observed |
| Dividing a limit by the number of servers assumes that a client's requests spread evenly, which "might not always be true" | [L] | observed |
| Limits per customer may add up to more than the capacity | [O] | observed |
| GitHub's limit for a person is shared across all of their tokens and apps | [U] | observed |
| GitHub had reset times that moved by a second, and rejections that showed 5,000 requests remaining | [B] | observed |
| Envoy waits 20 ms for its rate limit service by default, and then lets the request through unless told otherwise | [E] | observed |
| Answering every request of an attack with a 429 uses up resources itself | [R] | observed |
| 1M requests a second at peak worldwide: 100M people × 200 requests a day (assumed) = 20B a day = 231,000 a second on average, × 4 for the peak (assumed) = 926,000 | arithmetic on the persona's load; [H] uses 1M and 100M too | assumed |
| 500,000 a second in the busiest of three regions | the persona | assumed |
| 400,000 on top of 500,000 is 80% more load, if the whole attack lands in the busiest region at its peak | arithmetic (F7) | inferred |
| About 100 gateway servers in that region: 500,000 ÷ 10,000 a server (assumed) = 50 flat out, 100 at half load | arithmetic (F7) | inferred |
| If each of 100 servers counts alone, a limit of 100 a minute lets 100 × 100 = 10,000 a minute through, 167 a second. If each gets an equal share, that share is 1 a minute, and a good client whose requests spread unevenly is rejected | arithmetic (F7, 1.11) | inferred |
| 10M active clients in that region × 3 rules × 100 bytes = 3 GB of counts | the persona's sizes (F7, 3.4) | assumed |
| Limits per client don't protect capacity: 100M users at 100 a minute each may send 167M requests a second, 167 times the peak | arithmetic (F5) | inferred |
| A bucket of N refilled at N per W never rejected a client within its limit, and let at most N + N × t / W through in every interval tried. A log of request times did the same. Calendar windows let almost 2N through at once, and the two-counter estimate and ten sub-windows each rejected about 5% of a good client's requests | a simulation run for 1.8, with random bursty clients | observed |
| Both also meet FR1 as it now reads, one request at a time, after floods too. A server that remembers a verdict for the whole seconds it told rejected good requests, and the rule in S5 rejected none | a simulation run for S5, with random bursts | observed |
| With two rules on one request, one for search and one for everything, FR1's final text held: no protected request was rejected in about 44,000. The text before it, read rule by rule, would have failed almost half of the correct rejections | a simulation run for SO1, a bucket and a log | observed |
| A client that is always over its limit gets at least half of N per window from a design that hands out the full N: it waits at most W, and uses up N within the next W. The simulation's lowest was half | arithmetic, and the same simulation (S3) | inferred |
| A client that was idle gets up to almost 2N through in one window; at full push for an hour, 100 a minute gives 6,100, 1.7% over 6,000 | arithmetic (1.8) | inferred |
| At 10 times the limit, a count that is d old lets an extra 10N × d / W through, so 10% allows d ≤ W / 100: 10 ms for one second, 600 ms for one minute | arithmetic (1.10) | inferred |
| At 10 times the limit, each 1% of checks that give up and pass adds 10% of N, since no single server sees the client go over | arithmetic (1.11) | inferred |
| After losing one zone of three, about 67 gateway servers take 7,500 requests a second each, against 10,000. With a flood of 400,000 on top it is 13,400, more than they can take | arithmetic (2.2) | inferred |
| 1 in 10,000 requests wrongly rejected would allow 1,000 of the 10M clients to be locked out completely | arithmetic (2.3) | inferred |
| Checks that arrive 20 ms apart in delay make a plain bucket of 1,000 a second reject 20 good requests | arithmetic (2.3) | inferred |
| In EC2, a flood gets through at most 100 servers × N, then N per window: about 11,700 in 10 seconds on 100 a minute. With the standing rule it is never more than 100 × (1,000 + 10 × 1,000) = 1.1M in 10 seconds, 22% on top of the peak | arithmetic (2.10, 2.11) | inferred |
| Without the standing rule, a limit of 60,000 a minute would let each server pass 60,000 at once, 6M in all, so a flood would pass untouched | arithmetic (2.10) | inferred |
| During a flood each server sees 4,000 requests a second from that client, so one check without an answer for 20 ms lets 80 through, where 10% of a limit of 100 allows about 10 | arithmetic (3.2) | inferred |
| 1,000 a second is enough for every partner | the persona (2.10) | assumed |
| 400,000 new addresses a second × 3 rules × 100 bytes = 120 MB a second, so 3 GB of counts doubles in 25 seconds | arithmetic (2.8, 3.4) | inferred |
| One trip to a shared count inside a region fits in 5 ms at p99 | the persona (1.10) | assumed |

## Open questions

The user left these choices to the persona, so they are its decisions, in its order of consequence, each with what the other choice would have meant. None of them waits for the user, but numbers 1, 3, 4 and 7 rest on taste or on facts about the company, which the persona guessed. Only the last row is the user's. The smaller defaults are under Coverage.

| Question | Owner | Default |
| --- | --- | --- |
| 1. What happens to requests when the limiter can't answer (1.11, NFR4)? | persona, at the user's request | They pass, and each server still limits by its own count. Refusing them would make every outage of the limiter an outage of the API |
| 2. What does N per window promise (1.8, FR1)? | persona, at the user's request | A client within its limit is never rejected, and an idle one can get almost 2N through in its first window. A strict N in any window means keeping the time of every request, or rejecting some good clients |
| 3. Who is a client (1.3, 3.5, FR2)? | persona, at the user's request | The user, else the third-party account, else the address. With the key first, everyone who uses our own app would share one limit |
| 4. Is a limit counted per region or worldwide (F5, 1.7)? | persona, at the user's request | Per region, so a client that uses all three gets three times its limit. One worldwide limit needs a trip between regions, which doesn't fit in 5 ms |
| 5. What is the shortest window (1.10, FR3)? | persona, at the user's request | 1 second, so almost every request asks a shared count. With 1 minute, servers could count alone and exchange totals a few times a second |
| 6. How far over its limit may a client go (1.9, NFR3)? | persona, at the user's request | 10%. Never over would make every request wait for one agreed count and be refused without it; twice would let every server count alone |
| 7. How much may any one client have (2.10, FR3)? | persona, at the user's request | 1,000 a second (guess). Ten times that would let one flood pass untouched while the counts are gone |
| 8. What does a lost machine or zone cost (2.11, EC2)? | persona, at the user's request | At most 10 seconds and one restart from zero. Keeping the counts intact means a second copy of every count, kept up to date at 500,000 requests a second |
| 9. Is the load right (2.1, NFR1)? | persona, at the user's request | 500,000 requests a second on about 100 servers in the busiest region, all assumed. On a few servers, a share of the limit for each might do |
| Should the core be built in Rust later (1.12)? | user | Yes, later and optional, with `/implement-design`, as url-shortener's was. It changes no row |

The three assumptions that matter most if they are wrong, in the persona's order (SO1):

1. The gateway hands over the right identity (F4, FR2). If the address is that of our own load balancer, all signed-out users share one limit and good clients are rejected in masses, as at PostHog [P]; if a caller can forge its address, it has no limit. No other row catches it, so the design should say how it is tested, behind the real load balancer.
2. One trip to a shared count fits in 5 ms at the 99th percentile, with room for a second ask inside the 20 ms (1.10, 3.2). If not, one-second windows, NFR2 and NFR3 can't all hold, and the design has to let servers count alone, with longer windows or a looser bar.
3. Something behind the limiter sheds load when it has to (F5, out of scope). If nothing does, several floods at once during a limiter outage can bring the API down, since passing requests adds about 22% for each flooding client at most.

Fourth: the number of gateway servers. Above 400 of them, each sees fewer than 1,000 a second of a flood of 400,000, so on the largest limit the count each server keeps stops helping.

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| rate-limiter | all | design | none | `/new-design rate-limiter` |

## Reader test

**12/30/26, phase 5.** A fresh reader with only the doc was asked ten builder's questions: a burst after an idle hour, a job that sends exactly its limit, whose limit counts, a flood, a lost zone, five minutes without any answer, two rules broken at once, a mistyped limit, a new server while the rules are out of reach, and a partner on 60,000 a minute.

- **Right:** all ten, each from the row meant to answer it, with the numbers agreed in the interview: 200 a minute for a flooding client on 100 a minute, 220 with the 10%, and about 11,600 over EC2's 10 seconds.
- **Contradictions, put to the persona:** NFR4 and NFR3 didn't say which wins (C15); FR5's promise breaks when a rule changes during the wait, or when a retry in EC2 reaches another server (C16). A third, "whatever else fails" in NFR5, was wording: it now says "in the limiter".
- **Gap, put to the persona:** what a client over its limit is owed (G1).
- **Fixed as wording:** FR1, a window is a rolling one, and a client that was over is protected again once it slows down (F5); FR3, "all" endpoints share one count (1.2), and the fixed rule covers named clients too (2.10); NFR1, 10 million clients active in an hour (2.1); EC1, the 5 ms is measured on the other clients' requests alone (2.9); EC2, a count restarts from zero once, after the 10 seconds (2.11).
- **Left to the design:** which limit a 429 names when two are hit (default: the one with the longer wait); what a server's own count covers; whether one bad rule or the whole update it came in is held back; that arrival times on 100 servers can be compared.
- **No change:** the reader asked which figures are confirmed. `(assumed)` is this repository's tag for a claim that nobody has verified.

**12/30/26, final check.** A second fresh reader, given only the doc's path, read the humanized text. It would build a limiter for each region, with counts shared by the 100 servers, a count of its own in each server for when they can't answer, and rules that spread one region at a time. It found "no contradiction that blocks a design".

- **Fixed as wording:** NFR4 said "but not to NFR3", which NFR5 then relaxed; it now says that what passes counts toward NFR3's 10%, as decided in 2.4. EC1 now says that the 400,000 comes on top of the peak (F7), and that only the 5 ms leaves the flooding client out, so its requests keep the 20 ms. NFR1 now says that the fixed rule is one of the 3 (3.4).
- **Read as contradictions, and settled:** one slow answer can already use up NFR3's margin on a small limit (C12: the bar stands). FR1 and EC4 don't clash: FR1 sets no floor, and EC4 does.
- **Left to the design:** a server that rejects on its own count can't see what the others let through, so the wait it tells must be long enough to keep FR5; W always is. When "too slow" starts, and how long a "told so" is valid, were left there already (S5).
- **No change:** both readers asked about account rules that never see a third-party app's calls for its users. That is the persona's decision (1.3, S5).
- These edits changed wording, not a requirement, so no third reader was sent.

**12/30/26, sign-off.** The persona read the final text and found what both readers had missed: FR1 spoke of each rule by itself (C18). FR1 now carries its words, and no other row changed after that.

## Conflicts

The decisions here are the persona's, made at the user's request.

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | F5's rolling window, F3's "a good client is not rejected" | A client may spend its whole limit at once, and the cheap ways of counting then either let almost 2N through in one window or reject a client that keeps to its limit | exact both ways; a tenth of a window of grace; or a bucket (1.8) | A good client is never rejected, and up to N + N × t / W may pass | 12/30/26 |
| C2 | "never over a limit", "let requests through when the limiter is down" | An exact limit has to refuse when the count can't be reached | exact; 10% over; or twice (1.9) | 10% over, or one request, at 10 times the limit | 12/30/26 |
| C3 | F5's plain fail open, EC1 | A client that floods makes its own checks time out, and a timeout lets it through: it switches off its own limit | let all through; refuse all; let through, with each server still limiting by itself; or a switch per rule (1.11) | Let through, with each server still limiting by itself | 12/30/26 |
| C4 | F5's order of identities, our own apps | If the API key wins over the user, everyone on our mobile app shares one limit (1.3) | the key first; or the user first | The user first, then the key's account, then the IP address | 12/30/26 |
| C5 | FR1, NFR3 as first drafted | "Never rejected" against "1 in 10,000 may be", which would also allow 1,000 clients to be locked out | keep the share; per client; or drop it (2.3) | Dropped: FR1's "never" stands, in every failure | 12/30/26 |
| C6 | NFR3, NFR4 | If whatever NFR4 lets through is exempt from the 10%, a design whose checks time out half the time meets every row | exempt; or counted (2.4) | Counted; only EC2's 10 seconds are exempt | 12/30/26 |
| C7 | EC2 as first drafted, NFR4 | "At most one fresh allowance" can't hold while the machine is gone, when a client gets N from every server | none open: a time to take over was missing (2.11) | Within 10 seconds, and NFR4 applies until then | 12/30/26 |
| C8 | FR4's "everywhere within 60 seconds", [G] | It is how Google's outage spread | one region at a time; everywhere; or by itself in stages (2.12) | One region at a time | 12/30/26 |
| C9 | FR2, 2.8 | One caller can hold a huge range of IPv6 addresses, and FR2 made each one a client | none open: the address must be a block (2.8) | FR2 says IPv4 address or IPv6 block | 12/30/26 |
| C10 | FR3's one-hour windows, NFR4 | A limit of 60,000 a minute lets every server pass 60,000 at once when the counts are gone | a ceiling on the rate; a standing rule for every client; or no ceiling (2.10) | A standing rule: 1,000 a second for every client | 12/30/26 |
| C11 | EC1 and EC2 together, NFR5 as the persona first worded it | "Two at once are not promised" would excuse an outage of the API in the likely pair, a flood that takes the limiter down | nothing promised; the promises that keep the API safe always hold; or everything holds (3.1) | "Never rejected", the 20 ms and NFR4 hold whatever fails | 12/30/26 |
| C12 | NFR3, NFR4 | One check without an answer during a flood lets 80 requests through on a limit of 100 | the bar stands; it holds in 99 of 100 windows; or a server without an answer passes only its share (3.2) | It stands: the design asks again inside the 20 ms | 12/30/26 |
| C13 | FR2 as redrafted after 1.3, our own apps | Signed-out users of our apps all send our own key, so they would share one limit (3.5) | none open: 1.3 had settled the reason | Only a third party's account counts as a client; our own key doesn't | 12/30/26 |
| C14 | FR5, F5 ("a client that keeps hammering still gets its normal limit's worth through") | A ban of an hour after one request too many would meet FR5 (3.5) | none open: F5 had settled it | The wait is at most W, and the same request passes after it | 12/30/26 |
| C15 | NFR3, NFR4 | An unanswered request passes, and what passes is capped at 10%: which one wins (reader test)? | none open: 2.4 and 3.2 had settled it (S1) | Both bind; NFR4 is an exception to FR1 only, and NFR5 says that NFR3 may not hold in a bigger failure | 12/30/26 |
| C16 | FR5, FR4 and EC2 | The promised retry fails when a rule changes during the wait, or when it reaches another server in EC2 (reader test) | FR5 gives way; or a wait once told is always kept (S2) | FR5 gives way | 12/30/26 |
| C17 | FR1, 2.9 | A server that remembers a verdict for the whole seconds it told rejects a request that FR1 protects | none open: FR1's first half is the fatal one (S5) | The memory gives way; how is left to the design | 12/30/26 |
| C18 | FR1 after the sweep, NFR1's 3 rules a request | "Rejected only if more than N arrived", said of each rule, forbids rejecting a request that is over one rule and under another | none open: 1.2 had settled that a request must pass every rule (SO1) | "Only if, for some rule", in the persona's words, as its condition for signing | 12/30/26 |
| G1 | F5, FR5 | "A client that keeps hammering still gets its normal limit's worth through" had no row: a design could pass one request a window | 90% of N; half of N; or no row (S3) | A new row, EC4, with half of N | 12/30/26 |

## Humanizer

**12/30/26.** The Problem Statement and every table were read with the `humanizer` skill, keeping the house style. Changed: FR1, FR3 and FR5, for word order and an unclear "its". Every ID, number, tag and bounding word was compared before and after. No line had to go back to its original wording.
