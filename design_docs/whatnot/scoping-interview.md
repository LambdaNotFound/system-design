# Scoping interview: Whatnot

Scoping record: design_docs/whatnot/scoping-record.md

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
Answer: "Read `design_docs/ticketmaster/requirements.md` first, and don't redo its payment section. Then Whatnot's posts on scaling with Elixir and on Secret Max Bid, and its help page on starting an auction. I could not open any of these: medium.com, whatnot.com, help.whatnot.com and aws.amazon.com are blocked here, so I have search excerpts only. The Phoenix channels guide did open and matters: its messages to clients are at-most-once, so catching up on missed state is our job. I have no inside knowledge of Whatnot, and this design is not a claim about how it works." (12/30/26)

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

## Round 1 of 3: Problem and core behavior

> The restatement is right, with one fix: **at most** one winner. An item can end unsold, cancelled or void. The collapsed defaults are fine.

### 1.1
Question: The boundary: what is out, and is there anything to add or bring back?
Default: out are chat; sudden death; bids before the item is up; giveaways, fixed prices and offers; discovery, follows and notifications; shipping, tax, payouts, refunds and disputes; fraud detection; recordings; losing the region.
Asked: 12/30/26
Answer: "Keep the list. Add to "out": reserve prices (the first price does that job), several copies of one item in one auction, and co-hosts. Video delivery is bought, but reacting to its loss is in." (12/30/26)

### 1.2
Question: What does the seller do to run an item, and what can they set or change?
Default: start the item with a first price, a step and a length; one item at a time in a show.
Asked: 12/30/26
Answer: "Default accepted. Nothing changes after the start; to fix a mistake, cancel and start again. The next item waits until this one is sold, unsold, cancelled or void, and never waits for payment. Tapping Start twice starts one auction." (12/30/26)

### 1.3
Question: What does a bid take and return, and who may bid?
Default: an amount, from a signed-in viewer with a saved card who isn't the seller; the answer is leading, outbid, or too late.
Asked: 12/30/26
Answer: "Yes, a bid may jump: any amount at least one step above the price, or the first price if nobody has bid. A plain bid sets the price to its amount, unless a rival's maximum answers it. A fourth answer is needed: refused, with the reason (paused, no card, payment owed, own show). Resending a bid returns its first answer." (12/30/26)

### 1.4
Question: How does a private maximum behave, and what may others learn from it?
Default: it bids one step above the rival up to its amount, the earlier one wins a tie, and nobody else ever sees it.
Asked: 12/30/26
Answer: "It can be raised, never lowered or withdrawn. The cost is that a typo binds, so the app should confirm large amounts." (12/30/26)

> - With two maximums, the higher leads at one step above the lower, or at its own amount if that is less.
> - Raising your own while leading moves neither the price nor the clock. For ties, the raised amount counts from when it was raised.
> - "Nobody else ever sees it" is too strong. Once beaten, the price gives it away, and support can read it after the close. The rule: nobody else learns an unbeaten maximum while the auction runs.

### 1.5
Question: How does an auction end, and is there a limit to how long it is extended?
Default: under 10 seconds left, a new leading bid sets the clock back to 10; when it runs out, one winner is named.
Asked: 12/30/26
Answer: "Correction: the clock resets when the **price rises**, not only when the leader changes. If a rival pushes against the leader's maximum, the leader stays but the rival must get time to answer. Otherwise a maximum becomes a sniping tool. There is no limit on length: every reset costs someone more money, so it ends itself. The cost is that a seller can't promise when an item finishes." (12/30/26)

### 1.6
Question: What do viewers see, and what must someone who joins late or reconnects get?
Default: the price, the leader, the time left and the result, always the latest.
Asked: 12/30/26
Answer: "Yes, by public username, both leader and winner. A live auction without names loses the contest, and hidden names make bidders suspect fakes. The cost is some privacy. People get the latest state, not every price in between. Nobody is told that a maximum is in play." (12/30/26)

### 1.7
Question: What happens after the close, and what if the card fails?
Default: the winner is charged in the background; after a decline they have 10 minutes, then the sale is void.
Asked: 12/30/26
Answer: "The seller sees "sold, payment pending" at the close, then "paid" or "void", and is told to ship only on "paid". After a decline:" (12/30/26)

> - New bids and raises are refused everywhere until the buyer pays or the sale is void.
> - Bids already standing elsewhere remain binding, because removing them would change prices for others.
> - The 10 minutes run from the decline.
>
> The block ends when the sale is void. Punishing repeat offenders is policy, so out.

### 1.8
Question: Can a seller cancel an item, or a bidder take back a bid?
Default: the seller until the close, a bidder never.
Asked: 12/30/26
Answer: "Accepted, even with bids standing. The cost is that a seller can dodge a low price. Everyone sees "cancelled", and it stays in the history. After the close the seller can't undo it here." (12/30/26)

### 1.9
Question: Who can read the history of bids, and for what?
Default: support, bid by bid, to settle a dispute.
Asked: 12/30/26
Answer: "Put it in the row that ends the auction, not in its own row. It must hold every accepted bid and maximum, extension, freeze, cancel and close, in order, enough to recompute the winner and price. Refused bids aren't promised. Keep one year (guess). Upper bound: 830 bids/s x 200 bytes x 31.5 million seconds = 5.2 TB, so storage isn't the argument." (12/30/26)

### 1.10
Question: Which functions stay, at most five, and what check proves each?
Asked: 12/30/26
Answer: "" (12/30/26)

> 1. **Run an item, or cancel it.** Start twice, then start a second item while the first runs: one auction exists and the second is refused. Cancel: no winner, no order.
> 2. **Bid, with an optional maximum.** First price 10, step 1. A sets a maximum of 50 and leads at 10; B bids 20, so A leads at 21; C sets a maximum of 50, so A leads at 50; D bids 51 and leads. No message to anyone else carries A's maximum before 50 is reached.
> 3. **End with one winner, on the record.** A price rise with 4 seconds left puts the clock at 10; one with 15 left changes nothing. Recomputing from the history gives the announced winner and price.
> 4. **Watch.** Someone who joins late, or drops and returns, shows the same price, leader, time left and result as someone who never left.
> 5. **Pay.** Card works: one order, one charge. Card declines: new bids refused. Fixed in 10 minutes: paid. Not fixed: void, never charged.

### 1.11
Question: The seller's video drops during an auction.
Options: (a) the clock is frozen, and the sale is void after 60 seconds; (b) the auction goes on.
Asked: 12/30/26
Answer: "(a). Bids are refused while frozen, earlier ones stand, and the clock resumes with at least 10 seconds. The 60 seconds are per freeze (guess). The cost is that the video provider's trouble stops sales. Bidding blind is worse." (12/30/26)

### 1.12
Question: The winner's card fails for good.
Options: (a) the sale is void; (b) the runner-up is offered it.
Asked: 12/30/26
Answer: "(a). The runner-up was told they lost and may have spent the money. The cost is a lost sale; the seller can run the item again." (12/30/26)

### 1.13
Question: A phone shows time left, but the bid arrives after the close.
Options: (a) refused, by the server's order; (b) a short grace period.
Asked: 12/30/26
Answer: "(a). A grace period only moves the deadline and lets someone win after "sold". The cost is a few angry bidders, and the 10-second reset is their protection." (12/30/26)

## Round 2 of 3: Scale, failure and correctness

> Row objections first:
> - **FR2:** add "who isn't the seller". "Once and for all" reads as if a leader can't be outbid later: say each bid gets one answer, which a resend repeats. Restore "the earlier of two equal maximums leads".
> - **FR5:** say the ban ends when they pay **or** the sale is void, and that bids already standing elsewhere stay.

### 2.1
Question: Which scale numbers are requirements, which does the design derive, and is there growth to hold?
Default: 5,000 shows and 3 million viewers at once, a show of 500,000, and 5,000 bids in one second on one item.
Asked: 12/30/26
Answer: "Required: 5,000 shows, 3 million viewers, one show of 500,000, and 5,000 bids a second on one item. I'm changing the last from one second to **10 seconds in a row** (guess): a queue can hide one second, and resets keep people tapping. Closes, total bids, message rate and machine counts are derived. No growth on top; these are already peak guesses." (12/30/26)

### 2.2
Question: How fast is a bid answered, and how soon does everyone see a new price?
Default: 99% of bids within 200 ms at the server, and 99% of connected viewers within 500 ms.
Asked: 12/30/26
Answer: "Yes, both hold in the 500,000 show's busiest seconds; that's when they matter. The 500 ms runs from the price being confirmed to it reaching the phone, for viewers with a working connection. It covers the latest price, not each one." (12/30/26)

### 2.3
Question: Losing the machine that runs an auction: how long is it stopped, and what may be lost?
Default: back within 10 seconds with at least 10 left, and nothing a bidder was told is lost.
Asked: 12/30/26
Answer: "Default accepted. Meanwhile they see the last price, a stopped clock and "paused", and new bids are refused as paused. An unanswered bid shows as "not confirmed". Resending it returns the first answer if it was recorded; otherwise it is judged as a new bid. It names an amount, so it can't cost more than they agreed to." (12/30/26)

### 2.4
Question: Losing a zone, or being cut off from the rest: what must hold?
Default: the same, for every auction in it, and never two winners.
Asked: 12/30/26
Answer: "Never two winners, in every case. A cut-off or slow machine is treated as lost: if it can't record, it can't announce. For a zone I'd allow **30 seconds** (guess). The 1,667 auctions are the easy part; a third of viewers, 1 million, also reconnect. Over 40 surviving gateways that is 2,500 connections a second each in 10 seconds, or about 830 in 30. Survivors also go from 50,000 to 75,000 viewers each, so that room must exist beforehand." (12/30/26)

### 2.5
Question: Isolation: what does the biggest show cost the small ones?
Default: nothing.
Asked: 12/30/26
Answer: "Accepted, made testable: every other show stays within 2.2 while the biggest is in its busiest 10 seconds, or loses its machine." (12/30/26)

### 2.6
Question: A gateway dies and 50,000 people come back at once: how soon do they see the price again?
Default: within a few seconds.
Asked: 12/30/26
Answer: "99% see the current price within 5 seconds (guess), half a reset. They can't bid before that, since the first thing a connection delivers is the current state. The auction does not stop for them. That narrows my frame, where I called closing while bidders can't get in fatal. I now mean when the **auction** can't take bids, not when some viewers are cut off. The cost is real: in a zone loss, auctions elsewhere may close without a third of their audience. Freezing every auction for any lost connections would be worse." (12/30/26)

### 2.7
Question: Is the clock on the phone promised to match the server's, and how closely?
Default: within half a second.
Asked: 12/30/26
Answer: "A promise for 99% of connected viewers, in the same row as the price, but it never decides who wins. At zero the phone shows "closing" until the result arrives." (12/30/26)

### 2.8
Question: What does "fair" mean between two bids that arrive together from different places?
Default: the server's order of arrival, and nothing more.
Asked: 12/30/26
Answer: "Accepted: the order in which the auction receives them. Distance is not compensated. The cost is a few milliseconds' edge for people nearby; the reset makes that harmless." (12/30/26)

### 2.9
Question: The payment provider is down: what goes on?
Default: auctions go on, and charges wait.
Asked: 12/30/26
Answer: "Auctions go on. Charges wait up to 24 hours (guess), then the sale is void. No cap on wins meanwhile: sellers ship only on "paid", so the worst case is voided sales. No answer is not a decline, so it starts neither the 10 minutes nor the ban. If a charge turns out to have succeeded after the void, it is reversed." (12/30/26)

### 2.10
Question: What may be lost for good, and what may be wrong for a moment?
Asked: 12/30/26
Answer: "" (12/30/26)

> - **Never lost, even with a machine or zone gone:** any bid, maximum or raise that was answered; cancels, closes, winners, charges.
> - **May be lost:** bids that got no answer, refused bids, prices in between.
> - **May be briefly wrong:** price, leader and time on a phone, within 2.2; payment status and support's history, up to a minute (guess).
> - **Never wrong, even briefly:** "you're leading" as an answer, and "sold".

### 2.11
Question: More bids arrive than can be answered in time.
Options: (a) the clock waits until those already received are answered; (b) the extra ones are refused at once.
Asked: 12/30/26
Answer: "(a), up to the load in 2.1: a bid received before zero is answered before the close. The cost is that an item may close a moment after zero. Beyond that load, refuse extras at once as "busy", before they count as received; otherwise a flood could hold an auction open." (12/30/26)

### 2.12
Question: An auction can't be brought back quickly after a failure.
Options: (a) it is void after some time; (b) it waits, however long.
Asked: 12/30/26
Answer: "(a), with the same 60 seconds as the video freeze, so there is one rule: any freeze longer than that cancels the auction, with no winner and no order. If nothing can record the cancellation yet, it is the first thing recorded on return. The cost is that a leader loses an item they were winning; the seller can run it again. Say "cancelled" here and keep "void" for unpaid sales." (12/30/26)

> **Least sure:** 5,000 bids a second on one item. Most of those taps lose, and a price check before taking the lock would refuse them cheaply. So the row-lock version is weaker in our Problem Statement than a good engineer would build it. If the real peak is 500, a database row with that check may be enough, and the single-owner path is overbuilt. If it's 50,000, losing bids must be refused at the gateways. Recovery, one winner and fan-out stand either way. The RFC must compare against the improved row version, not the naive one.

## Round 3 of 3: Trade-offs and walk-back

> I'd sign with the corrections below. I'll read the final text again before I do.

### 3.1
Question: NFR4 lets a zone take 30 seconds, and EC1 cancels a pause after 60: how much of the 60 may a failure use?
Asked: 12/30/26
Answer: "One count per pause, whatever the causes. Bidders see one stopped clock and don't care why. Cost: some double failures cancel a sale that could have recovered." (12/30/26)

### 3.2
Question: A zone is lost and a third of the viewers with it, while auctions elsewhere go on and may close without them: is that said in a row?
Asked: 12/30/26
Answer: "Name it in NFR5: 1 million back within 30 seconds, and auctions don't wait for them. Cost: some lose an item they'd have fought for." (12/30/26)

### 3.3
Question: A leader whose maximum is hidden is told "leading", and everyone sees the price move when a rival bids: does anything told to others give away that a maximum is in play?
Asked: 12/30/26
Answer: "Fine. The secret is how high it goes, not that it exists." (12/30/26)

### 3.4
Question: The seller cancels as the last bid lands, or after the clock has run out but before the close is announced: which wins?
Asked: 12/30/26
Answer: "Order received, as for bids: a cancel received before zero wins, a later one is too late. Cost: a seller's last-moment tap can miss." (12/30/26)

### 3.5
Question: A buyer under a ban leads another auction already: they may win it while they owe.
Asked: 12/30/26
Answer: "Fine as a consequence. Three words in FR5: "and can win"." (12/30/26)

### 3.6
Question: The Problem Statement argues against a row lock that a good engineer would improve: which obvious version does it name?
Asked: 12/30/26
Answer: "Honest version: look at the price, refuse low bids, lock the row for the rest, recheck price and deadline under the lock, and close the same way. That is **correct**, and enough for most shows. It fails on bids that change the auction: 200 a second at 5 ms. Same-price taps don't count, but different amounts and maximums do. I guess 1 in 10, so 500 a second. It also tells none of the 500,000 watchers. Replace the second and third sentences of the Problem Statement with:" (12/30/26)

> "The obvious version is a database row: refuse low bids after a look at the price, then lock the row and recheck. It is correct, and enough for most shows, but at 5 ms a commit it takes 200 changes a second where the biggest may bring 500 (assumed), and it tells none of the people watching (inferred)."
>
> Also change "in one second" to "a second".

### 3.7
Question: Which five edge cases earn a row?
Asked: 12/30/26
Answer: "Drop EC5 and use the leader bidding again, which no row covers. Today FR2 lets a leader bid against themselves. The other left-outs stay out." (12/30/26)

### 3.8
Question: Every row: keep, reword or cut.
Asked: 12/30/26
Answer: "Keep FR1, FR3, NFR3, EC3, EC4 and the LLDs. Two rewordings fix real errors. FR2 has a resend repeat every answer, though we never promised to keep refused bids. NFR5 counts from reconnecting, which hides the wait it should limit." (12/30/26)

> | ID | Wording |
> | --- | --- |
> | FR2 | A signed-in viewer with a saved card, not the seller, can bid the first price or more, then at least a step above the price, or set a maximum, which can only be raised, bids a step above rivals up to its amount, and beats a later equal one; each bid is answered (leading, outbid, too late, or refused and why), and a resend never counts twice. |
> | FR4 | Everyone watching, however late they join or return, sees the latest price, leader, time left and result, but not how high an unbeaten maximum goes while the auction runs. |
> | FR5 | The winner is charged in the background, never twice; after a decline they have 10 minutes to pay before the sale is void, and until then can't place new bids, though standing ones stay and can win; the seller sees pending, paid or void (assumed). |
> | NFR1 | **Scale and isolation.** All rows hold with 5,000 shows and 3 million viewers at once, one show of 500,000, and 5,000 bids a second for 10 seconds on one item, 500 of them changing the auction; that show, busy or failing, slows no other (assumed). |
> | NFR2 | Keep, adding "as an exception, not during NFR4 or NFR5". |
> | NFR4 | **Surviving a failure.** Losing a machine or zone loses no accepted bid, cancel, close or charge, and its auctions go on within 10 seconds, or 30 for a zone, with at least 10 left on the clock (assumed). |
> | NFR5 | **Coming back.** When a machine's loss cuts off 50,000 viewers, 99% see the current price and can bid within 5 seconds, or 30 for a zone's 1 million, and auctions elsewhere don't wait for them (assumed). |
> | EC1 | The seller's video drops, or the auction can't take bids: the clock stops and no bid is taken until it goes on with at least 10 seconds left, or is cancelled after 60 in all, whatever the causes, as an exception to NFR4 (assumed). |
> | EC2 | A bid or cancel received before the clock runs out is answered before the close; one received after is too late, whatever the phone showed. |
> | EC5 | The leader bids again: only a higher maximum is taken, it moves neither price nor clock, and it counts for ties from then. |

### 3.9
Question: The deciding trade-offs, stated back, with the bid rate at which the design would change.
Asked: 12/30/26
Answer: "" (12/30/26)

> - More time over a predictable end: late bids extend.
> - Correct over available: pause, then cancel, never guess a winner.
> - Latest price over every price: that makes 500,000 viewers affordable.
> - A lost sale over reopening a result: no runner-up.
> - One owner per auction stops being worth it below about 200 **changing** bids a second on one item, whatever the total. It rests on two guesses, 5 ms and 1 in 10, so the RFC must say so.

### 3.10
Question: Is there anything else, that nobody asked?
Asked: 12/30/26
Answer: "One thing: nobody has measured any of this. The first thing to measure is the share of bids that change the auction, because it decides the bid path. Also, some places may license auctioneers; I don't know the rules, and it doesn't change the design." (12/30/26)

## Conflict sweep

### C5 to C9
Question: Five points a fresh reader found, each with a recommendation, and six wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "C5, C7 and C8 agreed, C6 a, C9 by arrival; signed with these ten rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C5.** Accepted.
>
> **C6.** (a), it doesn't wait either. A lost zone cuts off about a third of every show's viewers, wherever the auction ran, so giving extra time only to the moved ones would be arbitrary. Cost: up to a third of an audience can miss a close.
>
> **C7.** Accepted: the 10 minutes stop while the provider is down. Cost: the buyer stays barred through the outage, up to 24 hours, even if their new card is good.
>
> **C8.** Accepted. The bids stay in the history; only the sale is lost.
>
> **C9.** The two loads in NFR1 are what must be carried, not a point at which to start refusing. Past either one, refuse only what can't be answered in time, latest arrivals first, whatever the amount. Picking by amount would break the order of arrival. Bids already too low are simply answered "outbid". Cost: a higher bid can be turned away, and its bidder has to tap again.
>
> **Wordings**
> - FR5: confirmed, paying lifts the ban at once.
> - FR3: confirmed, the first bid counts.
> - EC2 and NFR3: confirmed, by the auction's own order. Time spent reaching it is the bidder's risk.
> - NFR2: confirmed, only those the failure touched.
> - NFR1: confirmed.
> - EC5: drop it, you're right. While someone leads, no rival can hold an equal or higher maximum, so the raise date never decides anything.
>
> | ID | Final wording |
> | --- | --- |
> | FR3 | With under 10 seconds left, every rise in price, the first bid included, sets the clock back to 10; when it runs out the auction names at most one winner, and its history, kept for a year, is enough to work out the winner and price again (assumed). |
> | FR5 | The winner is charged in the background, never twice; after a decline they have 10 minutes to pay before the sale is void, and until it is paid or void they can't place new bids, though standing ones stay and can win; the seller sees pending, paid or void (assumed). |
> | NFR1 | **Scale and isolation.** All rows hold with 5,000 shows and 3 million viewers at once, one show of 500,000, and 5,000 bids a second for 10 seconds on one item, 500 of them changing the auction; that show, busy or failing, slows no other, except that auctions on the same lost machine pause as in NFR4 (assumed). |
> | NFR2 | **Speed.** 99% of bids are answered within 200 ms at the server, and 99% of connected viewers see a new price within 500 ms and a countdown within 500 ms of the server's, except for the auctions and viewers that a failure in NFR4 or NFR5 is touching (assumed). |
> | NFR5 | **Coming back.** When a machine's loss cuts off 50,000 viewers, 99% are connected and see the current price within 5 seconds, or 30 for a zone's 1 million, and can bid once their auction is running; no auction waits for them (assumed). |
> | EC1 | The seller's video drops, or the auction can't take bids: the clock stops and no bid is taken until it goes on with at least 10 seconds left, or, as an exception to NFR4's promise that it goes on, is cancelled after 60 in all, whatever the causes (assumed). |
> | EC2 | A bid or cancel that reaches the auction before the clock runs out is answered before the close; one that reaches it after is too late, whatever the phone showed. |
> | EC3 | More bids arrive than either load in NFR1: those that can't be answered in time are refused at once as busy, latest arrivals first whatever their amount, and don't hold the auction open. |
> | EC4 | The payment provider is down: auctions go on, and charges and FR5's 10 minutes wait for up to 24 hours, after which the sale is void, and a charge that turns out to have succeeded is reversed, as an exception to FR5 (assumed). |
> | EC5 | The leader bids again: only a higher maximum is taken, and it moves neither price nor clock. |
>
> I read the whole doc again. **With those rows pasted unchanged, I sign it**, on the authority the user delegated; the user has not read it. What I'd still doubt: the 500 changes a second, the 5 ms commit, and 30 seconds to bring back 1 million viewers. All three are guesses.

### C10 to C14
Question: Five points the first final check found, each with a recommendation, and five wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All five decided, C11 a and C12 with 5 minutes; EC1's 60 seconds corrected to one unbroken stop; signed with these seven rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C10.** 5,000 auctions at once, one per show as the worst case, and 1,000 bids a second over all the other shows (guess: 830 on average, rounded up). Assume all 1,000 change an auction, so size for 1,500 changes a second.
>
> **C11.** (a), it reopens. A new machine can't tell whether a late bid was lost with the old one. So nobody may hear "too late" or "sold" until the close is recorded. Cost: a leader who saw zero may pay more or lose the item.
>
> **C12.** Second 11 is promised. I'm changing 10 seconds to 5 minutes (guess); past that, EC3 applies. Cost: one auction's history can reach 150,000 changes, about 30 MB at 200 bytes, and recovery must still take 10 seconds.
>
> **C13.** Only the one who was declined. Cost: some waiting wins will turn out void.
>
> **C14.** Accepted.
>
> **Wordings**
> - FR2: confirmed, unless a rival's maximum answers the bid.
> - FR4 and NFR2: confirmed.
> - EC2 and EC3: confirmed.
> - EC1: **corrected**. The 60 seconds are for one unbroken stop, as I meant in 3.1; "in all" said it badly. Cost: flickering video can drag an auction out, but the seller can cancel. Overload is not a stop: confirmed.
> - EC4: confirmed, as a hard limit, even if a decline comes late.
>
> | ID | Final wording |
> | --- | --- |
> | FR2 | A signed-in viewer with a saved card, not the seller, can bid the first price or more, then at least a step above the price, and that bid becomes the price, or set a maximum, which can only be raised, bids no more than it needs to lead (the first price, or a step above rivals, up to its amount), and beats a later equal bid or maximum; each bid is answered (leading, outbid, too late, or refused and why), and a resend never counts twice. |
> | NFR1 | **Scale and isolation.** All rows hold with 5,000 auctions at once, one per show, 3 million viewers, 500,000 of them at one show, 5,000 bids a second for 5 minutes on that show's item, 500 of them changing the auction, and 1,000 bids a second over all the others; that show, busy or failing, slows no other, except that auctions on the same lost machine pause as in NFR4 (assumed). |
> | NFR2 | **Speed.** 99% of bids are answered within 200 ms at the server, and 99% of connected viewers see the latest price within 500 ms of its change, though prices in between may be skipped, and a countdown within 500 ms of the server's, except for the auctions and viewers that a failure in NFR4 or NFR5 is touching (assumed). |
> | EC1 | The seller's video drops, or the auction can't take bids: the clock stops and no bid is taken until it goes on with at least 10 seconds left, or, as an exception to NFR4's promise that it goes on, is cancelled once one unbroken stop, whatever its causes, reaches 60 seconds (assumed). |
> | EC2 | A bid or cancel that reaches the auction before the clock runs out is answered before the close, and one that reaches it after is too late, whatever the phone showed; nobody is told "too late" or "sold" until the close is recorded, and a machine lost before that reopens the auction as in NFR4. |
> | EC3 | More bids arrive than NFR1's loads: those that can't be answered in time are refused at once as busy, latest arrivals first whatever their amount, and don't hold the auction open. |
> | EC4 | The payment provider is down: auctions go on, a winner whose charge is only waiting isn't barred, and charges and FR5's 10 minutes wait until at most 24 hours after the close, when the sale is void, and a charge that turns out to have succeeded is reversed, as an exception to FR5 (assumed). |
>
> Problem Statement: replace "refunds" with "refunds, except EC4's reversal".
>
> **With these pasted unchanged, I sign it**, on the user's delegated authority; the user has not read it. My doubts stand, and I add the 5 minutes to the guesses.

### C15 to C18
Question: Four gaps the second final check found, each with a recommendation, and five wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All four decided, C15 a; a resend repeats the first answer only for a bid that changed the auction; signed with these seven rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C15.** (a). Cost: A pays 100 instead of 105 if nobody bids again. The next valid bid is still 105, and A's maximum then answers at 110.
>
> **C16.** Accepted.
>
> **C17.** Accepted, for a cancel too. Cost: a bid can lose its place through our failure, but the reopened clock gives time to send it again.
>
> **C18.** Accepted, and dropped from EC4.
>
> **Wordings**
> - FR2, price: confirmed.
> - FR2, new maximum: confirmed. The leader's own only has to be higher than what they lead with (EC5).
> - FR2, resend: **corrected**. The first answer comes back only for a bid that changed the auction. We don't promise to keep the others, so those are judged as new.
> - FR3: confirmed. The history also holds extensions, stops, cancels and the close.
> - FR5: confirmed on both. A standing maximum goes on bidding by itself.
>
> | ID | Final wording |
> | --- | --- |
> | FR1 | A seller can put up one item at a time in their live show, with a first price, a step and a length that don't change, cancel it until its clock runs out, and start the next one without waiting for payment. |
> | FR2 | A signed-in viewer with a saved card, not the seller, can place a bid or a maximum of at least the first price, then at least a step above the price; a bid becomes the price unless a rival's maximum answers it, while a maximum, which can only be raised, bids no more than it needs to lead (the first price, or a step above rivals, up to its amount) and beats a later equal bid or maximum; each is answered (leading, outbid, too late, or refused and why), and a resend never counts twice: it gets the first answer if the bid changed the auction, and is judged as new if not. |
> | FR3 | With under 10 seconds left, every rise in price, the first bid included, sets the clock back to 10; when it runs out the auction names at most one winner, and its history of everything that changed it, in order, kept for a year, is enough to work out the winner and price again (assumed). |
> | FR5 | The winner is charged in the background, never twice; a decline, but not a charge still waiting, gives them 10 minutes to pay before the sale is void, and bars them from new bids and raised maximums in every show until it is paid or void, though standing ones stay and can win; the seller sees pending, paid or void (assumed). |
> | EC2 | A bid or cancel that reaches the auction before the clock runs out is answered before the close, and one that reaches it after is too late, whatever the phone showed; nobody is told "too late" or "sold" until the close is recorded, and a machine lost before that reopens the auction as in NFR4, where a bid or cancel it had received but not recorded counts only if sent again, judged by when it arrives again. |
> | EC4 | The payment provider is down: auctions go on, and charges and FR5's 10 minutes wait until at most 24 hours after the close, when the sale is void, and a charge that turns out to have succeeded is reversed, as an exception to FR5 (assumed). |
> | EC5 | The leader bids again: only a maximum higher than what they lead with is taken, and it moves neither price nor clock until a rival bids, as an exception to FR2. |
>
> I checked these against each other and against the rows that stay, and found no further clash. **With them pasted unchanged, I sign the doc**, on the user's delegated authority; the user has not read it. The doubts I named earlier stand.
