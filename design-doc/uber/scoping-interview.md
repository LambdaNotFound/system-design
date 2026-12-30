# Scoping interview: Uber

Scoping record: design-doc/uber/scoping.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/30/26. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. [1] to [7] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/30/26
Answer: "Build the dispatch core of a ride-hailing service. A rider asks for a car now, the system finds a good free driver nearby, offers that driver the ride, and carries both through pickup to drop-off. The hard part is assigning moving drivers, who can say no or vanish, without ever promising one driver to two riders. Everything else called "Uber" is somebody else's design." (12/30/26)

> Basis: judgment; Uber describes making an offer to match a trip with a driver as a core transaction [3]. Confidence: high.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/30/26
Answer: "Riders who want a car now, and drivers who want the next ride without long empty drives. Also affected: the maps service that supplies travel times, the pricing and payment systems on either side of a ride, and operators watching a city. When the two groups' interests clash, I cut the total wait across riders, not the wait of whoever tapped first." (12/30/26)

> Basis: Uber's matching page says it waits a few seconds, batches, and aims at everyone's average wait [4]. Confidence: high on who, medium on the tie-break.

### F3
Question: What does done look like: what would you check?
Asked: 12/30/26
Answer: "Five checks, all at peak:" (12/30/26)

> 1. No driver ever has two live offers or rides, and no ride has two drivers, including when a matching machine dies mid-offer.
> 2. Where free drivers are nearby, 99% of requests produce a first offer within 5 seconds, and 95% have a driver within 1 minute.
> 3. The positions used for matching, and the car a rider watches, are at most 10 seconds old 99% of the time.
> 4. Losing a zone loses no accepted ride, and new requests work again within 1 minute.
> 5. A stadium emptying in one city slows no other city.
>
> Basis: targets are (guess), tested against the arithmetic below. Confidence: high on the checks, medium on the numbers.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/30/26
Answer: "No deadline, vendor or existing system. I impose two boundaries: an existing maps service answers travel-time queries, and an existing pricing service returns a fare that is fixed when the rider requests. Sign-in exists too. Phones are untrusted and often offline, so the server alone decides who has a ride." (12/30/26)

> Basis: my scoping choice. Confidence: high.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/30/26
Answer: "Read [2] and [3] first: a dispatch system that relaxed consistency, then moved to transactions. Then [4] for batching and [5] for offers over push. In this repo, `yelp` covers finding things in map cells and `ticketmaster` covers timed holds, so link to those and don't re-teach them. From memory, not read today: Alex Xu vol. 2 on proximity and nearby friends, and Hello Interview's Uber page. Warning: this environment blocked the two sites I tried (uber.com and highscalability.com), so every source below is a search excerpt." (12/30/26)

> Basis: searches this session and the repo's docs. Confidence: medium, because I read no source page in full.

The dump that came with it, in the persona's words:

> Rides a day: 4.061 billion trips in Q3 2026 [1] / 92 days = 44 million a day, but that includes food delivery. I found no split. Take 25 million rides (guess, a bit over half). 25M / 86,400 = 290/s; times 3 for peak (guess) = 870/s. Add 20% for requests that never become rides (guess): about 1,000 requests a second. Tiny. Request rate is not the problem.
>
> Drivers: a ride ties one up about 20 minutes, 5 to pickup and 15 driving (guess). 870 x 1,200 s = 1.04 million busy. At 60% busy (guess), 1.7 million online; call it 2 million. One position every 4 seconds = 500,000 writes a second. A 2015 talk write-up gives the same 4 seconds and a goal of a million index writes a second [6], so the order of magnitude holds.
>
> That's 500 location writes per ride request, and the two kinds of data are opposites. A position is worthless in 10 seconds and the next one repairs a loss: keep it in memory, never in the ride database. A ride or an accepted offer must survive anything. 2 million x 100 bytes = 200 MB, so size isn't the issue either; churn and isolation are.
>
> Biggest city: New York's app rides were 22.1 million in December 2025 across companies [7], / 31 = 713,000 a day. Round up to 1 million: 35 requests/s at 3x peak, about 70,000 drivers online, 17,000 positions/s. One machine can probably match a whole city (guess; probe it). So the city is the natural unit of ownership and isolation, and scale-out is mostly placement. Don't let anyone shard the planet by tiny hexagons before noticing that.
>
> Obvious version: a drivers table with lat/lng, updated on each ping; query nearest free; send the offer; mark busy on accept. It dies three ways. Half a million index-moving updates a second. Two requests read the same nearest driver as free, and between offer and accept there are up to 15 seconds of a human thinking, so you can't hold a database transaction open. And if the matcher crashes after sending, nobody knows who was offered what.
>
> "Free" must come from ride and offer state, never from the ping stream. A late ping must not make a busy driver look free.
>
> Broadcast to ten drivers, first accept wins? Rejected: nine get a dud, and they learn to tap without reading. One driver per ride at a time, one offer per driver at a time. Cost: declines are serial.
>
> Offer window: 15 seconds. One excerpt says Uber's is 30 [5]; I want shorter because misses add up. If 70% accept (guess), three tries reach 97.3%, and three full timeouts plus 2 seconds of batching each is 51 seconds, which is where "95% within 1 minute" comes from.
>
> Batching: collect requests for about 2 seconds, then assign together. Rider 1 is 2 minutes from car A and 3 from B; rider 2 is 3 from A and 9 from B. Nearest-first totals 11 minutes, together 6. Two seconds is cheap.
>
> Staleness: 50 km/h is 14 m/s, so a 4-second-old position is 56 m off and 10 seconds is 140 m. Fine for matching. Silent for 30 seconds: stop offering to that driver (guess).
>
> Travel times are the hidden load. 1,000 requests/s x 20 candidates = 20,000 lookups/s worldwide. Now a stadium: 3,000 riders waiting, retried every 2 seconds x 20 = 30,000/s from one car park. Retry work must be bounded by free drivers, not waiting riders.
>
> Connections: 2 million drivers plus a million riders watching a car = 3 million open. Pushing positions to riders is 1M / 4 = 250,000/s. Known problem, not a deep dive.
>
> Fatal: a driver double-booked; an accepted ride lost; a driver stuck "offered" forever after a crash, silently draining supply; one city taking down the rest.
> Only annoying: a jumpy car icon, a second-best match, a pickup time off by a minute, a request that must be resent.
>
> When unsure, refuse to assign. A slower match beats two riders at the kerb with one car.
>
> Deep dives I'd pick: (1) matching and offers, one driver to one ride across timeouts and crashes; (2) the position stream and the free-driver index, including its rebuild after a machine dies. Rebuild is pleasant: everyone reports again within 4 seconds. Availability doesn't come back that way; it's read from ride state.
>
> Leave out: surge (its own feedback-loop design); payments, payouts and tips (ticketmaster did payment); shared rides (different matching problem); scheduled rides; food; airport queues, which are first-come and a real loss to skip; car classes beyond one; multi-stop trips; route-finding; ratings, chat, safety features, driver vetting, fraud and fake GPS; ride history beyond reading your ride; loss of a whole region, where that region's cities go down. Position history too: the fare is fixed up front, so nothing here needs the path.
>
> Undecided: whether a driver finishing nearby can get the next offer early. Default: no, since it breaks the clean "one ride per driver" rule.
>
> Edge cases I smell:
> - Accept arrives as the offer expires, or after the ride went to someone else.
> - Rider cancels as the driver accepts. The server picks one order and both hear the same answer.
> - Rider's request is retried after a timeout: one ride, not two.
> - Driver accepts, then goes silent before pickup: rematch after a limit, and that driver must learn it's gone. With a passenger aboard, silence changes nothing; the ride goes on.
> - The best driver is across a city's ownership line.
> - No free drivers: keep trying up to 5 minutes (guess), then say so plainly.
> - A driver goes offline holding an offer.
> - Two phones signed in as one driver.
