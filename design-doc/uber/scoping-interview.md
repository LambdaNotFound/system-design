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

## Round 1 of 3: Problem and core behavior

> Restatement: right. The three collapsed rows: fine. On signing: I'll decide and sign as the persona. Record it as that, on the user's instruction, not as the user's own approval.

### 1.1
Question: The boundary: what is out, and is there anything to add or bring back?
Default: out are surge pricing; payments, payouts and tips; shared, scheduled and multi-stop rides; food; airport queues; car classes beyond one; route-finding; ratings, chat, safety, vetting, fraud and fake GPS; ride history; position history; losing a whole region.
Asked: 12/30/26
Answer: "Add to the out list: changing the drop-off mid-ride, calls between rider and driver, and operators' tools. Bring nothing back." (12/30/26)

### 1.2
Question: What does a request take, and what does the rider see while waiting?
Default: pickup, drop-off and an accepted fare; one unfinished ride per rider.
Asked: 12/30/26
Answer: "Take it. While waiting, the rider sees "looking", how long they've waited, and that it stops at 5 minutes. No list of drivers tried, no queue position: declines are noise to them. The fare is fixed at request, even if a second driver takes over." (12/30/26)

### 1.3
Question: How is a good match worded so someone can pass or fail it?
Default: a ride goes to a free driver among those with the shortest travel times to it.
Asked: 12/30/26
Answer: "Your wording is lazy: "among those with the shortest times" passes almost anything. Mine: "Riders waiting together get free drivers within a 10-minute drive (guess), longest-waiting riders first when drivers are short, paired so that the total drive to pickup is the least possible." Check: replay a recorded round through an exact solver; the same riders must be served, with the total within 5% (guess)." (12/30/26)

> This changes F2, where I said the total wait beats whoever tapped first. That holds only while there are enough drivers. When they're short, least-total can pass over an awkwardly placed rider every round until they time out. Cost of my rule: some longer drives to pickup in a crunch.

### 1.4
Question: What does a driver see in an offer, and do repeated misses change anything?
Default: one offer at a time, 15 seconds; a decline or a timeout sends the ride to another driver, never the same one again.
Asked: 12/30/26
Answer: "Take it. The driver sees pickup point, drive time to it, drop-off, fare and a countdown. Showing the drop-off costs some cherry-picking, but hiding it just turns declines into cancellations. Three timeouts in a row (guess) put the driver offline, and the app says so: that phone is on a dashboard with nobody looking. Declines never count against them. A ride sent on keeps its original request time, so it goes near the front." (12/30/26)

### 1.5
Question: Which states does a ride have, who moves it, and can it go backwards?
Default: looking, driver on the way, arrived, on the ride, finished, cancelled, no driver found.
Asked: 12/30/26
Answer: "Your states are right. The driver moves it to arrived, on the ride, and finished. The system moves it to driver on the way (on an accept) and no driver found. One backwards move only: from "on the way" or "arrived" to "looking", when the driver drops out. The rider then gets a fresh 5 minutes. Finished, cancelled and no driver found are final. The driver may finish anywhere, since people get out early." (12/30/26)

### 1.6
Question: Who can cancel, and until when?
Default: the rider and the driver, any time before pickup; after a driver cancels, the ride looks again.
Asked: 12/30/26
Answer: "Take it, with one hole filled: the driver has arrived and the rider never shows. After 5 minutes at the pickup (guess) the driver can end the ride as a no-show, and it does not look for another driver. Otherwise we'd send drivers one by one to an empty kerb. After pickup nobody cancels; the driver finishes early." (12/30/26)

### 1.7
Question: What do rider and driver see after acceptance, and who else can read a ride?
Default: the rider sees the car and an arrival time, the driver the pickup point.
Asked: 12/30/26
Answer: "Take it. Only the rider and the ride's current driver can read it; a driver who dropped out loses access. The rider stops seeing the car at drop-off. Support reading rides is out." (12/30/26)

### 1.8
Question: How does a driver go online and offline, and what if two phones share one account?
Default: offline with an offer is a decline; offline is refused during a ride; the latest sign-in wins.
Asked: 12/30/26
Answer: "Latest sign-in wins, mid-ride too: the new phone takes over the ride, and the old one is told it's signed out and its messages are refused. Otherwise a dead battery strands a passenger's ride. Offline during an offer is a decline. Offline during a ride is refused. A rider may watch on two phones; that harms nothing." (12/30/26)

### 1.9
Question: Is there an operator action the design would change for?
Default: none.
Asked: 12/30/26
Answer: "None. Pausing a city is useful, but it's a switch in front of matching and changes nothing in the design." (12/30/26)

### 1.10
Question: Which functions stay, at most five, and what check proves each?
Asked: 12/30/26
Answer: "Five:" (12/30/26)

> - **Request.** Ask twice while a ride is unfinished: still one ride, and it reads back the fare accepted.
> - **Match and offer.** The 1.3 replay, plus: decline, and let another offer time out; each time the ride reaches a different driver, and no driver ever holds two offers or an offer and a ride.
> - **Carry the ride.** Try every move from every state: only the listed ones succeed, and both phones show the same state.
> - **Follow.** After acceptance the rider sees that driver's car and an arrival time; before it, and after drop-off, no position; a stranger gets nothing.
> - **Driver on and off.** An offline driver gets no offers, one who comes online does, and going offline mid-ride is refused.
>
> Cancelling belongs in "carry the ride", not in a sixth row.

### 1.11
Question: Is a driver about to finish nearby offered the next ride?
Options: (a) not until free; (b) one ride ahead, shorter waits, but a second promise that can break.
Asked: 12/30/26
Answer: "(a), not offered until free. Cost: a driver two minutes from finishing next door is ignored, so some pickups are slower and drivers sit idle between rides. I want "one driver, one promise" to be a rule with no exceptions, because that's the invariant the whole design defends. Name (b) as the first extension." (12/30/26)

### 1.12
Question: Can a better driver replace one who has accepted?
Options: (a) no, a match is final unless someone cancels; (b) yes before pickup, less driving, but people are told two things.
Asked: 12/30/26
Answer: "(a), final unless someone cancels. Cost: we knowingly keep some worse pairings when a closer car frees up seconds later. A swap means retracting something two people were told, and the 2-second batch already gets the cheap part of that gain." (12/30/26)

### 1.13
Question: What happens when no driver is free?
Options: (a) the rider waits in the system up to 5 minutes, needs a fair order; (b) told at once and asks again, moves the retries to phones.
Asked: 12/30/26
Answer: "(a), wait up to 5 minutes. Fair order is 1.3's rule: oldest request first among those a free driver can reach. Cost: we hold waiting state and must bound the retry work ourselves. With (b), phones hammer us at the worst moment, and the winner is whoever taps fastest. A rider with nobody in reach still waits, since drivers come online and finish rides." (12/30/26)

> Basis: judgment throughout, except batching, which follows the excerpt of Uber's matching page [4]. Confidence: high on 1.5, 1.8, 1.11 and 1.12; medium on 1.3 and 1.13; low on the exact 10 minutes, 5 minutes and three timeouts.
