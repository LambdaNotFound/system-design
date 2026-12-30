# Requirement doc: Whatnot

Status: draft
Slug: whatnot
Route: undecided
Scoping record: design-doc/whatnot/scoping.md

## Problem Statement

A seller on live video puts up one item at a time, and viewers bid for seconds: most auctions are small, but one show can have 500,000 people watching and 5,000 bids in one second on one item (assumed). The obvious version locks the auction's row for every bid and closes it from a timer: at 5 ms a commit it clears 200 bids a second, and a bid that lands as the timer fires can leave two people thinking they won (assumed). Keeping the auction in one machine's memory is fast until the machine dies and forgets a bid it had confirmed. Out of scope: chat; auctions that never extend; bids before an item is up; reserve prices; several copies in one auction; co-hosts; giveaways, fixed prices and offers; discovery, follows and notifications; shipping, tax, payouts, refunds and disputes; fraud detection and repeat offenders; delivering and recording video; losing the region.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A seller can put up one item at a time in their live show, with a first price, a step and a length that don't change, cancel it until it closes, and start the next one without waiting for payment. |
| FR2 | A signed-in viewer with a saved card can bid any amount at least one step above the price, or set a maximum that bids for them one step above their rival and can only be raised, and is told once and for all for each bid whether it leads, is outbid, came too late, or is refused and why. |
| FR3 | With under 10 seconds left, every rise in price sets the clock back to 10; when it runs out the auction names at most one winner, and its history, kept for a year, is enough to work out the winner and price again (assumed). |
| FR4 | Everyone watching sees the latest price, leader, time left and result, however late they join or come back, and nobody else learns an unbeaten maximum while the auction runs. |
| FR5 | The winner is charged once in the background; after a decline they have 10 minutes to pay and can't bid anywhere until they do, then the sale is void, and the seller sees pending, paid or void (assumed). |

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
