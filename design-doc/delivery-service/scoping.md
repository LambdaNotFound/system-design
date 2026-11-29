# Scoping record: Delivery Service

Mode: interview
Origin: scope-problem 11/29/26
Frame: 11/29/26
Grounded: 11/29/26
Exit check: 11/29/26, not offered
Covered: 11/29/26
Decomposed: 11/29/26
Reader test: 11/29/26
Swept: 11/29/26
Humanized: 11/29/26
Final check: 11/29/26, capped after two runs

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior | done |
| 2 | Scale, failure and correctness | done |
| 3 | Trade-offs and walk-back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise and a rework of v1 with no live system (F0) | |
| The null option | collapsed: as for Why now | |
| Who it serves | settled: customers through search and checkout; DCs register and restock; fulfillment reads orders; the catalog is a service of its own | Problem Statement; FR4, FR11, FR15; F2, 1.12 |
| Done means | settled | FR1 to FR17 wording; F3 |
| The boundary | settled | `Out of scope:` line; 1.11, 1.20 |
| Scale | settled | NFR4 to NFR8, NFR17; 2.7 to 2.9, 2.15 |
| Correctness bar | settled | NFR1, NFR9, NFR10, FR22 to FR24, NFR15; 2.11 to 2.13, 2.16, 2.18 |
| Failure behavior | settled | NFR10 to NFR12; 2.16, 2.18, 2.19 |
| Imposed constraints | collapsed: none imposed; v1 is a baseline open to challenge (F4) | |
| Existing state | collapsed: greenfield, nothing to migrate; a DC's first counts arrive through restock calls (v1 NFR13), proposed 11/29/26 | NFR19 |
| Blast radius | collapsed: callers are search and checkout for queries and orders, DCs for restocks, fulfillment reading orders by ID (F2), proposed 11/29/26 | |
| Operations | collapsed: p99 latency and error rate per call, the lag of the data behind queries, orders failed as short, and an alert on any count below 0 (v1 NFR12), proposed 11/29/26 | NFR18 |

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| This scoping run is a rework of v1: to walk the updated `/scope-problem` and `/new-design` flow end to end, and to re-check that the requirements are accurate. | Interview F0, 11/29/26 | assumed |
| The 1-hour delivery promise is dropped; a DC covers nearby locations only, within 50 miles. | Interview F1, 11/29/26 | assumed |
| No double booking means no overselling: orders together never take more units of an item from a DC than it holds. | Interview F1, F13, 11/29/26 | assumed |
| Units are interchangeable, a count per item per DC; no per-unit ID. | Interview F13, 11/29/26 | assumed |
| Users are online shoppers; search and checkout call queries and orders, fulfillment reads orders; authentication is out of scope. | Interview F2, 11/29/26 | assumed |
| Restocks are out of scope for the MVP; DCs use their initial inventories. Revised by F8: restocks are supported. | Interview F2, F8, 11/29/26 | assumed |
| Each DC has its own delivery radius, at most 50 miles. | Interview F9, 11/29/26 | assumed |
| An order may hold several items and is all or nothing: if any item is short it fails and takes nothing. | Interview F7, F10, 11/29/26 | assumed |
| Restocks and orders are the only things that change a count; stock-check adjustments are out of scope. | Interview F11, 11/29/26 | assumed |
| Done is a design RFC with clear requirements, a design boundary and a validation plan. | Interview F3, 11/29/26 | assumed |
| v1's requirement doc is a baseline: its rows are kept unless a round challenges them, and each stays assumed until checked. | Interview F4, 11/29/26 | assumed |
| v1's design (rfc.md, review.md at tag `delivery-service-v1`) may be read, with the requirements now changed. | Interview F5, 11/29/26 | assumed |
| v1's requirement doc: FR1 to FR14, NFR1 to NFR15, and amendment A1 (FR8, FR13, FR14 restated; NFR16 to NFR18 added after the design was approved). | `git show delivery-service-v1:design-doc/delivery-service/requirement.md` | observed |
| v1's interview ran 5 rounds; all seven round 3 answers (DC status and area as inputs within 1 minute, restock keys, 50 items of 10 units, fulfillment reads by ID, metrics, greenfield) were taken as "use all default answers", never argued. | v1 `scoping-interview.md`, 3.1 to 3.6 | observed |
| v1's adjustment call (FR7, FR14) produced conflicts C1, C5 and C8 and a post-approval amendment to FR14; adjustments are now out of scope (F11), so those rows and conflicts fall away. | v1 `scoping.md` Conflicts; v1 `requirement.md` Amendment | observed |
| v1's design review spent four rounds mostly on replication and failover mechanics (synchronous standbys, the change feed's failover, a 2.5 s lag threshold, balancer panic routing), driven by NFR6's 5 s freshness, NFR7's 60 s cutoff and 99.99% uptime on both paths (NFR9, NFR10). | v1 `review.md`, Rounds 1 to 4 and residual risks | observed |
| v1's RFC sat at its 4,000-word budget from round 1 on, and deferred objection R4-3 for lack of words. | v1 `review.md`, R1-9, R4-3 | observed |
| v1 sized reads from K, the DCs serving one location, at about 10 (NFR17, added by amendment), for 1-hour service areas. | v1 `rfc.md` Estimates; v1 NFR17 | observed |
| At 10,000 DCs spread evenly over the contiguous US (about 3.1M square miles), a 50-mile circle (about 7,850 square miles) holds about 25 DCs; clustering in metros raises that. | Arithmetic on NFR3's 10,000 DCs; the US land area is recalled, not read | inferred |
| v1 left to the design: the DC-picking rule, key scope, service-area geometry, how DCs and items are registered, order ID generation. | v1 `scoping.md` Reader test | observed |
| The repo's one concept note is `concepts/follower-reads.md`; the url-shortener design stays unread, as v1's F7 asked. | `concepts/`, `design-doc/` listing | observed |
| Catalog comes into scope as its own service (register, rename, read by ID; never remove); search stays out. | Interview 1.12, 11/29/26 | assumed |
| A query marks unknown item IDs not found inside a 200; an uncovered location is an error; an order with an unknown item is rejected apart from a shortage. | Interview 1.13 to 1.15, 11/29/26 | assumed |
| Round 2: all bars kept from v1 except freshness (30 s, degraded to 5 minutes, was 5 s and 60 s), query uptime (99.9%, was 99.99%) and serving density (about 25 DCs on average and at most 100, per 3.3; was about 10); catalog visibility within 1 minute is new. | Interview 2.1 to 2.20, 11/29/26 | assumed |
| Write-side calls hold p99 1 s and 99.9%; a catalog outage stops only registrations and renames. | Interview 3.1, 3.2, 11/29/26 | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| delivery-service | all | design | none | `/new-design delivery-service` |

## Reader test

**11/29/26, phase 5.** A fresh reader built the right system: one count per DC and item; queries summed over covering DCs from a read model up to 30 s stale (5 minutes degraded); all-or-nothing orders that split across DCs and never oversell, hot items included; keyed retries for orders and restocks; a separate catalog the other calls survive losing; faults reported in a fixed order. All nine builder questions were answered from the doc as the user decided them.

Fixed in wording: FR3 now puts the radius-above-0 condition in the rule instead of a carve-out after it; FR7 and FR8 now judge coverage on DC data within NFR13's 1 minute, which NFR13 already allowed (2.17); FR23's retry runs at the location the repeat carries; FR22 and FR23's "same items" holds in any order; FR4 says a DC is never removed (1.4: radius 0 stands in); NFR18's alert now reads as a guard against a defect NFR1 forbids.

Left to the design: the distance formula, datum and mile (FR3); the rule that picks a DC per unit (FR8); who assigns DC and order IDs, and how hard order IDs are to guess (FR4, FR11; security is out of scope); key scope, global or per DC, and a duplicate key in flight (FR22, FR24; FR22's "never creates a second one" already binds the outcome); what "committed" is measured from (NFR9) and what triggers degraded mode (NFR10); how uptime is measured (NFR11, NFR12, NFR20); what the system does past NFR7's 100 DCs; deletion after NFR16's 30 days; single region and one authority per count; the order record's shape (item, DC, count).

Put to the user in the sweep: a repeat key carrying an invalid or uncovered location (FR22 against FR17, FR18, FR19); a query with unknown IDs at an uncovered location (FR12, FR13, FR19); an item registered just before a catalog outage (NFR14, NFR21); whether a failed or rejected order binds its key (FR23); a restock key reused with a different payload (FR24); validation of the write calls and of empty or duplicate query input (FR4, FR5, FR18); no bar for reading an order or a catalog item (FR11, FR15); what NFR17's "sustains" counts.

**11/29/26, final check 1.** The reader built the right system and named no hard contradiction. Fixed in wording: FR13 now cites FR25's query rules as well as FR18's; FR17 says outright that FR19 ranks unknown items first for an order, so the query and order precedence differ on purpose (S2, 2.2); FR4 names the DC's ID, which FR25's "the DC's own" coordinates need. Put to the user as G6 to G8 and decided. Left to the design: the distance formula and mile; DC and order ID generation and guessability; key scope and a key in flight; repeats after NFR15's 24 hours; shortage and degraded-mode error contents; error precedence for restocks and registrations; the order record's shape; the count store apart from the query read model and the local catalog copy (FR9, NFR9, NFR21); clocks; single region.

**11/29/26, final check 2.** The reader built the right system and named four contradictions, put to the user as C6 to C9 and decided. Fixed in wording: FR22 says two attempts with one key never both succeed (a key in flight, which FR22's "never creates a second one" meant); NFR13 says a radius change takes effect growing or shrinking; FR15 says the catalog service is part of this system. Left to the design: latitude and longitude ranges and coordinate equality (FR18, FR25); key namespaces and collisions between clients (FR22, FR24); what a deduplicated repeat returns; repeats after 24 hours; where an NFR10 failure ranks for a query; shortage detail; order IDs apart from keys; the cross-DC atomic order's mechanism; ID formats; restock upper bounds; datum. The cap of two final checks is reached; the user reads FR13, FR15, FR19, FR22, FR26, FR27, NFR7 and NFR13 in the walk.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C2 | FR9, NFR9 | FR9 said taken units leave availability answers at once, while NFR9 lets answers lag 30 s. | at once for orders, within NFR9 for queries | FR9 reworded to name NFR9's bound, per 2.18 | 11/29/26 |
| C1 | 1.9, Out of scope | A not-found reply for an unknown item needs a list of real item IDs, which the out-of-scope catalog was the only source of. | never restocked anywhere; add an item registry; not stocked near you | catalog in scope as its own service (1.12) | 11/29/26 |
| C3 | FR22, FR17, FR18, FR19 | A repeat of a successful key returns the order whatever location it carries, while an invalid location is a bad request and FR19 ranks that first. | validate, then return the order; always return the order | validate, then return the order (FR19, FR22) | 11/29/26 |
| C4 | FR12, FR13, FR19 | A query with unknown IDs at an uncovered location succeeds under FR12, fails under FR13, and fails as unknown items under FR19 read literally. | area not served; 200 with marks and zeros | area not served; FR19 now orders order outcomes only (FR13) | 11/29/26 |
| C5 | NFR14, NFR21 | An item registered just before a catalog outage may not yet be accepted under NFR14, yet NFR21 accepts every item registered before the outage. | accepted before the outage; registered before the outage | accepted before the outage (NFR21) | 11/29/26 |
| G1 | FR23 | Nothing says whether a failed or rejected order binds its key, so a client may or may not reuse it with corrected items. | only success binds a key; the first attempt binds it | only success binds a key (FR23) | 11/29/26 |
| G2 | FR24 | A restock key repeated with a different payload has no stated outcome. | reject, apply nothing; return the first result | reject, apply nothing (FR24) | 11/29/26 |
| G3 | FR1, FR4, FR5 | Bad input to DC registration, restock and some query edges has no stated outcome. | all bad requests; bad requests with query IDs deduplicated | all bad requests (FR25) | 11/29/26 |
| G4 | FR11, FR15 | Reading an order or a catalog item by ID has no latency or uptime bar. | 100 ms, 99.99% for orders and 99.9% for items; both 99.99%; both 1 s and 99.9% | 100 ms, 99.99% for orders, 99.9% for items (NFR22) | 11/29/26 |
| G5 | NFR17 | "Sustains up to 100 orders a second" may count attempts of any outcome or forbid refusals caused by the load. | no refusals from the load; 100 attempts of any outcome | no refusals from the load (NFR17) | 11/29/26 |
| G6 | FR6, FR18, FR25 | A DC registration with invalid coordinates and an order with no items or a quantity below 1 have no stated outcome. | both bad requests; ignore zero-quantity lines | both bad requests (FR18, FR25) | 11/29/26 |
| G7 | FR20, NFR13 | Nothing says whether a restock to a just-registered DC may fail as an unknown DC. | accepted at once; within 1 minute | accepted at once (FR20) | 11/29/26 |
| G8 | FR15 | One call registers and renames, so a mistyped item ID silently creates an item. | separate calls, caller-picked IDs; catalog-assigned IDs; one upsert call | separate calls, caller-picked IDs (FR15) | 11/29/26 |
| C6 | NFR10, NFR13 | NFR13 shows DC changes in queries within 1 minute with no exception, while NFR10's degraded queries use data up to 5 minutes old. | NFR13 excepts degraded mode; DC changes always within 1 minute | NFR13 excepts degraded mode (NFR13) | 11/29/26 |
| C7 | NFR1, FR19, FR22, FR23 | An NFR1 refusal has no place in FR19 and no rule for its key, though the order may have committed. | retryable, settled by a same-key retry; the refusal frees the key | retryable, settled by a same-key retry (FR19, FR26) | 11/29/26 |
| C8 | FR24, FR16, FR20, FR25 | Nothing says whether a rejected restock uses up its key, so a retry is either applied or swallowed. | only applied restocks bind; any attempt binds | only applied restocks bind (FR27) | 11/29/26 |
| C9 | NFR7, FR4, FR25 | NFR7's at most 100 reads as an invariant that registration doesn't enforce. | a sizing assumption; enforced at registration | a sizing assumption (NFR7) | 11/29/26 |

## Humanizer

11/29/26: no humanizer skill in the session, so the pass was made by hand over the Problem Statement and both tables. Found no em or en dashes and no stock AI words; every row is one sentence. Changed FR4, FR23 and FR24 (chains of "and" split at a semicolon or colon), FR8 ("as FR7 judges it" made plain), NFR18 (the alert clause shortened). Kept original: the Problem Statement, every bold NFR lead-in, NFR1's "refused rather than risked".

11/29/26, after final check 1: hand pass over the rows G6 to G8 changed (FR15, FR18, FR20, FR25) and the wording fixes (FR4, FR13, FR17). Changed FR15's word order; kept the rest as written.
