# Scoping record: Ticketmaster

Mode: interview
Origin: scope-problem 12/29/26
Frame: 12/29/26
Grounded: 12/29/26
Exit check: 12/29/26, not offered
Covered: 12/29/26
Decomposed: 12/29/26
Reader test: 12/29/26
Swept: 12/29/26
Humanized: 12/29/26
Final check: 12/29/26, three runs

The interview's answers come from a persona, at the user's request on 12/29/26. They are not the user's approval: only the user signs the requirement doc. The user signed the requirement doc on 12/29/26. They answered six items directly: exact seats on a map (SO1), and the five choices put to them at sign-off (SO2 to SO6). `(guess)` marks an answer the persona gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: the line, choosing and holding seats, paying, who controls a sale, the boundary | done |
| 2 | Scale, failure and correctness: the crowd, the pace of a sale, payments that hang, what may be stale or lost | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases that make the cut, then the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Done means | settled: each frame check has a row (F3) | FR1 to FR5, NFR1 to NFR5 |
| Scale | settled: 1 million fans at one event, 5 million in all, 5,000 in their turn at each of 50 events (2.1, 2.2) | NFR3 |
| Failure behavior | settled: a lost machine or zone costs 1 minute and nothing anyone was told; a silent provider pauses every sale (2.6, 2.10, 2.11) | NFR5, EC2 |
| Correctness bar | settled: never two owners, never money kept without a seat, and a hold is refused when in doubt; a map 2 seconds old is fine (2.5, 2.7, 2.8, 2.11) | NFR1, NFR2, NFR4, EC1, EC4 |
| Why now | collapsed: a design exercise with no live system (F9) | |
| The null option | settled: the obvious version sells a seat twice or takes money for a seat that has gone (F5, F6) | Problem Statement |
| Who it serves | settled: fans, most of whom get nothing; operators; organizers, who set seats, prices and the limit; the payment provider (F2, F9) | Problem Statement; FR1 to FR5 |
| The boundary | settled (F7, 1.12); exact seats by the user (SO1) | `Out of scope:` line; FR3 |
| Imposed constraints | settled: the payment provider and the existing sign-in; no deadline and no product (F4, 3.12) | LLD1, LLD2 |
| Existing state | collapsed: greenfield; seats and prices are loaded before a sale (F9) | |
| Blast radius | collapsed: greenfield; the callers are the app and website, the operator's tool and the payment provider, which the system also calls (F9) | |
| Operations | collapsed: left to the RFC. Metrics for tickets sold a minute, people shopping, holds, and payments without an outcome; alerts on a payment with no order, and on people waiting while seats are free and nothing has sold for a minute (F9) | |

Left to the design, by the answer that says so:

- what 10 million fans in one line would change, in one line of the RFC (2.1)
- the bars for joining the line and opening the event's page (2.9)
- when the line opens for joining; [3] and [4] say 15 to 30 minutes before the sale (FR1)
- how "choosing" and "free" are counted across machines; a few seconds and a few turns off do no harm (3.1)
- the count of turns that end without one attempt to hold, which would decide whether an "I'm here" step is worth adding (2.3)
- what a fan sees when the system can't be sure of a seat: a third answer beside "held" and "taken", never "taken" (2.11)
- a yes that arrives too late never brings an order back, even when the seats are still free (2.5)
- a capture refused after the order says paid: the fan keeps the seats, and finance has up to 7 days to take the money (2.7, [6])
- how the system asks the provider again before it fails an attempt, and why a "too many requests" reply counts as an answer in EC2 (3.3, 3.10)
- the second card declined because the first authorization still reserves the money, and what the page says about it (3.9)
- the opening draw when a zone is lost in the middle of it, walked through under NFR5 (3.4)
- a request to hold different seats while holding some: refused, since a fan has one hold at a time (1.6)
- how long orders are kept; 7 years is the persona's guess (F5)
- 600 payments a second are at least twice as many calls to the provider, since each is authorized and then captured (3.12)
- after how many seconds an attempt counts as unanswered in EC2, how the system tests whether payments work again (reader test)
- what happens when an account already at its limit asks for a place; how fans prove who they are after signing in, on a second device too; how arrival order is kept when machines' clocks differ (reader test)
- where an event's opening time, limit and first number of turns come from, and how operators sign in (reader test)
- the closing time of a sale that doesn't sell out. Default: loaded with the event; from then on no turn or hold starts, the line closes and is told that sales have ended, fans who hold seats finish as usual, a running payment included, and a pause doesn't move it (S1)
- a "cancel this payment" button, which would let a fan give up seats while a payment runs (S4)
- an operator who ends an automatic pause while the provider is still silent sees the sales pause again within about a minute; that is meant (S3)
- how events share the 600 payments a second, and why a payment not sent yet doesn't count as unanswered in EC2 (S5)
- load tests against an imitation of the provider (3.9, [18])

Moved out of the rows when they were cut to interview size (S9). Each is a decision from the interview, and the value given is the default to design with:

- **FR1:** from the opening on, fans in the line also see roughly how many seats are unsold (1.11). A place is kept when the page is closed, until the fan gives it up or their turn ends; after that they can join again as a new arrival (1.4, C18).
- **FR2, FR3:** a turn ends when the fan buys, gives it up with no payment running, or holds nothing once its first 10 minutes are over, so it lasts as long as a hold taken in time (1.4, 3.11, C19). Giving up a hold never restarts the 10 minutes (C3). A turn starts when it is given, whether or not the fan is online, and nobody is skipped, so an absent fan uses it up (2.3). A hold that ends frees its unsold seats at once.
- **FR4:** the price shown is the full total, fees included (1.8). After a failed attempt the fan can try again while the hold lasts (2.15).
- **FR5:** a lower cap ends nobody's turn, and a cap of 0 lets nobody new in (2.15). A fan with more than 2 minutes left when the pause starts keeps them all. During a pause fans can still join the line, and a sale due to open waits, with the draw when it opens (1.9, 3.2). A hold that only a payment carries, when that payment fails in a pause, comes out of it with 2 minutes (C23).
- **NFR2:** an attempt ends within 10 seconds of the provider's final answer reaching the system (3.11). A failed attempt's authorization is cancelled within 15 minutes of the attempt's start, or of the provider's return if it was down (2.7).
- **NFR3:** each of the 50 events has 50,000 seats. Half of the 5 million join in the last minute before the opening: 41,700 joins a second over all events, 8,300 at the biggest (2.1, 3.6).
- **NFR4:** the bars count every minute that has at least 100 of the thing measured (3.8). Hold attempts are timed at the server; maps and places are those on open pages; turns are those that FR2 allows.
- **NFR5:** "told" covers having joined, a place, a hold, a paid order and a pause (2.10). Clocks run on during the minute (2.11, C8). A new hold is refused when the system can't be sure that its seats are free (2.11).
- **EC2:** the 20 attempts are counted over all events (2.6). A bank asking for a second step counts as an answer, and a payment still waiting on our side doesn't count as sent (2.6, S8). An operator's own pause stays when answers return (2.6).
- **EC3:** fans in the line are told that seats may come back. The last sale tells everyone that the event is sold out, and closes the line (1.10).
- **EC4:** the same request can come from a double click, a second device or a retry after a lost connection. A copy of Pay that arrives after its attempt has ended starts nothing either (S6).
- **LLD1:** the provider keeps card data away from the system (F4). Each event's share is 12 payments a second, and faster bursts wait inside NFR2's 5 minutes, which start when the fan presses Pay (2.5, S5).
- **LLD2:** "a place" covers the turn it leads to (3.9, 3.12). Reading owned seats later, on a new device, may need a sign-in.
- **Out of scope,** in full: the event's public page (date, venue, prices), which anyone can open; any change to an event's seats or prices once its sale opens; moved events; priority places; presale codes; emails, and telling a fan who has left the page that their turn has come.

Agreed, with no row of its own: the limit per account is not a defence against bots, and the RFC must not claim it is (1.3, 1.7); a limit is at most 8 (guess, 1.7); seats whose payment is still being checked count as held (1.7); a single empty seat between two groups is allowed (1.5); "sold out in an hour" is written nowhere, since it depends on what fans do (2.2); an operator can end an automatic pause (2.6).

## Evidence

Pages were read on 12/29/26. [1] to [19] are the persona's numbers for its sources. The fetch tool returns extracts, so a quoted line is as the tool gave it.

- [1] [Taylor Swift: The Eras Tour onsale explained](https://business.ticketmaster.com/press-release/taylor-swift-the-eras-tour-onsale-explained/), Ticketmaster, 2022
- [2] [Ticketmaster problem breakdown](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ticketmaster), Hello Interview
- [3] [How the Ticketmaster queue works](https://discover.ticketmaster.com/how-ticketmaster-queue-works/), Ticketmaster US
- [4] [Guide to Smart Queue](https://discover.ticketmaster.com.au/guide-to/ticketmasters-guide-to-smart-queue-15286), Ticketmaster Australia
- [5] [Live Nation's annual report for 2025](https://www.sec.gov/Archives/edgar/data/1335258/000133525826000009/lyv-20251231.htm). Read in part: the first 100,000 of 250,951 characters.
- [6] [Place a hold on a payment method](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method), Stripe
- [7] [Idempotent requests](https://docs.stripe.com/api/idempotent_requests), Stripe
- [8] [BookMyShow buckles under Coldplay onsale](https://news.pollstar.com/2024/09/26/bookmyshow-buckles-under-coldplay-onsale-in-india-as-13-million-try-to-secure-tickets/), Pollstar, 2024
- [9] [Ticketmaster France and the Eras Tour](https://fortune.com/2023/07/11/ticketmaster-france-crashes-taylor-swift-eras-tour-1-million-queue/), Fortune, 2023
- [10] [Live Nation's Senate hearing remarks](https://www.digitalmusicnews.com/2023/01/24/live-nation-ticketmaster-hearing/), Digital Music News, 2023
- [11] [Oversold and changed seats](https://www.ticketnews.com/2024/06/taylor-swift-fans-furious-after-ticketmaster-oversold-tickets-changes-seats), TicketNews, 2024
- [12] [FTC press release](https://www.ftc.gov/node/299426), 2025
- [13] [How long tickets are held](https://help.ticketmaster.co.uk/hc/en-us/articles/360006439534), Ticketmaster UK
- [14] [How Payment Intents work](https://docs.stripe.com/payments/paymentintents/lifecycle), Stripe
- [15] [Receive events in a webhook endpoint](https://docs.stripe.com/webhooks), Stripe
- [16] [Authenticate cardholders](https://docs.adyen.com/issuing/3d-secure/oob-auth-sdk/authenticate-cardholders), Adyen's guide for card issuers
- [17] [What is PSD2](https://www.riskified.com/blog/what-is-pds2/), Riskified, a vendor's page
- [18] [Rate limits](https://docs.stripe.com/rate-limits), Stripe
- [19] [Black Friday and Cyber Monday 2025](https://stripe.com/us/newsroom/news/bfcm2025), Stripe

| Claim | Source | Label |
| --- | --- | --- |
| On 11/15/22 Ticketmaster saw 3.5 billion system requests, 4 times its earlier peak, and sold over 2 million tickets; it put the share of interactions with problems at 15% | [1] | observed |
| A stadium show usually sells through in about an hour | [1] | observed |
| About 40% of invited fans turn up and buy, 3 tickets each on average | [1] | observed |
| Passcode checks that failed cost fans tickets already in their cart, and sales were slowed or pushed back to keep the systems stable | [1] | observed |
| [2]'s core requirements are viewing events, searching for events and booking; it leaves out viewing one's bookings, adding events, dynamic pricing and fault tolerance | [2] | observed |
| [2]'s numbers: 10 million users for one event, search under 500 ms, 100 reads to a write, a hold of 10 minutes | [2] | observed |
| The most tickets ever sold for one artist in a day, 2 million, is 23 a second averaged over that day. It is not the busiest day on the platform, which averages 1.77 million a day | [1]; arithmetic on [5] (F6) | inferred |
| At [1]'s hour and 3 tickets each: 13.9 seats, 4.6 orders and 9.3 fans let in a second, and about 2,800 shopping at once, if half of them buy and they stay 5 minutes | arithmetic on [1]; the half and the 5 minutes are the persona's (F8) | inferred |
| A few hundred shopping at once ([3]) does not fit a stadium in an hour ([1]): 500 sell 2.5 seats a second, 5.6 hours for 50,000 | arithmetic on [1] and [3] (F8) | inferred |
| If 30% of turns go to nobody (guess), 2,800 shoppers sell the stadium in about 1.9 hours, and an hour takes about 5,200 | arithmetic (1.4) | inferred |
| [1]'s 40% is the share of invited fans, no-shows included, who buy. It is not the share of fans let in who buy | [1] (F8) | observed |
| A payment can be cancelled before it succeeds; that releases any held money and can't be undone | [14] | observed |
| A callback can arrive more than once and out of order, and an undelivered one is retried for up to three days | [15] | observed |
| One bank-side product gives a cardholder 10 minutes to approve a payment | [16] | observed |
| A successful second step at the bank can take "upwards of 60 seconds, and in some cases average over 2 minutes" | [17] | observed |
| 5,000 fans in their turn sell about 13.5 seats a second, so 50,000 in about 62 minutes, if 30% never show up, half of the rest buy 3, and they stay 5 minutes. The tail is slower: 8,300 held seats, half coming back each 10 minutes | arithmetic (2.2); the shares and minutes are guesses | inferred |
| Stripe's default limits are 100 requests a second for an account and 25 for one kind of call; a large increase needs 6 weeks' notice, and load tests against its sandbox are discouraged | [18] | observed |
| 50 events opening together bring 580 payments a second with 2,800 fans present at each, about 730 with 3,500 and about 1,040 with 5,000, if half of them pay within the same 2 minutes. At 600 a second the surplus waits 26 to 88 seconds | arithmetic (3.6, S5); the half and the 2 minutes are guesses | inferred |
| Stripe's peak over its big sale weekend in 2025 was more than 152,000 transactions a minute, about 2,500 a second, for all its customers | [19] | observed |
| A turn takes about 1 seat on average, 0.7 x 0.5 x 3, so one fan choosing for each free seat is about right | arithmetic on the same guesses (3.1) | inferred |
| 1 million fans who check every 10 seconds make 100,000 checks a second; 10 million make 1 million | arithmetic (2.1) | inferred |
| 50 events opening together: 41,700 joins a second in the last minute (2.5 million / 60), 25,000 hold attempts a second (5,000 × 50 / 10 s), and about 230 orders a second | arithmetic (2.2, 2.9, 3.6); the 10 seconds are a guess | inferred |
| A whole map of 50,000 seats is 12.5 KB at 2 bits a seat, so 5,000 fans refreshing every 2 seconds read 250 Mbit/s | arithmetic (2.8) | inferred |
| A lost zone's minute costs up to 280 fans an event their hold: a tenth of 2,800 | arithmetic (2.11) | inferred |
| If all 1 million fans came in at once, at most 1 in 20 could get even one seat: 50,000 / 1 million | arithmetic | inferred |
| When a hold runs out during payment, [2] lets one buyer win and refunds the other | [2] | observed |
| [2] adds a waiting queue only for "extremely popular events", and its booking service refuses anyone the queue has not let in | [2] | observed |
| [2] does not mention general admission | [2] | observed |
| Only a few hundred people shop at once, fewer at smaller venues | [3] | observed |
| Without the waiting room "the queue would order on a first-come basis", which bots would win; anyone who joins after the sale starts goes to the back | [3] | observed |
| The time a person joins the waiting room does not set their place, and latecomers go to the end | [4] | observed |
| A person whose turn comes has 10 minutes to begin shopping, and an error in the queue does not cost them their place | [3], [4] | observed |
| Neither queue page says the order is random | [3], [4] | observed |
| 646 million tickets went through Ticketmaster in 2025, 346 million of them with a fee, for 10,500 clients | [5] | observed |
| An online card payment can be authorized first and captured within 7 days, or cancelled; an authorization that runs out releases the money | [6] | observed |
| A retry with the same idempotency key returns the first saved response, a 500 included, and keys may be removed once they are 24 hours old (API v1) | [7] | observed |
| 13 million people tried for two Coldplay shows at a 55,000-seat stadium, and some were logged out as the sale opened and came back to a very long queue | [8] | observed |
| In France in 2023 more than 1 million people queued, the sale stopped on "an issue with a third-party provider", carts could not be bought, and tickets already bought stayed valid | [9] | observed |
| Bots sent 3 times the traffic seen before and attacked the servers that checked fans' codes, so sales were slowed and paused | [10] | observed |
| Fans were turned away at a 2024 show, one saying about 70 had the same problem; the page gives no official cause | [11] | observed |
| The FTC alleges that five brokers held 6,345 accounts, 246,407 tickets and 2,594 events' worth of seats, past Ticketmaster's limits | [12] | observed |
| The time a fan may hold tickets varies with demand | [13] | observed |
| An ordinary day is about 11 fee-bearing tickets a second, 20 with the rest: 346M and 646M / 31.5M seconds | arithmetic on [5] | inferred |
| 98% of 1 million fans leave without a ticket: 50,000 seats at 2.5 or 3 each go to 20,000 or 16,667 of them | arithmetic on F5 and [1] | inferred |
| 1 million fans for one 50,000-seat event, and 5 million waiting across the platform | the persona (F5) | assumed |
| This repo sells limited stock already, in one transaction that ends with the request: no hold that outlives a request, no payment, no crowd at a gate | `design_docs/delivery-service/requirements.md:10` | observed |
| A hot row under a lock held 5 ms serves about 200 orders a second | `trade_offs/ordered-vs-optimistic-locking.md:15` | inferred there |
| A booking rule that is uniqueness is cheapest as a unique constraint, which holds at any isolation level | `concepts/phantom-reads.md:28` | observed |

## Open questions

The most consequential first. Each default is the persona's answer. It is in the doc now, except four that are defaults under "Left to the design" since the cut: the rough unsold count, clocks that run on while a zone is lost, no check that a fan is still there, and the limit of 8. Only the user can confirm them. At sign-off on 12/29/26 the user confirmed the first four and the sixth (SO2 to SO6); the others were pointed to as smaller choices and stand as defaults.

| Question | Owner | Default |
| --- | --- | --- |
| Do some events also sell general admission or standing places (F1)? The user was asked only about exact seats against a number of tickets in a section (SO1) | user | No: every ticket is for a numbered seat. If yes, the design needs a second kind of hold that counts places, with a whole crowd on one number |
| Is searching for events out (F7)? [2] has it as one of three core requirements | user | Yes: fans arrive by a link, and `design_docs/yelp/` already covers search. If it is in, FR5 is the row to give up |
| Does a fan who starts paying in time keep the seats while the bank is answering, for at most 5 minutes (2.5)? [2] lets the hold end and refunds the loser. The 5 minutes are a guess | user | Yes: a hold with a payment running at its end lasts at most 15 minutes |
| Do payments go through one provider, and only by cards and wallets that can be authorized before they are charged (2.5, 3.12)? | user | Yes to both. With bank debits, money is taken before the seats are sure, and refunds become normal; a second provider would make EC2 rarer and cost a second contract |
| Do fans waiting when the sale opens get random places (1.3)? It is a public promise about fairness, and neither queue page says "random" | user | Yes, and later arrivals queue in order |
| When payments stop being answered, does every sale pause by itself (2.6)? | user | Yes, within about a minute, and it resumes by itself |
| Are 50 events opening together, with 5,000 fans in their turn at each, the size to build for (2.2, 3.6)? It needs a provider contracted for 600 payments a second, about a quarter of Stripe's own peak ([19]) | user | Yes, and if everyone let in pays at once, some payments fail after 5 minutes and those fans can lose their seats (C24). Fewer events means the same design on fewer machines and an easier contract |
| Is the crowd 1 million fans at one event and 5 million in all (2.1)? [2] uses 10 million, and [8]'s sale had 6.5 million a show | user | Yes. 10 million makes the line about ten times bigger and leaves seats and payments as they are |
| Must a fan sign in and wait their turn to see which seats are free, at a quiet event too (1.11)? | user | Yes, one rule for every event |
| During a pause, may fans who hold seats still pay (1.9)? | user | Yes, at the price shown when they took the hold |
| Are 10 minutes to choose and a 10-minute hold right, with no check that a fan is still there when their turn comes (2.3, 2.4)? | user | Yes. If 70% of fans miss their turn, a stadium takes about 3 hours instead of one |
| Are these bars right (2.8, 2.9, 2.11): a hold answered in 500 ms, a map 2 seconds old, the line 10 seconds old, and sales back 1 minute after a lost zone, with the clocks running meanwhile? All are guesses | user | Yes |
| Does the line show roughly how many seats are unsold (1.11)? Promoters may dislike it | user | Yes; it changes no design decision |
| Small ones: at most 8 tickets an account (1.7), at least 2 minutes left after a pause (3.2), no deadline, the slug `ticketmaster` (F4), a closing time loaded with each event (S1) | user | Yes to all |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| ticketmaster | all | design | none | `/new-design ticketmaster`, after the user signs |

## Reader test

**12/29/26, phase 5.** A fresh reader with only the doc was asked ten builder's questions: the 9:59 payment, when a turn opens near the end, 20 minutes of a silent provider, places in the line, a zone lost during the opening, a hold asked for twice, sizing, "sold out", an hour's pause, and how to test NFR2 and NFR4.

- **Right:** all ten, each from the row meant to answer it, down to 41,700 joins a second and "a hold can never open a turn".
- **Contradictions:** six, all about the line and the clocks, none about who owns a seat or whose money moves. Five were put to the persona (C16 to C20). The sixth, FR4's price "when they took them", while prices can't change during a sale, is now "the full price shown".
- **Fixed as wording, each settled in the interview:** when a turn ends (1.4), now in FR2; a pause freezes the clocks and the 2 minutes are a floor (1.9, 3.2); leaving means giving the place up, not closing the page (1.4); fans can join during a pause (1.9); NFR2's 5 minutes are the outer limit, and "the provider's return" counts only if it was down; NFR3's 5 million wait for the 50 events that open together; NFR4 is measured at the server; NFR5 refuses new holds, never existing ones, and the clocks run on (2.11); EC2 counts attempts over all events, and an operator can end the pause (2.6); EC4's second Pay is one pressed while an attempt runs; the line closes when the event sells out (1.10); the provider can be asked for a result (LLD1).
- **Left to the design:** added to the list under Coverage.
- **For the persona:** nothing says when a sale with seats left ends (G1).

**12/29/26, first final check.** A second fresh reader, given only the doc's path, read the humanized text.

- **Contradictions:** two that matter. NFR3 puts 250,000 fans in their turn while LLD1 contracts 580 payments a second for all events, and no row said how much paying each event brings (C22, to the persona). EC1 freed seats that FR5 keeps for at least 2 minutes after a pause (C23). Two small ones were wording: FR1 no longer says how a fan joins again, since that is joining.
- **Fixed as wording:** FR5, the 2 minutes are for fans choosing and for holds, and a sale due to open during a pause waits for its end (1.9); FR4 says once that nothing can be given up while a payment runs (S4); NFR2, "released" is an authorization cancelled at the provider (2.7); NFR4 counts open pages (2.14), and only the hold's bar is measured at the server; EC4, a late copy of the same Pay starts nothing; the Problem Statement no longer hints that the draw keeps scripts from good seats inside a turn.
- **Shortened:** no row was over 56 words in the other three designs, and five here were over 70.
- **Left to the design,** all on the list already: when an attempt counts as unanswered, how the pause ends, a refused capture, other seats asked for while holding some, how a sale with seats left closes.
- **Accepted before:** absent fans use up a turn (2.3), and clocks run on after a crash (2.11). Both are on the user's list.

**12/29/26, second and last final check.** A third fresh reader, given only the doc's path, read the text after C22 and C23.

- **Contradictions:** none on who owns a seat or on lost money. The opening's payment load went to the persona (C24). Three rows overrode another without naming it, all settled before (C25). It also asked whether one event's burst can use up another's payments: LLD1 keeps 12 a second for each event.
- **Fixed as wording:** NFR4 counts the turns that FR2 allows, so a pause or a full house doesn't break it.
- **Left to the design,** on the list under Coverage already: a refused capture, when an attempt counts as unanswered, how the pause ends, other seats asked for while holding some, how early the line opens, how sign-in carries over, the closing time.
- The cap of two final checks is reached, so C24 and C25 were not read by another fresh reader. The rows they changed are FR4, NFR3, NFR4, EC2 and EC3.

## Cut to interview size

**12/29/26, after the second final check,** at the request of the session's lead. The rows held 985 words, 80 in the longest; the other three designs hold 393 to 540, and 56 in the longest. No decision changed.

- **Out of the rows:** what is under "Moved out of the rows" in Coverage, each item with its value.
- **Merged:** FR4's "can't give up during an attempt" is now in FR3 ("with no payment running"), so FR4's exceptions to FR2 and FR3 went. EC3's exception to FR1 went with its clause on closing the line. The account limit is only in NFR1.
- **Kept:** the 2 minutes after a pause stay in FR5. As a design default they would break FR3's 10 minutes.
- **Put back by the persona (S9):** all or none (FR3), no hold runs out in a pause (FR5), the 20 attempts and "sent" (EC2), the first wave (NFR3), separate bars for places and turns (NFR4), a place kept while offline (FR1), and an authorization cancelled after the attempt, not within its 5 minutes (NFR2).

**12/29/26, third fresh reader,** approved by the session's lead because the text had changed so much. It read the cut with the persona's corrections in, given only the doc's path.

- **Contradictions:** five, none needing a new decision. The cut itself had caused four, fixed as wording: FR2 limits seeing and taking seats, not keeping a hold that outlives the 10 minutes; NFR3's 2,500 payments are started, not finished, in 2 minutes; LLD2 again names what needs no sign-in, since "not after that" would have covered owned seats read months later; NFR4's bar for turns is for fans who are online. The fifth, one event's burst using up the shared 600 payments a second, is settled by S5: each event has its share.
- **Fixed as wording too:** FR1 says that the draw is when the sale opens; FR3 says that buying ends a turn; FR5 says that fans can still pay in a pause, not only that payments go on.
- **Left to the design,** on the list above already, or added to it: absent fans at the front, a payment that fails in a pause, when the 5 minutes start, when an attempt counts as unanswered, how answers are seen to return, what makes two requests the same, a refused capture, the limit's value, the price.
- The rows changed after this reader are FR1 to FR5, NFR2 to NFR5, EC1, EC2, LLD1 and LLD2, by a few words each. No fresh reader has read them since.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | [1], [3] | A stadium sells in about an hour ([1]), but a few hundred shopping at once ([3]) needs 5.6 hours | trust the hour; or the few hundred | The hour, with 5,000 fans in their turn at once. No row says "an hour", since that depends on what fans do (2.2) | 12/29/26 |
| C2 | 1.9 as first worded, F5 | A pause that stops the turn's clock but not the hold's takes seats from fans who may be unable to pay, and frees them for nobody | stop one clock; or both | Both clocks stop, and payments stay open | 12/29/26 |
| C3 | 1.4 as first worded, FR2 | A fan could hold, give up and hold again without end, and never leave their turn | restart the 10 minutes at each hold; or never | They never restart, so a turn is at most 10 minutes plus one hold | 12/29/26 |
| C4 | 1.10, 1.4 | Near the end, fans would be called in to find nothing free, use up their 10 minutes and lose their place | start turns regardless; or only while a seat is free | Only while a seat is free, until C10 went further | 12/29/26 |
| C5 | FR3, FR4 | The bank says yes 2 minutes after the hold's time is up (2.5) | the paying fan keeps the seats; or whoever got them, with a refund ([2]); or no payment in a hold's last 2 minutes | The paying fan, for at most 5 minutes from the start of the attempt (EC1) | 12/29/26 |
| C6 | FR2 as first drafted, 1.3 | A newcomer was let in ahead of the line whenever a turn was open, and a fan who asked before the opening was let in at once (2.15) | none open: 1.3 had settled it | FR1 and FR2 rewritten: only the front of the line gets a turn, and only while the sale is open | 12/29/26 |
| C7 | 2.6, 2.12 | One provider's trouble pauses every sale, while trouble at one event must not stop another | every sale pauses; or only the operator pauses; or only the clocks of fans who tried to pay stop | Every sale pauses, as an exception to NFR3 | 12/29/26 |
| C8 | 2.11, F5 | The clocks run on during a lost zone's minute, though losing held seats by our fault was "nearly fatal" | stop the clocks; or let them run | They run: at most 280 fans an event, on a rare day | 12/29/26 |
| C9 | 2.7 as first worded, FR4 | A system that answers "failed" to every payment passes "every attempt ends in 5 minutes" (2.7, 3.8) | none open: 2.5 had settled it | NFR2 says that a yes the system can get in time makes the order paid. EC1 alone did not close it: it speaks only of a hold whose time has passed | 12/29/26 |
| C10 | 1.10, FR2 | "While a seat is free" calls in 2,000 fans when one seat comes back (3.1) | as it is; or no more fans choosing than free seats; or fans who find nothing go back to the front | No more fans choosing than free seats. The last seats can wait up to 10 minutes for a fan who never shows up | 12/29/26 |
| C11 | FR5, EC1 | A fan whose hold time ran out in a pause has 0 seconds left when the sale resumes (3.2) | clocks go on as they stood; or at least 2 minutes for everyone | At least 2 minutes; EC1 gives way during a pause | 12/29/26 |
| C12 | NFR5, NFR2, NFR4 | In a lost zone's minute, no system also keeps the 5 minutes and the 99% (3.3) | NFR5 is the exception; or keep answering through the loss | NFR5 is the exception, and an attempt due in that minute is asked about before it is failed | 12/29/26 |
| C13 | EC5, the cap of five | Overlapping seat requests had no row (3.4) | replace the draw during a lost zone; or leave it to the design; or drop EC3 | The overlap is EC5; the draw is a case for the RFC under NFR5 | 12/29/26 |
| C14 | NFR3, LLD1 | Events share nothing but the payment provider, whose default limits are far under 50 openings at once (3.6) | fewer openings together; or a contract for the peak | A contract for the peak, written down as LLD1 | 12/29/26 |
| C15 | NFR3, NFR4 as first drafted | The line had no bar, so nothing tested the 1 million fans, and "every minute" failed a good system at a quiet event (3.5, 3.8) | none open: 2.14 had settled the 10 seconds | The line's 10 seconds are back in NFR4, which counts minutes with at least 100 of a thing | 12/29/26 |
| C16 | FR1, NFR4 | A fan in the line sees a place, but places are drawn only at the opening (reader test) | none open: 2.14 had settled it | FR1: "from the opening on" | 12/29/26 |
| C17 | FR5, FR3 | A pause lets turns and holds outlast 10 minutes, without naming the rule (reader test) | none open: 1.9 and 3.2 had settled it | FR5 names FR2 and FR3 | 12/29/26 |
| C18 | FR1 | A fan who leaves goes to the back, but everyone waiting at the opening is placed at random (reader test) | none open: 1.3 had settled it | They join again as a new arrival: before the opening that is one place in the draw, after it the back | 12/29/26 |
| C19 | FR2, FR3 | Only a fan in their turn can hold, but a hold taken at minute 6 outlives 10 minutes (reader test) | none open: 1.4 had settled it | The turn lasts as long as the hold; FR2 says when it ends | 12/29/26 |
| C20 | NFR5, FR2, FR3, EC1 | "At once" and "whenever" can't hold in a lost zone's minute (reader test) | none open: 3.3 had settled it for NFR2 and NFR4 | NFR5 is an exception to the times in every other row | 12/29/26 |
| G1 | FR2, EC3 | A sale ends only by selling out, and most events don't sell out (reader test) | a closing time in FR2; an operator ends it; or leave it to the design (S1) | Left to the design with an exact default: see the list under Coverage | 12/29/26 |
| G2 | FR3, NFR2, NFR1 | A fan who gives up a hold while its payment runs frees seats that a yes one second later makes theirs | they can't until the attempt ends; or giving up ends the attempt first (S4) | They can't, for at most 5 minutes; FR3 says so | 12/29/26 |
| C21 | NFR2, EC2 | When the bank asks for a second step, that is an answer for EC2 but not for NFR2 (S3) | none open: 2.6 had settled it | "Final answer" in NFR2, "no answer of any kind" in EC2 | 12/29/26 |
| C22 | NFR3, LLD1 | 5,000 fans in their turn at each of 50 events could pay far faster than the contracted 580 a second, and NFR3 did not say how fast they do (final check) | name the payments in the load; or give fewer turns when payments near the limit; or contract for more (S5) | 600 payments a second in LLD1, 12 for each event; faster bursts wait inside NFR2's 5 minutes. NFR3's load was reworded by C24 | 12/29/26 |
| C23 | EC1, FR5 | A payment that fails just after a pause frees seats that FR5 keeps for 2 more minutes (final check) | none open: 3.2 had settled it | FR5 is an exception to EC1 too, and says again that no hold runs out during a pause (S6) | 12/29/26 |
| C24 | NFR3, LLD1, NFR2 | NFR3's 12 payments a second is less than a normal opening, 15 to 21 at each event, and if all 5,000 fans paid at once, 600 a second would take 417 seconds (second final check) | name the opening's wave in NFR3; or build for everyone paying at once, about 1,400 a second; or start turns more slowly (S7) | The wave: 2,500 payments within 2 minutes at each event, whose last payment waits 88 seconds, or 208 if all come in the first second. If everyone pays at once, some payments fail after 5 minutes, and those fans can lose their seats but no money | 12/29/26 |
| C25 | FR4, FR2, FR3; EC3, FR1; EC2, LLD1 | Three rows overrode another without naming it, and payments still waiting on our side could have counted as unanswered (second final check) | none open: S4, 1.10 and S5 had settled them | FR4 and EC3 name their exceptions; EC2 counts attempts sent to the provider (S8) | 12/29/26 |

## Humanizer

**12/29/26.** The Problem Statement and every table were read with the `humanizer` skill, keeping the house style. Changed: the Problem Statement, FR1, FR2, NFR3, NFR5, EC5 and LLD2, for clauses that ran together. Every ID, number, tag and bounding word was compared before and after. No line had to go back to its original wording.

**12/29/26, second pass,** after the first final check: the rows changed since then were read again. FR1 to FR5, NFR2 to NFR5, EC1 and EC4 were shortened by hand, and the persona checked them for lost meaning (S6): two were put back, in FR1 and FR5. After the second final check, FR4, NFR3, NFR4, EC2 and EC3 changed by a few words each, and the persona read them (S8).

**12/29/26, third pass,** after the cut: the Problem Statement and every row were read again as cut. IDs, tags and numbers were compared with the text before it; each one missing is on the list of what moved out of the rows.
