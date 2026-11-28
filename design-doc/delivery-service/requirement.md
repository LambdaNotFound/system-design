# Requirement doc: Delivery Service

Status: signed-off 11/28/26
Slug: delivery-service
Route: design
Scoping record: design-doc/delivery-service/scoping.md

## Problem Statement

A local delivery service promises customers items within 1 hour, from inventory held across its Distribution Centers (DCs), so a customer needs to see which items can reach their location within the hour and to order several of them at once without being sold a unit someone else already bought. Out of scope: payments and purchases; driver routing and deliveries; search and catalog APIs; cancellations and returns; pushing orders to fulfillment; turning an address into coordinates; privacy, security and authentication; disaster recovery.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A customer can query availability with a location, given as latitude and longitude, and a list of up to 100 item IDs. |
| FR2 | For each queried item, the answer gives its available quantity: the sum of its units across every DC that serves the location. |
| FR3 | A DC serves a location when the DC is open and the location falls inside its 1-hour service area, both of them inputs to the system (the area a radius or a polygon) whose changes take effect within NFR11's 1 minute. |
| FR4 | A customer can place one order for up to 50 distinct items, each with a quantity of up to 10, for delivery to a location given as latitude and longitude. |
| FR5 | An order succeeds only if every item in it can be filled in full from DCs that serve its location, including a DC that closed less than NFR11's 1 minute ago; otherwise it fails, takes no units, and names the items that were short. |
| FR6 | An order may take its units from several DCs that serve its location; the system picks the DC for each unit and records it in the order. |
| FR7 | A DC adds units of an item through a restock call, and removes units or sets the count of sellable units after a stock check through an adjustment call; these calls and successful orders are the only things that change a DC's count. |
| FR8 | An order carries a key the client picks, and a repeat of a successful order's key with the same items within its retention (NFR14) returns that order and never creates a second one. |
| FR9 | An item that no serving DC has ever stocked has quantity 0, as does every item at a location no DC serves, and neither case is an error. |
| FR10 | A restock or an adjustment carries a key the DC picks, and a repeat with the same key within its retention (NFR14) is never applied twice. |
| FR11 | Anyone holding an order's ID can read the order (its items, their units, and the DC each unit comes from) as soon as placing it has returned success. |
| FR12 | No adjustment or order ever takes a DC's count of an item below 0. |
| FR13 | A repeat of a failed order's key with the same items tries the order again, and any order key reused with different items is rejected with an error. |
| FR14 | An adjustment that sets a count carries the time of its stock check, and the system subtracts the units that orders took after that time before setting it. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Availability latency.** An availability query returns within 100 ms at p99, measured at the server from request received to response sent. |
| NFR2 | **Order consistency.** No unit in a DC's count is ever sold to two orders, and an order whose units the system can't confirm is refused rather than risked. |
| NFR3 | **Scale.** The system supports 10,000 DCs and a catalog of 100,000 distinct items, any of which any DC may stock. |
| NFR4 | **Order volume.** The system handles 10 million orders a day, with a peak of about 350 orders a second, 3 times the average (assumed). |
| NFR5 | **Query volume.** The system handles about 35,000 availability queries a second at peak, from 100 queries per order (assumed). |
| NFR6 | **Freshness.** Outside the degraded mode of NFR7, an availability answer reflects every restock, adjustment and order committed more than 5 seconds before the query. |
| NFR7 | **Degraded freshness.** When the data behind availability queries can't be refreshed, queries keep answering from data up to 60 seconds old, and fail past that. |
| NFR8 | **Order latency.** Placing an order completes within 1 second at p99, measured at the server. |
| NFR9 | **Order uptime.** Ordering is available 99.99% of the time, and an order refused under NFR2 counts against it, while an order that fails as short under FR5 does not, and where this bar and NFR2 conflict, NFR2 wins. |
| NFR10 | **Query uptime.** Availability queries are answered 99.99% of the time, and a query that fails under NFR7 counts against it. |
| NFR11 | **Input propagation.** A change to a DC's open or closed status or to its service area takes effect in queries and orders within 1 minute, so an order placed in that minute may take units from a DC that has just closed. |
| NFR12 | **Operability.** The system reports p99 latency and error rate per call, the lag of the data behind availability queries, and the count of orders refused for shortage, and alerts if any DC's count for an item goes below zero, which FR12 forbids. |
| NFR13 | **Existing state.** Nothing is live today: the first counts arrive through restock calls, and nothing is migrated. |
| NFR14 | **Key retention.** An order, restock or adjustment key is remembered for at least 24 hours after its first use. |
| NFR15 | **Hot items.** One item at one DC sustains up to 100 orders a second. |

## Amendment 11/28/26 (after approval)

Answers to the design's open questions on key matching, set adjustments, order retention and sizing, given by the user on 11/28/26. FR8, FR13 and FR14 are restated below and replace their signed text; NFR16 to NFR18 are new.

| ID | Requirement |
| --- | --- |
| FR8 | An order carries a key the client picks, and a repeat of a successful order's key with the same items within its retention (NFR14) returns that order and never creates a second one, whatever location the repeat carries. |
| FR13 | A repeat of a failed order's key with the same items tries the order again, and any order key reused with different items is rejected with an error; "the same items" means the same item IDs with the same quantities, and the location is not compared. |
| FR14 | An adjustment that sets a count carries the time of its stock check, and before setting it the system subtracts the units that orders took after that time and adds the units that restocks added after that time. |

| ID | Requirement |
| --- | --- |
| NFR16 | **Order retention.** An order stays readable by its ID (FR11) for at least 30 days after it is placed. |
| NFR17 | **Serving density.** A location is served by about 10 DCs at most (assumed). |
| NFR18 | **Order size.** An order holds 5 distinct items on average (assumed); FR4's 50 remains the limit. |
