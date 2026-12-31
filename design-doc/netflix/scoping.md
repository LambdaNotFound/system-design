# Scoping record: Netflix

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
| 1 | Problem and core behavior: playing, adapting, resuming, publishing, draining, the boundary | done |
| 2 | Scale, failure and correctness: the peak, what may be stale or lost, what survives | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: members, providers, the content team, operators (F2) | FR1 to FR5 |
| Done means | settled: a check for each function (1.10) | FR1 to FR5 |
| Scale | settled: 50 million streams, 30,000 Play calls a second, 540 TB, 3,000 sites (2.1) | NFR1 |
| Failure behavior | settled: a server, a site, a region, every region (2.5, 2.6, 2.11, 2.12) | NFR4, EC1 to EC3 |
| Correctness bar | settled: never playable early; a position may be 1 minute behind, 2 after losing a region (2.7, 2.8, 3.4) | FR3, NFR4, NFR5 |
| Existing state | collapsed: greenfield | |
| Blast radius | collapsed: greenfield; the callers are the player, the content team's tool and the operator's tool | |
| Operations | collapsed: left to the RFC: start time, stalls, the share served locally for each provider, sites near capacity | |
| Imposed constraints | settled: own edge servers; sign-in, plan and DRM services; finished files (F4, 1.8, 3.1, 3.9) | LLD1 to LLD3 |
| The boundary | settled (1.1) | `Out of scope:` line |
| The null option | settled: renting a CDN, rejected as a premise and not proved to lose (1.9) | Problem Statement |

Left to the design, by the answer that says so:

- what breaks first at double the load, in one line (2.1)
- copies damaged on a server, and addresses that expire during a long pause (3.6a)
- what a refusal looks like when a site is full, and who measures "full" (2.11)
- the headroom that LLD1's premise implies for each site (3.1)
- old players on old TVs: what Play returns stays backward compatible (1.3)
- a region that can't reach most regions accepts no submission, pull or drain, and a pull shows as complete only once every region has it (C12)

## Evidence

No page could be opened on 12/30/26: this environment's network blocks every host below, for the persona and for the lead. [1] to [8] were seen only as search excerpts, so every claim that rests on them is assumed. The repo has no design or concept note on video delivery, CDNs or consistent hashing.

- [1] [Open Connect Overview](https://openconnect.netflix.com/Open-Connect-Overview.pdf)
- [2] [Distributing Content to Open Connect](https://netflixtechblog.com/distributing-content-to-open-connect-3e3e391d4dc9) and [How Data Science Helps Power Worldwide Delivery of Netflix Content](https://netflixtechblog.com/how-data-science-helps-power-worldwide-delivery-of-netflix-content-bac55800f9a7), merged in the excerpt
- [3] [Fill patterns](https://openconnect.zendesk.com/hc/en-us/articles/360035618071-Fill-patterns)
- [4] [Open Connect Appliances](https://openconnect.netflix.com/en/appliances/)
- [5] [Network configuration](https://openconnect.zendesk.com/hc/en-us/articles/360035533071-Network-configuration)
- [6] [What We Watched, first half of 2026](https://about.netflix.com/en/news/what-we-watched-the-first-half-of-2026)
- [7] [Q4 2025 Shareholder Letter](https://s22.q4cdn.com/959853165/files/doc_financials/2025/q4/FINAL-Q4-25-Shareholder-Letter.pdf)
- [8] [Netflix-recommended internet speeds](https://help.netflix.com/en/node/306)

| Claim | Source | Label |
| --- | --- | --- |
| Members watched over 97 billion hours in the first half of 2026, so about 22 million streams run on average | [6]; arithmetic: 97B / 181 days / 24 | assumed |
| Over 325 million paid memberships in January 2026 | [7] | assumed |
| At least 5 Mbps is recommended for 1080p | [8] | assumed |
| A server holds up to 120 TB, and serves about 200 Gbps, or about 80 for another model | [4] | assumed |
| Internet providers host servers, and their route announcements shape which servers a client is sent to | [1], [5] | assumed |
| Files are pushed off-peak, chosen by predicted popularity per file, hot ones on every server of a site by weighted consistent hashing | [2] | assumed |
| Flash servers fill at up to 300 Mbps in their window; excerpts disagree on the window's hours | [3] | assumed |
| The player gets about three or more ranked servers | [5] | assumed |
| Peak is 2.2 times the average, so 50 million streams | the persona's guess (dump) | assumed |
| 5 Mbps average, so 250 Tbps at peak and about 1,800 servers at 200 Gbps, 70% busy | the persona's guess on 5 Mbps; arithmetic | assumed |
| 540 TB of files: 30,000 hours at 18 GB an hour; 3,000 sites | the persona's guesses (dump) | assumed |
| Renting delivery would cost about $2.2 billion a year | the persona's guess of $0.005 a GB; arithmetic | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| How is viewing spread over titles? The 95% rests on it: the top 22% of files draw 86% of viewing at a Zipf exponent of 1, 71% at 0.8 (2.12) | the staff engineer | exponent 1, assumed |
| Do providers with 98% of viewing link directly to a site that can hold every file (3.9)? | the staff engineer | yes, a premise in LLD1 |
| How long may a pulled title's viewing go on (1.11)? | the staff engineer | 12 hours from its Play |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| netflix | all | design | none | `/new-design netflix` |

## Reader test

12/30/26, a fresh reader with eight questions. It would build the right system. What it found:

- For the sweep, as C7 to C11: a drain at peak against EC1; the exceptions NFR4 didn't name; every region lost; 30,000 Play calls a second read as the normal peak; one release time or one per country.
- Wording: FR3's "within 1 minute", whether NFR3 is counted over all viewers, who EC1 refuses, when a title counts as open in EC2, whose "yes" EC3 means, when EC4's hour starts, and which Play EC5 refuses.
- Left to the design: how many control regions; the window that peak is measured over; which sites hold every file; how players learn that a region is gone; how positions merge after a cut; what a full copy is made of; who hears of a release that waits.

12/30/26, final check, a fresh reader on the text after the sweep. Back to the sweep as C12 to C18: a lost region looks the same as a cut-off one; exceptions NFR4 and EC2 didn't name; the backlog against the ceiling; a surprise hit that fills every site; EC4's exception to a share counted over all viewers; what counts as a new Play. Left to the design: the regions' number, how positions merge after a cut, site sizes, clocks, how long a key lasts.

12/30/26, second final check, the last the skill allows: exceptions that EC1, EC4 and FR4 didn't name, and what a cut-off region does when it can't reach another, or after its 24 hours. To the staff engineer as C19 to C22, with no reader after that.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | NFR4, LLD1 | Losing a site needs spare room that the given sites don't promise | a premise; or headroom stated by the design | a premise, for running streams only (3.1) | 12/30/26 |
| C2 | NFR4, NFR1 | The plays held back by a lost region return at once | spread over a second minute; or sized for double | spread (3.2) | 12/30/26 |
| C3 | FR4, NFR3, NFR5 | An unready title may release | an exception; EC4's hour; or blocked | an exception, with a floor of one full copy (3.3) | 12/30/26 |
| C4 | FR3, NFR4 | 1 minute against 2 after losing a region | | the exception is in NFR4 (3.4) | 12/30/26 |
| C5 | EC2, FR1 | A cut-off region's viewers are dark for a new release | sent to another region; or dark | sent to another region (3.5) | 12/30/26 |
| C6 | EC3, FR1 | Country came from entitlement, so an outage would have waived it | | country is where the member connects from (3.9) | 12/30/26 |
| C7 | FR5, EC1, LLD1 | Draining a provider's only site at peak can leave no room for new plays | EC1 covers a drain; or a drain that doesn't fit is refused | refused, and EC1 covers a site that is down for any reason | 12/30/26 |
| C8 | NFR4, FR1, NFR2, NFR5 | Plays fail during the lost minute and the backlog | | NFR4 names the exceptions | 12/30/26 |
| C9 | NFR4, FR1, FR3 | With every region lost, no play starts and no position is kept | in the row; or the design's | in the row | 12/30/26 |
| C10 | NFR1, NFR4 | 30,000 Play calls a second read as the normal peak leaves no room for a backlog | | about twice the usual peak | 12/30/26 |
| C11 | FR4, NFR5 | One release time, or one for each country | | one for each country; a pulled title comes back only as a new submission | 12/30/26 |
| C12 | NFR4, EC2 | A lost region and one that is cut off look the same from outside | the side that reaches most regions carries on; or the design's | the side that reaches most regions, which needs at least three | 12/30/26 |
| C13 | NFR4, FR4, FR5 | With every region lost, submitting, pulling and draining stop too | | with more than one lost, only a short list is promised | 12/30/26 |
| C14 | EC2, FR4, FR5, EC5 | A cut-off region starts pulled titles and misses drains, with no end | | all named, and it ends after 24 hours | 12/30/26 |
| C15 | NFR4, NFR1 | The backlog can't clear in a minute at 30,000 Play calls a second | | at the usual peak | 12/30/26 |
| C16 | EC4, EC1, FR1 | A surprise hit can fill every site, and only EC1 allows a refusal | EC1 covers it; or EC4 names it | EC1 starts from sites running out of room, and EC4 points to it | 12/30/26 |
| C17 | EC4, NFR3 | One title can't miss a share counted over all viewers | | EC4 promises quality instead | 12/30/26 |
| C18 | FR1, FR3, EC5 | What counts as a new Play | | every start on a device; an un-pause doesn't, in FR1 | 12/30/26 |
| C19 | EC2 | Nowhere to send a Play when no other region can be reached | | it is refused | 12/30/26 |
| C20 | EC2, NFR5, FR4 | A title pulled and submitted again with a later time plays early in a cut-off region | an exception; or a new title | a title submitted again is a new title, in FR4 | 12/30/26 |
| C21 | EC1, EC4, NFR2 to NFR4 | Sites out of room break more than FR1 | | NFR2's start and stalls and NFR3 named; NFR4 is kept, since running streams come first | 12/30/26 |
| C22 | FR4, NFR2 | A release with one full copy can start slowly and refuse Plays | | NFR2 named, and shortage handled as in EC1 | 12/30/26 |

## Humanizer

12/30/26, by the lead, with no humanizer skill in the session. The rows are the staff engineer's final wording, kept as given, except that NFR4's three sentences are joined by semicolons. The Problem Statement was read again and not changed.
