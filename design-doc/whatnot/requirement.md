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
| FR2 | A signed-in viewer with a saved card who isn't the seller can bid any amount at least one step above the price, or set a maximum that bids for them one step above their rival, can only be raised, and wins a tie if it came first; each bid gets one answer (leading, outbid, too late, or refused and why), which a resend repeats. |
| FR3 | With under 10 seconds left, every rise in price sets the clock back to 10; when it runs out the auction names at most one winner, and its history, kept for a year, is enough to work out the winner and price again (assumed). |
| FR4 | Everyone watching sees the latest price, leader, time left and result, however late they join or come back, and nobody else learns an unbeaten maximum while the auction runs. |
| FR5 | The winner is charged once in the background; after a decline they have 10 minutes to pay, then the sale is void; until it is paid or void they can't place new bids anywhere, though bids already standing stay, and the seller sees pending, paid or void (assumed). |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale and isolation.** All rows hold with 5,000 shows and 3 million viewers at once, one show of 500,000 viewers, and 5,000 bids a second for 10 seconds on one item, and that show, busy or failing, slows no other (assumed). |
| NFR2 | **Speed.** 99% of bids are answered within 200 ms at the server, and 99% of connected viewers see a new price within 500 ms and a countdown within 500 ms of the server's (assumed). |
| NFR3 | **One winner.** By the order in which the auction received the bids, it never announces two winners or a lead that isn't recorded, even from a machine that is cut off, slow or replaced. |
| NFR4 | **Surviving a failure.** Losing any machine loses no bid, cancel, close or charge that was answered, and its auctions go on within 10 seconds, or 30 for a zone, with at least 10 seconds left on the clock (assumed). |
| NFR5 | **Coming back.** 99% of viewers who lose their connection, 50,000 at once included, see the current price within 5 seconds of reconnecting, and can bid from then on (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | The seller's video drops, or the auction can't take bids: the clock stops, new bids are refused as paused, and it goes on with at least 10 seconds left, or is cancelled after 60 (assumed). |
| EC2 | A bid is received just before the clock runs out: it is answered before the close, and one received after is told it came too late, whatever its phone showed. |
| EC3 | More bids arrive than NFR1 allows: the extra ones are refused at once as busy, and don't hold the auction open. |
| EC4 | The payment provider is down: auctions go on and charges wait for up to 24 hours, after which the sale is void, and a charge that turns out to have succeeded is reversed (assumed). |
| EC5 | A rival's bid pushes the price up against the leader's maximum: the leader stays, the price rises, and the clock goes back to 10 as in FR3. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | Live video is bought from an outside provider, and its picture may trail the auction by seconds. |
| LLD2 | Cards go through an outside payment provider that accepts a repeated charge request once, and sign-in is an existing service. |
| LLD3 | One country, one currency, and one region with several zones. |
