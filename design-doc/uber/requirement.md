# Requirement doc: Uber

Status: draft
Slug: uber
Route: undecided
Scoping record: design-doc/uber/scoping.md

## Problem Statement

Riders ask for a car now, about 1,000 times a second at the world's peak, while 2 million drivers move and report where they are every 4 seconds (assumed). The obvious version finds the nearest free driver and marks them busy when they accept, but a person takes up to 15 seconds to answer, so two riders can be sent the same driver, and a crash in between leaves nobody knowing who was asked. Out of scope: surge pricing; payments, payouts and tips; shared, scheduled and multi-stop rides; food; airport queues; car classes beyond one; route-finding; changing the drop-off during a ride; ratings, chat, calls, safety, vetting, fraud and fake GPS; operators' and support's tools; ride and position history; losing a whole region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A rider can request a ride with a pickup, a drop-off and an accepted fare, one unfinished ride at a time, and see that it is looking, for how long, and when it stops, 5 minutes after it began. |
| FR2 | Riders waiting together get free drivers within a 10-minute drive, longest-waiting first when drivers are short, paired so that the total drive to pickup is within 5% of the least possible (assumed). |
| FR3 | A driver who is online with no ride gets one offer at a time, with its pickup, drop-off, fare and drive time, and 15 seconds to accept; a decline or a timeout sends the ride to a different driver. |
| FR4 | The driver moves a ride through arrived, on the ride and finished; before pickup the rider can cancel it, and the driver can leave it, which sends it looking again for a fresh 5 minutes. |
| FR5 | From acceptance to drop-off, the rider sees the car's position and an arrival time, and only the rider and the current driver can read the ride. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |

## Edge Cases

| ID | Edge case |
| --- | --- |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | Existing services answer travel-time queries, sign users in, and return a fare that is fixed when the rider requests. |
