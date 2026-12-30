# Scoping record: Uber

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: asking, matching, offers, the ride's life, cancelling, the boundary | done |
| 2 | Scale, failure and correctness: the peak, one driver one ride, how old a position may be, what survives | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

## Evidence

No page could be opened on 12/30/26: this environment's network blocks the hosts tried. [1] to [7] were seen only as search excerpts, so every claim that rests on them is assumed. In this repo, `design-doc/yelp/rfc.md` covers finding things in map cells, and `design-doc/ticketmaster/requirement.md` covers timed holds.

- [1] "Uber Announces Results for Third Quarter 2026", https://investingnews.com/uber-announces-results-for-third-quarter-2026/. The 4.061 billion figure is from the Zacks and Securities.io reports in the same search.
- [2] "Fulfillment Platform Rearchitecture", https://www.uber.com/blog/fulfillment-platform-rearchitecture/. Fetch failed.
- [3] "Building Uber's Fulfillment Platform for Planet-Scale using Google Cloud Spanner", https://www.uber.com/en-US/blog/building-ubers-fulfillment-platform/.
- [4] Uber marketplace matching page, https://www.uber.com/us/en/marketplace/matching/. Fetch failed.
- [5] "Uber's Next Gen Push Platform on gRPC", https://www.uber.com/en-IT/blog/ubers-next-gen-push-platform-on-grpc.
- [6] "How Uber Scales Their Real-time Market Platform", https://highscalability.com/how-uber-scales-their-real-time-market-platform/. Fetch failed; secondhand notes on a 2015 talk.
- [7] New York City TLC license pause report, February 2026, https://www.nyc.gov/assets/tlc/downloads/pdf/license-pause-report-2026-02.pdf. TLC testimony in the same search gives a conflicting yearly total, so use this only for order of magnitude.

| Claim | Source | Label |
| --- | --- | --- |
| 4.061 billion trips in Q3 2026, food delivery included | [1] | assumed |
| 25 million rides a day, so 870 a second at 3 times the average, and 1,000 requests a second with 20% that never become rides | the persona's guesses; arithmetic | assumed |
| 2 million drivers online, each reporting every 4 seconds: 500,000 positions a second | the persona's guesses (a 20-minute ride, 60% busy); [6] gives the same 4 seconds | assumed |
| New York had 22.1 million app rides in December 2025, so its peak is about 35 requests and 17,000 positions a second | [7], which another excerpt contradicts; arithmetic | assumed |
| Uber's matching waits a few seconds, batches requests and aims at everyone's average wait | [4] | assumed |
| Uber's dispatch once relaxed consistency and later moved to transactions | [2], [3] | assumed |
| Offers go out by push, with a 30-second window | [5] | assumed |
| 70% of offers are accepted, so three tries reach 97.3%; three timeouts of 15 seconds with 2 seconds of batching take 51 seconds | the persona's guess; arithmetic | assumed |
| 50 km/h is 14 m/s, so a position 10 seconds old is up to 140 m off | arithmetic | inferred |
| 20 candidates a request make 20,000 travel-time lookups a second; 3,000 riders retried every 2 seconds in one place would make 30,000 | the persona's guess of 20; arithmetic | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
