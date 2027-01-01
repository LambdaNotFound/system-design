# Scoping record: Uber

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered
Covered: 12/30/26
Decomposed: 12/30/26
Reader test: 12/30/26
Swept: 12/30/26
Humanized: 12/30/26
Final check: 12/30/26, capped after two runs

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: asking, matching, offers, the ride's life, cancelling, the boundary | done |
| 2 | Scale, failure and correctness: the peak, one driver one ride, how old a position may be, what survives | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: riders and drivers (F2) | FR1 to FR5 |
| Done means | settled: a check for each function (1.10) | FR1 to FR5 |
| Scale | settled: 1,000 requests a second, 2 million drivers, a biggest city of 70,000 (2.1) | NFR1 |
| Failure behavior | settled: a machine or a zone, a silent phone, the maps service (2.5, 2.10, 2.11) | NFR5, EC2, EC3 |
| Correctness bar | settled: one promise per driver by the server's record (2.3, 3.4) | NFR3, EC1 |
| Existing state | collapsed: greenfield | |
| Blast radius | collapsed: greenfield; the callers are the rider's and the driver's apps | |
| Operations | collapsed: left to the RFC: time to a driver, acceptance by city, drivers stuck, position age | |
| Imposed constraints | settled: maps, sign-in and fare services (F4) | LLD1 |
| The boundary | settled (1.1) | `Out of scope:` line |
| The null option | settled: the nearest free driver, marked busy on accept (dump) | Problem Statement |

Left to the design, by the answer that says so:

- "free" defined once: online, no live offer or ride, heard from within 10 seconds (3.10)
- two phones on one driver account, the latest sign-in taking over; and a driver who crosses a city's line mid-offer (1.8, 2.6)
- going offline is refused during a ride (1.8)
- one city's crowd can't use up the travel-time lookups of the others (3.6)
- the acceptance rate below which a ride would go to several drivers at once, about 55%, measured by city from the first day (3.9, 3.10)
- what doubling the biggest city changes, in one line (2.1)

## Evidence

No page could be opened on 12/30/26: this environment's network blocks the hosts tried. [1] to [7] were seen only as search excerpts, so every claim that rests on them is assumed. In this repo, `design_docs/yelp/rfc.md` covers finding things in map cells, and `design_docs/ticketmaster/requirements.md` covers timed holds.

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
| What share of offers do drivers accept (2.12)? | the staff engineer | 70%, assumed; below about 55% the design would change |
| Do real metros have quiet edges to draw a city's line along (2.12)? | the staff engineer | yes, assumed |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| uber | all | design | none | `/new-design uber` |

## Reader test

12/30/26, a fresh reader with eight questions. It would build the right system. What it found:

- For the sweep, as C6 to C12: a passenger aboard whom the server doesn't know of; a ride that can't finish; exceptions that EC3 and NFR5 didn't name; a decline lost in a crash; the stadium's rate; an offer that never arrives.
- Wording: who is chosen first in FR2, "final" in FR3, the place in line after a driver leaves, when NFR2's clock starts, and one driver at a time.
- Left to the design: how often phones report; when the no-show clock starts and resets; what an offered driver keeps after the offer ends; a city's line; what happens while the fare or sign-in service is down; how long rides are kept.

12/30/26, final check, a fresh reader on the text after the sweep: no contradiction that breaks the design. Back to the sweep as C13 to C17: when EC5's riders are told; what may be down during NFR5's minute; which free drivers FR2 counts; the rider's choice in EC2 once they are aboard; going online and offline. Left to the design: the matching window, how often phones report, when the no-show clock resets, a driver's city after a drop-off elsewhere, the load on the travel-time service.

12/30/26, second final check, the last the skill allows. It would build the right system and found no two rows that forbid each other. To the staff engineer as C18 to C21, with no reader after that: what NFR5's minute suspends, a driver who comes back with a passenger the record has let go, a ride that nobody ends, and an offer that is due before the system knows the driver is in reach. Left to the design: how long riders are gathered before a match, how often phones report, and what a driver's record looks like after a failure.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | FR1, FR3 | An offer can be open when the 5 minutes end | it finishes; or it is withdrawn | it finishes (3.1) | 12/30/26 |
| C2 | FR2, NFR2 | A rider queued behind longer-waiting ones could miss 5 seconds with a free driver near | | NFR2 counts only a driver FR2 gives that ride (3.8) | 12/30/26 |
| C3 | NFR5, NFR2, NFR4 | Offers and positions stop during the lost minute | | NFR5 names the exception (3.3) | 12/30/26 |
| C4 | NFR3, FR3 | An offer whose delivery is unknown may be on a phone while the next goes out | | live from the server's record, before sending (3.4) | 12/30/26 |
| C5 | F2, FR2 | Least total wait can pass over one rider every round | | longest-waiting first when drivers are short (1.3) | 12/30/26 |
| C6 | EC2, FR4 | The server can't know whether the passenger is aboard when the driver's phone is silent | ask the rider; or never drop a driver who has arrived | silence never moves a ride: after 3 minutes the rider chooses, which reverses 2.11 | 12/30/26 |
| C7 | EC2, FR1 | A driver's phone that dies for good leaves a ride that never finishes | the rider ends it; or it ends by itself | the rider ends it, in EC2 | 12/30/26 |
| C8 | EC3, FR3, FR5 | Without travel times there is no drive time to offer and no arrival time to show | | EC3 names all three, with an estimate in the offer | 12/30/26 |
| C9 | NFR5, FR3 | A decline lost in a crash sends the ride back to that driver | keep declines; or except FR3 | nothing confirmed to a phone is lost except positions | 12/30/26 |
| C10 | NFR5, NFR1 | A zone is shared by many cities | | NFR1 is among the exceptions | 12/30/26 |
| C11 | EC5, NFR1 | 3,000 riders inside a minute pass the biggest city's rate | over 5 minutes; or on top of NFR1 | over 5 minutes | 12/30/26 |
| C12 | FR3, FR1 | An offer that never arrives has no end | in the row; or the design's | missed after 3 seconds without the phone's confirmation, in FR3 | 12/30/26 |
| C13 | EC5, FR1, FR4 | "Told at 5 minutes" ignores an open offer and a driver who leaves | | as in FR1 | 12/30/26 |
| C14 | NFR5, FR1, FR4, FR5 | More is down in the lost minute than the exceptions named | a list; or one phrase | one phrase, for what the lost machine or zone served | 12/30/26 |
| C15 | FR2, FR3, NFR4 | "Free drivers" includes those who can't be offered the ride | | defined in FR2 | 12/30/26 |
| C16 | EC2, FR1, NFR3 | With the passenger aboard there is no pickup to send another driver to, and an untouched ride never ends | | the rider can only end it then, and 6 hours of silence end it | 12/30/26 |
| C17 | FR3 | No row let a driver go online or offline | | in FR3 | 12/30/26 |
| C18 | NFR5, FR5, EC1 | The lost minute also suspends privacy and the same answer for a repeat | | NFR3, EC1 and FR5's limit on readers hold throughout | 12/30/26 |
| C19 | EC2, FR3, NFR3 | A silent driver whose ride was ended comes back with the passenger aboard, and counts as free | no offers until they confirm; or the design's | no offers until they confirm the car is empty, in FR3 | 12/30/26 |
| C20 | FR4, FR1 | A ride that nobody finishes has no end, and the rider can't ask again | the rider ends it; or support does | the rider, at any time after pickup, which reverses 1.6 | 12/30/26 |
| C21 | NFR2, NFR4 | An offer is due before the system can know the driver is in reach | | known to be in reach | 12/30/26 |

## Humanizer

12/30/26, by the lead, with no humanizer skill in the session. The rows are the staff engineer's final wording, pasted unchanged; the Problem Statement was read again and not changed.
