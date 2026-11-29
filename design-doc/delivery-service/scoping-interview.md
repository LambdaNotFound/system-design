# Scoping interview: Delivery Service

Scoping record: design-doc/delivery-service/scoping.md

## Frame

### F0
Question: Why rework it: what was wrong with v1, or what should come out differently?
Asked: 11/29/26
Answer: "this rework is mainly needed to walk through the flow for the updated skills, as well as double checking the requirements to make sure they are accurate" (11/29/26)

### F1
Question: What are we building? (v1: a distributed service for a local 1-hour delivery business; customers query which items can reach their location within the hour, across nearby DCs, and place multi-item orders that never sell the same unit twice.)
Default: v1's answer.
Asked: 11/29/26
Answer: "remove the 1-hour delivery constraint, the DC covers the nearby areas only (within 50 miles). "place multi-item orders that never sell the same unit twice." this constraint can be removed too, you need to ensure there is no double booking, i.e. the same item (same unit) cannot be ordered by multiple orders, once it's ordered, it's no longer available for another order." (11/29/26)

### F2
Question: Who is it for, and who else is affected? (v1: online shoppers; search and checkout call the queries and orders, DCs send restocks, fulfillment reads orders; authentication out of scope.)
Default: v1's answer.
Asked: 11/29/26
Answer: "this is mostly accurate, "DC send restocks" restocks can be out of scope too, just let DC use the inital inventories, no need to cover restock in MVP" (11/29/26)
Revised by: F8

### F3
Question: What does done look like? (v1: a solid design RFC with clear requirements, a design boundary and a validation plan.)
Default: v1's answer.
Asked: 11/29/26
Answer: kept v1's answer: "a solid design RFC with clear requirements, a design boundary and a validation plan." (11/29/26)

### F4
Question: Anything that must or must not be used? v1 said "do not reference prior decision", which now clashes with reading v1 as a source: is v1 a prior decision to re-argue from zero, or a baseline whose rows stay unless a round challenges them?
Default: baseline, every row open to challenge.
Asked: 11/29/26
Answer: "baseline, every row open to challenge." (11/29/26)

### F5
Question: Anything else to read first? Read v1's review.md and rfc.md too, for which requirements made the design hard?
Default: yes.
Asked: 11/29/26
Answer: "you can read the priori v1 design but pls keep in mind the requirements has changed this time" (11/29/26)

### F6
Question: Is the restatement right? A service over DCs that each deliver within 50 miles: customers query per-item availability at a location, summed over the DCs in range, and place orders that never take a unit another order already took; each DC starts from its initial inventory, with no restocks.
Asked: 11/29/26
Answer: needs a correction; the correction given is F8's: restocks are supported. (11/29/26)

### F7
Question: "This constraint can be removed too" on "place multi-item orders that never sell the same unit twice": does an order still hold several items at once (all or nothing), or is it now one item per order?
Default: several items, all or nothing, as in v1.
Asked: 11/29/26
Answer: "if an item is not available, user will not be able to place an order with it successfully." (11/29/26)

### F8
Question: With restocks out, how do counts change? Initial inventory loaded once per DC, then only orders lower it; v1's adjustment call (a stock check setting the count) is out too?
Default: a one-time initial load per DC; adjustments out of scope too.
Asked: 11/29/26
Answer: "Each DC starts from its initial inventory, with no restocks. <= i changed my mind, the restock should be supported in this design" (11/29/26)

### F9
Question: What does "within 50 miles" mean? v1 had a per-DC service area (radius or polygon) plus an open/closed status.
Default: straight-line distance of at most 50 miles from the DC's coordinates, the same for every DC; open/closed status dropped.
Asked: 11/29/26
Answer: per-DC radius, max 50 miles. (11/29/26)

### F10
Question: Read together with F7: an order may hold several items, and it succeeds only if every item in it is available in full; if any one is short, the whole order fails and takes nothing. Is that the rule?
Default: yes, all or nothing, as in v1.
Asked: 11/29/26
Answer: "yes, all or nothing, as in v1." (11/29/26)

### F11
Question: With restocks back in: does a DC also need v1's adjustment call, a stock check that sets the count (shrinkage, damage), or is restock the only way a count goes up and orders the only way it goes down?
Default: restock and orders only; adjustments out of scope.
Asked: 11/29/26
Answer: "restock and orders only, adjustments out of scope." (11/29/26)

### F12
Question: The restatement, corrected: DCs each deliver within their own radius of at most 50 miles; customers query per-item availability at a location, summed over the DCs in range, and place orders that never take a unit another order already took; DCs restock. Anything else to correct?
Asked: 11/29/26
Answer: asked what "They place orders that never take a unit another order already took" means; explained in F13. (11/29/26)
Revised by: F13

### F13
Question: Explained: a DC holds a count of each item, and "never take a unit another order already took" means no overselling, so concurrent orders together never take more units of an item from a DC than it holds. Is that what you mean by no double booking, and are units interchangeable (a count per item per DC) rather than each physical unit tracked by its own ID?
Default: yes to both: no overselling, and interchangeable units counted per item per DC.
Asked: 11/29/26
Answer: "1. yes, ... this means no overselling 2. for this design, let's say units are interchangeable. no per-unit ID for this design" (11/29/26)

## Round 1 of 3: Problem and core behavior

### 1.1
Question: A customer gives their location as latitude and longitude, and turning an address into coordinates is out of scope (v1 FR1).
Default: keep.
Asked: 11/29/26
Answer: "keep" (11/29/26, annotated in Plannotator)

### 1.2
Question: An availability query takes a location and up to 100 item IDs, sized to a search results page, and returns per item the quantity summed across every DC that covers the location (v1 FR1, FR2).
Default: keep both: up to 100 IDs, a summed quantity per item.
Asked: 11/29/26
Answer: "keep" (11/29/26, annotated in Plannotator)

### 1.3
Question: "Covers" (F9): the straight-line distance from the DC's coordinates to the location is at most the DC's radius, a boundary point counts as covered, and the radius is a number of miles from 0 to 50. Right?
Default: yes.
Asked: 11/29/26
Answer: "keep" (11/29/26, annotated in Plannotator)

### 1.4
Question: v1 also had an open or closed status per DC, so a closed DC's units were neither shown nor sold (v1 FR3, NFR11). Keep it, or drop it now that there is no 1-hour promise?
Default: drop it; a DC that stops delivering sets its radius to 0.
Asked: 11/29/26
Answer: "drop it; a DC that stops delivering sets its radius to 0" (11/29/26, annotated in Plannotator)

### 1.5
Question: How do DCs get into the system? v1 never said (its reader left it to the design).
Default: a DC is registered with its coordinates and radius through a call, and the same call changes its radius later.
Asked: 11/29/26
Answer: "a DC is registered with its coordinates and radius through a call, and the same call changes its radius later" (11/29/26, annotated in Plannotator)

### 1.6
Question: One order holds at most 50 distinct items with at most 10 units of each (v1 FR4, taken as a default in v1's round 3, never argued).
Default: keep.
Asked: 11/29/26
Answer: "keep" (11/29/26, annotated in Plannotator)

### 1.7
Question: One order may take its units from several DCs that cover its location; the system picks the DC for each unit and records it in the order (v1 FR6).
Default: keep.
Asked: 11/29/26
Answer: "keep" (11/29/26, annotated in Plannotator)

### 1.8
Question: A failed order names the items that were short (v1 FR5).
Default: keep.
Asked: 11/29/26
Answer: "eep", read as keep (11/29/26, annotated in Plannotator)

### 1.9
Question: An item no covering DC has ever stocked, and every item at a location no DC covers, has quantity 0, and neither is an error (v1 FR9).
Default: keep.
Asked: 11/29/26
Answer: "the item not found should return not found, 404 error" (11/29/26, annotated in Plannotator)
Revised by: 1.12, 1.13, 1.14, 1.15

### 1.10
Question: Fulfillment reads an order by its ID: its items, their units and the DC each unit comes from, readable as soon as placing it returned success; pushing orders to fulfillment is out of scope (v1 FR11).
Default: keep.
Asked: 11/29/26
Answer: "keep" (11/29/26, annotated in Plannotator)

### 1.11
Question: The boundary (v1's Out of scope, plus F11): payments; driver routing and delivery; search and catalog; cancellations and returns; pushing orders to fulfillment; geocoding; authentication and security; disaster recovery; stock-check adjustments. Anything to bring in or take out? Note that with no cancellations, a unit an order took never comes back to the count.
Default: keep the list as it stands.
Asked: 11/29/26
Answer: "keep the list as it stands" (11/29/26, annotated in Plannotator)

### 1.12
Question: You want an unknown item to return not found (404), but catalog is out of scope, so the service has no list of real item IDs. What should "not found" mean?
Options: never restocked anywhere, costs a real but unstocked item reading as a typo; add an item registry, costs a call and a slice of catalog in scope; not stocked near you, costs an ID found in one city and not in another.
Asked: 11/29/26
Answer: "scope in the catalog, as a microservice, catalog service" (11/29/26)

### 1.13
Question: One query asks about up to 100 item IDs (FR1). If one is not found, what happens to the whole query?
Options: 200 with that item marked not found, costs a 404 only for single-item lookups; whole query 404, costs one stale ID blanking a results page; 404 only on a separate single-item endpoint, costs two rules for one item.
Asked: 11/29/26
Answer: 200, per-item not found. (11/29/26)

### 1.14
Question: A location no DC covers: what does the query return?
Options: 200 with every quantity 0, costs a page of zeros for "we don't deliver here"; a distinct error such as area not served, costs one more error clients handle.
Asked: 11/29/26
Answer: error: area not served. (11/29/26)

### 1.15
Question: An order names an item ID that is not found. What happens to the order?
Options: reject with a not-found error naming the items, apart from FR7's short failure, costs a second failure shape; fail as short, costs a typo reading as sold out.
Asked: 11/29/26
Answer: reject: unknown item. (11/29/26)

### 1.16
Question: With the catalog in scope as its own service, what is the least it must do? An item is registered with an ID and a name through a call, can be read by its ID, and availability, orders and restocks check item IDs against it; search, prices, images and descriptions stay out.
Default: yes, exactly that.
Asked: 11/29/26
Answer: "yes, exactly that" (11/29/26, annotated in Plannotator)

### 1.17
Question: Can an item be removed from the catalog, or its name changed?
Default: a name can change through the same call; items are never removed (a removed item would strand units DCs still hold).
Asked: 11/29/26
Answer: "a name can change through the same call; items are never removed (a removed item would strand units DCs still hold)" (11/29/26, annotated in Plannotator)

### 1.18
Question: A restock names an item the catalog does not hold. What happens?
Default: rejected with not found, and no units are added.
Asked: 11/29/26
Answer: "rejected with not found, and no units are added" (11/29/26, annotated in Plannotator)

### 1.19
Question: An order to a location no DC covers: same "area not served" error as a query (1.14), or fail as short under FR7?
Default: the same "area not served" error, and the order takes no units.
Asked: 11/29/26
Answer: "the same “area not served” error, and the order takes no units" (11/29/26, annotated in Plannotator)

### 1.20
Question: Search stays out of scope (v1 1.7 kept both out; only catalog comes in now)?
Default: yes, search stays out.
Asked: 11/29/26
Answer: "yes, search stays out" (11/29/26, annotated in Plannotator)

## Round 2 of 3: Scale, failure and correctness

### 2.1
Question: Check after round 1, invalid input: a query or order whose location is not a valid latitude and longitude, a query with more than 100 item IDs, or an order over FR6's limits. What happens?
Default: rejected as a bad request, and an order takes no units.
Asked: 11/29/26
Answer: reject as a bad request. (11/29/26, in a dialog)

### 2.2
Question: Check after round 1, one request with several faults: an order that names an unknown item, to a location no DC covers, with other items short. Which error does the caller get?
Default: the first that applies, in this order: bad request, unknown items (FR14), area not served (FR17), short (FR7).
Asked: 11/29/26
Answer: first applies, in the fixed order. (11/29/26, in a dialog)

### 2.3
Question: Check after round 1: the same item ID twice in one order, for example 3 units and then 4. Rejected as a bad request, or merged into 7?
Default: rejected as a bad request.
Asked: 11/29/26
Answer: reject as a bad request. (11/29/26, in a dialog)

### 2.4
Question: Check after round 1: FR4's call changes a DC's radius. Can it also move the DC, changing its coordinates?
Default: no: coordinates are fixed at registration; a moved DC is a new DC.
Asked: 11/29/26
Answer: no, coordinates are fixed. (11/29/26, in a dialog)

### 2.5
Question: Check after round 1: a restock for a DC that was never registered. What happens?
Default: rejected as not found, and no units are added.
Asked: 11/29/26
Answer: reject as not found. (11/29/26, in a dialog)

### 2.6
Question: Check after round 1: reading an order (FR11) by an ID that does not exist.
Default: not found.
Asked: 11/29/26
Answer: not found. (11/29/26, in a dialog)

### 2.7
Question: Scale, from v1 (NFR3 to NFR5): 10,000 DCs, 100,000 catalog items any DC may stock, 10 million orders a day with a peak of about 350 a second (3 times the average), and about 35,000 availability queries a second at peak (100 per order). Keep?
Default: keep all four, still assumed.
Asked: 11/29/26
Answer: keep all four. (11/29/26, in a dialog)

### 2.8
Question: Serving density: v1 assumed about 10 DCs serve one location (NFR17), for 1-hour areas. A 50-mile radius over 10,000 DCs gives about 25 on average and more in metros (phase 2). What bound should the design hold?
Default: at most 100 DCs cover any one location (assumed).
Asked: 11/29/26
Answer: at most 25. (11/29/26, in a dialog)
Revised by: 3.3

### 2.9
Question: Order size, from v1 (NFR18): 5 distinct items on average, FR6's 50 the limit. Keep?
Default: keep.
Asked: 11/29/26
Answer: keep. (11/29/26, in a dialog)

### 2.10
Question: Latency, from v1 (NFR1, NFR8): an availability query returns within 100 ms at p99 and an order within 1 second at p99, both measured at the server, catalog checks included. Keep?
Default: keep both.
Asked: 11/29/26
Answer: keep both. (11/29/26, in a dialog)

### 2.11
Question: Retries, from v1 and its amendment (FR8, FR13): an order carries a key the client picks; a repeat of a successful order's key with the same items returns that order and never creates a second one; a failed key retries; a key reused with different items is an error; the location is not compared. Keep?
Default: keep.
Asked: 11/29/26
Answer: keep v1's rule. (11/29/26, in a dialog)

### 2.12
Question: Restock retries, from v1 (FR10): a restock carries a key the DC picks, and a repeat with the same key is never applied twice. Keep?
Default: keep.
Asked: 11/29/26
Answer: keep. (11/29/26, in a dialog)

### 2.13
Question: Key retention, from v1 (NFR14): an order or restock key is remembered for at least 24 hours after its first use. Keep?
Default: keep.
Asked: 11/29/26
Answer: at least 24 hours. (11/29/26, in a dialog)

### 2.14
Question: Order retention, from v1's amendment (NFR16): an order stays readable by its ID for at least 30 days. Keep?
Default: keep.
Asked: 11/29/26
Answer: at least 30 days. (11/29/26, in a dialog)

### 2.15
Question: Hot items, from v1 (NFR15): one item at one DC sustains up to 100 orders a second. Keep?
Default: keep.
Asked: 11/29/26
Answer: up to 100 a second. (11/29/26, in a dialog)

### 2.16
Question: Refuse rather than risk, from v1 (NFR2): when the system cannot confirm an order's units, it refuses the order rather than risk overselling. Keep?
Default: keep.
Asked: 11/29/26
Answer: refuse. (11/29/26, in a dialog)

### 2.17
Question: A DC's registration or radius change: how soon must it reach queries and orders? v1 allowed 1 minute (NFR11).
Default: within 1 minute.
Asked: 11/29/26
Answer: within 1 minute. (11/29/26, in a dialog)

### 2.18
Question: How stale may an availability answer be against the true counts after orders and restocks?
Options: 30 s, failing past 5 minutes of unrefreshed data, costs more orders that find stock short; 5 s, failing past 60 s (v1), costs v1's lag measurement, clock bounds and failover choreography; 1 s, failing past 10 s, costs synchronous fan-out or primary reads at 35,000 queries a second.
Asked: 11/29/26
Answer: 30 s, fail past 5 minutes. (11/29/26)

### 2.19
Question: How available must ordering and availability queries be? Refused orders count against ordering; short orders do not.
Options: orders 99.99% and queries 99.9%, costs about 8.8 hours a year of query downtime; both 99.99% (v1), costs automatic failover under a minute on both paths; both 99.9%, costs checkout down about 8.8 hours a year.
Asked: 11/29/26
Answer: orders 99.99%, queries 99.9%. (11/29/26)

### 2.20
Question: How soon after an item is registered must restocks, queries and orders accept it?
Options: within 1 minute, costs a restock in the first minute being rejected and retried; as soon as registration returns, costs a strong catalog check or a synchronous push on every call; within 10 minutes, costs DCs waiting to stock a new product.
Asked: 11/29/26
Answer: within 1 minute. (11/29/26)

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: Only queries and orders have latency and uptime bars. What bar do restock (FR5), DC registration (FR4) and catalog register and rename (FR15) hold?
Options: p99 within 1 s and 99.9%, costs a few hours a year of delayed stock; the same 99.99% as orders, costs restocks riding the order store's failover; no bar, costs a design no reviewer can fail on it.
Asked: 11/29/26
Answer: p99 1 s, 99.9%. (11/29/26)

### 3.2
Question: If the catalog service is down, what happens to queries, orders and restocks?
Options: keep working on items registered before the outage, only new registrations stop, costs a cached item list on the inventory side; fail with the catalog, costs a catalog held to 99.99%.
Asked: 11/29/26
Answer: keep working on known items. (11/29/26)

### 3.3
Question: Walk-back: are the edge cases and decided trade-offs, as stated back in the conversation on 11/29/26, right as written?
Asked: 11/29/26
Answer: no objection to the walk-back beyond NFR7: "lets make it \"about 25 on average, at most 100\"" (11/29/26)

### 3.4
Question: Is there anything else, such as a constraint, a caller, an incident or an expectation, that the doc doesn't yet say?
Asked: 11/29/26
Answer: "i dont have anything to add" (11/29/26)

## Decomposition

### D1
Question: Should the catalog service be designed as its own piece, or stay inside one delivery-service design?
Options: one design piece, costs nothing extra and argues the catalog boundary in one design; two pieces, inventory and catalog, costs about twice the loop runs and one contract written into both docs.
Asked: 11/29/26
Answer: one design piece. (11/29/26)

## Sweep

### S1
Question: C3: A repeat of a successful order's key returns that order whatever location it carries (FR22), but an invalid location is a bad request (FR18), an uncovered one fails as area not served (FR17), and FR19 ranks bad request first. What does a repeat with an invalid or uncovered location get?
Default: validation first: an invalid location is a bad request; any valid location, covered or not, returns the order.
Asked: 11/29/26
Answer: validate, then return the order. (11/29/26)

### S2
Question: C4: A query whose location no DC covers fails (FR13), a query with unknown IDs succeeds and marks them (FR12), and FR19 ranks unknown items above area not served. What does a query with unknown IDs at an uncovered location get?
Default: FR19 orders order faults only; a query that is invalid gets a bad request, else an uncovered location fails as area not served, else unknown IDs are marked.
Asked: 11/29/26
Answer: area not served. (11/29/26)

### S3
Question: C5: An item registered 20 s before a catalog outage may not yet be accepted (NFR14), while NFR21 says every item registered before the outage is. Which holds?
Default: NFR21 covers every item the other calls had accepted before the outage; one still inside NFR14's minute may stay not found until the catalog is back.
Asked: 11/29/26
Answer: accepted before the outage. (11/29/26)

### S4
Question: G1: FR23: a failed order's key retries with the same items, and a key reused with different items is an error. After a rejected or short order, is reusing the key with different items an error, or a fresh attempt?
Default: only a successful order binds its key to its items; after any failed or rejected attempt the key is free, so different items make a fresh attempt.
Asked: 11/29/26
Answer: only a successful order binds its key. (11/29/26)

### S5
Question: G2: FR24 says a repeated restock key is never applied twice, but not what a repeat with a different DC, item or quantity does.
Default: rejected with an error, and nothing is applied, as for orders (FR23).
Asked: 11/29/26
Answer: reject, apply nothing. (11/29/26)

### S6
Question: G3: Validation of the write calls and query edges: a radius outside 0 to 50 or a re-registration with other coordinates (FR4), a restock of 0 or fewer units (FR5), a query with no item IDs or the same ID twice (FR1).
Default: all rejected as bad requests, and nothing is changed.
Asked: 11/29/26
Answer: all bad requests. (11/29/26)

### S7
Question: G4: Reading an order by ID (FR11) and reading a catalog item by ID (FR15) have no latency or uptime bar.
Default: both within 100 ms at p99 at the server, and as available as ordering, 99.99%, since fulfillment reads orders.
Asked: 11/29/26
Answer: 100 ms p99; order reads 99.99%, catalog item reads 99.9%. (11/29/26)

### S8
Question: G5: NFR17's "sustains up to 100 orders a second" on one item at one DC: 100 successful orders a second, with no NFR1 refusals caused by the load, or 100 attempts of any outcome?
Default: 100 orders a second are placed or fail as short on their merits, and none is refused under NFR1 because of the load.
Asked: 11/29/26
Answer: no refusals from the load. (11/29/26)

### S9
Question: G6 (final check 1): a DC registration whose coordinates are not a valid latitude and longitude, and an order with no items or a quantity below 1. What happens?
Options: both bad requests, costs nothing new; bad request but ignore zero-quantity lines, costs "the same items" comparing filtered lines.
Asked: 11/29/26
Answer: both bad requests. (11/29/26)

### S10
Question: G7 (final check 1): can a restock to a DC registered 10 seconds ago fail as an unknown DC (FR20)?
Options: accepted as soon as the registration returns, costs nothing on queries and orders; within 1 minute as NFR13, costs a new DC's first restock bouncing.
Asked: 11/29/26
Answer: accepted at once. (11/29/26)

### S11
Question: G8 (final check 1): FR15's one call both registers and renames, so a typo in an item ID creates a new item. Who picks item IDs, and are register and rename separate?
Options: separate calls with caller-picked IDs, costs one more call; catalog-assigned IDs, costs callers storing IDs and a key on register; one upsert call, costs stray items kept forever.
Asked: 11/29/26
Answer: separate calls, caller-picked IDs. (11/29/26)

### S12
Question: C6 (final check 2): NFR13 shows DC changes in queries within 1 minute with no exception, while NFR10 lets degraded queries use data up to 5 minutes old. Which gives?
Options: NFR13 excepts degraded mode, costs queries using DC data up to 5 minutes old then; DC changes always within 1 minute, costs a separate refresh path for DC data.
Asked: 11/29/26
Answer: NFR13 excepts degraded mode. (11/29/26)

### S13
Question: C7 (final check 2): an NFR1 refusal has no slot in FR19 and no rule for its key, though the order may have committed.
Options: a retryable error, last in FR19, settled by a same-key retry, costs nothing new; the refusal frees the key, costs a possible second order.
Asked: 11/29/26
Answer: retryable, the same key settles it. (11/29/26)

### S14
Question: C8 (final check 2): does a rejected restock use up its key?
Options: only applied restocks bind the key, costs nothing new; any attempt binds it, costs a DC retry that never lands.
Asked: 11/29/26
Answer: only applied restocks bind. (11/29/26)

### S15
Question: C9 (final check 2): is NFR7's 100 an enforced limit or a sizing assumption?
Options: a sizing assumption, costs queries past 100 missing NFR2; enforced at registration, costs a geo scan per registration and blocked DCs.
Asked: 11/29/26
Answer: a sizing assumption. (11/29/26)

## Sign-off

### SO1
Question: Sign off the requirement doc as walked on 11/29/26 (coverage, the three top assumptions, and the eight rows changed after the last reader)?
Asked: 11/29/26
Answer: approved in Plannotator. (11/29/26)
