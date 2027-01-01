# Scoping interview: Ticketmaster

Scoping record: design_docs/ticketmaster/scoping-record.md

The answers here come from a persona, at the user's request on 12/29/26, and are not the user's approval. The exceptions are SO1 to SO6 under Sign-off, which the user answered. `(guess)` marks an answer the persona gave from judgment, with no source behind it. [1] to [19] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/29/26
Answer: "A service that sells reserved seats to live events: a fan opens an event, sees which seats are free, holds some for a few minutes, pays, and owns them. The design is about the on-sale, the moment when far more people than seats arrive at once for one event, and it has to sell each seat exactly once while staying up. I'm narrowing "a Ticketmaster service" to that on purpose, because an ordinary day is a small CRUD app (arithmetic in the dump)." (12/29/26)

> Basis: judgment, plus the 2022 Eras on-sale ([1]). Confidence: high on the on-sale as the core, medium on reserved seats only. Real user should confirm the narrowing and the reserved-seats choice.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/29/26
Answer: "For the fan buying one to a few seats, and that includes the fan who waits and gets nothing: in my starting numbers that is 98% of them, so what they see is a product requirement and not an error page. Also affected: the organizer (artist, promoter, venue), who sets seats, prices, the per-person limit and the on-sale time, and wants a full house with no disputes at the door; the on-call operator, who must be able to slow, pause and resume a sale; the payment provider, which sees our spike; and door staff, who meet every double-sold seat in person. Bots and brokers are users too, unwanted ones." (12/29/26)

> Basis: arithmetic for the 98%, judgment for the rest. Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/29/26
Answer: "For the RFC: someone presents it in 45 to 60 minutes and can defend two things without notes, (a) what happens when a hold runs out while the payment is in flight, and (b) why the sale admits the number of people it does." (12/29/26)

> For the system, I'd check a simulated on-sale of 1M fans for 50,000 seats, killing servers and making the payment provider time out during it:
> - seats with more than one paid owner: 0
> - payments kept with no ticket behind them once things settle, say 15 minutes (guess): 0
> - paid tickets lost after a crash: 0
> - accounts over the per-event limit: 0
> - every seat sold or back on sale, none stuck in a hold nobody owns
> - the sale finishes in about an hour (guess), and a fan who refreshes or drops off keeps their place in line
> Basis: judgment. The hour and the 15 minutes are guesses. Confidence: high on the zeros, low on the times. Real user should confirm the hour, since it sets how many people shop at once.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/29/26
Answer: "Must: an outside payment provider that can authorize and capture separately, accepts idempotency keys and calls us back; card data never touches us. Sign-in is an existing service that gives us a user ID. Must also: this repo's own limits (five rows of each kind, 1,500-word RFC, Mermaid). No deadline that I know of (guess), and I impose no database, cache, queue product or language. Slug: `ticketmaster`, to match `yelp`; it is annoying to change once folders and commits use it." (12/29/26)

> Basis: [6], [7] for the provider; the repo's CLAUDE.md for the limits; judgment for the rest. Confidence: high on payments, medium on "no deadline". Real user should confirm the deadline and the slug.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/29/26
Answer: "In this order:" (12/29/26)

> 1. [1], Ticketmaster's own account of the Eras on-sale. Two minutes, and most of the real numbers.
> 2. [2], Hello Interview's Ticketmaster breakdown. It is the version interviewers know. Read it to know where I disagree (below), not as the default.
> 3. [3] and [4], how the real waiting room behaves.
> 4. In the repo, so we don't redo decided work: `design_docs/delivery-service/requirements.md` and `rfc.md`, `trade_offs/ordered-vs-optimistic-locking.md`, `concepts/optimistic-concurrency-control.md`, `concepts/two-phase-locking.md`, `design_docs/yelp/requirements.md`. I haven't opened these, only seen their names.
> 5. Book chapters, from memory, not read this session: DDIA first edition ch. 7 on transactions (lost updates, write skew) and ch. 9, where seat booking is an example of a uniqueness constraint; Alex Xu vol. 2 on the hotel reservation system, which is the closest chapter but has no crowd arriving at once.
> One thing to know first: if the delivery-service design already covers "two buyers, one unit of stock", this one should spend its depth on what is new, which is a hold that outlives a request, a payment we don't control, and a crowd that has to be metered.
> Basis: [1] to [7]. Confidence: high on 1 to 3, low on the book chapter numbers.

The dump that came with it, in the persona's words:

> On an ordinary day this is tiny. 346M fee-bearing tickets in 2025 ([5]) / 31.5M seconds = 11 tickets a second, about 4.4 orders a second at 2.5 tickets each (guess). 646M if you count the ones with no fee: 20 a second. Ten times that at peak is still nothing. Storage is nothing: 646M x 1 KB (guess) = 646 GB a year. So don't let anyone size this from the yearly numbers. It's a spike problem, on one event.
>
> The spike: Eras, Nov 15 2022 ([1]): 3.5M registered, about 1.5M got codes, 3.5B requests that day, 4x their previous peak, over 2M tickets sold, about 15% of interactions had problems. 3.5B / 86,400 = 40,500 requests a second averaged over the day, peak not published, 10x is my guess, so 400,000. 3.5B / 2M = 1,750 requests per ticket sold. The writes that matter are 2M / 86,400 = 23 tickets a second on average. So reads and joins are the volume and seat writes are the correctness. Different problems, and I'd like them to fail separately.
>
> Other crowd sizes: BookMyShow, Coldplay in Mumbai, Sept 2024: 13M tried for two shows, stadium of 55,000 ([8]), so 6.5M per show. Ticketmaster France, July 2023: over 1M in the queue, six shows ([9]). Hello Interview uses 10M for one event ([2]). I'd start at 1M waiting for one 50,000-seat event, and about 5M waiting across the platform because a tour opens many dates at once (both guesses). Real user should confirm 1M vs 10M. My argument for not caring much: if people are let in at a controlled rate, the crowd size only sizes the waiting room. The booking side is sized by the rate we let in. If a design's booking path gets bigger when the crowd goes from 1M to 10M, the design is wrong.
>
> 1M fans, 50,000 seats, 2.5 each = 20,000 orders. 2% get tickets. 98% don't. The waiting room and an honest "sold out" is the whole product for them.
>
> How many shop at once: sell 20,000 orders in 60 min = 5.6 orders/s. If half of the people let in buy (guess), let in 11/s. If they stay 5 min (guess), 11.1 x 300 = 3,300 shopping at once. Ticketmaster's page says a few hundred at a time ([3]). At 500 it's 500/300 x 0.5 = 0.83 orders/s, so 6.7 hours to sell the stadium. That number is a product knob, not an implementation detail. Too low and the promoter screams, too high and people fight over the same seats and see "someone got it first" again and again.
>
> Seat-hold attempts with admission: 11/s x 5 tries (guess) = 56/s for the event. Without: 1M people clicking in the first 10 seconds = 100,000/s at the same 50,000 seats, and really at the same 2,000 good ones. Nearly all fail. And autoscaling doesn't save you: zero to a million in seconds, and more servers don't make more front-row seats.
>
> Waiting room load: 1M people checking their place every 10 s = 100,000/s. That's the biggest number in the system and it's cheap to answer slightly stale.
>
> Why the obvious version fails. Obvious version: seats table with a status, check it's free, charge the card, mark it sold.
> - two people check at the same time, both see free, both pay.
> - so lock the seat for the whole checkout: checkout is minutes, so thousands of transactions sit open while people look for their wallet. One slow payment provider and the database is full of waiting.
> - so mark the seat "held" and have a job clean up: job dies or lags, seats are stuck in a sale where people are begging for seats.
> - charge first, then take the seat: you charge people for seats that went. Take the seat first, then charge: server dies in between and you don't know if they paid.
> - hold runs out at 10:00, the bank says yes at 10:02, someone else took the seat at 10:01. This is THE case. I want to see it walked through second by second in the design.
> - payment call times out: did it charge? Not rare. 20,000 orders x 0.5% (guess) = 100 of these per big event.
> - put a queue page in front but don't check at the booking side: people share the deep link and walk around it.
>
> What has gone wrong for real:
> - Eras: passcode checks failing cost fans tickets that were already in their cart ([1]). Berchtold told the Senate that bot traffic was 3x anything they'd seen, bots hit the Verified Fan password servers for the first time, and they had to slow and sometimes pause the sale ([10]). Lesson: the gate in front was the weak part, not the seat inventory. And something in the checkout path that fails must not cost you the seats you hold.
> - France 2023: Ticketmaster blamed a third-party provider and paused the whole sale ([9]). So: what happens to 3,300 people with holds when the payment provider is down for five minutes? Their clocks are running.
> - BookMyShow: fans logged out as it opened, came back at the end of a long queue ([8]). Place in line has to survive a disconnect and a server dying.
> - Double-sold seats: fans turned away at Anfield in June 2024, one of them saying about 70 people had the same problem ([11]). Not verified, no cause given. It may well not be a race at all, it can be a seat-map change by the venue. I'd use it for what it looks like at the door, not as evidence of a race bug.
> - FTC complaint, Sept 2025: five brokers, 6,345 accounts, 246,407 tickets, 2,594 events ([12]). An allegation, not a finding. But: a limit per account doesn't stop brokers, it stops one account. I still want the limit because organizers and the law care, and I don't want the doc to claim it is bot defence.
>
> Fatal:
> - one seat, two paid owners. Found at the door, can't be fixed that night.
> - we keep money and there's no ticket, and nobody notices.
> - a paid ticket vanishes.
> - the sale falls over and nobody can buy. But if I must choose, a paused sale beats an oversold one. When we can't be sure about a seat, refuse. That's the consistency choice and I'd say it out loud in the review.
>
> Bad but fixable: charged twice and refunded by itself. Lost place in line. Held seats lost because of OUR fault (that was the Eras headline, so nearly fatal for trust).
>
> Only annoying:
> - seat map a few seconds old: you click a free seat and it's gone. Fine, tell them fast. 5 s old is OK (guess).
> - a dead hold's seat coming back 30 s late (guess).
> - queue position or wait estimate being off.
> - confirmation email minutes late.
> - an authorization that was never captured sitting on a card for days. Stripe: 7 days for ordinary online card payments ([6]). Release it ourselves instead of waiting.
> - queue order not perfectly fair.
>
> Numbers I'd start with, all guesses unless marked: hold 10 min (Hello Interview uses 10, [2]; Ticketmaster UK says it varies with demand, [13]; Ticketmaster's queue pages give 10 min to START shopping, [3]/[4], which isn't the same thing, don't mix them up). Take a hold: p99 under 500 ms. Event page p99 under 300 ms. Join the line p99 under 1 s. Payment: seconds, and minutes if the bank asks for a second step, so whatever we do about the clock has to live with that. Limit 4 to 8 per account per event, set by the organizer. Buying path 99.95% on ordinary days, but a monthly number hides a one-hour sale, so I'd rather state it for the on-sale window. Orders kept 7 years for tax and disputes.
>
> Fairness: everyone in the room when the sale opens gets a random place, everyone later goes to the back. Then being first by a millisecond is worth nothing, which takes away the reason to hammer at 10:00:00. Ticketmaster's AU page says the time you join doesn't set your place, latecomers go to the end ([4]). The US page reads more like first come ([3]), so sources don't agree. Neither says "random" in so many words. I'd pick random; it's taste. Real user should confirm.
>
> Things that smell like edge cases: hold runs out mid-payment. Payment outcome unknown. Provider down during a sale. All seats held but not sold: is it "sold out"? No, half of those may come back, so don't send 900,000 people home yet. Fan double-clicks Pay. Same fan, two tabs or two devices, going over the limit. Server dies between "paid" and "ticket issued". Wants 4 together, gets 3: all or nothing, please. Organizer pauses mid-sale.
>
> What I'd leave out, and why:
> - search and browsing by city or date. Hello Interview has it as a core requirement, I disagree. For an on-sale people come from a link. It's a different system, and the repo has a yelp design. An interviewer may ask for it, so one sentence saying it's out and why. Real user should confirm, it's the cut most likely to be challenged.
> - resale and transfers, own product, own fraud problem.
> - dynamic pricing. Price is fixed when the hold is taken.
> - organizer tools for creating events and seat maps. Assume the event and its seats are loaded before the sale.
> - refunds, cancelled and moved shows. Real, big, and not a race. Only the automatic money-back when WE fail stays in.
> - general admission. It's a counter and not a seat, so the contention looks different. Good follow-up question ("50,000 people, one counter"), one line in the doc.
> - bot detection. We leave a place for it at the entrance to the line. The per-account limit stays.
> - entry barcodes and scanning, emails, promo codes, presale codes, taxes, currencies.
> - more than one region taking orders. One event's seats have one home. Say what happens when that home dies.
>
> Who will object:
> - the interviewer: "where is search?" and "isn't a waiting room overkill?" The 100,000 clicks a second on 2,000 seats is the answer to the second.
> - promoters: letting people in slowly looks like not selling. They'll also want fan-club priority.
> - trust and safety: cutting bot detection. They have the FTC on their side.
> - finance: any answer that ends in "then we refund". Fees, chargebacks, angry fans. I accept a refund as a last resort, not as the plan.
> - whoever is on call: the waiting room runs flat out a few times a month and is idle otherwise, so it breaks when it matters and nobody has practised. If it isn't rehearsed it isn't done. And if it dies, does everybody get in or nobody? Nobody, for the hot event; other events must keep selling.
> - accessibility: a short timer is hard on people using a screen reader.
>
> Where I disagree with Hello Interview, so you can push back: search as core (above). Fault tolerance listed as out of scope there: here it is the point, since the interesting cases are all crashes and timeouts. And their chosen hold lives in a separate lock store with a timeout, with "one succeeds, the other is refunded" when it runs out mid-payment. That's a mechanism so I leave it to the design, but it shouldn't be the default just because it's the known answer: the hold and the sale then live in two places that can disagree.
>
> Hard to undo later: event, seat and order IDs once they are in links and receipts; how seats are divided up over storage (by event is the obvious cut, and it makes the hot event one hot spot); a promise about fairness once it's public.
>
> Open for the rounds: 1M or 10M. How long a sale should take. Does the hold clock stop while the bank is answering. Pick your own seats, or "best available", or both (pick your own is what I'd start with; best available fights less). Whether slow/pause/resume is a requirement of its own or part of another row.

### F6
Question: Is this restatement right? For one event at a time, far more fans arrive at once than there are seats. Each waits in a line, is let in when their turn comes, picks seats that are free, holds them for a few minutes, pays, and owns them. Three things make it hard, and none is data size or an average rate (23 tickets a second on the busiest day on record, [1]). The hold outlives any one request or transaction. The payment happens at a company we don't control, which can answer late, twice or never. And the crowd has to be let in at a pace the seats can stand. Most fans get nothing, so being told so honestly is part of the product. `design_docs/delivery-service/requirements.md:10` already covers two buyers and one unit of stock, inside one transaction that ends with the request, so this design spends its depth on the hold, the payment and the line.
Default: yes.
Asked: 12/29/26
Answer: "Yes, with two fixes." (12/29/26)

> - "For one event at a time" should be "for each event": a tour opens many dates together, and each event is its own crowd with its own line.
> - "The busiest day on record" is wrong. [1] says the most tickets sold for one *artist* in a day, 2M. The whole platform averages 646M / 365 = 1.77M a day ([5]). Say "23 tickets a second, averaged over the day one artist sold 2 million".
>
> On delivery-service, agreed. It counts interchangeable units, takes no payment, and is done within the request. Here each seat is its own thing, but that is the easy part, so don't spend a deep dive on it.
>
> Basis: [1], [5], `design_docs/delivery-service/requirements.md` (NFR1, LLD1, out of scope). Confidence: high.

### F7
Question: You leave search out, and [2] has "search for events" as one of its three core requirements. This decides what the system is. Which one do you want?
Options: (a) no search: fans arrive by a link to an event; costs a question from any interviewer who knows [2], and one of the best-known halves of this problem goes unpractised; (b) search by words, city and date as one of the five FRs: costs a row, a latency bar and part of 1,500 words, for a part that never meets the on-sale crowd; (c) no search, but fans can list the events of one artist or venue: costs a thin row that changes nothing in the design.
Recommendation: (a). `design_docs/yelp/requirements.md` already has search under a latency bar, and nothing about a sale depends on it.
Asked: 12/29/26
Answer: "(a), no search. My real reason is that search changes no decision about a seat, a hold, a payment or the line. The RFC has 1,500 words and two deep dives, and I want both on the hold against the payment and on the line; a search row with a latency bar would take words from one of them. The user also signed a search design today (yelp FR1, NFR1 to NFR3), so a second one teaches little." (12/29/26)

> What I accept losing: anyone who knows [2] will ask. So put the reason in the out-of-scope sentence, not only the word: "searching for events (fans arrive by a link)". Not (c): a row that changes nothing shouldn't take one of five.
>
> Basis: [2], `design_docs/yelp/requirements.md`, judgment. Confidence: high for the design, medium for interview practice. Real user should confirm. If they mainly want to rehearse the [2] version of this question, (b) is the honest choice, and I'd then drop 1.1(e) to make room.

### F8
Question: The pages differ from your dump in four places. (1) [1] itself says "it usually takes us about an hour to sell through a stadium show", so your hour has a source. (2) [1] says fans buy 3 tickets each on average, not 2.5, so 50,000 seats are 16,667 orders. (3) [3] doesn't read as first come: it says that without the waiting room "the queue would order on a first-come basis", which bots would win. So [3] and [4] agree, though neither says "random". (4) [3]'s "a few hundred people" at once doesn't fit [1]'s hour: 500 people for 5 minutes each, half of them buying 3, sell 2.5 seats a second, which is 5.6 hours for 50,000. Do you correct them?
Default: use [1]'s hour and 3 tickets; drop the claim that [3] and [4] disagree; settle how many shop at once in round 2.
Asked: 12/29/26
Answer: "I correct all four." (12/29/26)

> 1. One hour, [1]. No longer a guess.
> 2. 3 tickets each, so 16,667 orders. 98% still go home empty: 1 - 16,667 / 1M = 98.3%.
> 3. I misread [3]. It agrees with [4].
> 4. Your arithmetic is right: 500 / 300 s x 0.5 x 3 = 2.5 seats/s, and 50,000 / 2.5 = 20,000 s = 5.6 hours. My number at one hour becomes 13.9 seats/s = 4.6 orders/s = 9.3 people let in a second = about 2,800 shopping at once.
>
> One warning for round 2: [1]'s "around 40% of invited fans actually show up and buy" is the share of *invited* people, no-shows included. It isn't the share of people let in who buy, so my 50% is still a guess.
>
> Basis: [1] and [3] re-read, arithmetic. Confidence: high on 1 to 3, medium on the 2,800 because of the 50% and the 5 minutes.

### F9
Question: The plan has no round for four coverage rows and gives each a default. Why now: a design exercise with no live system. Existing state: greenfield, and each event's seats and prices are loaded before its sale. Blast radius: the callers are the app and website, the operator's tool, and the payment provider's callbacks. Operations: left to the RFC, with metrics for tickets sold a minute, people shopping, holds, payments without an outcome, and an alert on any payment with no order. Any objection?
Default: none.
Asked: 12/29/26
Answer: "No objection, two additions. The payment provider is also something we call, not only a caller, and its outage is our outage ([9]). And add one alert: people are waiting, seats are free, and nothing has sold for a minute (guess), because that is the failure fans see first." (12/29/26)

> Basis: [9], judgment. Confidence: high.

## Round 1 of 3: Problem and core behavior

### 1.1
Question: Five things callers do come out of your dump: (a) see an event's free seats; (b) wait in a line and get a turn; (c) hold seats; (d) pay for them and own them; (e) an operator slows, pauses and resumes a sale. Are these the five FRs?
Default: yes. The per-person limit goes inside (c), reading one's order afterwards goes inside (d), and organizer tools stay out.
Asked: 12/29/26
Answer: "Yes, these five. Each has a caller doing something, and each changes the design. For (e), write "sets how many fans may shop at once, and pauses and resumes the sale", so that "slow" has a meaning you can test." (12/29/26)

> Basis: judgment; [1] and [10] for sales being slowed and pushed back. Confidence: high.

### 1.2
Question: When does an event have a line?
Options: (a) always, as one rule: each event has a number of people who may shop at once, and whoever arrives while it is full waits, so a quiet event's line is empty and nobody sees it; costs a check on every entry, even at small events; (b) only when an operator turns it on, as [2] has it; costs a sale that falls over when nobody expected the crowd; (c) for every event from a fixed time before its opening until it calms down; costs a second set of rules for when it ends.
Recommendation: (a).
Asked: 12/29/26
Answer: "(a), always. The sale that hurts is the one nobody flagged, and a line that runs every day is one we know works." (12/29/26)

> What I accept losing: the line becomes something every sale depends on, quiet ones too. That pulls against my frame, where I said a broken line shuts the hot event while others keep selling. So with (a) I need a promise in round 2: trouble in one event's line doesn't stop any other event's sale.
>
> Basis: judgment. [2] has (b) and [3] implies something like (c). Confidence: high.

### 1.3
Question: Who goes first? [4] says the time you join the waiting room doesn't set your place and latecomers go to the end, and [3] says why: ordering by arrival is a race that bots win.
Options: (a) everyone waiting when the sale opens gets a random place, and later arrivals queue behind them in order of arrival; costs the fan who came an hour early nothing for it; (b) by arrival from the start; costs a race at the moment the waiting room opens, which rewards bots and hammers the entrance.
Recommendation: (a), checked by comparing places with arrival times: there is no relation.
Asked: 12/29/26
Answer: "(a), random among those waiting at the opening, then by arrival. What I accept losing: the fan who came early gets nothing for it, and someone with 1,000 accounts gets 1,000 draws, so the doc mustn't call this bot defence." (12/29/26)

> Add one rule, or the draw can be gamed: a place is drawn once. Refreshing, leaving and coming back never gets a better one.
>
> Basis: [3], [4]; [12] for the accounts. "Random" is my reading, since neither page says it. Confidence: high. Real user should confirm, it's a public promise about fairness.

### 1.4
Question: What is a turn, and what ends it? [3] and [4] give a person 10 minutes to begin shopping. If a turn never ended, the number shopping at once would fill with people who walked away.
Default: one place in line per account per event, on any number of tabs or devices. The place survives a refresh, a lost connection and a new sign-in. The line shows how many are ahead. A turn lasts 10 minutes to hold seats, then as long as the hold lasts, and ends early if the fan buys or leaves. A fan who misses their turn goes to the back of the line.
Asked: 12/29/26
Answer: "Yes, with one hole to close. As written, a fan can hold, give up, and hold again forever, and never leave." (12/29/26)

> - The 10 minutes to choose start with the turn and never restart.
> - A fan who gives up a hold goes back to whatever is left of those 10 minutes. If nothing is left, the turn is over.
> - So a turn is at most 10 minutes plus one hold. A hold that runs out ends the turn too.
>
> A place needs a signed-in account, which is stricter than Ticketmaster, whose advice is one device and one browser ([3]). It's what makes a place survive a lost phone.
>
> For round 2: after an hour in line many people will have walked away. If 30% of turns go to nobody (guess), the average stay goes from 5 minutes to 0.3 x 10 + 0.7 x 5 = 6.5, so 23% fewer people get in per minute, and only 70% of those are there to buy. Sales run at 0.77 x 0.7 = 54% of the plan, and the hour becomes about 1.9 hours. Ask me then whether an unused turn should end sooner than 10 minutes.
>
> Basis: [3], [4], arithmetic, judgment. Confidence: high on the rules, low on the 10 minutes.

### 1.5
Question: How does a fan choose seats? You said "pick your own" is where you'd start, and that "best available" fights less.
Options: (a) pick exact seats on a map; costs many clicks on the same good seats, so some fans hear "just taken" several times; (b) ask for a number of seats in a price section and get the best ones together; costs the fan the choice, and gives the design a search for adjacent seats; (c) both; costs a second path through the hardest part of the design.
Recommendation: (a). It is what [2] has, and it puts two fans on the same seat, which is the case worth designing for.
Asked: 12/29/26
Settled by: SO1, the user
Answer: "Decided by the user, as you relayed it on 12/29/26: exact seats. What follows:" (12/29/26)

> - A hold names exact seats. The system never swaps in others, even equally good ones: the fan gets the seats they clicked or hears which were taken (1.6).
> - Two fans on the same seat is the normal case, not the rare one. At the opening about 2,800 people come in together and want about 8,300 seats, mostly the same good ones (2,000, guess), so most fans hear "just taken" at least once in the first minute.
> - How old the seat map may be now matters to the fan, because they click on what it shows. It needs a number in round 2.
> - No search for adjacent seats, and no rule against leaving a single empty seat between two groups.
>
> Check of my other answers: no change. 1.6, 1.10 and 1.11 already assumed exact seats, and so did the rest. The only text that didn't was in this answer, a line keeping "best available" as a fallback, and it's gone.
>
> This doesn't settle general admission or standing places. Reserved seats only is still my default. Real user should confirm it.
>
> Basis: the user's decision, relayed; arithmetic on F8's numbers. Confidence: high.

### 1.6
Question: What are the rules of a hold?
Default: a fan holds up to the event's limit in one go, all of the seats asked for or none; they learn at once which seats were taken; they have one hold at a time per event and can give it up early, and then its seats are free again; a hold can't be renewed or extended by the fan. How long it lasts is round 2.
Asked: 12/29/26
Answer: "Yes to all of it. Three clarifications:" (12/29/26)

> - To change seats, a fan gives up the hold and takes a new one, and may lose the old seats. Swapping in one step isn't worth its complexity.
> - Asking again for seats you already hold gives you your own hold back, not "taken". Otherwise a fan whose connection dropped is told they lost seats to themselves. It's a candidate edge case.
> - "Can't be extended by the fan" is right. Whether *we* extend it, for a pause or a payment in flight, is 1.9 and round 2.
>
> Basis: judgment. Confidence: high.

### 1.7
Question: What does the per-person limit count? [12] is about accounts created to get round such limits, so the limit can only promise something about one account.
Default: an account's seats held plus seats bought for that event never pass the limit the organizer set, at most 8 (guess), however many tabs, devices or orders. The doc says "account", never "person".
Asked: 12/29/26
Answer: "Yes. Add that seats whose payment has no known outcome yet count as held, so a fan with a hanging payment can't go over by trying again. And yes to "account", never "person"." (12/29/26)

> Basis: [12] for accounts, judgment for the 8 (guess). Confidence: high on the rule, medium on the 8.

### 1.8
Question: What happens when a fan pays?
Default: the fan pays the price shown when the hold was taken. If the card is declined they keep the hold and can try again until it ends. On success they have an order that lists their seats, which they can read at any time afterwards, and that order is what "own" means here. They also use it to find out what happened when the connection dropped during payment.
Asked: 12/29/26
Answer: "Mostly yes. Three things are missing, and the first two matter:" (12/29/26)

> - A fan is told "paid" only once the seats are theirs for good. Until we know, the order says "we're checking". Never "paid" and then "sorry".
> - One payment attempt at a time per hold. While one has no known outcome, the fan can't start another with a second card, or we have built a double charge. It costs a fan who sits and watches "we're checking" and can do nothing.
> - The price is the full total, fees included.
>
> Basis: judgment. [7] makes a repeat of the *same* attempt safe, but a second card is a new attempt, so it doesn't help there. Confidence: high.

### 1.9
Question: What does pausing a sale do? In France the sale stopped with people's seats stuck in their carts ([9]), and during the Eras sale fans lost carted tickets ([1]).
Options: (a) a pause only stops letting people in; those already in go on choosing and paying; costs up to 20 minutes of sales after someone hit pause; (b) a pause also stops new holds, and fans who hold seats can still pay; costs fans in their turn time they can't use, unless their clock stops too; (c) a pause stops everything, payments included, and every clock stops with it; costs a second kind of time in the hold's rules, and seats that stay tied up for as long as the pause lasts.
Recommendation: (b), with the turn's clock stopped during the pause.
Asked: 12/29/26
Answer: "(b), but stop the hold's clock as well as the turn's. Your version stops one clock and leaves the other running, and that is the wrong one to leave. During a pause nobody can take a new hold, so a hold that runs out frees a seat nobody can have. It hurts the holder and helps no one. In a case like France, where the likely reason for the pause is that fans can't pay, it would take seats from people through no fault of theirs." (12/29/26)

> - The cost you name under (c), a second kind of time, is already paid once the turn's clock stops.
> - The other cost, seats tied up for the length of the pause, is no cost while nobody may take them. After the resume, seats of fans who walked away come back within one hold's length.
> - Payments stay open, at the price shown at the hold. If the reason for the pause is a wrong price, we honor it for the seats already held, about 8,300 at 3 each. I accept that.
> - Pausing before the opening delays the opening. The random draw happens when the sale really opens.
> - People in line keep their places, and new ones can still join at the back.
>
> (a) isn't a separate choice: setting the number of shoppers to zero already does it.
>
> Basis: [9], [1], judgment. Confidence: high on stopping both clocks, medium on leaving payments open. Real user should confirm the second.

### 1.10
Question: When is an event "sold out", and what are the people in line told?
Default: only when every seat is sold. While the rest are held, a fan in their turn sees that nothing is free right now and that some seats may come back. When the last seat is sold, everyone in the line is told and the line ends.
Asked: 12/29/26
Answer: "Yes on "sold out", plus one rule: a turn starts only while at least one seat is free. Otherwise, near the end, we call people in to look at nothing, burn their 10 minutes and send them to the back. They're better off keeping their place and reading "all seats are held, some may come back"." (12/29/26)

> What I accept losing: the line now has to know roughly how many seats are free. A party of four may also be let in to find one seat.
>
> "Sold out" is then final, because cancellations and refunds are out. A seat whose payment is still unknown isn't sold, so it keeps the line open.
>
> Basis: judgment. With about 8,300 seats held and half of them coming back (guess), thousands of seats sell after the first "nothing free". Confidence: high.

### 1.11
Question: Do people still in the line see which seats are free? [2] puts fans in the queue before they can see the seat map.
Options: (a) no: the live seats are shown only in a turn, or when there is no line; costs waiting fans any idea of what is left; (b) yes; costs a live map read by 1 million people, and shows them seats they can't take.
Recommendation: (a), with FR1 saying so.
Asked: 12/29/26
Answer: "(a), with two changes." (12/29/26)

> - One rule and no exception: free seats are shown only in a turn. On a quiet event the turn starts at once, so "or when there is no line" can go. Two rules would mean a page that changes behavior at the moment the crowd arrives. It costs a fan having to sign in to see free seats, even at a quiet event.
> - The line shows the fan's place and roughly how many seats are unsold. It's one number per event, not a live map. Someone at place 400,000 for 50,000 seats should be able to go home, and their place alone doesn't tell them that. Drop this first if FR2 gets too long.
>
> FR1 could then read: "Anyone can open an event's page; a fan in their turn also sees which of its seats are free." The page itself (date, venue, prices, plain map) needs no turn and no sign-in.
>
> Basis: [2] for the gate before the map, judgment for the rest. Confidence: high on the gate, medium on sign-in to look and on showing seats left, which promoters may dislike. Real user should confirm those two.

### 1.12
Question: You put out: search, general admission, resale and transfers, dynamic pricing, creating events and seat maps, refunds for cancelled or moved events, bot detection, entry barcodes and scanning, emails, promo and presale codes, taxes and currencies, and orders in more than one region. Should these go out too: sign-in; changes to an event's seats or prices once its sale has opened ([11] shows what those do at the door); a fan cancelling an order; card disputes; places in line for a disability or a fan club; the loss of the whole region?
Default: yes, all of them.
Asked: 12/29/26
Answer: "Yes, all of them out, with notes:" (12/29/26)

> - Changes after the opening: write it as something we rely on, "an event's seats and prices don't change once its sale opens". [11] is two separate complaints, seats that were changed and seats sold twice, with no cause given for the second. Cite it only for the first.
> - Loss of the region: out. This narrows my frame, where I said "say what happens when that home dies". I now mean a machine or a zone, which must be in, in round 2, as in the other two designs.
> - Places for a disability or a fan club: out of this design, but a real launch would need an answer on accessible seating, so say "left out", not "not needed".
> - Add one: telling a fan by email or text that their turn has come. The turn shows only on the open page, which is why a missed turn has to be cheap for us and clearly announced in advance.
>
> Basis: [11], the scope of yelp and delivery-service, judgment. Confidence: high.

## Round 2 of 3: Scale, failure and correctness

### 2.1
Question: How big is the crowd? [2] designs for 10 million at one event, [8]'s Mumbai sale had 6.5 million a show, [9]'s had over 1 million, and you'd start at 1 million. Your argument that only the line grows with it holds: at one check every 10 seconds, 1 million waiting is 100,000 checks a second and 10 million is 1 million a second, while the booking side sees only those let in.
Options: (a) 1 million at the biggest event, 5 million over all events; costs an interviewer's "what about 10 million?"; (b) 10 million at one event; costs a line at least ten times bigger, on a number [2] gives without a source.
Recommendation: (a), with the RFC showing in one line what 10 million changes.
Asked: 12/29/26
Answer: "(a), 1 million at one event and 5 million over all events. What I accept losing: [8]'s sale was 6.5 million a show, so our number is well under the worst public case, and the RFC should say so in the line about 10 million." (12/29/26)

> A bad system could pass "1 million waiting" if they all drift in over half an hour. Add the shape: half of them join in the last minute (guess), which is 500,000 / 60 = 8,300 joins a second.
>
> Basis: [2], [8], arithmetic. Confidence: medium. Real user should confirm 1 million.

### 2.2
Question: How fast must a sale go? "Sold out in an hour" depends on what fans do, so a system can fail it with nothing wrong, or pass it by luck. What the system controls is how many fans can shop at once with every other row still holding. By your no-show arithmetic, one hour needs about 5,200 at once; 2,800 needs nobody to miss their turn.
Default: the row is "5,000 fans shopping at once at one event", which sells 50,000 seats in about an hour, and the operator can set less. For the whole platform: 50 such events at once, about the size of a tour ([1] has 47 dates in a day), so 250,000 shoppers and about 230 orders a second.
Asked: 12/29/26
Answer: "Yes to 5,000 fans shopping at once as the row, and to 50 events at once. I checked the hour: 5,000 / 390 s x 0.7 x 0.5 x 3 = 13.5 seats a second, so 50,000 in 62 minutes. Two fixes, because a bad system passes the row as worded:" (12/29/26)

> - 5,000 idle fans would satisfy it. "Shopping" has to mean the real mix: looking at the map, trying to hold, paying.
> - A system that lets the next group in only every 5 minutes would also satisfy it, and sell at half speed. Add: while people wait and a seat is free, a freed place is filled within 10 seconds (guess).
>
> Don't write "sells out in an hour" anywhere. That arithmetic ignores the end of a sale. When nothing is free, about 8,300 seats are held; if half come back each round, and a round takes up to 10 minutes, it takes 4 rounds, up to 40 minutes, to get under 1% unsold (8,300, 4,150, 2,075, 1,040, 520).
>
> 50 events is a ceiling I can defend: [1] had 47 dates in one day, not in one second. It also means about 231 payments a second at the provider, which has to be agreed with them in advance.
>
> Basis: [1], arithmetic. Confidence: high on the shape, low on the 5,000, since it rests on three guesses (30% no-shows, half buy, 5 minutes). Real user should confirm 5,000 and 50.

### 2.3
Question: How long does an unused turn last? You asked for this one. [3] and [4] give 10 minutes to begin shopping.
Options: (a) 10 minutes, as now; costs 37% of the shopping places if 30% of fans have walked away; (b) a fan has 2 minutes to say "I'm here", then the full 10 to choose; costs a second clock, and a place for the fan who stepped away for 3 minutes; the hour then needs about 3,300 shoppers instead of 5,200.
Recommendation: (a), because the operator can already raise the number of shoppers, which buys the same pace with no new rule.
Asked: 12/29/26
Answer: "(a), one 10-minute clock. It works like overbooking a flight: 5,200 places with 46% of the place-time held by nobody is the same 2,800 people fighting over seats, so there are no more "just taken" answers than planned." (12/29/26)

> What I accept losing: it stops working when no-shows are very common. At 70%, 5,000 places sell the stadium in 3.1 hours instead of one, while (b) would still take 1.1. So count the turns that end without one attempt to hold, and let that number decide whether the second rule earns its place later.
>
> Basis: arithmetic, [3] and [4] for the 10 minutes, judgment. Confidence: medium.

### 2.4
Question: How long does a hold last? [2] uses 10 minutes, and [13] says the real one varies with demand.
Default: 10 minutes, the same for every event, counted from the moment the seats are held.
Asked: 12/29/26
Answer: "Yes: 10 minutes, the same for every event, from the moment the seats are held. Not longer, because of the slow end of the sale in 2.2: every extra minute is added to each round." (12/29/26)

> One addition: a seat counts as free the moment its hold ends. Otherwise a system whose cleanup runs 10 minutes late passes every row we have.
>
> Basis: [2], [13], judgment. Confidence: high.

### 2.5
Question: The hold ends at 10:00, the bank says yes at 10:02. Who has the seats?
Options: (a) the paying fan: a hold does not end while its payment has no known outcome; costs seats that stay tied up while the provider is silent, so it needs a limit; (b) whoever got them: the hold ends on time, and a late yes for seats that have gone is cancelled or refunded, as [2] has it; costs a fan who paid in time, sees "sorry", and is out of the line; (c) nobody can start a payment in the last 2 minutes of a hold; costs a shorter hold for everyone, and still leaves the slow bank to (a) or (b).
Recommendation: (a), with a limit: 5 minutes after the hold would have ended, the system gives up on the payment, the seats go back on sale, and a yes that arrives later is cancelled and never captured. [6] allows that, since an authorization can be cancelled, so finance never sees a refund. What is your limit?
Asked: 12/29/26
Answer: "(a), the paying fan keeps the seats. But I'd count the limit from the start of the payment, not from the end of the hold: **a payment attempt has 5 minutes to get an answer.** A hold ends at 10:00, or when its running attempt ends if that is later." (12/29/26)

> THE case, fan holds at 0:00 and presses Pay at 9:59:
>
> | Time | What happens | Who has the seats |
> | --- | --- | --- |
> | 9:59 | attempt starts, its limit is 14:59 | the fan |
> | 10:00 | hold time is up, but an attempt is running | still the fan; everyone else sees "taken" |
> | 10:02 | bank says yes | the fan, for good. Order says paid, and only then do we take the money |
> | or 10:02 | bank says no | hold is over at once, no second try; the seats are free and the turn ends |
> | or 10:02 | bank asks for a second step | the fan has until 14:59 and the page shows that clock |
> | 12:30 | fan approves in the bank's app | the fan, as at 10:02 |
> | or 14:59 | nothing yet | we give up, write that down, and only then free the seats. Order says failed, you weren't charged |
> | 15:01 | another fan takes the seats | the other fan |
> | 15:30 | the first bank says yes after all | the other fan. The late yes is cancelled and never captured |
>
> Why it's safe with the provider silent: a bank's yes only reserves the money. We take it only after the seats are recorded as sold. So we may give up without knowing the bank's answer.
>
> Three things must hold:
> - Each attempt gets one outcome, once. If the yes and the give-up arrive together, whichever is recorded first wins, and the other does nothing. Callbacks can come twice and out of order ([15]).
> - A late yes never brings an order back, even when the seats are still free.
> - Only payment methods that can be authorized first are accepted, so cards and wallets, not bank debits ([6]). Put it in the out-of-scope line.
>
> Why from the start of the payment. With your version, a payment started at 2:00 that hangs blocks the fan until 15:00, because of the one-attempt rule. With mine it's over at 7:00, and they have 3 minutes to try again. The worst case is the same, just under 15:00.
>
> Why 5. The bank's second step averages over 2 minutes in some tests ([17], a vendor's page, so weak), so 2 or 3 would cut off honest people. One bank-side product allows 10 ([16]), so at 5 we'll turn away a few slow ones. That costs them the seats but no money. At 10, anyone could keep seats for 20 minutes by opening a payment and doing nothing.
>
> What I accept losing: seats sit idle for up to 5 minutes after someone walks away from the bank's page. If 0.5% of payments never answer (guess), that is 83 orders, about 250 seats.
>
> Basis: [6], [14], [15], [16], [17], arithmetic. Confidence: high on the rule, medium on the 5. Real user should confirm the 5 minutes.

### 2.6
Question: The payment provider stops answering in the middle of a sale. At one hour a stadium, 5 minutes is about 1,400 orders, and the clocks of everyone holding seats are running. By 1.9 an operator can pause; does the system wait for them?
Options: (a) it pauses by itself: when payments stop getting answers for 1 minute (guess), every sale pauses as if an operator had done it, and resumes when they work again; costs a false alarm that stops every sale at once, since all share the provider; (b) only the operator pauses; costs seats taken from fans who could not pay, for as long as it takes someone to notice; (c) only the clocks of fans who tried to pay stop; costs a rule per fan, and new fans go on filling seats they can't pay for.
Recommendation: (a).
Asked: 12/29/26
Answer: "(a), it pauses by itself. The two mistakes cost very different things. A false pause delays sales by minutes, with every place, hold and clock kept. A missed one takes seats from people who tried to pay." (12/29/26)

> "No answers for 1 minute" needs work, because a good system would fail it at 3 a.m., when one lost payment is all the payments there are:
> - It triggers when most of at least 20 payment attempts (guess) in the last minute got no answer. A decline is an answer, and so is "needs a second step".
> - It has to be quicker than the 5 minutes in 2.5. At 1 minute, every fan with a running attempt is still safe when the pause starts.
> - It ends once payments have been answered for a minute. Payments stay open during a pause, so holders trying again is one signal, but the system also has to check for itself.
> - It never ends a pause an operator made. An operator can end an automatic one.
>
> What I accept losing: one provider's trouble stops every sale, which is an exception to 2.12. A fan who hasn't pressed Pay and is in the last minute of a hold can still lose the seats before the pause starts.
>
> Basis: [9], judgment. Confidence: high on pausing, low on the 20 and the minute. Real user should confirm that it stops all sales.

### 2.7
Question: Your "no payment kept without a ticket" had 15 minutes to settle. From when?
Default: every payment attempt ends, within 15 minutes of its start, either as a paid order or with the money released, and never with both or neither. While the provider itself is down, the 15 minutes count from its return. "Kept" covers an authorization as well as a charge, and a refund counts as a failure of this row unless the provider captured the money against our cancel.
Asked: 12/29/26
Answer: "Split it in two, since they fail differently:" (12/29/26)

> - The answer to the fan: every attempt is paid or failed within 5 minutes of its start, provider up or down, and that never changes afterwards.
> - The money: for a failed attempt it's released within 15 minutes of the start, or of the provider's return if it was down. "Released" means the provider accepted our cancel. When the bank shows it is up to the bank.
>
> And yes, a refund counts as a failure of this row.
>
> A counterexample that worries me: a system that answers "failed" to every payment passes this row perfectly. So one row must also say: a bank's yes that reaches us inside the 5 minutes always becomes a paid order. I'd put it in EC1.
>
> If the final capture is refused after we said "paid", the fan keeps the seats and finance chases the money. We have up to 7 days to capture ([6]).
>
> Basis: [6], [14], arithmetic from 2.5. Confidence: high on the split, medium on the 15.

### 2.8
Question: How old may the seat map be? You said 5 seconds is fine, and in 1.5 that it now matters more. At the opening rush your 8,300 seats go in about a minute, 140 a second out of about 2,000 good ones: a map 5 seconds old shows about 700 seats that have gone, a third of the good ones; at 1 second it is 140, or 7%. After the rush, 14 seats a second go and the age hardly matters. The whole map is small: 50,000 seats at 2 bits are 12.5 KB, so 5,000 shoppers cost 100 Mbit/s at 5 seconds and 500 Mbit/s at 1.
Options: (a) 5 seconds; costs many "just taken" answers in the first minutes; (b) 2 seconds; costs 2.5 times the reads; (c) 1 second; costs 5 times.
Recommendation: (b), for 99% of the maps shown. The line's numbers may be 10 seconds old.
Asked: 12/29/26
Answer: "(b), 2 seconds, and the line's numbers may be 10 seconds old." (12/29/26)

> A person also needs time to choose, say 5 seconds (guess), so what counts is map age plus that: 10 seconds at (a), 7 at (b), 6 at (c). Going from 5 to 2 removes 30% of the staleness. Going from 2 to 1 removes another 14% for double the reads. At 2 seconds it's 250 Mbit/s an event, 12.5 Gbit/s for 50.
>
> A small correction: at 140 seats a second, 2,000 good seats are gone in 14 seconds, not a minute. After that people fight over the next best, so the argument still holds.
>
> Basis: arithmetic on your numbers. Confidence: medium.

### 2.9
Question: Latency. You gave p99 bars of 500 ms for a hold, 1 second to join the line and 300 ms for the event page. Which of them binds? The hard moment is the opening: 5,000 fans let in together, all clicking within about 10 seconds (guess), is 500 hold attempts a second at one event and 25,000 a second if 50 events open in the same second.
Default: one bar binds: 99% of hold attempts are answered within 500 ms at the server, the opening rush included, whether the answer is yes or "just taken". Joining the line and opening the page are left to the design. Do 50 events really open in the same second?
Asked: 12/29/26
Answer: "Yes, the hold is the bar that binds: 99% answered within 500 ms, the opening included. Yes to 50 openings at once as the test. I believe tours tend to open at a round hour in each time zone (guess), so many do share a second. 500 attempts a second at each event is the number that matters, because the events share nothing." (12/29/26)

> Two additions:
> - **Measure it for each event and each minute.** Averaged over everything, a system can fail one stadium's whole opening and still show 99%. The same goes for 2.8 and 2.14.
> - Add a second bar: 99% of orders show the provider's answer within 5 seconds of it arriving (guess). By 1.8 the fan can do nothing while it says "still being checked", and without a bar a system may leave them there for minutes.
>
> Basis: judgment, [1] for many dates in a day. Confidence: high on the way of measuring, medium on the 500 ms, low on the 5 seconds.

### 2.10
Question: What must survive a crash? In the frame, a paid ticket lost is fatal, and a place in line or a hold lost by our fault is "nearly fatal for trust". That was the headline in 2022 ([1]), and [8] has fans thrown to the back.
Options: (a) paid orders, holds and places in line all survive the loss of any one machine or zone; costs a copied write for each of 1 million joins, about 560 a second over 30 minutes and perhaps 8,000 a second in the last minute if half join then; (b) orders and holds survive, and a lost line is drawn again; costs fans their place on the day everyone is watching; (c) only orders.
Recommendation: (a).
Asked: 12/29/26
Answer: "(a). Word it as "whatever a fan or an operator has been told": held, paid, your place, paused. That covers two things your list misses:" (12/29/26)

> - The operator's settings. If a restart forgets the pause, the sale starts selling again on its own.
> - Fans who joined before the opening have no place yet, but if their joining is lost, the draw makes them latecomers.
>
> A place can be checked with one sentence: once a fan has been shown how many are ahead, that number never goes up, unless they miss their turn.
>
> (a) costs less than it looks: 8,300 small writes a second, for one minute, on something that splits by event.
>
> Basis: [1], [8], arithmetic. Confidence: high.

### 2.11
Question: A machine or a zone is lost in the middle of a sale. How soon must it sell again, and what happens to the clocks meanwhile?
Default: turns, holds and payments work again within 1 minute (guess, the same bar as `design_docs/yelp/requirements.md` NFR5). When the system can't be sure that a seat is free, it refuses the hold, as `design_docs/delivery-service/requirements.md` NFR1 does. The clocks don't stop for that minute, because one minute of 10 is not worth a rule.
Asked: 12/29/26
Answer: "Yes, 1 minute, and refuse when unsure. "We can't tell right now, try again" is a third answer beside "held" and "taken". Never say "taken" for a seat we aren't sure about." (12/29/26)

> Yes to not stopping the clocks, though it goes against my own frame, where seats lost by our fault were nearly fatal. The size is what changes my mind. At most a tenth of 2,800 shoppers are in the last minute of a hold, so up to 280 an event, and those who pressed Pay are covered by 2.5. It takes a lost zone during a sale. The 2022 failure went on far longer than a minute.
>
> Basis: yelp NFR5, delivery-service NFR1, arithmetic. Confidence: medium.

### 2.12
Question: In 1.2 you asked for a promise that trouble in one event's line doesn't stop another event's sale. How would you check it?
Default: with 1 million fans on one event, a quiet event's holds stay inside 2.9's bar and its fans are let in as usual. If one event's line stops working, nobody new gets a turn there, those already in their turn go on, and every other event sells as before.
Asked: 12/29/26
Answer: "Yes to both checks. Also check it for the seats and not only the line: 5,000 shoppers at one event don't slow holds or maps at another. A part that all lines share, if the design has one, falls under 2.11's minute. The one exception is 2.6, where the provider's trouble pauses every sale." (12/29/26)

> Basis: judgment. Confidence: high.

### 2.13
Question: What about a fan who goes around the line, with a shared link to the seat map or a script that calls "hold" directly? [2]'s booking service checks this, and [1] and [10] say the gate was the weak part.
Default: a hold or a look at the seats without a turn is refused, however it is called, and a turn works only for the account it was given to.
Asked: 12/29/26
Answer: "Yes, and the system decides it, not the page, so a turn that has ended is refused too. It doesn't need its own row. One phrase in FR2 does it: "whatever link or script they use"." (12/29/26)

> Basis: [2], [10]. Confidence: high.

### 2.14
Question: How do fans learn about their turn? The random draw happens at the opening, for 1 million people at once.
Default: within 10 seconds of the opening every waiting fan sees their place, and within 10 seconds of a turn starting its fan's open page says so, so at most 10 seconds of the 10 minutes are lost.
Asked: 12/29/26
Answer: "Yes, for 99% of fans with the page open, since we can't promise anything to a phone with no signal. The first 5,000 need it most, and the 900,000th could wait a minute, but one number is simpler, and it equals the 10-second check we already count." (12/29/26)

> Basis: arithmetic (1 million every 10 seconds is 100,000 a second). Confidence: high.

### 2.15
Question: Do the five FRs drafted from round 1 say what you meant, and would two builders read them the same way?
Asked: 12/29/26
Answer: "FR1 is fine. FR2 has two serious holes, FR3, FR4 and FR5 smaller ones." (12/29/26)

> **FR1.** Fine, if "free" means neither sold nor held now, with ended holds counted as free.
>
> **FR2.** Four problems, and the first two are serious:
> - As written, a newcomer who arrives when a place is open is let in ahead of the people in line.
> - As written, a fan who asks before the opening is let in, since seats are free and nobody is shopping.
> - "Shopping" can mean "choosing" or "in their turn, holding and paying too". I mean the second.
> - It's missing one place per account, that a place is kept, what a missed turn does, and sold out.
>
> My version: "A signed-in fan can ask to buy and gets one place per account in the event's line, at random among those waiting when the sale opens and by arrival after that, and keeps it unless they leave or miss their turn, which sends them to the back. While the sale is open and a seat is free, the front of the line gets the next turn whenever fewer fans are in theirs than the event allows, and nobody sees or holds seats without a turn, whatever link or script they use. The line shows how many are ahead and roughly how many seats are unsold, until all are sold."
>
> It's long. If you need words, cut "roughly how many are unsold" first.
>
> **FR3.** It doesn't say how long a hold lasts, so one builder puts it inside the 10 minutes and another after them. It also doesn't say what giving up does to the clock. My version: "A fan in their turn has 10 minutes to hold exact seats picked on a map, all they ask for or none, up to the event's limit on what one account may hold and buy. A hold lasts 10 minutes from when it is taken, and giving it up early doesn't restart the first 10."
>
> **FR4.** "Failed" can mean a declined card or a lost order. A decline at minute 3 isn't a failed order. My version: "A fan can pay for the seats they hold, one attempt at a time and again after a decline while the hold lasts, at the full price shown when they took them. Their order, readable at any time, says paid once the seats are theirs for good, failed once they can't be, and still being checked until then."
>
> **FR5.** Two gaps. Lowering the number doesn't end anyone's turn, and 0 lets nobody new in. "Every fan's clock" might be read to include the 5 minutes of a payment, which keep running. My version: "An operator can set how many fans may be in their turn at once at an event, without ending anyone's turn, and can pause and resume its sale: during a pause no turn or hold starts or runs out, payments stay open, and a sale that hasn't opened waits."
>
> **Problem Statement.** Add to out of scope: payment methods that can't be authorized before they are charged.

### 2.16
Question: What does one row promise while another row's failure is going on?
Asked: 12/29/26
Answer: a table of eight situations. (12/29/26)

> | Situation | What each row promises |
> | --- | --- |
> | Pause while a payment hangs | The 5 minutes keep running. An answer counts as usual. If we give up, the fan keeps the hold, because no hold ends during a pause, and may try again. |
> | Provider down when a hold ends | If Pay was pressed, the attempt carries the hold for up to 5 minutes, and the pause starts within about 1. If it wasn't pressed, the hold ends unless the pause has started. |
> | Provider down, attempt given up | The order says failed after 5 minutes. The money waits for the provider's return, then has 15 minutes. |
> | Zone lost during the opening draw | The draw happens once. Nobody who has seen a place gets another one. Fans who haven't seen theirs wait up to a minute longer. |
> | Zone lost while a hold request is being answered | The fan asks again and gets their own hold back, or a clear "taken". |
> | Zone lost and payments go quiet for a minute | It may set off the automatic pause. Harmless, since it only stops clocks. |
> | Provider back while an operator's pause is on | Stays paused. |
> | Last seats waiting on a hanging payment | Not sold out. The line stays open, at most 5 minutes for each such attempt. |

### 2.17
Question: Which five NFRs and five edge cases would you defend?
Asked: 12/29/26
Answer: the two lists below. (12/29/26)

> NFRs:
> 1. **One owner per seat.** As drafted, the account limit included.
> 2. **No lost money.** Every payment attempt is paid or failed within 5 minutes of its start and never changes after. A failed one's money is released within 15 minutes of the start, or of the provider's return, and never by a refund.
> 3. **Scale.** 1 million waiting at one event, half joining in the last minute, 5 million in all. 5,000 fans in their turn at each of 50 events, freed places filled within 10 seconds. One event's crowd or broken line doesn't slow or stop another.
> 4. **Speed and freshness.** At each event, in each minute, for 99%: hold attempts answered within 500 ms, maps at most 2 seconds old, news about the line at most 10 seconds old, orders showing the provider's answer within 5 seconds.
> 5. **Surviving a failure.** After losing any one machine or zone, everything a fan or an operator was told still stands, sales work again within 1 minute, and a hold the system can't be sure of is refused.
>
> Edge cases:
> 1. **Hold time ends while a payment is running.** The fan keeps the seats until the attempt ends, at most 5 minutes from its start. A yes in that time is a paid order; a later one is never charged. Exception to FR3.
> 2. **The provider stops answering.** Every sale pauses by itself and resumes by itself, never undoing an operator's pause. Exception to FR5 and NFR3.
> 3. **Every seat is held but not all are sold.** No turns start, places are kept, and the line says seats may come back.
> 4. **The same request twice** (double click, second device, lost connection). A repeated hold returns the fan's own hold. A repeated payment never starts a second one.
> 5. **A machine or zone is lost during the opening draw.** Nobody shown a place gets a different one, and the rest see theirs within 1 minute. Exception to NFR4.
>
> If one has to go, drop EC3 and put "while a seat is free" in FR2, which already carries most of it. The two deep dives would be EC1 with NFR2, and FR2 with NFR3.
>
> What the user should confirm from this round: 1 million fans (2.1), 5,000 shoppers and 50 events (2.2), the 5-minute payment limit (2.5), and an automatic pause that stops all sales (2.6).

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: "A turn starts only while a seat is free" (1.10) fails near the end, by your own reason for it. Say 2,000 turns are open and one seat comes back: 2,000 fans are called in for one seat, 1,999 of them find nothing, use up their 10 minutes and go to the back of the line.
Options: (a) as it is; costs those fans their place; (b) a turn starts only while more seats are free than fans are choosing (in their turn, holding nothing); costs the line an up-to-date count of both, and a few seats that wait a little longer for a buyer; (c) as it is, but a fan who finds nothing free goes back to the front; costs a second way through the line.
Recommendation: (b). It changes nothing at the opening, with 50,000 seats free, and gives small venues fewer shoppers without a setting, which is what [3] describes.
Asked: 12/29/26
Answer: "(b). Your example is right, and my 1.10 was wrong. I also checked the ratio you picked, one fan choosing for each free seat. By our own guesses, a turn takes 0.7 x 0.5 x 3 = 1.05 seats on average, so one to one is about right and not too careful." (12/29/26)

> The cost is bigger than "a little longer", though. A fan who walked away counts as choosing for 10 minutes, so the very last seats can wait up to 10 minutes for each no-show. That only affects a few seats at the end, and it beats sending 1,999 people to the back.
>
> The two counts may be a few seconds old. Being off by a few turns harms nobody.
>
> Basis: arithmetic on 1.4, F8 and 2.2. Confidence: high.

### 3.2
Question: After a pause, how much time do fans have? Take your 9:59 fan during a provider outage. Their hold time ran out at 10:00, the attempt fails at 14:59, the pause keeps their hold, and the sale resumes: they have 0 seconds to try again. The people the outage hit hardest lose their seats at the moment payments come back.
Options: (a) clocks go on from where they stood; costs those fans their seats; (b) when a sale resumes, every turn and hold has at least 2 minutes left (guess); costs seats held up to 2 minutes longer after each pause, and one more rule.
Recommendation: (b), for pauses only. A lost zone's minute stays as you decided in 2.11.
Asked: 12/29/26
Answer: "(b), for pauses only. My round 2 answer let that fan try again during the pause, which doesn't help while the provider is down. 2 minutes is enough, because they only have to press Pay: after that the attempt has its own 5 minutes." (12/29/26)

> What I accept losing: many short pauses in a row can stretch a hold well past 10 minutes.
>
> Basis: 2.5, judgment. Confidence: high on the rule, medium on the 2 minutes (guess).

### 3.3
Question: NFR5 lets sales stop working for up to 1 minute after a lost zone, while NFR2 ends every attempt within 5 minutes "provider up or down", and NFR4 holds "in each minute". In that minute no system keeps all three.
Options: (a) NFR5's minute is an exception to the times in NFR2 and NFR4: an attempt due to end in it ends when the system is back; costs a fan up to 6 minutes of "still being checked"; (b) the system keeps answering through the loss of a zone; costs a much harder design for a rare minute.
Recommendation: (a).
Asked: 12/29/26
Answer: "(a). One condition: an attempt that was due to end in that minute isn't failed the moment we're back. We ask the provider first. The bank may have said yes while we were down, and the callback may arrive much later ([15]: retries go on for up to three days)." (12/29/26)

> Basis: [15], judgment. Confidence: high.

### 3.4
Question: Your EC5, a zone lost during the draw, adds little to NFR5, which already says that what a fan was told still stands and that sales work again within 1 minute. A case no row covers: two fans ask at the same moment for sets that share a seat, A for seats 1 and 2, B for 2 and 3. With "all or none", a poor design gives both of them nothing, or makes them wait on each other (`trade_offs/ordered-vs-optimistic-locking.md` is about that).
Options: (a) replace EC5 with the overlap: one of them gets all of theirs, the other gets nothing and hears which seats were taken; (b) keep the draw and leave the overlap to the design; (c) drop EC3, which FR2 mostly carries, and keep both.
Recommendation: (a), with the draw as a case the RFC walks through under NFR5.
Asked: 12/29/26
Answer: "(a). The overlap happens at every opening and the lost zone during a draw almost never, so it's the better row. Keep the draw as a case the RFC walks through, and add "having joined" to what NFR5 protects. Before the draw a fan has no place yet, so NFR5 as worded wouldn't cover them." (12/29/26)

> Basis: judgment, 2.10. Confidence: high.

### 3.5
Question: NFR4 has four bars in one row. Which ones would change the design? You had low confidence in "an order shows the provider's answer within 5 seconds", and the page will ask for its order every second or two anyway.
Default: three bars, for 99% at each event in each minute: a hold attempt answered within 500 ms, the map at most 2 seconds old, and an open turn given to the next fan, who is told, within 10 seconds. The 5 seconds and the age of the line's numbers go to the design.
Asked: 12/29/26
Answer: "Partly. I agree on the hold, the map and the open turn. I disagree on both things you dropped, because a bad system now gets through:" (12/29/26)

> - **The provider's answer.** A system that asks the provider once, at the 5-minute mark, passes every row, and every fan stares at "still being checked" for 5 minutes. The page asking us every second doesn't help if we haven't asked. It fits in NFR2 as a few words, 10 seconds instead of my 5.
> - **The line.** With no bar for it, nothing tests the 1 million fans. A system that takes 20 minutes to show people their place passes, as long as the first 5,000 get their turns.
>
> So four bars in NFR4: hold, map, open turn, line. The open turn stays separate from the line. 1% of 1 million is 10,000 fans, so all 5,000 who go first could be in the 1% that failed.
>
> Basis: arithmetic, judgment. Confidence: high.

### 3.6
Question: Your 8,300 joins a second are for one event. With 50 events opening together and 5 million fans, half of them joining in the last minute, it is 2.5 million / 60 = 41,700 a second, each copied to survive a lost zone (2.10), next to 25,000 hold attempts a second. Do you want that as the bar?
Options: (a) yes, all 50 at the same moment; costs machines that stand idle most of the year; (b) 50 on sale at once but 10 opening together; costs a tour that has to stagger its openings, which [1] says happened only as an emergency; about 8,300 to 10,000 joins a second.
Recommendation: (a). Events share nothing, so it costs more machines and no new idea.
Asked: 12/29/26
Answer: "(a), with a condition. Your 41,700 is right, and my 8,300 was one event's number, which I should have said. Two corrections:" (12/29/26)

> - (b) is about 14,500 joins a second, not 8,300 to 10,000, if the biggest event is one of the 10: (1M + 9 x 81,600) / 2 / 60.
> - [1] says some sales were pushed back in an emergency. It gives no start times, so it doesn't show that the 47 opened together. 50 in the same second is our guess.
>
> **The condition: events do share something, the payment provider.** 231 payments a second is the average over the hour. The opening is worse: 2,800 fans present, half of them paying within the same 2 minutes (guess), is 12 a second at one event and about 580 over 50. Stripe's default limits are 25 a second for one kind of call and 100 in all, and it asks for 6 weeks' notice for a large increase ([18]). So "the provider is contracted for our peak" has to be written down as something we rely on, or the 50 is fiction.
>
> There is a way to live with less, and it makes a good minute in the review. At 231 a second, the opening wave leaves (580 - 231) x 120 = 42,000 payments waiting, cleared in about 3 minutes. That fits inside the 5, but only just.
>
> Basis: arithmetic, [1], [18]. Confidence: high on the line's numbers, medium on 580. Real user should confirm 50.

### 3.7
Question: To fit your version of FR2 in one sentence each, the line and the turn became FR1 and FR2, and the event's public page lost its row, since a page of date, venue, prices and a plain map changes nothing in the design. An interviewer may still ask about 1 million people opening it. Is leaving it to the design right?
Default: yes.
Asked: 12/29/26
Answer: "Yes. But don't let it vanish: name it in the out-of-scope line, "the event's public page (date, venue, prices), which anyone can open". [2] starts with viewing events, so a reader will look for it." (12/29/26)

> Basis: [2], judgment. Confidence: high.

### 3.8
Question: The walk-back. `design_docs/ticketmaster/requirements.md` now states everything decided so far, with my recommendations for 3.1 to 3.7 already in its rows. Read each row as someone who has to defend it. Which row is wrong, can't be tested, or would be passed by a bad system? Which guess worries you most?
Asked: 12/29/26
Answer: two rows have holes that matter, NFR2 and NFR4, and nine more need a word. (12/29/26)

> **The two holes that matter**
>
> **1. NFR2 is passed by a system that fails every payment.** C9 in the record says EC1 closes this. It doesn't: EC1 only applies when the hold's 10 minutes pass during a payment. An ordinary payment at minute 3 has no row saying that a yes makes it paid. NFR2 has to say it itself.
>
> **2. NFR4 has no bar for the line, and its "every minute" fails good systems.** The first half is in 3.5. The second is my own rule from 2.9: a quiet event with 3 hold attempts in a minute, one of them slow, scores 67%. It needs a minimum count.
>
> **Row by row**
>
> | Row | A bad system that passes | A good system that fails | Verdict |
> | --- | --- | --- | --- |
> | Problem Statement | | | Good. "1 in 20 can get even one" is better than my 98%, since it needs no guess about 3 tickets each. |
> | FR1 | None | None | Good. Say what follows a missed turn: they can join again at the back. |
> | FR2 | None | None | Define "choosing": in their turn, holding nothing. |
> | FR3 | The 10 minutes restart each time a hold is given up (C3 again) | None | Say "10 minutes in all" and "one hold at a time". "When they pay" could mean pressing Pay, so say "is paid for". |
> | FR4 | Pays and never says which seats | None | It lost "own" and the list of seats. "Again after a decline" misses an attempt that got no answer. |
> | FR5 | Holds the draw during a pause, making fans who join meanwhile latecomers | None | Say that an unopened sale stays closed. |
> | NFR1 | None that also passes the rest | None | Good. The easiest row to defend. |
> | NFR2 | Fails every payment | None | Hole 1. |
> | NFR3 | 5,000 fans who do nothing | One that gets 1 ms slower | Give them something to do: 500 hold attempts a second. Replace "neither slows" with "never pushes another event outside these rows". |
> | NFR4 | A line that updates once in 20 minutes | A quiet event with 3 attempts | Hole 2. |
> | NFR5 | Forgets who joined before the draw | None | Add "having joined". |
> | EC1 | Ignores a yes whose callback got lost | None | Fixed by the new NFR2. Then EC1 can be shorter. |
> | EC2 | None | At 3 a.m., one lost payment is all the payments there are | Needs the minimum of 20 attempts. |
> | EC3 | None | None | Good. |
> | EC4 | None | None | Good. |
> | EC5 | Leaves seat 3 stuck after refusing the second fan | None | Say the refused fan's other seats stay free. |
>
> **The rows I'd change**
>
> - **FR2:** "While a sale is open, the front of the line gets the next turn whenever fewer fans are in theirs than the event allows and more seats are free than fans are choosing (in their turn, holding nothing), and only a fan in their turn can see which seats are free or hold any."
> - **FR3:** "A fan in their turn has 10 minutes in all to pick exact seats on a map and hold them, one hold at a time, all they ask for or none, up to the event's limit per account. A hold ends when it is paid for, given up or 10 minutes old, and its unsold seats are free at once."
> - **FR4:** "A fan can pay for the seats they hold, at the full price shown when they took them, one attempt at a time and again if one fails, and can read at any time whether an attempt is paid, failed or still being checked, and which seats they own."
> - **FR5:** as drafted, plus "and an unopened sale stays closed" after "can still pay".
> - **NFR2:** "**No lost money.** Every payment attempt ends once, at most 5 minutes after its start and 10 seconds after the provider answers the system: as a paid order if the system can get the bank's yes from the provider by then, and otherwise as failed, its money released, never captured and refunded, within 15 minutes of the start or of the provider's return (assumed)."
> - **NFR3:** "**Scale and isolation.** The other rows hold with 1 million fans in one event's line and 5 million in all, half of whom join in the last minute before the opening, and with 50 events opening together, each with 5,000 fans in their turn making 500 hold attempts a second, and trouble at one event never pushes another outside these rows (assumed)."
> - **NFR4:** "**Speed.** At every event, in every minute with at least 100 of them, 99% of hold attempts are answered within 500 ms at the server, 99% of maps shown are at most 2 seconds old, 99% of open turns reach the next fan within 10 seconds, and 99% of fans in the line see a place at most 10 seconds old (assumed)."
> - **EC1:** "The 10 minutes of a hold pass while a payment attempt is running: the fan keeps the seats until that attempt ends, and if it fails they are free at once, as an exception to FR3."
> - **EC2:** "The payment provider stops answering: once most of at least 20 attempts in a minute got no answer, every sale pauses by itself, as in FR5, and resumes by itself once payments are answered again, never undoing an operator's pause, as an exception to NFR3 (assumed)."
> - **EC5:** as drafted, plus "and the others they asked for stay free".
>
> **Too long to say aloud**
>
> FR5, NFR3 and NFR4. In the review I'd say FR5 as "set the pace, pause, resume, and nobody loses time to a pause", and read the rest off the page. Cut in this order: "roughly how many seats are unsold" (FR1), the map bar (NFR4), then EC3 down to its last sentence.
>
> **The guess that worries me most**
>
> 50 events opening together. Not for our own machines, but because it needs about 580 payments a second from a company we don't control, whose default limit is 25 ([18]). The 5 minutes and the 5,000 can be changed on the day of a sale. This one takes a contract.
>
> Basis: the rows read against each other, [15], [18]. Confidence: high on the two holes, medium on my wordings.

### 3.9
Question: Is there anything else, something neither of us has said, that would change this design?
Asked: 12/29/26
Answer: "Four things. Only the first two touch the design:" (12/29/26)

> - **Sign-in is the part we left out and lean on most.** 41,700 joins a second all need a signed-in fan, and [8]'s fans were logged out as the sale opened. Write down that we rely on it for joining only. Once a fan has a place, a turn or a hold, sign-in being down must not take it away.
> - **Trying again can fail because of us.** If an attempt got a yes we never heard, the fan's bank still has the money reserved when they try again, up to 15 minutes later. On a debit card the second try may be declined for lack of funds. I accept it, but the page should say so.
> - **The rows are long.** By my rough count the 15 rows are about 700 words, and the RFC carries them word for word in a budget of 1,500. If they count toward it, half is gone before the design starts. Check how yelp handled that before you accept my longer wordings.
> - **Testing needs a fake provider.** Stripe discourages load tests against its sandbox, whose limits are lower, and suggests imitating it ([18]). One line under operations.
>
> Otherwise nothing.
>
> Basis: [8], [15], [18], 2.5, 2.7. Confidence: high on the first two, medium on the word count.

### 3.10
Question: What should the real user confirm, most consequential first, and what are the three biggest risks?
Asked: 12/29/26
Answer: the two lists below. (12/29/26)

> Exact seats isn't here, since the user already decided it. None of the rest has been approved. Most consequential first:
>
> 1. **No general admission or standing places.** If yes: a ticket is no longer always a seat, and the design needs a second kind of hold that counts places, with a whole crowd on one number.
> 2. **No search.** If in: one FR and one speed bar go to a part that has nothing to do with the sale, and something else must leave, first the operator row (FR5).
> 3. **A fan who pays in time keeps the seats, even when the bank answers late.** If the hold ends on time instead, as in Hello Interview: simpler clocks, but some fans pay and are refunded, and NFR2 and EC1 are rewritten.
> 4. **Only cards and wallets that can be authorized first.** If bank debits too: money is taken before we know the seats are theirs, so refunds become normal.
> 5. **Random places for everyone waiting at the opening.** If by arrival: no draw to build, but the rush moves to the moment the line opens, and bots win it.
> 6. **Provider trouble pauses every sale by itself.** If only a person can pause: fans lose the seats they hold until somebody notices.
> 7. **50 events opening together, 5,000 fans in their turn at each.** If fewer: the same design with fewer machines and an easier contract with the provider.
> 8. **1 million fans at the biggest event, 5 million in all.** If 10 million: the line is ten times bigger, and seats and payments don't change.
> 9. **Sign in and wait for a turn to see free seats, even at a quiet event.** If anyone may look: a live map open to the whole crowd, and a second set of rules.
> 10. **Fans who hold seats can still pay during a pause.** If not: a pause can also stop sales at a wrong price, but it freezes people who are ready to pay.
> 11. **5 minutes for a payment.** If 2 or 3: seats come back sooner and slow bank approvals fail. If 10: someone can keep seats for 20 minutes without paying.
> 12. **10 minutes to choose, 10 minutes to pay, and no check that a fan is still there when their turn comes.** If shorter: a faster sale and more fans who run out of time.
> 13. **The line shows roughly how many seats are unsold.** If not: fans far back wait for nothing, but promoters keep it private. No design change.
> 14. **Small ones:** at most 8 tickets per account, at least 2 minutes left after a pause, no deadline, the name `ticketmaster`. Changing these changes a number or a label.
>
> If the user has time for only four, ask 1 to 4. The others can change later without a new design.
>
> **The three biggest risks**
>
> 1. **We rely on a bank's yes only reserving the money until we take it.** Stripe works this way for cards ([6], [14]). If it's false for a payment method we accept, a yes that comes after we gave up takes money for seats someone else has. Refunds come back and NFR2 fails.
> 2. **We rely on the provider taking about 580 payments a second at a big opening.** If it's false, payments pile up, attempts reach their 5 minutes and fail, and that looks like an outage, so every sale pauses because of our own load. A "too many requests" reply should count as an answer, not as silence.
> 3. **We rely on three guesses about fans: 30% miss their turn, half of the rest buy, and a turn lasts 5 minutes.** If 70% miss their turn, 5,000 turns need 3.1 hours to sell a stadium instead of 1. Nothing breaks, but the promoter thinks it did, and the operator can't go above 5,000, because nothing above it has been tested.

### 3.11
Question: Your walk-back wordings are in the draft, with two additions. EC1 now ends "unless the sale is paused", because "free at once if the attempt fails" and FR5's "no hold runs out during a pause" disagreed about exactly the fan in 3.2. And NFR2 says "ends once" with the 10 seconds in it. The rows are 765 words before these changes, but `/new-design` doesn't count the FR, NFR and EC rows toward its 1,500 words, so length costs readers, not budget. Is every row now one you'd defend?
Default: yes.
Asked: 12/29/26
Answer: "Yes, once two rows are fixed. Your addition to EC1 is right, and so is C11. The length answer settles my worry." (12/29/26)

> **Must fix:**
> - **NFR2.** You wrote "10 seconds after the payment provider's answer". I meant after that answer *reaches the system*. As worded, a lost callback breaks the row unless we ask the provider about every open payment every 10 seconds. At 231 payments a second, each open for a minute (guess), that is about 14,000 open and 1,400 questions a second, to a company whose default is 25 ([18]). Say "10 seconds after the payment provider's answer reaches the system". A lost yes is still safe, because "if the system can get the bank's yes by then" makes us ask before we fail the attempt.
> - **FR3.** Nothing says that buying ends the turn (1.4). A fan who buys 2 of 4 at minute 3 is "in their turn, holding nothing", so FR2 counts them as choosing for 7 more minutes, and one builder lets them hold again while another doesn't. Add at the end: "and buying ends the turn".
>
> **Small, take or leave:**
> - EC3: "Every seat is held but not all are sold" reads as if none were sold. "Every unsold seat is held" is shorter and exact.
> - NFR4: "at least 100 of them" comes before the reader knows what "them" is. "Counting only minutes with at least 100 of the thing measured" is clearer.
>
> The other rows I'd defend as they stand.
>
> Basis: rows read against each other, 1.4, [15], [18], arithmetic. Confidence: high.

### 3.12
Question: Two things you said must be true had no row: F4's payment provider and sign-in, and now the contract for the opening's 580 payments a second (3.6) and "sign-in being down takes nothing away" (3.9). They are things you impose, not things the design derives, so I put them in two Low-level Design Preferences, LLD1 and LLD2. Is that right, and is it all you impose?
Default: yes to both.
Asked: 12/29/26
Answer: "Yes, both belong there, and that is all I impose. No database, cache, queue or language. Two notes:" (12/29/26)

> - **LLD2:** add paying. If sign-in is down and a fan can't pay, they lose the hold anyway. "...but not to keep a place, a turn or a hold, or to pay."
> - **LLD1:** "one provider" is now a real choice, and it's why EC2 exists. A second provider would make EC2 rarer, and costs a second contract and a second set of payments to settle. I'd keep one. Also, 580 payments is at least twice as many calls, since each is authorized and then captured, and [18]'s limits count calls. The RFC should say so.
>
> Basis: F4, 3.6, 3.9, [6], [18]. Confidence: high. Real user should confirm the single provider, together with "cards and wallets only".

## Decomposition

### D1
Question: Is this one piece or several? The line, the seats and the payments could each be designed alone, but every hard case sits where they meet: a turn that ends, a hold that outlives its time because of a payment, a pause that stops both clocks.
Default: one piece, `ticketmaster`, route design, next step `/new-design ticketmaster`.
Asked: 12/29/26
Answer: "Yes, one piece, route design. The pieces share one clock: a pause moves turns and holds together, and a payment can stretch a hold. Split up, each design would leave its hardest case to its neighbor. For depth, take two of the three: the hold against the payment, and the line." (12/29/26)

> `/new-design ticketmaster` comes after the real user has signed, not after this answer.
>
> Basis: EC1, EC2, FR5. Confidence: high.

## Sweep

### S1
Question: G1. When does a sale with seats left end? No row says, and most events never sell out, so the line of such an event would stay open for ever.
Options: (a) a closing time, loaded with the event like its opening time: from then on no turn or hold starts, and fans who hold seats can finish; costs a few words in FR2 and changes nothing in the design; (b) an operator ends it by hand; costs a sale left open by mistake; (c) leave it to the design, with (a) as the default in the record.
Recommendation: (c), because no part of the design would change with it.
Asked: 12/29/26
Answer: "(c), leave it to the design, with (a) as the written default. It is one more time loaded with the event, next to the opening time, and closing the line is something the design already does when an event sells out. FR2 is long enough." (12/29/26)

> What I accept losing: the next stranger will ask again. So the default has to be exact:
> - From the closing time on, no turn and no hold starts, the line closes, and everyone in it is told that sales have ended.
> - Fans who hold seats finish under the usual rules, a running payment included.
> - A pause doesn't move the closing time.
>
> Not (b): a forgotten sale would go on selling seats to a show that is over.
>
> Basis: judgment, EC3. Confidence: high. Real user should confirm, with the small ones.

### S2
Question: C16 to C20. The fresh reader found five places where two rows disagreed, all on the line and the clocks. I believe your earlier answers settle every one, and the rows now say so: FR1 "from the opening on" (2.14) and "join again as a new arrival" (1.3); FR2 has the end of a turn, so a turn lasts as long as its hold (1.4); FR5 stops the clocks and names FR2 and FR3 (1.9, 3.2); NFR5 is an exception to the times in every other row (2.11, 3.3). Did I read any of them differently from what you meant?
Default: no.
Asked: 12/29/26
Answer: "No, you read all five as I meant them. I checked the rows against my own answers:" (12/29/26)

> | Clash | My answer | The row now | Right? |
> | --- | --- | --- | --- |
> | C16 | 2.14: places are seen from the opening | FR1 "from the opening on" | yes |
> | C17 | 1.9, 3.2: both clocks stop, then at least 2 minutes | FR5 | yes |
> | C18 | 1.3: leaving never gets a better place | FR1 "as a new arrival" | yes. Before the opening there is no place yet, so joining again is still one draw |
> | C19 | 1.4: at most 10 minutes plus one hold | FR2's end of a turn | yes. A payment can add up to 5 more (EC1) |
> | C20 | 2.11, 3.3: clocks run on, times slip | NFR5 | yes |
>
> Basis: my round 1 to 3 answers. Confidence: high.

### S3
Question: Read the whole doc against itself, against the out of scope line, and against `design_docs/delivery-service/requirements.md` and `design_docs/yelp/requirements.md` once more. Do any two things still clash?
Default: no.
Asked: 12/29/26
Answer: "Yes, two, both inside the doc. Each is a few words." (12/29/26)

> **1. Giving up a hold while its payment is running (FR3 against NFR2 and NFR1).** You found the same one: it is S4, and my answer and wording are there.
>
> **2. "Answer" means two things (NFR2 against EC2).** When the bank wants a second step, the provider does reply. For EC2 that has to count as an answer (2.6), or a busy opening with many fans in their bank's app would pause every sale. For NFR2 it must not, or the attempt has to end within 10 seconds while the fan is still approving it.
>
> - NFR2: "within 10 seconds of the payment provider's **final** answer reaching the system".
> - EC2: "got no answer **of any kind**".
>
> **Not a clash, but say it in the RFC:** if an operator ends an automatic pause while the provider is still silent, EC2 pauses the sales again a minute later. That is what I want.
>
> I found nothing else. The out-of-scope line fits the rows. Against the other two docs, a hold refused when unsure matches delivery-service NFR1, the 1 minute matches yelp NFR5, and neither doc covers payments or bookings.
>
> Basis: every row read against every other, 1.6, 2.5, 2.6. Confidence: high on both.

### S4
Question: G2. FR3 lets a fan give up a hold at any time, a running payment included. Then the seats are free at 5:00 and the bank's yes arrives at 5:01: NFR2 calls the attempt paid, and the seats may be someone else's. What happens when a fan gives up a hold, or their turn, while a payment is running?
Options: (a) they can't until the attempt ends, at most 5 minutes; costs a fan who changed their mind the wait, and the seats stay off sale with them; (b) it ends the attempt as failed first and frees the seats after that, and a later yes is released; costs a second way to end an attempt, racing with the bank's answer.
Recommendation: (a). 1.8 already accepts that a fan can do nothing while an attempt has no outcome.
Asked: 12/29/26
Answer: "(a): a fan can't give up a hold, or the turn it belongs to, while a payment attempt is running on it." (12/29/26)

> Why it must be closed one way or the other: seats freed at 5:00 can be held by someone else at 5:01, when the bank's yes arrives. NFR2 then calls the first fan's order paid. That is either two owners (NFR1) or a payment with no seats.
>
> Why (a): the fan already pressed Pay, so "wait for the answer" is easy to understand, and there is nothing new to build. What I accept losing: a fan who changed their mind waits up to 5 minutes, and may end up owning the seats. The page has to say "your payment is being checked", not just ignore the button.
>
> One correction to your case against (b). It isn't a new race. Giving up at 5 minutes already ends an attempt while a yes may be on its way, and there whichever is recorded first wins (2.5). So (b) is safe and could be added later without undoing anything. Its real use would be a "cancel this payment" button, for a fan who closed the bank's page and wants to try another card. I'd leave that out of the first version and keep it as the answer if the review asks.
>
> Wording:
> - FR3's end: "...and a hold ends when it is paid for or, if no payment attempt is running, when it is given up or 10 minutes old, which frees its seats at once."
> - FR2's end: "...and a turn ends when the fan buys, gives it up with no payment attempt running, or holds nothing once its first 10 minutes are over."
> - EC1 can then lose "as an exception to FR3", because FR3 now says it.
>
> Closing the page isn't giving up (1.4), so nothing changes there.
>
> Basis: NFR1, NFR2, 1.8, 2.5. Confidence: high. With S3's second point and this one in, I'd defend the doc.

### S5
Question: C22. NFR3 allows 250,000 fans in their turn at once, while LLD1 contracts the provider for about 580 payments a second over all events. The final reader worked out that this fits only if fans pay slowly, and that one event's burst could use up another's share, which NFR3 forbids.
Options: (a) name the payments in NFR3's load, 12 a second at each event, which is your own opening figure (2,800 fans, half of them paying within 2 minutes), and make LLD1 the same number, 600; costs nothing new, says up to where the rows are promised, and leaves it to the design to share the 600 fairly and to make a burst wait inside its 5 minutes; (b) give fewer turns when payments come near the limit; costs a second rule in FR2, tied to a contract; (c) contract for the worst case, about 1,750 paying fans an event at once; costs a contract nobody needs outside one minute a month.
Recommendation: (a).
Asked: 12/29/26
Answer: "(a): 12 payments a second at each event, 600 in all. But my 12 is too low for the opening, so the doc also has to say what happens above it." (12/29/26)

> **My mistake.** 2,800 is the number of fans present in the middle of a sale, when many turns belong to people who left. At the opening, up to 5,000 come in together:
>
> | At the opening | Present | Half pay within 2 minutes | 50 events | Extra wait at 600 a second |
> | --- | --- | --- | --- | --- |
> | 30% don't show up | 3,500 | 15 a second | 730 a second | about 26 seconds |
> | everyone shows up | 5,000 | 21 a second | 1,040 a second | about 88 seconds |
>
> So a normal opening goes over 12 for about two minutes. That is fine, because the surplus can wait: even 88 seconds fits inside NFR2's 5 minutes. But no row says that it waits, and a system that turns the surplus away would pass.
>
> **What I'd add to LLD1:** "...and is contracted for 600 payments a second, 12 for each of NFR3's events, with faster bursts waiting inside NFR2's 5 minutes (assumed)." Splitting it per event also closes the reader's second point, that one event's burst could use up another's share.
>
> **For the design's list:** a payment we haven't sent yet must not count as "no answer" in EC2. Otherwise our own waiting line pauses every sale.
>
> Why not a bigger contract, as in (c): Stripe's peak for *all* its customers on Black Friday weekend 2025 was 152,000 payments a minute, about 2,500 a second. Our 600 is already a quarter of that, and 1,040 would be 40%. Why not (b): the wait does the same job without tying the line to a contract.
>
> What I accept losing: at a big opening some fans read "still being checked" for up to a minute and a half longer.
>
> Basis: arithmetic on 2.2 and 3.6; the peak is from a search result I didn't open, https://stripe.com/us/newsroom/news/bfcm2025. Confidence: high on (a) and the wait, low on the 12 itself, since "half pay within 2 minutes" is a guess. Real user should confirm the 600, together with the 50 events.

### S6
Question: C23 and the length. EC1 freed seats that FR5 keeps for 2 minutes after a pause; FR5 now names EC1 as well. I also shortened the rows: the longest had 82 words, where no row in the other three designs has more than 56. "Can't give up while paying" is now said once, in FR4. Did any row lose something you meant?
Default: no.
Asked: 12/29/26
Answer: "Two rows lost something. The other nine say what I meant." (12/29/26)

> **1. FR5 lost "runs out". This one matters.** "Their clocks stop" doesn't cover the fan from 3.2:
> - 9:59, they press Pay. 10:00, the hold's time is up, but the attempt carries it.
> - Then the sale pauses. This clock has nothing left to stop.
> - The attempt fails during the pause. By EC1 the seats are free at once, and at the resume there is no hold left to give 2 minutes to.
>
> Naming EC1 as an exception hints at the right answer, but the reader has to work it out. Say it, and keep the clocks too, or a fan with 8 minutes left would get only the 2:
>
> "...during a pause no turn or hold starts or ends for lack of time, their clocks stop, a sale due to open waits, and fans can still join the line and pay..."
>
> **2. FR1 lost what happens after a turn.** "One place per account" can now be read as once and never again. Three words fix it: "one place **at a time** per account". "Given by arrival after that" then puts them at the back.
>
> **Better than what I wrote:**
> - FR5's "every fan choosing and every hold" is clearer than my "every turn and hold".
> - EC4's "the same Pay sent again, even late" also covers a retry that arrives after the attempt has ended. Mine didn't.
> - FR4 is the right place to say "can't give up while paying", once.
>
> C23 is what I meant in 3.2: a hold that comes out of a pause keeps its 2 minutes even if its payment then fails.
>
> One slip in the record, not the doc: G2 still says "FR2 and FR3 say so". It's FR4 now.
>
> Basis: rows read against 1.3, 1.4, 1.9, 3.2, S4. Confidence: high. With FR1, FR5 and LLD1 changed, I have nothing left to raise, and the doc is ready for the real user to read and sign.

### S7
Question: C24. The second and last final reader found that NFR3's "12 payments a second" is not the opening: by your own table in S5 a normal opening brings 15 a second at each event and a full one 21, so the load the rows are tested under never happens at the one moment that matters. It also worked out that if all 5,000 fans paid at once, 600 a second would need 417 seconds, more than NFR2's 5 minutes.
Options: (a) NFR3 names the wave instead of a rate: 2,500 payments within 2 minutes at each event, your worst case of everyone present and half of them paying. Over 50 events that is 125,000 payments, sent in 208 seconds at 600 a second, so the last one waits about 88 seconds; LLD1 stays as it is; costs nothing, and says that a wave where everyone pays at once is not promised; (b) build for all 5,000 paying at once; costs a contract of about 850 a second or more only to fit the 5 minutes, for a wave where nobody hesitates; (c) let turns start more slowly at the opening; costs a slower start and a second rule in FR2.
Recommendation: (a). The draft already says it.
Asked: 12/29/26
Answer: "(a). The reader is right, and naming the wave is better than my 12 a second." (12/29/26)

> I checked the arithmetic, and it holds:
> - 2,500 x 50 = 125,000 payments. At 600 a second that takes 208 seconds. If they arrive evenly over the 2 minutes, the last one waits 208 - 120 = 88 seconds and has 212 of its 300 left for the bank.
> - Everyone paying at once: 250,000 / 600 = 417 seconds, over the 300.
>
> Two things to know when defending it:
> - "Within 2 minutes" also allows all 2,500 in the first second. Then the last one waits the full 208 seconds and has 92 left. NFR2 still holds, but a slow second step at the bank may not fit.
> - (b) costs more than you wrote. 250,000 / 300 = 833 a second leaves the bank no time at all. With 2 minutes for the bank it is 250,000 / 180, about 1,400 a second. That makes (a) an easier choice.
>
> What I accept losing: if everyone pays at once, some payments fail after 5 minutes, and those fans can lose their seats. They lose no money.
>
> Basis: arithmetic; [17] for the 2 minutes. Confidence: high on the arithmetic, low on "half of them, within 2 minutes" (guess).

### S8
Question: C25. The same reader found three rows that override another without naming it. FR4 now names FR2 and FR3 (nothing can be given up during a payment), EC3 names FR1 (the line closes at sell-out), and EC2 counts attempts "sent to it", so payments still waiting on our side can't pause every sale, which was your point in S5. Any objection?
Default: none.
Asked: 12/29/26
Answer: "No objection to the three changes. FR4, NFR3 and EC2 are right as they stand." (12/29/26)

> **One wording fix in EC3.** It now says "only once the last seat is sold is everyone told ..., and the line closed". That can be read as "the line closes only at sell-out", and then the closing time we left to the design (S1) would break it. Let "only" cover the telling and not the closing:
>
> "...fans in the line keep their places and are told that seats may come back, and that the event is sold out only once the last seat is sold, which closes the line, as an exception to FR1."
>
> It changes no decision, so it needs no new reader.
>
> One slip in the record, not the doc: C22 still says "12 payments a second at each event in NFR3". That is now the wave, by C24.
>
> Basis: the four rows read against S1, S5 and FR1. Confidence: high. After this I have nothing left. The rest is the real user's: the open questions, then the signature.

### S9
Question: The doc was not interview-sized: 985 words over 17 rows, 80 in the longest, where the other three designs hold 393 to 540 words and no row over 56. The session's lead asked for a cut without changing a decision: at most 550 words, no row over 45, and a Problem Statement of at most 130. What went out of a row is under "Left to the design" in the record, with its present value as the default. Did the cut lose a decision, or change what a row means? If a clause must come back, what goes in its place?
Default: no.
Asked: 12/29/26
Answer: "Yes, in six rows. One decision is gone from both the doc and the record, two defaults in the moved block break the row they came from, and three rows changed meaning. My fixes and trims together come to one word less than now. Nothing here reopens a decision." (12/29/26)

> Stand-in answer for the real user, not their approval.
>
> **What must come back**
>
> | Row | What went wrong | Fix | Words |
> | --- | --- | --- | --- |
> | FR3 | "All they ask for or none" (1.6) is in no row and not in the moved block. EC5 covers only two fans asking at once. A fan who asks for 3 seats, one of them taken an hour ago, could now get 2. | "...and hold them, **all or none**, one hold at a time; ..." | +3 |
> | FR5 | "Running clocks stop" leaves out the fan from 3.2: their clock has already run out and only the payment carries the hold. S6 fixed this once. | "...no turn or hold starts **or runs out, clocks stop** with at least 2 minutes left..." | +2 |
> | NFR2 | It reads as if the authorization is cancelled within the 5 minutes. The default says 15, or later if the provider is down, so the default breaks the row. | "...its authorization cancelled **afterwards**, never captured (assumed)." | -1 |
> | NFR3 | Without "first wave", 2,500 payments in 2 minutes reads as a steady rate: 1,040 a second over 50 events, against 600 in LLD1. | "...with 5 million fans in line, 1 million at one; **each has** 5,000 turns, 500 hold attempts a second and **the first** 2,500 payments in 2 minutes; ..." | +1 |
> | NFR4 | "99% of turns and places" can be counted together. 1% of 1 million is 10,000, so all 5,000 who go first could miss their turn and the row still passes (3.5). A place shown once and never updated passes too. | "...99% of open maps are at most 2 seconds old, **99% of places in line at most 10, and 99% of turns show within 10 seconds** (assumed)." | +4 |
> | EC2 | The row pauses every sale for one lost payment at 3 a.m., and the default of 20 contradicts it. Without "sent", a normal opening pauses itself: after 2 minutes of the full wave, 85% of the last minute's payments are still waiting on our side. | "...once most of **20+** attempts **sent** in a minute get no answer, ..." | +3 |
>
> **What goes in their place**
>
> | Row | Cut | Why it's safe | Words |
> | --- | --- | --- | --- |
> | NFR1 | "However many requests race," | "ever" already says it | -4 |
> | EC5 | End it at "...the other gets none and is told which were taken." | FR3's "all or none" covers the rest | -4 |
> | EC3 | "no turn starts," | FR2 already says it: no seat is free | -3 |
> | FR2 | "there are" in "than there are turns without a hold" | grammar only | -2 |
>
> NFR2's -1 already counts dropping "and refunded": money that is never captured needs no refund. By my count FR5 and NFR3 land on 45 words, the limit, and the other changed rows stay under it.
>
> **The exceptions**
>
> All of them still relax something the other row says:
> - FR5 relaxes FR2 (turns start), FR3 (10 minutes) and EC1 (free at once).
> - EC1 relaxes FR3's 10 minutes.
> - EC2 relaxes NFR3, and NFR5 relaxes the times.
>
> The two you dropped aren't needed any more. FR4's is now inside FR3 ("with no payment running"), and EC3 no longer says that the line closes.
>
> **The other rows**
>
> FR4, EC1, EC4, LLD1 and LLD2 say what I decided, and none of their defaults breaks them.
>
> FR1 is weaker but not wrong. Nothing in the doc now says that a place survives a lost connection, which is what went wrong at BookMyShow (F5). The record has it, so the design will too. If you have 3 words, put them here: "one place at a time per account, **kept while offline**, drawn at random...". That makes the total 2 words more than now.
>
> **For the record, free of the word limit**
> - In EC2, a bank asking for a second step counts as an answer (2.6). The word "silent" suggests it, but nothing says it now.
> - NFR3's 50 events have 50,000 seats each.
>
> **Problem Statement:** fine. It no longer names the event's public page, which I asked for in 3.7, but the record does. If you want it back, "at the same moment" can become "at once", which makes room for "the event's public page" at 130 words by my count.
>
> Basis: each row compared with before-cut.md, the moved block and my earlier answers; arithmetic for NFR3, NFR4 and EC2. Confidence: high on the six rows, medium on the word counts, which I did by hand.

## Sign-off

### SO1
Question: Does a buyer pick exact seats on a map, or ask for a number of tickets in a section, such as 2 tickets in section B?
Asked: 12/29/26
Answer: "go with exact seats". This is the user's own answer, not the persona's. The user was not asked about general admission or standing places. (12/29/26)

### SO2
Question: Does every event sell numbered seats only, with no general admission or standing places (F1)?
Default: yes.
Asked: 12/29/26
Answer: "yes", given to the five choices together and to signing the requirements: numbered seats only. (the user, 12/29/26)

### SO3
Question: Is searching for events out of scope, so that fans arrive by a link (F7)?
Default: yes.
Asked: 12/29/26
Answer: "yes", given to the five choices together and to signing the requirements: out of scope. (the user, 12/29/26)

### SO4
Question: Does a fan who starts paying in time keep the seats until the bank answers, for at most 5 minutes (2.5)?
Default: yes.
Asked: 12/29/26
Answer: "yes", given to the five choices together and to signing the requirements: they keep them. (the user, 12/29/26)

### SO5
Question: Do payments go through one provider, and only by cards and wallets that can be authorized before they are charged (2.5, 3.12)?
Default: yes.
Asked: 12/29/26
Answer: "yes", given to the five choices together and to signing the requirements: one provider, and only those payment methods. (the user, 12/29/26)

### SO6
Question: When payments stop being answered, does every sale pause by itself (2.6)?
Default: yes.
Asked: 12/29/26
Answer: "yes", given to the five choices together and to signing the requirements: every sale pauses by itself. (the user, 12/29/26)
