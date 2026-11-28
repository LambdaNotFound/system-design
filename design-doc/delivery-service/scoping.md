# Scoping record: Delivery Service

Mode: interview
Origin: scope-problem 11/27/26
Frame: 11/27/26
Grounded: 11/27/26
Exit check: 11/27/26, not offered
Covered: 11/27/26
Decomposed: 11/27/26
Reader test: 11/27/26
Swept: 11/27/26
Humanized: 11/27/26
Final check: 11/28/26, capped after two runs

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Goal, users and core behavior | done |
| 2 | Scale, performance, failure and correctness | done |
| 3 | Operations, existing state and constraints | done |
| 4 | Trade-offs | done |
| 5 | Walk-back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Who it serves | settled | Problem Statement; F2 |
| Done means | settled | FR1 to FR7 wording; F3 |
| Imposed constraints | settled: none imposed, no prior design referenced | F4, F7 |
| Why now | collapsed: a design exercise with no live system; proposed 11/27/26, not objected | |
| The null option | collapsed: as for Why now | |
| Scale | settled | NFR3, NFR4, NFR5; 2.2 |
| Correctness bar | settled | NFR2, NFR6, NFR7, FR8, FR11, FR12, FR13; 2.3, 2.4, 2.7, C5, C7, G1 |
| Failure behavior | settled | NFR7, NFR9, NFR10; 2.7, 2.8, C6 |
| Existing state | settled | NFR13; 3.6 |
| Blast radius | settled: callers are search and checkout for queries and orders, DCs for restocks, fulfillment reading orders | FR11, NFR11; 3.4 |
| Operations | settled | NFR12; 3.5 |
| The boundary | settled | `Out of scope:` line; 1.2, 1.7 |

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| Customers query availability of items deliverable in 1 hour by location; effective availability is the union of inventory across nearby DCs. | User's opening brief, 11/27/26 | assumed |
| Customers order multiple items at the same time. | User's opening brief, 11/27/26 | assumed |
| Availability requests complete in under 100 ms, to support use cases like search. | User's opening brief, 11/27/26 | assumed |
| Two customers can't purchase the same physical product. | User's opening brief, 11/27/26 | assumed |
| 10k DCs and 100k catalog items across DCs. | User's opening brief, 11/27/26 | assumed |
| O(10M) orders a day, about 116 orders a second on average. | User's opening brief, 11/27/26; the rate is 10^7 / 86,400 | assumed; the rate is inferred |
| The users are customers shopping online for delivered items; authentication is out of scope. | Interview F2, 11/27/26 | assumed |
| Done is a design RFC with clear requirements, a design boundary and a validation plan. | Interview F3, 11/27/26 | assumed |
| No tool, system or prior decision is imposed, and none is to be referenced. | Interview F4, 11/27/26 | assumed |
| A DC's 1-hour service area is an input (radius or polygon); a DC serves a location inside it. | Interview 1.1 | assumed |
| Location is latitude and longitude; geocoding is out of scope. | Interview 1.2 | assumed |
| A query takes up to 100 item IDs and returns a quantity per item, summed across serving DCs. | Interview 1.3, 1.8 | assumed |
| Orders are all or nothing and may span DCs; the system picks the DC per unit. | Interview 1.4, 1.5 | assumed |
| This system is the source of truth for DC counts; restock adds, orders subtract. | Interview 1.6 | assumed |
| Search and catalog stay out of scope. | Interview 1.7 | assumed |
| 100 ms is p99 at the server; peak is 3x average; 100 queries per order (35,000 a second at peak). | Interview 2.1, 2.2 | assumed |
| Shown quantity may lag 5 s; up to 60 s when data can't be refreshed, then fail. | Interview 2.3, 2.7 | assumed |
| Orders carry a client key; repeats return the first result. | Interview 2.4 | assumed |
| Order p99 under 1 s; ordering 99.99% available. | Interview 2.5, 2.8 | assumed |
| Unknown item or unserved location: quantity 0, no error. | Interview 2.6 | assumed |
| DC status and area are inputs; changes take effect within 1 minute; restocks carry a key; orders hold at most 50 items of at most 10 units; fulfillment reads orders by ID; metrics and alert list; greenfield. | Interview 3.1 to 3.6, defaults accepted | assumed |
| Availability queries are 99.99% available. | Interview 3.7 | assumed |
| Adjustment call added; keys kept 24 h; one item at one DC sustains 100 orders a second; orders may see a DC closing up to 1 minute late. | Interview 4.1 to 4.4 | assumed |
| The user named no sources to read. | Interview F5, 11/27/26 | observed |
| No decision from this repo's existing designs is carried over or referenced. | Interview F7, 11/27/26 | observed |
| Phase 2 read only `concepts/follower-reads.md`; the repo holds no other concept note, and its one other design was left unread at the user's word. | `concepts/README.md`; Interview F7 | observed |
| A replica that is not the leader can answer a read from its own copy, skipping the trip to the leader, and the answer may be a few seconds old. | `concepts/follower-reads.md:4` | observed |
| A consistent read in a leader-based store goes to the leader, which costs a cross-region round trip of tens of milliseconds against about one for a local read. | `concepts/follower-reads.md:7` | observed |
| A caller that writes and then reads through a stale replica inside the lag does not see its own write. | `concepts/follower-reads.md:33` | observed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |


## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| delivery-service | all | design | none | `/new-design delivery-service` |

## Reader test

**11/27/26, phase 5.** A fresh reader got the build right: one store of per-DC, per-item counts; a strongly consistent order path that checks and decrements every item in one transaction and records the DC per unit; a query path over a copy of the counts that lags at most 5 s (60 s degraded) and sums across open serving DCs; restock and adjustment as the other writers; keyed retries; DC inputs applied within 1 minute. It answered all ten builder questions from the doc and its arithmetic on NFR4 and NFR5 held.

Fixed in wording: FR8 and FR10 "never" now holds within NFR14's retention, which the reader read as a contradiction; FR5 now names NFR11's 1-minute bound on which DCs serve, so a just-closed DC is not a contradiction; NFR6 now covers adjustments, which it omitted; NFR3 now says 100,000 distinct items, any stocked at any DC, which the reader read two ways.

Left to the design: the rule that picks a DC per unit (FR6); the shape of a shortage reply and of a refusal, and how a client tells them apart (FR5, NFR9); what "can't confirm" and "can't be refreshed" mean in mechanism (NFR7, NFR9); what NFR12's error rate counts; service-area geometry (boundary points, distance model); a repeated item within one order (FR4); key scope (per customer or global); order ID generation; how DCs and items are registered.

Put to the user in the sweep: adjustments that take a count below orders already sold, and what "set the count" means (NFR2, FR7, NFR12); whether stale-data failures and refusals count against 99.99% (NFR7, NFR9, NFR10); whether a failed order's result is remembered under its key, and a repeated key with different items (FR8); how soon a placed order is readable (FR11).

**11/27/26, final check 1.** The reader built the right system and named six contradictions, each a wording gap against a decision already made: FR8 vs FR13 on a reused key (C7 rejects any mismatch), FR3 vs NFR11 (FR3 now names the 1-minute lag), NFR6 vs NFR7 (NFR6 now excepts the degraded mode), FR12 vs NFR12 (the alert now guards FR12), NFR9 vs FR5 (shortages don't count as downtime, refusals do, per C6), NFR2's "physical unit" (now the DC's count, per C5). All fixed in wording. Left to the design: the DC-picking rule (FR6), clamp or reject for an adjustment below 0 (FR12), concurrent requests on one key, a restock key reused with a different payload (FR10), partial vs whole failure under NFR7, clocks for NFR6, order record retention, error shapes, geometry, the intake for DC status and areas.

**11/28/26, final check 2.** The reader built the right system and named one real contradiction: an absolute "set the count" overwrites orders that commit between the stock check and the call, against NFR2. Put to the user as C8 and decided (FR14). Two more were wording against decisions already made: whether a just-closed DC's units count as confirmed (FR5 now names that DC outright, per C4) and which of NFR2 and NFR9 wins in a partition (NFR9 now says NFR2 wins, per 2.8's "refuse rather than oversell"). Left to the design: key scope (global or per customer, per DC), "same items" (quantities, location), a duplicate key in flight, a key reused after 24 h, restock key payload mismatch, an adjustment below 0, the DC-picking rule and order record shape, the degraded-mode trigger, geometry, input validation beyond the limits, how uptime is measured, order read volume and retention. The cap of two final checks is reached; the user reads FR5, FR14 and NFR9 in the walk.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | FR7, NFR2 | Counts only restocks and orders change can drift above the shelf, so an order can be sold a unit that doesn't exist. | adjustment call; keep FR7 strict | adjustment call (FR7, FR10) | 11/27/26 |
| C2 | FR8, FR10 | A key remembered for no stated time leaves "a repeat is never applied twice" open to two readings. | 24 hours; 7 days; forever | 24 hours (NFR14) | 11/27/26 |
| C3 | NFR4, NFR8 | A system-wide 350 orders a second says nothing about demand piled on one item at one DC. | 100 a second; 10 a second; no bar | 100 a second (NFR15) | 11/27/26 |
| C4 | NFR11, FR3 | A closing that takes 1 minute to reach orders lets an order take units from a closed DC. | within 1 minute; orders see it at once | within 1 minute, stated in NFR11 | 11/27/26 |
| C5 | FR7, NFR2, NFR12 | An adjustment after a stock check could take a count below units already sold, and "set the count" reads two ways. | a: set sellable units, never below 0; b: allow negative, alert | a (FR7, FR12) | 11/27/26 |
| C6 | NFR7, NFR9, NFR10 | Failing a stale query and refusing an unconfirmed order are correct behavior, so it is open whether either counts as downtime. | a: both count; b: neither counts | a (NFR9, NFR10) | 11/27/26 |
| C7 | FR8 | Whether a failed order's result is remembered under its key, and what a key reused with different items does. | a: only successes remembered, a failed key retries, a mismatched body is an error; b: all results remembered, mismatch returns the first | a (FR8, FR13) | 11/27/26 |
| C8 | FR7, NFR2 | An absolute set from a stock check overwrites orders committed between the check and the call, so their units can be sold twice. | set as of the check; remove units only; blind overwrite | set as of the check (FR14) | 11/28/26 |
| G1 | FR11 | Nothing says how soon a placed order is readable, so fulfillment could miss an order the customer was told succeeded. | a: readable once placing it returns success; b: left to the design | a (FR11) | 11/27/26 |

## Humanizer

11/27/26: humanizer skill pass over the Problem Statement, FR and NFR tables. Found no dashes, no staged contrasts or closers, no inflated or stock AI words. Changed FR3 (dropped "where both ... given to the system", a run-on qualifier) and FR9 (split a nested subject into two cases). Kept original: NFR2's "refused rather than risked", a house-style scope contrast; every bold NFR lead-in; the Problem Statement as written.
