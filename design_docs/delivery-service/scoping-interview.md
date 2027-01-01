# Scoping interview: Delivery Service

Scoping record: design_docs/delivery-service/scoping-record.md

## Frame

The answers to F1 to F5 are carried from the v2 interview log (tag `delivery-service-v2`, 11/29/26), with the corrections given there in F7 to F13 applied. The user asked on 12/07/26 that they be reused rather than asked again.

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 11/29/26
Answer: carried from v2: "remove the 1-hour delivery constraint, the DC covers the nearby areas only (within 50 miles)", per-DC radius with a maximum of 50 miles (v2 F9); orders hold several items, all or nothing (v2 F10); no overselling, with "units are interchangeable. no per-unit ID for this design" (v2 F13). (11/29/26)

### F2
Question: Who is it for, and who else is affected?
Asked: 11/29/26
Answer: carried from v2: online shoppers, through search and checkout; DCs send restocks ("the restock should be supported in this design", v2 F8); fulfillment reads orders; authentication out of scope. Restock and orders are the only changes to a count, and adjustments are out of scope (v2 F11). (11/29/26)

### F3
Question: What does done look like: what would you check?
Asked: 11/29/26
Answer: carried from v2: "a solid design RFC with clear requirements, a design boundary and a validation plan." (11/29/26)

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 11/29/26
Answer: carried from v2, where it applied to v1: "baseline, every row open to challenge." (11/29/26)

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 11/29/26
Answer: carried from v2, where it applied to v1: "you can read the priori v1 design but pls keep in mind the requirements has changed this time" (11/29/26)

### F6
Question: Why rework v2?
Asked: 12/06/26
Answer: "in the requirement doc, and the design doc, there are too many items for functional and non functional requirements. it's not practical to have so many in the system design interview." Re-scoping uses the updated /scope-problem, which caps each table at five rows. (12/06/26)

### F7
Question: Is the restatement right? A service over DCs that each deliver only within their own radius of at most 50 miles. Customers see which items, and how many units of each, can be delivered to their location, summed over the DCs in range, and place orders of several items that succeed in full or take nothing. Concurrent orders never take more units of an item from a DC than it holds. Units are interchangeable, counted per item per DC; restocks raise a count, orders lower it, and nothing else changes it. Shoppers reach it through search and checkout, DCs send restocks, fulfillment reads placed orders, and authentication is out.
Asked: 12/07/26
Answer: not answered directly; the same capabilities were confirmed with "yes" to 1.1, taken as confirming the restatement. (12/07/26)

### F8
Question: F4 and F5 were answered about v1. This time, is v2 (archived at tag `delivery-service-v2`) the baseline, its rows open to challenge and cut down to the five-row caps, or should the requirements start from the frame above alone?
Asked: 12/07/26
Answer: "cut down to the five-row caps" (12/07/26)

### F9
Question: Which of v2's files should I read: its requirement doc, scoping record and interview log, and also its review ledger and RFC for what made the design hard?
Asked: 12/07/26
Answer: "scoping record and requirement doc, and interview log, plus its review ledger and RFC for what made the design hard." (12/07/26)

## Round 1 of 3: Problem and core behavior

### 1.1
Question: Under v2's 27 FRs sit five capabilities: (a) a customer queries a location (latitude and longitude) for up to 100 item IDs and gets each item's units summed over the DCs whose radius covers it (v2 FR1 to FR3); (b) a customer places one order of up to 50 distinct items, up to 10 units each, filled in full from one or more covering DCs, or failing with the short items named and nothing taken (v2 FR6 to FR9); (c) a DC restocks an item (v2 FR5); (d) a DC registers with fixed coordinates and a radius of up to 50 miles, and can change the radius later, 0 to stop delivering (v2 FR4, 1.4, 2.4); (e) fulfillment reads an order by its ID, with the DC each unit comes from (v2 FR11). The other 15 FRs (FR12 to FR14, FR16 to FR27) are errors, validation, retry keys and error order, which go to edge cases or the design. Are (a) to (e) the five FRs?
Default: yes, these five.
Asked: 12/07/26
Answer: "yes" (12/07/26)

### 1.2
Question: The limits (100 item IDs a query; 50 distinct items and 10 units of each an order) come from v1 and were kept without argument (v2 1.2, 1.6). They size the estimates. Keep them in the FR rows, or leave them to the design?
Default: keep them in the rows.
Asked: 12/07/26
Answer: "keep them" (12/07/26)

### 1.3
Question: The boundary, from v2's Out of scope line: payments; driver routing and delivery; search; removing items from the catalog; item prices, images and descriptions; cancellations and returns; pushing orders to fulfillment; turning an address into coordinates; authentication and security; disaster recovery; stock-check adjustments to a DC's count. Keep it as it stands? Whether the catalog itself is in scope goes to this round's dialog.
Default: keep it as it stands.
Asked: 12/07/26
Answer: "keep the list as boundary" (12/07/26)

### 1.4
Question: Is the catalog service in scope? v2 brought it in (v2 1.12) only so an unknown item ID could return not found, and with it came FR15, NFR14, NFR21 and parts of NFR20 and NFR22. The FR table already holds five rows (1.1).
Options: out of scope, an existing catalog owns item IDs and how an unknown ID is answered is the design's, costs telling a mistyped ID from an item no DC stocks unless the design keeps its own list; in scope as its own service replacing FR5 (reading an order by ID), costs fulfillment's read path and adds catalog propagation and outage behavior to the NFRs and edge cases.
Asked: 12/07/26
Answer: out of scope, in a dialog. (12/07/26)

## Round 2 of 3: Scale, failure and correctness

### 2.1
Question: NFR1 holds no overselling. v2 added that an order whose units the system can't confirm is refused rather than risked (v2 NFR1, 2.16), which is the stance that orders choose consistency over availability. Keep that clause in NFR1?
Default: yes.
Asked: 12/07/26
Answer: "yes" (12/07/26)

### 2.2
Question: One row for queries: an availability query answers within 100 ms at p99, measured at the server (v2 NFR2), and reflects every order and restock committed more than 30 seconds before it (v2 NFR9). v2's degraded mode (NFR10: data up to 5 minutes old, then fail) becomes an edge-case candidate for round 3. Right?
Default: yes.
Asked: 12/07/26
Answer: "yes" (12/07/26)

### 2.3
Question: Placing an order completes within 1 second at p99, measured at the server (v2 NFR3). Keep?
Default: keep.
Asked: 12/07/26
Answer: "yes" (12/07/26)

### 2.4
Question: One scale row, from the numbers the problem gives: 10,000 DCs, 100,000 items that any DC may stock, and 10 million orders a day with a peak of about 350 a second, 3 times the average (v2 NFR4, NFR5). Serving density (about 25 DCs a location, at most 100; v2 NFR7) and order size (5 items on average; v2 NFR8) follow from these or are assumptions, so they move to the RFC's Estimates. Query volume goes to this round's dialog. Right?
Default: yes.
Asked: 12/07/26
Answer: "yes" (12/07/26)

### 2.5
Question: The rest of v2's NFRs leave the table: the hot item (NFR17), DC propagation (NFR13) and degraded mode (NFR10) become edge-case candidates for round 3; the catalog rows (NFR14, NFR21) went with the catalog; key and order retention (NFR15, NFR16), the write-side bars (NFR20) and reads by ID (NFR22) are the design's to decide; operability (NFR18) and existing state (NFR19) are collapsed coverage rows. Agreed?
Default: yes, as listed.
Asked: 12/07/26
Answer: "yes" (12/07/26)

### 2.6
Question: Query volume. v2 derived 35,000 availability queries a second at peak from an assumed 100 queries per order (v2 NFR6), and that number, with 100 items a query over 25 to 100 DCs, shaped most of v2's design. What goes into the scale row?
Options: keep 100 queries per order (assumed), about 35,000 a second at peak, costs the read path the RFC must deep-dive; assume 10 per order, about 3,500 a second, costs a guess with no source and a much smaller read problem; leave the ratio to the RFC's Estimates, costs the biggest driver of the read path being picked by the design rather than signed by the user.
Asked: 12/07/26
Answer: keep 100 per order, in a dialog. (12/07/26)

### 2.7
Question: The fifth NFR slot. Durability (an order that returned success is never lost, and its units stay taken), or an uptime bar (v2: orders 99.99%, queries 99.9%; NFR11, NFR12), or none?
Options: durability, costs leaving uptime qualitative, with NFR1 already saying orders give up availability first; uptime, costs a failover budget and its arithmetic, a large part of v2's review, with durability left implicit; leave it empty, costs nothing now and leaves both to the design.
Asked: 12/07/26
Answer: durability, in a dialog. (12/07/26)

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: Edge cases about orders: which go into the doc? (a) A customer retries an order, or a DC a restock, after a timeout: it takes effect once. (b) One item at one DC takes up to 100 orders a second (v2 NFR17): each is placed or fails as short on its own counts, within NFR3's 1 second. (c) An order asks for units a query showed but other orders have since taken: it fails as short, naming those items, rather than trusting the query.
Options: each, costs one of five edge-case rows and the design work that handles it; left out, the design decides.
Asked: 12/07/26
Answer: (b) and (c), in a dialog; (a), retries, left to the design. (12/07/26)

### 3.2
Question: Edge cases about DC and query data: which go into the doc? (d) A DC shrinks its radius or sets it to 0: within 1 minute queries and orders stop counting it for locations it no longer covers, and an order in that minute may still take its units (v2 NFR13). (e) The data behind availability queries stops refreshing: queries keep answering from data up to 5 minutes old, then fail (v2 NFR10).
Options: each, costs one of five edge-case rows and the design work that handles it; left out, the design decides.
Asked: 12/07/26
Answer: none selected in the dialog, read as both left to the design; to be confirmed in the walk-back (3.3). (12/07/26)

### 3.3
Question: Walk-back: is the doc as stated back in the conversation on 12/07/26 right, including the reading of 3.2 (DC radius changes and stale query data both left to the design)?
Asked: 12/07/26
Answer: "I want to choose the opposite actually"; asked which set in 3.5. (12/07/26)
Revised by: 3.5

### 3.4
Question: Is there anything else, such as a constraint, a caller, an incident or an expectation, that the doc doesn't yet say?
Asked: 12/07/26
Answer: "right, looks good to me", read as nothing to add. (12/07/26)

### 3.5
Question: Which edge-case set is "the opposite": a full swap (retries, DC radius changes and stale query data in; the hot item and the stale-query order to the design), keeping both and adding the data cases, or all five?
Options: full swap, 3 rows; keep both and add the data cases, 4 rows; all five, 5 rows.
Asked: 12/07/26
Answer: full swap, in a dialog. (12/07/26)

### 3.6
Question: C1. EC3 lets queries answer from data up to 5 minutes old, which breaks NFR2's 30 seconds and EC2's 1 minute for queries. Is EC3 the stated exception to both, or do queries fail once their data passes NFR2's bound?
Options: EC3 excepts both, costs queries showing data, DC changes included, up to 5 minutes old while it lasts; no exception, queries fail past 30 seconds, costs query availability during any refresh stall, and EC3 is reworded to say so.
Asked: 12/07/26
Answer: no exception, in a dialog. (12/07/26)

### 3.7
Question: Walk-back, with the edge cases swapped (3.5) and C1 decided (3.6): is the doc as stated back on 12/07/26 right?
Asked: 12/07/26
Answer: "right, looks good to me" (12/07/26)

## Decomposition

### D1
Question: One piece: the whole service, slug `delivery-service`, route `design`, handed to `/new-design delivery-service`. Right?
Asked: 12/07/26
Answer: "ok" (12/07/26)

## Sweep

### S1
Question: C2. A location exactly at a radius-0 DC's coordinates is at distance 0, so FR1 counts the DC while FR4 says radius 0 stops it delivering. Which holds?
Options: a) FR1 counts only DCs with a radius above 0, costs nothing; b) radius 0 still serves the DC's own point, costs FR4's meaning.
Asked: 12/07/26
Answer: "all use your recommandation", option a. (12/07/26)

### S2
Question: C3. FR2 fills orders only from DCs that cover the location, while EC2 lets an order in the minute after a shrink take units from a DC that no longer covers it. Which holds?
Options: a) EC2 is the stated exception to FR2, costs that minute of out-of-area orders; b) orders see a shrink at once and only queries get the minute, costs orders checking fresh DC data on every placement.
Asked: 12/07/26
Answer: "all use your recommandation", option a. (12/07/26)

### S3
Question: C4. FR2 allows two outcomes, filled or short, while NFR1 adds a refusal that may have no short item to name. Where does the refusal's outcome live?
Options: a) NFR1 says a refused order takes no units and gets an error distinct from a shortage, costs nothing in FR2; b) FR2 lists the refusal as a third outcome, costs a longer FR2.
Asked: 12/07/26
Answer: "all use your recommandation", option a. (12/07/26)

### S4
Question: C5. NFR5 says a placed order is never lost, while disaster recovery is out of scope. Which holds?
Options: a) NFR5 holds through the loss of any one machine or zone, and losing a whole region is disaster recovery, costs orders in a lost region; b) disaster recovery comes into scope and orders survive a region's loss, costs cross-region synchronous commits against NFR3's 1 second.
Asked: 12/07/26
Answer: "all use your recommandation", option a. (12/07/26)

### S5
Question: G1. EC2 bounds only a shrink, so a radius increase and a newly registered DC have no time bound. Should EC2 cover every change?
Options: a) EC2 covers every registration and radius change (within 1 minute queries and orders use the new radius; after a shrink an order in that minute may still take its units), costs nothing new in the design; b) growth left to the design, costs a bound you didn't sign.
Asked: 12/07/26
Answer: "all use your recommandation", option a. (12/07/26)

### S6
Question: G2. FR5 omits the order's delivery location, which fulfillment needs to deliver it. Add it?
Options: a) add the delivery location to FR5, costs nothing; b) leave FR5 as it is, costs fulfillment getting the address elsewhere.
Asked: 12/07/26
Answer: "all use your recommandation", option a. (12/07/26)

### S7
Question: C6. EC2 lets queries and orders use a DC's old radius for up to 1 minute. That also breaks FR1's and FR4's radius rule and FR3's "at once" for a new DC, while EC3 may bound query data to 30 seconds; EC2 names only FR2 as its exception. Which holds?
Options: a) EC2 is the stated exception to every row it touches, and EC3's 30 seconds covers counts, not DC data, costs a longer EC2 and two bounds to remember; b) one bound, DC changes reach queries and orders within 30 seconds like counts, costs a tighter bound on DC changes than the 1 minute chosen in 3.2.
Asked: 12/07/26
Answer: "C6. b", option b. (12/07/26)

### S8
Question: G3. NFR5 makes only orders durable, so an acknowledged restock could be lost, and EC1's once-only retry could apply it again after a failover. Should NFR5 cover restocks?
Options: a) NFR5 covers orders and restocks, costs nothing new, since both write the same counts; b) leave restocks to the design, costs restocked units that can vanish.
Asked: 12/07/26
Answer: "G3. a", option a. (12/07/26)

### S9
Question: G4. NFR5 makes orders and restocks durable but not a DC's registration or radius change. Should it cover them?
Options: a) NFR5 covers every write that returned success, DC changes included, costs nothing new, since 10,000 DC records sit in the same durable store; b) leave DC changes to the design, costs a registration or radius change that a zone loss can undo after it returned success.
Asked: 12/07/26
Answer: option a, "Cover DC changes", in the dialog. (12/07/26)
