# Requirement doc: Uber

Status: draft
Slug: uber
Route: design
Scoping record: design-doc/uber/scoping.md

## Problem Statement

Riders ask for a car now, about 1,000 times a second at the world's peak, while 2 million drivers are online and moving (assumed). The obvious version finds the nearest free driver and marks them busy when they accept, but a person takes up to 15 seconds to answer, so two riders can be sent the same driver, and a crash in between leaves nobody knowing who was asked. Out of scope: surge pricing; payments, payouts and tips; shared, scheduled and multi-stop rides; food; airport queues; car classes beyond one; route-finding; changing the drop-off during a ride; ratings, chat, calls, safety, vetting, fraud and fake GPS; operators' and support's tools; ride and position history; losing a whole region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A rider can request a ride with a pickup, a drop-off and an accepted fare, one unfinished ride at a time, and see how long it has been looking; after 5 minutes it stops, once any open offer ends. |
| FR2 | Riders waiting together get free drivers within a 10-minute drive, longest-waiting first when drivers are short, paired so that the total drive, as known then, is within 5% of the least possible (assumed). |
| FR3 | An online driver with no ride gets one offer at a time, showing pickup, drop-off, fare and drive time, and has 15 seconds from its arrival to accept, which is final; a ride never returns to a driver who declined, missed or left it, and three misses in a row take a driver offline (assumed). |
| FR4 | The driver moves a ride through arrived, on the ride and finished; before pickup the rider can cancel, the driver can leave, which restarts the 5 minutes of looking, or the driver can end it as a no-show after 5 minutes within 200 m of the pickup (assumed). |
| FR5 | From acceptance to drop-off the rider sees the car and an arrival time; apart from what an offer shows, only the rider and the current driver can read a ride. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale and isolation.** All rows hold at 1,000 requests a second with 2 million drivers online, the biggest city having 70,000 drivers and 35 requests a second, and neither a crowd nor a failure in one city slows another (assumed). |
| NFR2 | **Offer speed.** Whenever FR2 has a free driver for a waiting ride, 99% of offers go out within 5 seconds (assumed). |
| NFR3 | **One promise.** By the server's record, counting an offer from before it is sent, no driver ever has two live offers or rides at once, and no ride has two drivers, whatever fails. |
| NFR4 | **Freshness.** A driver silent for 10 seconds gets no new offer until they report; while both phones are connected, 99% of positions shown are at most 10 seconds old, and of ride states 5 (assumed). |
| NFR5 | **Surviving a failure.** Losing any machine or zone loses no confirmed request, accept, ride move or cancel, and matching works again within 1 minute, as an exception to NFR2 and NFR4, open offers starting over with their ride's original request time. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | An accept arrives late, twice, or as the rider cancels, or a request is repeated: the server picks one order, and every phone and retry hears the same answer. |
| EC2 | A driver goes silent for 3 minutes before pickup: the ride looks for another driver, and the silent one is told it is gone; with a passenger aboard, the ride goes on (assumed). |
| EC3 | The travel-time service is slow or down: after 1 second matching goes on by distance, as an exception to FR2, and the rider sees the car without an arrival time (assumed). |
| EC4 | The closest free driver is across a city's line: that driver isn't offered the ride, as an exception to FR2. |
| EC5 | 3,000 riders ask in one place with 200 drivers in reach: the longest-waiting get them, the rest are told at 5 minutes, and NFR2 holds (assumed). |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | Existing services answer travel-time queries, sign users in, and return a fare that is fixed when the rider requests. |
