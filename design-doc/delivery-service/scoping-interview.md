# Scoping interview: Delivery Service

Scoping record: design-doc/delivery-service/scoping.md

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 11/27/26
Answer: "design a distributed service for a local delivery service like Amazon. In this case, we need to be able to query availability of items in our Distribution Centers (DCs) and place orders." Given with the opening brief, which also lists the core and below-the-line functional and non-functional requirements. (11/27/26)

### F2
Question: Who is it for, and who else is affected?
Asked: 11/27/26
Answer: "it's for user who want to shop online and get items delivered. Authenticaiton is out of scope." (11/27/26)

### F3
Question: What does done look like: what would you check?
Asked: 11/27/26
Answer: "i want to have a solid design RFC ready, with clear requirements, design boundary and validation plan" (11/27/26)

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 11/27/26
Answer: "no reference must or must not be used, do not reference priori decision" (11/27/26)

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 11/27/26
Answer: "No" (11/27/26)

### F6
Question: Is the restatement right (two capabilities: availability across the DCs that can reach a location within the hour, in under 100 ms; multi-item orders that never sell a unit twice, at about 10M a day)?
Asked: 11/27/26
Answer: "this is correct" (11/27/26)

### F7
Question: Does "do not reference prior decision" mean no decision from this repo's other designs (the url-shortener RFC) is carried over, so every choice here is argued from this problem's own requirements?
Asked: 11/27/26
Answer: "yes, pls do not reference existing design from this repo" (11/27/26)

## Round 1 of 5: Goal, users and core behavior

### 1.1
Question: Driver routing is out of scope, so this system can't work out travel times itself. What decides whether a DC "can deliver to a location within 1 hour"?
Default: each DC has a 1-hour service area given to the system as input (a radius or a polygon), and a DC serves a location when the location falls inside it.
Asked: 11/27/26
Answer: "each DC has a 1-hour service area given to the system as input (a radius or a polygon), and a DC serves a location when the location falls inside it" (11/27/26)

### 1.2
Question: How does a customer give their location?
Default: as latitude and longitude; turning an address into coordinates is out of scope.
Asked: 11/27/26
Answer: "as latitude and longitude; turning an address into coordinates is out of scope." (11/27/26)

### 1.3
Question: Search and catalog are out of scope, so the caller already knows which items it is asking about. What does an availability query take, and what does it return per item?
Default: a location and a list of item IDs (up to 100, sized to a search results page); per item, available or not, with no quantity shown.
Asked: 11/27/26
Answer: "a location and a list of item IDs (up to 100, sized to a search results page); per item, available or not, with quantity shown. BTW if Search and catalog are in scope, can we add these 2 as micro services?" (11/27/26)

### 1.4
Question: When one item in a multi-item order has no unit left, what happens to the rest of the order?
Default: all or nothing: the whole order fails, nothing is reserved, and the customer is told which items were short.
Asked: 11/27/26
Answer: "all or nothing: the whole order fails, nothing is reserved, and the customer is told which items were short" (11/27/26)

### 1.5
Question: Can one order take units from several DCs, as long as each DC serves the customer's location within the hour?
Default: yes; the system picks the DC for each unit, and the order records which DC each unit comes from.
Asked: 11/27/26
Answer: "yes; the system picks the DC for each unit, and the order records which DC each unit comes from." (11/27/26)

### 1.6
Question: How does inventory get into the system, and is this system the source of truth for how many units each DC holds?
Default: yes, it is the source of truth; a DC adds units through a restock call, an order takes units away, and nothing else changes a count.
Asked: 11/27/26
Answer: "yes, it is the source of truth; a DC adds units through a restock call, an order takes units away, and nothing else changes a count." (11/27/26)

### 1.7
Question: Your 1.3 note asks whether search and catalog could be added as microservices; the opening brief put both out of scope. Should they come into scope?
Options: keep both out, costs no search or catalog design here; add catalog only, costs one more piece; add both as pieces, costs two pieces, search being a system of its own, and a split of the 100 ms budget.
Asked: 11/27/26
Answer: keep both out. (11/27/26)

### 1.8
Question: With a quantity shown (1.3) and orders drawing from several DCs (1.5), which number does the availability answer show per item?
Options: sum across serving DCs, costs adding up across DCs on each read; capped sum, costs hiding deep stock and one more number to pick; per-DC breakdown, costs exposing DC detail the customer can't act on and an answer that grows with the DC count.
Asked: 11/27/26
Answer: sum across serving DCs. (11/27/26)

## Round 2 of 5: Scale, performance, failure and correctness

### 2.1
Question: Is the 100 ms availability bar a p99 or a p50, and is it measured at the server or at the client?
Default: p99, measured at the server, from request received to response sent.
Asked: 11/27/26
Answer: "p99, measured at the server, from request received to response sent." (11/27/26)

### 2.2
Question: 10M orders a day is about 116 a second on average. What peak and what availability read volume should the design hold?
Default: peak is 3 times the average (about 350 orders a second), and each order is preceded by 100 availability queries from search and browsing, so about 35,000 queries a second at peak.
Asked: 11/27/26
Answer: "peak is 3 times the average (about 350 orders a second), and each order is preceded by 100 availability queries from search and browsing, so about 35,000 queries a second at peak" (11/27/26)

### 2.3
Question: A read that must be current goes to the leader of the data it reads and can cost tens of milliseconds, while a slightly stale local read costs about one (`concepts/follower-reads.md:7`). May the quantity an availability query shows lag the true count, and by how much?
Default: yes, by up to 5 seconds; only the order has to be exact (NFR2).
Asked: 11/27/26
Answer: "yes, by up to 5 seconds;" (11/27/26)

### 2.4
Question: A customer whose order request timed out may send it again. Must a repeat never create a second order?
Default: yes; each order carries a key the client picks, and a repeat with the same key returns the first attempt's result.
Asked: 11/27/26
Answer: "each order carries a key the client picks, and a repeat with the same key returns the first attempt's result" (11/27/26)

### 2.5
Question: How fast must placing an order be?
Default: p99 under 1 second at the server, a bar loose enough for a strongly consistent multi-item write.
Asked: 11/27/26
Answer: "p99 under 1 second at the server, a bar loose enough for a strongly consistent multi-item write" (11/27/26)

### 2.6
Question: Catalog is out of scope, so the system can't tell an item ID nobody sells from one that is out of stock. What does a query answer for an item ID no DC has ever stocked, and for a location no DC serves?
Default: quantity 0 in both cases, with no error.
Asked: 11/27/26
Answer: "quantity 0 in both cases, with no error" (11/27/26)

### 2.7
Question: If the inventory data behind availability queries can't be refreshed, what does a query do once its data is older than 5 seconds?
Options: serve up to 60 s of lag, then fail, costs a minute of possibly sold-out stock shown and more failed orders; fail at 5 s, costs search going down on any replication blip; serve last known with no limit, costs answers that can be hours wrong with nothing to say so.
Asked: 11/27/26
Answer: serve up to 60 s, then fail. (11/27/26)

### 2.8
Question: Ordering must refuse rather than oversell. How much downtime may ordering have?
Options: 99.99%, costs synchronous replication across three failure zones, a few ms per order; 99.9%, costs a full stop of orders during a zone outage until failover; 99.999%, costs a cross-region round trip per order and much harder operations.
Asked: 11/27/26
Answer: 99.99%. (11/27/26)

## Round 3 of 5: Operations, existing state and constraints

### 3.1
Question: A DC can close for the night or go offline, and its service area can change. Is a DC's open or closed status an input like its service area, and how soon must a change to either take effect?
Default: yes, both are inputs; a closed DC serves no location, so its units are neither shown nor sold; a change takes effect within 1 minute.
Asked: 11/27/26
Answer: the default, per "use all default answers you proposed for this question". (11/27/26)

### 3.2
Question: A DC that retries a restock call after a timeout could add the same units twice. Must a repeated restock never add units twice?
Default: yes; each restock carries a key the DC picks, as orders do (2.4).
Asked: 11/27/26
Answer: the default, per "use all default answers you proposed for this question". (11/27/26)

### 3.3
Question: How big can one order be?
Default: at most 50 distinct items, at most 10 units of each.
Asked: 11/27/26
Answer: the default, per "use all default answers you proposed for this question". (11/27/26)

### 3.4
Question: Driver routing and delivery are out of scope, but someone has to pick and send the units. How does the fulfillment side learn of an order?
Default: it reads the order by ID, with its items, units and DC per unit; pushing orders to fulfillment is out of scope.
Asked: 11/27/26
Answer: the default, per "use all default answers you proposed for this question". (11/27/26)

### 3.5
Question: What must be measured and alerted for this to be supportable?
Default: p99 latency and error rate per call; the lag of the data behind availability queries; orders refused for shortage; and an alert if any DC's count for an item ever goes below zero.
Asked: 11/27/26
Answer: the default, per "use all default answers you proposed for this question". (11/27/26)

### 3.6
Question: Nothing is live today. Is this greenfield, with the first counts arriving through restock calls and nothing to migrate?
Default: yes.
Asked: 11/27/26
Answer: the default, per "use all default answers you proposed for this question". (11/27/26)

### 3.7
Question: How much downtime may availability queries have?
Options: 99.99%, costs read replicas in every failure zone; 99.9%, costs search going dark during a zone outage while ordering stays up; 99.999%, costs cross-region replicas and fallbacks beyond NFR7, a stronger bar than ordering's.
Asked: 11/27/26
Answer: 99.99%. (11/27/26)

## Round 4 of 5: Trade-offs

### 4.1
Question: Only restocks and orders change a count (FR7), but real DCs lose units to damage, theft and miscounts. Should a DC be able to correct a count?
Options: add an adjustment call, costs a third writer on the counts; keep FR7 strict, costs drift never fixed and orders sold units that aren't on the shelf.
Asked: 11/27/26
Answer: add an adjustment call. (11/27/26)

### 4.2
Question: How long must an order or restock key be remembered?
Options: 24 hours, costs a retry after a day becoming a new request; 7 days, costs about 70M order keys held; forever, costs a key store growing 10M a day with no bound.
Asked: 11/27/26
Answer: 24 hours. (11/27/26)

### 4.3
Question: How many orders a second must one item at one DC sustain?
Options: up to 100, costs care on a hot count; up to 10, costs a real flash sale queueing or failing; no bar, costs a design free to cap one item at one row's limit.
Asked: 11/27/26
Answer: up to 100 a second. (11/27/26)

### 4.4
Question: In the minute NFR11 allows, an order could take units from a DC that has just closed. Should orders see a closing at once?
Options: within 1 minute is fine, costs orders assigned to a just-closed DC; orders see it at once, costs a strong status read on every order.
Asked: 11/27/26
Answer: within 1 minute is fine. (11/27/26)

## Round 5 of 5: Walk-back

### 5.1
Question: Are the edge cases and trade-offs, as stated back in the conversation on 11/27/26, right as written?
Asked: 11/27/26
Answer: "lets proceed", taken as yes to 5.1 and nothing to add for 5.2. (11/27/26)

### 5.2
Question: Is there anything else, such as a constraint, an incident, a caller or an expectation, that the doc doesn't yet say?
Asked: 11/27/26
Answer: "lets proceed", taken as yes to 5.1 and nothing to add for 5.2. (11/27/26)

## Sweep

### S1
Question: C5, C6, C7 and G1 as put in the conversation on 11/27/26: adjustments below zero, downtime counting, key results, order readability.
Asked: 11/27/26
Answer: "C5: a, C6: a, C7: a, G1: a" (11/27/26)

### S2
Question: C8: what does an adjustment's "set the count" mean, given orders that commit between the stock check and the call?
Options: set as of the check, costs a check time on each call and order history to net out; remove units only, costs DCs computing the difference; blind overwrite, costs NFR2 between adjustments.
Asked: 11/28/26
Answer: set as of the check. (11/28/26)
