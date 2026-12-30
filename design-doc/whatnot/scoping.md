# Scoping record: Whatnot

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: running a show, bidding, maximums, closing, paying, the boundary | done |
| 2 | Scale, failure and correctness: the big show, answer times, what a crash may cost, what everyone sees | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

## Evidence

This environment's network blocks most hosts. The persona fetched [7] and saw the other pages as search excerpts; the lead opened none, so every claim that rests on them is assumed. In this repo, `design-doc/ticketmaster/requirement.md` covers timed holds, a crowd arriving at one moment, and payment.

- [1] Whatnot engineering index, https://www.whatnot.com/engineering. Excerpt only.
- [2] "Whatnot engineering in 2026", https://www.whatnot.com/engineering/whatnot-engineering-in-2026. Excerpt only. **2b.** "Keeping Up with the Fans: Scaling for Big Events at Whatnot, with Elixir and Phoenix", https://medium.com/whatnot-engineering/keeping-up-with-the-fans-scaling-for-big-events-at-whatnot-with-elixir-and-phoenix-1916eba58a76. Excerpt only.
- [3] Whatnot help centre, https://help.whatnot.com/hc/en-us/articles/9779931101837 (starting an auction) and https://help.whatnot.com/hc/en-us/articles/14932924544141. Excerpts only; the search summary didn't always say which page a rule came from.
- [4] "Peeking Behind the Curtain of Secret Max Bid", https://medium.com/whatnot-engineering/peeking-behind-the-curtain-of-secret-max-bid-34abed6cbe70. Excerpt only.
- [5] UCC § 2-328, https://www.law.cornell.edu/ucc/2/2-328. Excerpt only.
- [6] Amazon IVS user guides, https://docs.aws.amazon.com/ivs/latest/RealTimeUserGuide/what-is.html and https://docs.aws.amazon.com/ivs/latest/LowLatencyUserGuide/what-is.html. Excerpts only, vendor claims.
- [7] Phoenix Channels guide, https://raw.githubusercontent.com/phoenixframework/phoenix/main/guides/real_time/channels.md. Fetched, read through the fetch tool's extract.
- [8] `design-doc/yelp/requirement.md` and `design-doc/ticketmaster/requirement.md`. Read in full.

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

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
