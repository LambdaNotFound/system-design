# Requirement doc: Delivery Service

Status: signed-off 11/29/26
Slug: delivery-service
Route: design
Scoping record: design-doc/delivery-service/scoping.md

## Problem Statement

A local delivery service holds its inventory across Distribution Centers (DCs), each of which delivers only to locations within its own radius of at most 50 miles, so a customer needs to see which items can be delivered to their location and to order several at once without the service overselling a DC's stock. Out of scope: payments; driver routing and delivery; search; removing items from the catalog; item prices, images and descriptions; cancellations and returns; pushing orders to fulfillment; turning an address into coordinates; authentication and security; disaster recovery; stock-check adjustments to a DC's count.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A customer can query availability with a location, given as latitude and longitude, and a list of up to 100 item IDs. |
| FR2 | For each queried item the catalog holds, the answer gives its available quantity: the sum of its units across every DC that covers the location, 0 when none of them stocks it. |
| FR3 | A DC covers a location when its radius, from 0 to 50 miles, is above 0 and the straight-line distance from the DC's coordinates to the location is at most that radius, boundary included. |
| FR4 | A DC is registered under an ID with its coordinates and radius through a call; the same call can change its radius later but never its coordinates, and a DC is never removed. |
| FR5 | A DC adds units of an item through a restock call, and restocks and successful orders are the only things that change a DC's count. |
| FR6 | A customer can place one order for up to 50 distinct items, each with a quantity of up to 10, for delivery to a location given as latitude and longitude. |
| FR7 | An order succeeds only if every item in it can be filled in full from DCs that cover its location, as the system knows them within NFR13's 1 minute; otherwise it fails, takes no units, and names the items that were short. |
| FR8 | An order may take its units from several of the DCs that FR7 counts as covering its location; the system picks the DC for each unit and records it in the order. |
| FR9 | Units an order takes from a DC leave that DC's count at once for other orders, and leave availability answers within NFR9's bound. |
| FR10 | A DC holds interchangeable units of each item as a count, with no per-unit identity. |
| FR11 | Anyone holding an order's ID can read the order (its items, their units, and the DC each unit comes from) as soon as placing it has returned success. |
| FR12 | A query succeeds for the items the catalog holds and marks each item ID it does not hold as not found. |
| FR13 | A valid query (FR18, FR25) for a location that no DC covers fails with an error saying the area is not served, even when it also names unknown items. |
| FR14 | An order that names an item the catalog does not hold is rejected with an error naming those items, distinct from FR7's shortage, and takes no units. |
| FR15 | This system includes a catalog service that registers an item with a name under an ID the caller picks, renames an existing item, returns an item by its ID, and never removes an item; registering an ID that exists, or renaming one that doesn't, is rejected with an error. |
| FR16 | A restock that names an item the catalog does not hold is rejected as not found and adds no units. |
| FR17 | An order to a location that no DC covers fails with the same area-not-served error as FR13 and takes no units, though FR19 ranks unknown items first for an order. |
| FR18 | A query or an order is rejected as a bad request, taking no units, when its location is not a valid latitude and longitude, a query names more than 100 item IDs, or an order breaks FR6's limits, names no items, names one item twice, or asks for fewer than 1 unit of an item. |
| FR19 | An order gets only the first outcome that applies, in this order: bad request (FR18), its key's earlier success or mismatch (FR22, FR23), unknown items (FR14), area not served (FR17), shortage (FR7), refusal under NFR1 (FR26). |
| FR20 | A restock for a DC that was never registered is rejected as not found and adds no units, while one for a DC whose registration has returned is accepted at once. |
| FR21 | Reading an order by an ID that does not exist returns not found. |
| FR22 | An order carries a key the client picks, and a repeat of a successful order's key with the same items within NFR15's retention returns that order and never creates a second one, whatever valid location the repeat carries, covered or not, and two attempts with one key never both succeed. |
| FR23 | A failed or rejected order leaves its key free, so a repeat makes a fresh attempt at the location it carries; only a successful order's key reused with different items is rejected with an error, and "the same items" means the same item IDs with the same quantities, in any order. |
| FR24 | A restock carries a key the DC picks: a repeat with the same key within NFR15's retention is never applied twice, and one with a different DC, item or quantity is rejected and applies nothing. |
| FR25 | A DC registration whose coordinates are not a valid latitude and longitude or differ from the DC's own, or whose radius is outside 0 to 50 miles, a restock of fewer than 1 unit, and a query with no item IDs or one ID twice are rejected as bad requests and change nothing. |
| FR26 | An order refused under NFR1 gets a retryable error, and a repeat with the same key and items returns the order if it did commit or tries it again if it didn't, never creating a second one. |
| FR27 | A rejected restock leaves its key free, so only an applied restock makes a repeat of its key a no-op. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **No overselling.** Orders together never take more units of an item from a DC than that DC holds, however many run at once, and an order whose units the system can't confirm is refused rather than risked. |
| NFR2 | **Query latency.** An availability query returns within 100 ms at p99, measured at the server from request received to response sent, its catalog check included. |
| NFR3 | **Order latency.** Placing an order completes within 1 second at p99, measured at the server, its catalog check included. |
| NFR4 | **Scale.** The system supports 10,000 DCs and a catalog of 100,000 distinct items, any of which any DC may stock (assumed). |
| NFR5 | **Order volume.** The system handles 10 million orders a day, with a peak of about 350 orders a second, 3 times the average (assumed). |
| NFR6 | **Query volume.** The system handles about 35,000 availability queries a second at peak, from 100 queries per order (assumed). |
| NFR7 | **Serving density.** About 25 DCs cover a location on average and at most 100 cover any one location (assumed), a sizing bound that registration never enforces, so a location past 100 still gets correct answers, if not within NFR2. |
| NFR8 | **Order size.** An order holds 5 distinct items on average (assumed), and FR6's 50 is the limit. |
| NFR9 | **Freshness.** Outside NFR10's degraded mode, an availability answer reflects every restock and order committed more than 30 seconds before the query. |
| NFR10 | **Degraded freshness.** When the data behind availability queries can't be refreshed, queries keep answering from data up to 5 minutes old, and fail past that. |
| NFR11 | **Order uptime.** Ordering is available 99.99% of the time; an order refused under NFR1 counts against it, an order that fails as short under FR7 does not, and where this bar and NFR1 conflict, NFR1 wins. |
| NFR12 | **Query uptime.** Availability queries are answered 99.9% of the time, and a query that fails under NFR10 counts against it. |
| NFR13 | **DC propagation.** A DC's registration or radius change, growing or shrinking, takes effect in orders within 1 minute and in queries within 1 minute, or within 5 minutes in NFR10's degraded mode, so an order placed in that minute may take units from a DC that has just set its radius to 0. |
| NFR14 | **Catalog propagation.** Restocks, queries and orders accept a newly registered item within 1 minute of its registration, and may treat it as not found until then. |
| NFR15 | **Key retention.** An order or restock key is remembered for at least 24 hours after its first use. |
| NFR16 | **Order retention.** An order stays readable by its ID (FR11) for at least 30 days after it is placed. |
| NFR17 | **Hot items.** One item at one DC sustains up to 100 orders a second, each placed or failed as short on its merits, and none refused under NFR1 because of the load. |
| NFR18 | **Operability.** The system reports p99 latency and error rate per call, the lag of the data behind availability queries, and the count of orders that failed as short, and alerts if any DC's count for an item goes below 0, a defect that NFR1 forbids. |
| NFR19 | **Existing state.** Nothing is live today: a DC's first counts arrive through restock calls, and nothing is migrated. |
| NFR20 | **Write-side calls.** Restock, DC registration and catalog register and rename calls each complete within 1 second at p99, measured at the server, and are available 99.9% of the time. |
| NFR21 | **Catalog outage.** While the catalog service is down, queries, orders and restocks keep accepting every item they had accepted before the outage (NFR14), and only new registrations and renames stop. |
| NFR22 | **Reads by ID.** Reading an order by its ID returns within 100 ms at p99 and is available 99.99% of the time, and reading a catalog item by its ID returns within 100 ms at p99 and is available 99.9% of the time. |

## Amendment 11/29/26

**Scope.** Out of scope also: load tests at NFR5's and NFR6's volumes, including 35,000 availability queries a second, query latency at NFR7's 100 covering DCs, and 17,500 count updates a second; and node clocks more than 1 second from the database's. NFR2 to NFR8 still bind the design, with its performance at those volumes untested. The benchmark of NFR17's 100 orders a second on one item at one DC stays in scope, and includes orders that hold two hot items. NFR9, NFR10 and NFR13 hold while node clocks are within 1 second of the database's.

**FR3.** The straight-line distance is the great-circle distance from the haversine formula on a sphere of radius 3,958.8 miles.

**FR4, FR25.** Each registration call, the first included, carries a revision number that the DC increases with each change. A call whose revision is lower than the DC's current one is rejected with an error and changes nothing. A call whose revision equals the current one succeeds and changes nothing when its radius is the same, and is rejected with an error and changes nothing when its radius differs. FR25's checks still apply to every call.

**FR19, FR22.** Two cases may get FR26's retryable error ahead of FR19's order. First, a repeat of a successful order's key with the same items, while the system can't confirm that the stored order would survive a failover; FR22's return of that order waits until it can. Second, an order that reaches the area or shortage check while the system's DC data is too old to meet NFR13.

**NFR14.** In NFR10's degraded mode, an availability query may mark a newly registered item as not found until updates resume; once the data is more than 5 minutes old, queries fail as NFR10 says. Orders and restocks get no such exception.

## Amendment 11/29/26, second

**Scope, NFR1.** Disaster recovery includes losing for good the only up-to-date disk while the other zone's is out of sync; NFR1 does not cover that loss.
