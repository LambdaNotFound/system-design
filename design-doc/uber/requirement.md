# Requirement doc: Uber

Status: draft
Slug: uber
Route: undecided
Scoping record: design-doc/uber/scoping.md

## Problem Statement

Riders ask for a car now, about 1,000 times a second at the world's peak, while 2 million drivers move and report where they are every 4 seconds (assumed). The obvious version finds the nearest free driver and marks them busy when they accept, but a person takes up to 15 seconds to answer, so two riders can be sent the same driver, and a crash in between leaves nobody knowing who was asked. Out of scope: draft, to settle in round 1.

## Functional Requirements

| ID | Requirement |
| --- | --- |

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
