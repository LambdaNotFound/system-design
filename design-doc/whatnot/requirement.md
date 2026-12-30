# Requirement doc: Whatnot

Status: draft
Slug: whatnot
Route: undecided
Scoping record: design-doc/whatnot/scoping.md

## Problem Statement

A seller on live video puts up one item at a time, and viewers bid for seconds: most auctions are small, but one show can have 500,000 people watching and 5,000 bids in one second on one item (assumed). The obvious version locks the auction's row for every bid and closes it from a timer: at 5 ms a commit it clears 200 bids a second, and a bid that lands as the timer fires can leave two people thinking they won (assumed). Keeping the auction in one machine's memory is fast until the machine dies and forgets a bid it had confirmed. Out of scope: draft, to settle in round 1.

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
| LLD1 | Live video is bought from an outside provider, and its picture may trail the auction by seconds. |
| LLD2 | Cards go through an outside payment provider that accepts a repeated charge request once, and sign-in is an existing service. |
| LLD3 | One country, one currency, and one region with several zones. |
