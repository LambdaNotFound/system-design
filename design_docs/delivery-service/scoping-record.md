# Scoping record: Delivery Service

Mode: interview
Origin: scope-problem 12/07/26
Frame: 12/07/26
Grounded: 12/07/26
Exit check: 12/07/26, not offered
Covered: 12/07/26
Decomposed: 12/07/26
Reader test: 12/07/26
Swept: 12/07/26
Humanized: 12/07/26
Final check: 12/07/26, capped after two runs

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: the five FRs out of v2's 27, and the boundary | done |
| 2 | Scale, failure and correctness: the five NFRs out of v2's 22, at realistic numbers | done |
| 3 | Trade-offs and walk-back: the five edge cases, then the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system, reworked to interview size (F6) | |
| The null option | collapsed: as for Why now | |
| Who it serves | settled | F2; Problem Statement |
| Done means | settled | F3; FR1 to FR5 wording |
| The boundary | settled | 1.3, 1.4; `Out of scope:` line |
| Imposed constraints | settled | F4, F5, F8; LLD1 |
| Scale | settled | 2.4, 2.6; NFR4 |
| Correctness bar | settled | 2.1, 2.7; NFR1, NFR5 |
| Failure behavior | settled: orders refuse rather than risk, a placed order survives, and queries fail once their data is more than 30 seconds old (3.5, C1) | NFR1, NFR5, EC3 |
| Existing state | collapsed: greenfield, nothing to migrate; a DC's first counts arrive through restocks (v2 NFR19), proposed 12/07/26 | |
| Blast radius | collapsed: callers are search and checkout for queries and orders, DCs for registration and restocks, fulfillment reading orders (F2), proposed 12/07/26 | Problem Statement |
| Operations | collapsed: left to the RFC's Failure Modes; default metrics are p99 latency and error rate per call, the lag of the data behind queries, orders failed as short, and an alert on any count below 0 (v2 NFR18), proposed 12/07/26 | |

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The frame answers F1 to F5 were given for v2 on 11/29/26, with corrections in F7 to F13 | `delivery-service-v2:design-doc/delivery-service/scoping-interview.md`, section Frame | observed |
| v2 signed off 27 FRs and 22 NFRs, and its RFC used 3,999 of its 4,000 words | `delivery-service-v2:design-doc/delivery-service/requirement.md`; the RFC spec's count on `rfc.md` at that tag | observed |
| 15 of v2's 27 FRs (FR12 to FR14, FR16 to FR27) are errors, validation, retry keys and the order errors are reported in | `delivery-service-v2:design-doc/delivery-service/requirement.md:28-42` | observed |
| v2's sweep added eight gap rows (G1 to G8) and decided nine conflicts (C1 to C9) | `delivery-service-v2:design-doc/delivery-service/scoping.md`, section Conflicts | observed |
| The catalog service came into scope only so an unknown item could return not found | `delivery-service-v2:design-doc/delivery-service/scoping-interview.md`, 1.9 and 1.12; v2 scoping.md C1 | observed |
| v2's query path (an 8.2 GB in-memory copy, a change feed, a freshness watermark and peer checks) was forced by NFR6, NFR7, NFR9, NFR10 and NFR12, and drew most of the five review rounds' objections | `delivery-service-v2:design-doc/delivery-service/review.md`, Round 1 derivation item 4 and objections R1-1 to R4-2; `rfc.md:23` | observed |
| v2's 35,000 queries a second derive from an assumed 100 queries per order | `delivery-service-v2:design-doc/delivery-service/requirement.md:54` (NFR6) | observed |
| The other hard parts were the hot row (NFR17), the 99.99% order uptime (NFR11), and DC and catalog propagation (NFR13, NFR14, NFR21) | `delivery-service-v2:design-doc/delivery-service/review.md`, Round 1 derivation items 2, 3 and 5 | observed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| delivery-service | all | design | none | `/new-design delivery-service` |

## Reader test

12/07/26, prompt C with nine questions, then the follow-up. The reader got right the five capabilities, all-or-nothing orders across DCs, no overselling with refusal, the 30-second bound with queries failing past it, the load figures (it rechecked 347 orders a second and 35,000 queries), and the boundary.

Fixed in wording: the Problem Statement now says customers check the items they name (FR1; search is out of scope); FR2 says each item's units may come from several DCs (as FR5 and v2 FR8 read); FR3 says restocked units reach orders at once and queries within NFR2's 30 seconds.

Left to the design: the distance formula and Earth model; unknown item IDs and all input validation; the rule for picking DCs and whether a failed order may hold units briefly; response shapes (short counts, the refusal, the order ID); how a retry is recognized and for how long; what counts as "can't confirm" (NFR1); clocks and where latency is measured (NFR2, NFR3, EC2, EC3); whether EC3 fails a whole query or only its stale parts; whether every DC stocks every item (NFR4); the load not given (restocks, radius changes, FR5 reads, DCs a location); how fulfillment learns order IDs.

To the sweep: the contradictions FR1 and FR4 (radius 0), FR2 and EC2, FR2 and NFR1, NFR5 and the boundary (C2 to C5); the gaps on radius growth and FR5's delivery location (G1, G2).

12/07/26, final check 1 (prompt C's final check, a fresh reader on the doc after the sweep and the pass). It built the same system and found nothing new in FR1 to FR5, NFR1 to NFR5 or the boundary. Fixed in wording: FR1 now defines "covers", which FR2 uses; FR5 lists how many of each item's units come from each DC, not a DC per unit (LLD1). Not a contradiction: a client timeout is not a fourth outcome, since the order still ends filled, short or refused and EC1's retry learns which. Left to the design: the distance formula, the DC-picking rule, NFR1's "can't confirm", retry identity and key retention, percentile windows, order retention, how fulfillment learns order IDs. Back to step 1: C6 (EC2's scope) and G3 (restock durability).

12/07/26, final check 2 (prompt C's final check, a fresh reader on the doc after C6 and G3). It built the same system, and checked NFR4's arithmetic and the three 30-second bounds as consistent. Fixed in wording, each a decision already made: the Problem Statement says each DC serves the area within its radius, without "only", since EC2 lets an order use an old radius for 30 seconds (C3, C6); NFR1 calls its refusal a third outcome beside FR2's two (C4); EC3 names itself an exception to FR1 (C1). Not a contradiction: NFR1 against NFR3 for an order whose commit is in doubt, since NFR3 binds the p99 and a rare in-doubt order may wait past it; how to bound that wait is the design's. Already decided, noted: one 30-second figure for NFR2, EC2 and EC3 (C6); no availability target, since durability took the fifth NFR (2.7); queries read data that can go stale (EC3). Left to the design: the distance formula, the DC-picking rule, holds during an order, retry identity and what a retry replays, NFR1's "can't confirm", how data age is measured and whether EC3 fails a whole query, what "reflects" means for a multi-DC order and for queries in a row, which requests count toward p99, unknown and duplicate item IDs, DC IDs and deletion, mixed radii within one order, FR5's read after an order and order retention, how fulfillment learns order IDs, clocks. Back to step 1: G4 (DC changes not durable). The cap applies: no third reader, and the step 5 walk shows the rows changed after this check.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | EC3, NFR2, EC2 | EC3 lets queries answer from data up to 5 minutes old, which breaks NFR2's 30 seconds and EC2's 1 minute for queries. | EC3 excepts both; no exception, queries fail past 30 seconds | no exception: queries fail once their data is more than 30 seconds old (EC3) | 12/07/26 |
| C2 | FR1, FR4 | A location exactly at a radius-0 DC is at distance 0, so FR1 counts the DC while FR4 says radius 0 stops it delivering. | FR1 counts only DCs with a radius above 0; radius 0 still serves the DC's own point | a: FR1 counts only DCs with a radius above 0 (FR1) | 12/07/26 |
| C3 | FR2, EC2 | FR2 fills orders only from DCs that cover the location, while EC2 lets an order in the minute after a shrink take units from a DC that no longer does. | EC2 is the stated exception to FR2; orders see a shrink at once and only queries get the minute | a: EC2 is the stated exception to FR2 (EC2) | 12/07/26 |
| C4 | FR2, NFR1 | FR2 allows two outcomes, filled or short, while NFR1 adds a refusal that may have no short item to name. | NFR1 names its own outcome (no units taken, an error distinct from a shortage); FR2 lists the refusal as a third outcome | a: NFR1 names its own outcome, no units taken and an error distinct from a shortage (NFR1) | 12/07/26 |
| C5 | NFR5, Out of scope | NFR5 says a placed order is never lost, while disaster recovery is out of scope. | NFR5 holds through the loss of any one machine or zone, and losing a region is disaster recovery; disaster recovery comes into scope | a: NFR5 holds through the loss of any one machine or zone; a region's loss is disaster recovery (NFR5) | 12/07/26 |
| G1 | EC2, FR4 | EC2 bounds only a shrink, so a radius increase and a newly registered DC have no time bound. | EC2 covers every registration and radius change; growth left to the design | a: EC2 covers every registration and radius change (EC2) | 12/07/26 |
| C6 | EC2, FR1, FR3, FR4, EC3 | EC2 lets queries and orders use a DC's old radius for up to 1 minute, which also breaks FR1's and FR4's radius rule and FR3's "at once" for a new DC, while EC3 may bound query data to 30 seconds; EC2 names only FR2 as its exception. | EC2 is the stated exception to every row it touches, and EC3's 30 seconds covers counts, not DC data; one bound, DC changes reach queries and orders within 30 seconds like counts | b: one 30-second bound; EC2 names FR1 to FR4 as the rows its 30 seconds excepts (EC2) | 12/07/26 |
| G3 | NFR5, FR3, EC1 | NFR5 makes only orders durable, so an acknowledged restock could be lost, and EC1's once-only retry could apply it again after a failover. | NFR5 covers orders and restocks; leave restocks to the design | a: NFR5 covers orders and restocks (NFR5) | 12/07/26 |
| G4 | NFR5, FR4, EC2 | NFR5 makes orders and restocks durable but not a DC's registration or radius change, so one could be lost with a zone after it returned success. | NFR5 covers every write that returned success, DC changes included; leave DC changes to the design | a: NFR5 covers every write that returned success, DC changes included (NFR5) | 12/07/26 |
| G2 | FR5 | FR5 omits the order's delivery location, which fulfillment needs. | add the delivery location to FR5; leave FR5 as it is | a: the delivery location added to FR5 (FR5) | 12/07/26 |

## Humanizer

12/07/26, with the `humanizer` skill. Changed: the Problem Statement's first sentence, split in two; FR2, restructured around a colon. Kept original: every other row, already one plain sentence. Tighten (step 2) cut nothing: every row is one sentence and every table is within its cap.

12/07/26, second pass after C6 and G3, on the two changed rows, with the `humanizer` skill. Kept original: EC2 and NFR5, each one plain sentence with no tell. Tighten cut nothing: still 5 FRs, 5 NFRs and 3 edge cases. Rescan of what the decisions changed: EC2's 30 seconds matches NFR2 and EC3, so a DC change that stops arriving makes queries fail under EC3; NFR5 now covers what EC1 retries; no new conflict.
