# Requirement doc: Delivery Service

Status: draft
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
| FR3 | A DC serves a location when the DC is open and the location falls inside its 1-hour service area, where both the open or closed status and the area (a radius or a polygon) are inputs given to the system. |
| FR4 | A customer can place one order for up to 50 distinct items, each with a quantity of up to 10, for delivery to a location given as latitude and longitude. |
| FR5 | An order succeeds only if every item in it can be filled in full from DCs that serve its location, as NFR11 bounds that set; otherwise it fails, takes no units, and names the items that were short. |
| FR6 | An order may take its units from several DCs that serve its location; the system picks the DC for each unit and records it in the order. |
| FR7 | A DC adds units of an item through a restock call, and removes units or sets the count after a stock check through an adjustment call; these calls and successful orders are the only things that change a DC's count. |
| FR8 | An order carries a key the client picks, and a repeat with the same key within its retention (NFR14) returns the first attempt's result and never creates a second order. |
| FR9 | A queried item that no serving DC has ever stocked, and every item at a location no DC serves, has quantity 0, with no error. |
| FR10 | A restock or an adjustment carries a key the DC picks, and a repeat with the same key within its retention (NFR14) is never applied twice. |
| FR11 | Anyone holding an order's ID can read the order: its items, their units, and the DC each unit comes from. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Availability latency.** An availability query returns within 100 ms at p99, measured at the server from request received to response sent. |
| NFR2 | **Order consistency.** No physical unit of an item is ever sold to two orders. |
| NFR3 | **Scale.** The system supports 10,000 DCs and a catalog of 100,000 distinct items, any of which any DC may stock. |
| NFR4 | **Order volume.** The system handles 10 million orders a day, with a peak of about 350 orders a second, 3 times the average (assumed). |
| NFR5 | **Query volume.** The system handles about 35,000 availability queries a second at peak, from 100 queries per order (assumed). |
| NFR6 | **Freshness.** An availability answer reflects every restock, adjustment and order committed more than 5 seconds before the query. |
| NFR7 | **Degraded freshness.** When the data behind availability queries can't be refreshed, queries keep answering from data up to 60 seconds old, and fail past that. |
| NFR8 | **Order latency.** Placing an order completes within 1 second at p99, measured at the server. |
| NFR9 | **Order uptime.** Ordering is available 99.99% of the time, and when it can't confirm a unit it refuses the order rather than risk selling it twice. |
| NFR10 | **Query uptime.** Availability queries are answered 99.99% of the time. |
| NFR11 | **Input propagation.** A change to a DC's open or closed status or to its service area takes effect in queries and orders within 1 minute, so an order placed in that minute may take units from a DC that has just closed. |
| NFR12 | **Operability.** The system reports p99 latency and error rate per call, the lag of the data behind availability queries, and the count of orders refused for shortage, and alerts when any DC's count for an item goes below zero. |
| NFR13 | **Existing state.** Nothing is live today: the first counts arrive through restock calls, and nothing is migrated. |
| NFR14 | **Key retention.** An order, restock or adjustment key is remembered for at least 24 hours after its first use. |
| NFR15 | **Hot items.** One item at one DC sustains up to 100 orders a second. |
