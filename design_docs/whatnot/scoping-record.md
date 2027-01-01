# Scoping record: Whatnot

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered
Covered: 12/30/26
Decomposed: 12/30/26
Reader test: 12/30/26
Swept: 12/30/26
Humanized: 12/30/26
Final check: 12/30/26, capped after two runs

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: running a show, bidding, maximums, closing, paying, the boundary | done |
| 2 | Scale, failure and correctness: the big show, answer times, what a crash may cost, what everyone sees | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: sellers, bidders, viewers, support (F2) | FR1 to FR5 |
| Done means | settled: a check for each function (1.10) | FR1 to FR5 |
| Scale | settled: 5,000 shows, one of 500,000, 5,000 bids a second on one item (2.1, 3.8) | NFR1 |
| Failure behavior | settled: a machine, a zone, a gateway, the video, the payment provider (2.3 to 2.6, 2.9, 2.12) | NFR4, NFR5, EC1, EC4 |
| Correctness bar | settled: at most one winner, nothing answered is lost (2.4, 2.10) | NFR3, NFR4 |
| Existing state | collapsed: greenfield | |
| Blast radius | collapsed: greenfield; the callers are the seller's app, the viewer's app and support | |
| Operations | collapsed: left to the RFC: answer time by show size, auctions without an owner, extensions, declined cards | |
| Imposed constraints | settled: bought video, an outside payment provider, one region (F4) | LLD1 to LLD3 |
| The boundary | settled (1.1) | `Out of scope:` line |
| The null option | settled: a database row, checked before it is locked (3.6) | Problem Statement |

Left to the design, by the answer that says so:

- the 1,000 bids a second of the other shows may all change an auction, so writes are sized for 1,500 changes a second (C10)
- one auction's history can reach 150,000 changes, about 30 MB, and a new machine must still take over in 10 seconds (C12)
- it is compared with the improved row version, not the naive one, and says at which rate of changing bids one owner per auction stops being worth it: about 200 a second (2.12, 3.9)
- the share of bids that change the auction is measured first (3.10)
- phones show "closing" at zero until the result arrives (2.7)
- cancelled is for auctions, void for unpaid sales; what the history holds (1.9, 2.12)

## Evidence

This environment's network blocks most hosts. The persona fetched [7] and saw the other pages as search excerpts; the lead opened none, so every claim that rests on them is assumed. In this repo, `design_docs/ticketmaster/requirements.md` covers timed holds, a crowd arriving at one moment, and payment.

- [1] Whatnot engineering index, https://www.whatnot.com/engineering. Excerpt only.
- [2] "Whatnot engineering in 2026", https://www.whatnot.com/engineering/whatnot-engineering-in-2026. Excerpt only. **2b.** "Keeping Up with the Fans: Scaling for Big Events at Whatnot, with Elixir and Phoenix", https://medium.com/whatnot-engineering/keeping-up-with-the-fans-scaling-for-big-events-at-whatnot-with-elixir-and-phoenix-1916eba58a76. Excerpt only.
- [3] Whatnot help centre, https://help.whatnot.com/hc/en-us/articles/9779931101837 (starting an auction) and https://help.whatnot.com/hc/en-us/articles/14932924544141. Excerpts only; the search summary didn't always say which page a rule came from.
- [4] "Peeking Behind the Curtain of Secret Max Bid", https://medium.com/whatnot-engineering/peeking-behind-the-curtain-of-secret-max-bid-34abed6cbe70. Excerpt only.
- [5] UCC § 2-328, https://www.law.cornell.edu/ucc/2/2-328. Excerpt only.
- [6] Amazon IVS user guides, https://docs.aws.amazon.com/ivs/latest/RealTimeUserGuide/what-is.html and https://docs.aws.amazon.com/ivs/latest/LowLatencyUserGuide/what-is.html. Excerpts only, vendor claims.
- [7] Phoenix Channels guide, https://raw.githubusercontent.com/phoenixframework/phoenix/main/guides/real_time/channels.md. Fetched, read through the fetch tool's extract.
- [8] `design_docs/yelp/requirements.md` and `design_docs/ticketmaster/requirements.md`. Read in full.

| Claim | Source | Label |
| --- | --- | --- |
| 583,000 people watched one show at its peak, and thousands of shows run at any moment | [1] | assumed |
| 5,000 shows at once with 600 viewers on average, so 3 million people connected; one item a minute each, so 83 closes a second | the persona's guesses; arithmetic | assumed |
| One weekend averaged 33 orders a second over four days | [2] | assumed |
| 1% of 500,000 viewers bid in the same second: 5,000 bids a second on one item | the persona's guess | assumed |
| At 5 ms a commit, one row takes 200 bids a second, so 5,000 take 25 seconds | arithmetic on a guessed 5 ms | assumed |
| 100 price changes a second to 500,000 people is 50 million messages a second; 5 a second is 2.5 million, 4 Gbit/s at 200 bytes | arithmetic on a guessed size | inferred |
| Under 10 seconds left, a new leading bid sets the clock back to 10 | [3] | assumed |
| A private maximum bids one step above the rival, and the earlier one wins a tie | [3], [4] | assumed |
| Low-latency video runs under 5 seconds behind, real-time video under 300 ms | [6], a vendor's claims | assumed |
| Messages to clients are delivered at most once, so catching up is the application's job | [7], the persona's fetch | assumed |
| By US law a bidder may take a bid back before the hammer, unless the parties agree otherwise | [5]; not legal advice | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| How many bids a second does the busiest item get, and what share of them change the auction (2.12, 3.6)? | the staff engineer | 5,000, and 1 in 10, both assumed |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| whatnot | all | design | none | `/new-design whatnot` |

## Reader test

12/30/26, a fresh reader with eight questions. It would build the right system. To the staff engineer as C5 to C9: viewers back before their auction is, an auction that resumes before its own viewers are back, two deadlines for one unpaid sale, what EC1 is an exception to, and what "busy" is measured by. Wording: when a ban ends, the first bid and the clock, where a bid counts as received. Left to the design: what a stopped clock looks like, how a resend is told from a new bid, how a dropped video is noticed.

12/30/26, first final check. It would build the right system, and found nothing that makes it unbuildable. To the staff engineer as C10 to C14: the bid rate over all shows, a machine lost after the clock ran out but before the close was recorded, a burst that outlasts its 10 seconds, who is barred while the provider is down, and what refunds out of scope means for a reversal. Wording: whether viewers get every price or the latest, what an ordinary bid sets the price to, whether busy is an answer. Left to the design: how long a resend is recognized, how a dropped video is noticed, who reads the history.

12/30/26, second final check, the last the skill allows. It would build the right system. To the staff engineer as C15 to C18, with no reader after that: the price when a leader raises a maximum that was capped, a cancel between the end of the clock and the close, bids that a lost machine had received but not recorded, and when the ban on a winner starts. Wording: the price an ordinary bid makes when a maximum beats it, a resend's answer, what the history holds. Left to the design: who notices a dropped video, how countdowns are corrected, where the price is read while its auction is down.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | NFR4, EC1 | A pause may be used up by two causes | one count; or one for each | one count for each pause (3.1) | 12/30/26 |
| C2 | NFR5, FR4 | A lost zone cuts off a million viewers while auctions elsewhere close | | named in NFR5: they don't wait (3.2) | 12/30/26 |
| C3 | FR1, FR3 | A cancel after the clock runs out but before the close | | by the order received, as for bids (3.4) | 12/30/26 |
| C4 | FR2, NFR4 | A resend repeats every answer, but refused bids aren't kept | | a resend never counts twice (3.8) | 12/30/26 |
| C5 | NFR5, NFR4 | Viewers can bid within 5 seconds, but their auction may need 10 | | they can once it is running | 12/30/26 |
| C6 | NFR4, NFR5 | An auction out of a lost zone may close before its own viewers are back | it doesn't wait; or 30 seconds on the clock | it doesn't wait: a third of every show is cut off, wherever its auction ran | 12/30/26 |
| C7 | EC4, FR5 | Two deadlines for one unpaid sale | | the 10 minutes stop while the provider is down | 12/30/26 |
| C8 | EC1, NFR4 | Which part of NFR4 a cancel breaks | | the promise that it goes on | 12/30/26 |
| C9 | EC3, NFR1 | Busy at 5,000 bids or at 500 changes | | neither is a threshold: what can't be answered in time is refused, latest first | 12/30/26 |
| C10 | NFR1 | No bid rate over all shows | | 5,000 auctions at once and 1,000 bids a second over all the others, both guesses | 12/30/26 |
| C11 | EC2, NFR4 | A machine lost after the clock ran out, before the close is recorded | reopen; or close with the bids it had | it reopens, and nobody hears "sold" or "too late" before the close is recorded | 12/30/26 |
| C12 | NFR1, FR3 | Late changes hold a hot item at its peak for longer than 10 seconds | | 5 minutes, a guess | 12/30/26 |
| C13 | EC4, FR5 | Whether a winner whose charge is waiting is barred | | only one who was declined | 12/30/26 |
| C14 | Problem Statement, EC4 | Refunds are out of scope, but a charge is reversed | | the reversal is excepted | 12/30/26 |
| C15 | EC5, FR2 | A leader whose maximum was capped raises it: 105 by one row, 100 by the other | the price stays; or it moves | it stays until a rival bids, as an exception to FR2 | 12/30/26 |
| C16 | FR1, EC2 | A cancel between the end of the clock and the close | | too late: FR1 says until its clock runs out | 12/30/26 |
| C17 | EC2, NFR4 | A bid received but not recorded by a machine that died | | counts only if sent again, judged by when it arrives again | 12/30/26 |
| C18 | FR5, EC4 | Whether every winner is barred until the charge goes through | | only after a decline, in FR5 | 12/30/26 |

## Humanizer

12/30/26, by the lead, with no humanizer skill in the session. The rows are the staff engineer's final wording, pasted unchanged; the Problem Statement was read again and not changed.
