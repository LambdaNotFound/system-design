# Requirement doc: Uber

Status: draft
Slug: uber
Route: undecided
Scoping record: design-doc/uber/scoping.md

## Problem Statement

Riders ask for a car now, about 1,000 times a second at the world's peak, while 2 million drivers are online and moving (assumed). The obvious version finds the nearest free driver and marks them busy when they accept, but a person takes up to 15 seconds to answer, so two riders can be sent the same driver, and a crash in between leaves nobody knowing who was asked. Out of scope: surge pricing; payments, payouts and tips; shared, scheduled and multi-stop rides; food; airport queues; car classes beyond one; route-finding; changing the drop-off during a ride; ratings, chat, calls, safety, vetting, fraud and fake GPS; operators' and support's tools; ride and position history; losing a whole region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A rider can request a ride with a pickup, a drop-off and an accepted fare, one unfinished ride at a time, and see that it is looking, for how long, and when it stops, 5 minutes after it began. |
| FR2 | Riders waiting together get free drivers within a 10-minute drive, longest-waiting first when drivers are short, paired so that the total drive to pickup, by the positions and drive times known then, is within 5% of the least possible (assumed). |
| FR3 | A driver who is online with no ride gets one offer at a time, with its pickup, drop-off, fare and drive time, and 15 seconds to accept; a decline or a timeout sends the ride to a different driver, three timeouts in a row take the driver offline, and going offline is refused during a ride (assumed). |
| FR4 | The driver moves a ride through arrived, on the ride and finished; before pickup the rider can cancel it, the driver can leave it, which sends it looking again for a fresh 5 minutes, and after 5 minutes at the pickup the driver can end it as a no-show (assumed). |
| FR5 | From acceptance to drop-off, the rider sees the car's position and an arrival time, and only the rider and the current driver can read the ride. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale and isolation.** All rows hold at 1,000 requests a second with 2 million drivers online, the biggest city having 70,000 drivers and 35 requests a second, and a crowd or a failure in one city changes nothing in another (assumed). |
| NFR2 | **Offer speed.** While a free driver is in reach, 99% of offers, first or next, go out within 5 seconds of the request or the last miss (assumed). |
| NFR3 | **One promise.** By the server's record, no driver ever has two live offers or rides at once, and no ride has two drivers, whatever fails. |
| NFR4 | **Freshness.** A driver silent for 10 seconds gets no new offer until they report, and 99% of the positions and ride states shown to a connected phone are at most 10 and 5 seconds old (assumed). |
| NFR5 | **Surviving a failure.** Losing any machine or zone loses no confirmed request, accept, ride move or cancel, and matching works again within 1 minute, open offers starting over with their ride's original request time. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | An accept arrives after its offer ended, or as the rider cancels: the server picks one order, and both phones hear the same answer. |
| EC2 | A driver goes silent for 3 minutes before pickup: the ride looks for another driver, and the silent one is told it is gone (assumed). |
| EC3 | The travel-time service is slow or down: after 1 second matching goes on by distance, as an exception to FR2, and the rider sees the car without an arrival time (assumed). |
| EC4 | The closest free driver is across a city's line: that driver isn't offered the ride, as an exception to FR2. |
| EC5 | A phone repeats a request or an accept after a timeout: there is one ride, and the same answer comes back. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | Existing services answer travel-time queries, sign users in, and return a fare that is fixed when the rider requests. |
