# Scoping interview: Whatnot

Scoping record: design-doc/whatnot/scoping.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/30/26. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. Numbers in brackets are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/30/26
Answer: "Build the live auction inside a seller's video show. The seller puts up one item, viewers bid against each other for seconds, the clock resets on late bids, and one winner is charged while the seller moves on to the next item. The hard part is one correct, fast hammer per item, seen the same way by everyone from ten viewers to half a million, and still correct when a machine dies mid-countdown. Moving video is not the problem here. We buy that." (12/30/26)

> Basis: my narrowing; ticketmaster already covers holds, queues and payment. Confidence: high.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/30/26
Answer: "It is for bidders, who need to trust that they won or lost fairly, and sellers, who run item after item and can't wait on our software. Also affected: viewers who only watch (most of the crowd and most of the fan-out), the payment provider, the video provider, and support, who must be able to replay a disputed auction bid by bid." (12/30/26)

> Basis: judgment. Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/30/26
Answer: "Done is what I could test:" (12/30/26)

> - Kill the machine running an auction with 3 seconds left. The auction resumes, nobody who was told "you're leading" is forgotten, and there is exactly one winner, holding the highest confirmed bid.
> - Cut a live auction owner off from the network and let a replacement start. The two never announce different winners.
> - Send 5,000 bids in one second to one item, with 500,000 watching. 99% are answered within 200 ms at the server, and 99% of connected viewers get the new price within 500 ms (both guesses).
> - Send the same bid three times. It counts once.
> - While the huge show runs, small shows notice nothing.
> - One auction gives at most one order and one successful charge, and the next item never waits for the card.
>
> Basis: judgment; the time limits are mine. Confidence: high on the list, medium on the numbers.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/30/26
Answer: "No deadline, vendor or product is imposed. My prior decisions:" (12/30/26)

> - Video ingest, transcoding and delivery are bought from an unnamed provider.
> - Cards go through an outside provider that accepts idempotency keys. Sign-in exists already.
> - One country, one currency, one region with several zones.
> - Late bids extend the clock. Whatnot's no-extension "sudden death" mode is out, because it turns every viewer's network and video delay into who wins.
> - Two deep dives: (1) the bid path, meaning ordering, durability, close and failover; (2) getting auction state to a huge crowd, in step with delayed video.
>
> Basis: my decisions. Confidence: high.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/30/26
Answer: "Read `design-doc/ticketmaster/requirement.md` first, and don't redo its payment section. Then Whatnot's posts on scaling with Elixir and on Secret Max Bid, and its help page on starting an auction. I could not open any of these: medium.com, whatnot.com, help.whatnot.com and aws.amazon.com are blocked here, so I have search excerpts only. The Phoenix channels guide did open and matters: its messages to clients are at-most-once, so catching up on missed state is our job. I have no inside knowledge of Whatnot, and this design is not a claim about how it works." (12/30/26)

> Basis: sources below. Confidence: medium, since most of it is excerpts.

The dump that came with it, in the persona's words:

> **Size.** Whatnot reports 583K peak viewers in one show and "1,000s" of shows at any moment [1]. I'd design for a 500,000-viewer show, 5,000 shows live at once (guess) and 600 viewers on average (guess), so 3 million connected. One item a minute per show (guess): 5,000 / 60 = 83 hammers a second. Sanity check: one big weekend averaged 33 orders a second over four days [2], so 83 is 2.5 times that average, believable as a peak. That count may include non-auction orders.
>
> **Bids.** Ten per item (guess) is 830 a second overall, which is nothing. The hot item is the problem: 1% of 500,000 tapping in the same second (guess) is 5,000 bids a second on one row. The system is small. One key is hot.
>
> **Why the obvious version fails.** Lock the auction row, compare, update, commit. At 5 ms a commit (guess) that is 200 a second, so one second of taps takes 25 seconds to drain, on an item with 10 seconds left. Then a timer job closes the auction from its own clock while a bid is mid-commit, and two people think they won. Or you keep it all in one process's memory: fast, until it dies and takes a confirmed bid with it.
>
> **My lean, for the investigator to attack.** One owner per auction puts bids in order, writes in batches to a replicated log, and answers only after the write. 200 batches a second of 25 bids is 5,000. The hammer is a record in the same log, so "bid or close first?" is settled by log position, never by comparing clocks. A new owner takes a higher epoch and the log refuses the old one. Losing bids can be refused from memory: the confirmed price only rises, so "you're outbid" stays true even from a stale owner. "You're leading" and "sold" must never come from memory.
>
> **Fan-out.** 100 price changes a second to 500,000 people is 50 million messages a second. Send the latest state at most 5 times a second instead: 2.5 million a second, at 200 bytes (guess) 500 MB/s or 4 Gbit/s, spread over 10 gateways of 50,000 connections (guess). Viewers need the latest state, not every bid. Each update carries a version, so stale ones are dropped and a reconnect starts from a snapshot. "Sold" must reach everyone still connected.
>
> **Useful side effect.** Most taps mean "displayed price plus one step". Everyone who sees the same price sends the same amount, so one wins and the rest are refused cheaply.
>
> **Video.** 500,000 x 2 Mbit/s (guess) is 1 Tbit/s. Buy it. AWS claims under 300 ms for its real-time product and under 5 seconds for its low-latency one [6]. So the picture may trail the price by seconds. Never burn the clock or price into the video: draw them from the state channel. The seller hears "sold" from our system, not the other way round. A 10-second reset leaves someone 3 seconds behind about 7 seconds to react. That is why extension is the fairness mechanism, and why I cut sudden death.
>
> **Clock.** Under 10 seconds left, each new leading bid resets it to 10, matching Whatnot's standard rule [3]. The server's arrival order decides. Never trust a phone's timestamp. Phones show a countdown to a server deadline, corrected for their clock offset. A bid after the hammer is told "too late", even if the phone showed 1 second.
>
> **Max bids: in.** Private, automatic, one step above the rival, and the earlier one wins a tie, as Whatnot does [3][4]. It is cheap with one owner. The leak is the trap: another person's maximum must never appear in any message, log for sellers, or error text.
>
> **A bid names an amount**, never "one more step", so a retry or a delayed tap can't bid you up against yourself. Bids are binding, with no retraction. The US auction statute's default lets a bidder retract before the hammer [5], so this is a deliberate product rule. I'm not a lawyer.
>
> **Payment.** A saved card is needed to bid. Charge after the hammer, in the background. If it fails, the buyer has 10 minutes (guess) to fix it and can't bid anywhere meanwhile; then the sale is void and the item goes back to the seller. Don't automatically sell to the runner-up: they were told they lost, and may have spent the money on the next item. Costs the seller a sale; keeps "you lost" true.
>
> **Fatal:** two winners; a confirmed leading bid forgotten; hammering while bidders couldn't get bids in; charging twice; leaking a maximum; one giant show taking down the rest.
>
> **Only annoying:** a price half a second old; skipped intermediate prices; an auction running 15 seconds long; a stuttering picture; a slow charge.
>
> **On failure, favour more time.** A recovering auction reopens with at least 10 seconds left. Target: back within 10 seconds of losing a machine or zone (guess). Sellers will grumble; nobody loses an item to our outage.
>
> **Edge cases I smell:**
> - A bid and the hammer arrive together.
> - The seller's video drops mid-auction: freeze the clock, resume with at least 10 seconds, void after 60 (guess). Bidding on something you can't see is wrong.
> - A bidder gets no answer: the retry returns the original result.
> - Two maximums collide, equal or not.
> - The leader raises their own maximum: the visible price must not move.
> - A gateway dies and 50,000 people reconnect at once.
> - The seller cancels as a bid lands: allowed until the hammer, same log, same ordering.
> - Nobody bids: unsold, no order.
> - The seller taps Start twice, or starts the next item before the last closes.
> - The payment provider is down: hammers continue, charges queue. The 10 minutes start at a decline, not at the hammer.
>
> **Left out, and why:**
> - Chat: big, but a separate system with its own moderation. It must not share the bid path. Whatnot's own post says chat in a 50,000-person room competes with bids and purchases [2b].
> - Sudden death: above.
> - Bids placed before the item goes up, giveaways, fixed-price sales, offers: other products.
> - Discovery, recommendations, follows, notifications.
> - Shipping, taxes, payouts, refunds, disputes.
> - Shill and fraud detection. One cheap rule stays: sellers can't bid in their own show.
> - Recordings and replays, except the bid log.
> - Losing the whole region.
>
> **If I had five functional rows:** run a show and put up one item at a time; watch and see price, leader and time; bid, with an optional private maximum; extend, close and name one winner; charge the winner and handle failure.
>
> **Least sure of:** the 1% tap rate, the 10-second recovery, and whether freezing on video loss lets the video provider's trouble stop every sale. I'd accept that last one.
