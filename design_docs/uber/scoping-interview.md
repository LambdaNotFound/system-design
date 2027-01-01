# Scoping interview: Uber

Scoping record: design_docs/uber/scoping-record.md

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

## Round 2 of 3: Scale, failure and correctness

> The split is fine, but the draft lost three decisions. FR4 needs the no-show: after 5 minutes at the pickup the driver can end the ride, and it doesn't look again. FR3 needs "three timeouts in a row put the driver offline" and "going offline is refused during a ride". FR2's 5% should be judged "by the positions and drive times known then".

### 2.1
Question: Which scale numbers are requirements, which does the design derive, and is there growth to hold?
Default: 1,000 requests a second, 2 million drivers online reporting every 4 seconds, 1 million rides under way, a biggest city of 70,000 drivers and 35 requests a second.
Asked: 12/30/26
Answer: "Requirements: 1,000 requests/s, 2 million drivers online, and a biggest city of 70,000 drivers and 35 requests/s, which decides whether one machine can own a city. Derived: rides under way, and the 4-second reporting, which is how the design meets 2.4. Take "every 4 seconds" out of the Problem Statement. No growth row; the RFC says in one line what doubling the biggest city changes." (12/30/26)

### 2.2
Question: How fast is a match, and is a driver within 1 minute ours to promise?
Default: where free drivers are within reach, 99% get a first offer within 5 seconds and 95% a driver within 1 minute.
Asked: 12/30/26
Answer: "I'm changing F3: drop "95% within 1 minute", since we can't promise people's answers. Ours: "while a free driver is in reach, 99% of offers, first or next, go out within 5 seconds of the request or the last miss." Test with simulated drivers. At 70% acceptance, 97.3% match within three tries, roughly a minute. That's a forecast." (12/30/26)

### 2.3
Question: Does "never two live offers or rides" cover the seconds when a phone still shows an offer that has ended?
Default: never, whatever crashes.
Asked: 12/30/26
Answer: ""Never" is about the server's record, where an offer is live until answered, timed out or withdrawn. A phone may show a dead offer for seconds; tapping it gets "gone". A driver has a ride only once the server says so; until then the app says "checking", and a repeated accept gets the same answer. Test: kill machines at random, then check that no intervals overlap." (12/30/26)

### 2.4
Question: How old may a position be, and what happens to a driver whose phone goes quiet?
Default: 99% at most 10 seconds old, for matching and on the rider's map.
Asked: 12/30/26
Answer: "I'm changing my 30 seconds, which clashed with this row. A driver silent for 10 seconds gets no new offer until they report, so for matching the limit is absolute. Riders see positions under 10 seconds old 99% of the time while the phone has signal, and otherwise see the age. Count age from arrival at our server; phone clocks lie. After 5 minutes' silence with no ride, they're offline (guess)." (12/30/26)

### 2.5
Question: What does losing a machine or a zone cost, and what happens to the offers open at that moment?
Default: no accepted ride and no told answer is lost; new requests work again within 1 minute.
Asked: 12/30/26
Answer: "Take it, for a machine or a zone. Open offers may die: the ride looks again with its original request time, and the driver isn't charged a miss. An accept that got no answer isn't an accept, unless a retry finds it was saved. The 5-minute clock keeps running; cost: some riders lose up to a minute of it." (12/30/26)

### 2.6
Question: Cities are kept apart: what is a city at its edge, where the best driver is across the line?
Default: trouble or a crowd in one city changes nothing in another.
Asked: 12/30/26
Answer: "A city is an area operators draw, with borders where few people ride; a joined-up metro is one city. Matching doesn't cross the line, as an exception to FR2. Cost: a rider at the edge may miss the closest car. A driver belongs to the city they're in, but an open offer or ride stays where it began until it ends. The handover must not break 2.3." (12/30/26)

### 2.7
Question: A stadium empties, 3,000 riders ask in one place and 200 drivers are near: which rows still hold for them, and for the rest of the city?
Asked: 12/30/26
Answer: "FR2, FR3 and 2.3 to 2.5 hold for everyone. 2.2 holds as worded: each freed driver gets an offer within 5 seconds. Most of the crowd gets no car: 200 drivers on 20-minute rides free up about 10 a minute, so roughly 250 of 3,000 are served in 5 minutes. Elsewhere in the city, speed holds where drivers are free, but neighbours in reach of the same drivers queue behind the crowd. That's fair, not a fault." (12/30/26)

### 2.8
Question: What does the arrival time promise?
Default: nothing; it is the maps service's estimate, refreshed with the car.
Asked: 12/30/26
Answer: "Take it. If the maps service is down, show the car without a time." (12/30/26)

### 2.9
Question: What may be lost for good, and what may be wrong for a few seconds?
Asked: 12/30/26
Answer: "Lost for good: positions, unanswered offers, miss counts. Never lost: a confirmed request, accept, ride move or cancel. Wrong for seconds: the car, the arrival time, and one phone's view of what the other did, 5 seconds at 99% while connected (guess)." (12/30/26)

### 2.10
Question: The travel-time service is slow or down: what does matching do?
Options: (a) use straight-line distance until it returns, worse pairings; (b) stop matching.
Asked: 12/30/26
Answer: "(a). Wait 1 second for travel times, then estimate from distance (guess), as an exception to FR2. Cost: a car across a river looks close." (12/30/26)

### 2.11
Question: A driver accepts, then goes silent before pickup: who ends it, and when?
Options: (a) the system after some minutes, may drop a driver who only lost signal; (b) only the rider, told that the driver is silent.
Asked: 12/30/26
Answer: "(a), 3 minutes (guess). Before that the rider sees the silence and can cancel. Cost: a driver who only lost signal may arrive to find the ride gone. The clock stops while we are the ones down. With a passenger aboard, silence never ends a ride." (12/30/26)

### 2.12
Question: When do an offer's 15 seconds start?
Options: (a) when it is sent, a slow network eats the driver's time; (b) when the phone confirms it, up to a limit.
Asked: 12/30/26
Answer: "(b), with a twist: the phone must confirm within 3 seconds, or the offer is withdrawn and counts as a timeout. Then 15 seconds run on the server's clock from that confirmation. Cost: one more message and state, and 18 seconds at worst. Gain: dead phones cost 3 seconds, not 15." (12/30/26)

> **Five rows:** scale, with isolation between cities (2.1, 2.6, 2.7); offer speed (2.2); one promise (2.3); freshness (2.4, 2.9); surviving a failure (2.5). 2.6's border, 2.10 and 2.11 are edge cases.
>
> **Least sure:** 70% acceptance, a pure guess, and showing the drop-off pushes it down. At 40%, three tries match only 78%. Then asking one driver at a time is too slow, and we'd offer a ride to several at once. "One live offer per ride" goes, accepting becomes a race with losers, and the first deep dive changes. The driver's side, one offer each, survives. So have the RFC state the acceptance rate at which it would switch. Second: the city line, if real metros have no quiet edges.

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: The search ends 5 minutes after the request, and an offer can be open at that moment.
Options: (a) the open offer finishes and may still win; (b) it is withdrawn at 5:00.
Asked: 12/30/26
Answer: "(a): no new offers after 5:00, but an open one finishes. Cost: up to 18 more seconds of waiting. A driver tapping accept in time shouldn't hear "gone"." (12/30/26)

### 3.2
Question: Can a driver who declined or missed a ride be offered it again, and is the row clear about it?
Asked: 12/30/26
Answer: "Fix the row. Anyone who declined, missed or left a ride never gets it again; it keeps looking for others. Cost: in a quiet town, the only driver can miss it by glancing away." (12/30/26)

### 3.3
Question: NFR2's 5 seconds can't hold in the minute after a failure: does NFR5 name the exception?
Asked: 12/30/26
Answer: "Yes, and to NFR4 too: positions go stale in that minute. Never to NFR3." (12/30/26)

### 3.4
Question: From which moment is an offer live for NFR3, when its delivery can't be confirmed?
Asked: 12/30/26
Answer: "Live from the moment the server records it, before sending, until it is withdrawn. Offers are numbered, the phone shows only the newest, and an accept names its offer, so a tap on the old one gets "gone". Cost: a card sometimes vanishes." (12/30/26)

### 3.5
Question: The driver alone says they have arrived: is a no-show accepted on their word, or checked against the car's position?
Asked: 12/30/26
Answer: "Check it, but only for the no-show, which ends the rider's ride. The 5 minutes count only while the car reports within 200 m of the pickup (guess). Cost: bad GPS blocks an honest driver, who can still leave the ride." (12/30/26)

### 3.6
Question: Every city shares one maps service and one sign-in: is their failure an exception to NFR1's isolation?
Asked: 12/30/26
Answer: "Their outage is out of our hands: maps down is EC3 everywhere, and sign-in down stops only new sign-ins. Their capacity is in our hands: one city's crowd mustn't use up every city's travel-time lookups." (12/30/26)

### 3.7
Question: Each driver who leaves restarts the 5 minutes: can a ride look forever?
Default: fine.
Asked: 12/30/26
Answer: "Fine, no cap. Each round needs a person to accept and then drop out, and the rider can cancel. Cost: a rare unlucky rider loops." (12/30/26)

### 3.7a, edge cases
Question: Does one of the left-out cases (no free driver, the stadium crowd, two phones on one account, a silent driver with a passenger, crossing a city line mid-offer) deserve a row more than one that is in?
Asked: 12/30/26
Answer: "The stadium deserves a row: it's the load that breaks naive retrying. It takes EC5's place, and EC5 folds into EC1. A silent driver with a passenger joins EC2. FR1 covers no free driver. Two phones and crossing a line mid-offer fall under NFR3; the RFC must walk through both." (12/30/26)

### 3.8
Question: Every row: keep, reword or cut.
Asked: 12/30/26
Answer: "Keep the Problem Statement, EC3, EC4 and LLD1. Reword:" (12/30/26)

> - **FR1** A rider can request a ride with a pickup, a drop-off and an accepted fare, one unfinished ride at a time, and see how long it has been looking; after 5 minutes it stops, once any open offer ends.
> - **FR2** Riders waiting together get free drivers within a 10-minute drive, longest-waiting first when drivers are short, paired so that the total drive, as known then, is within 5% of the least possible (assumed).
> - **FR3** An online driver with no ride gets one offer at a time, showing pickup, drop-off, fare and drive time, and has 15 seconds from its arrival to accept, which is final; a ride never returns to a driver who declined, missed or left it, and three misses in a row take a driver offline (assumed).
> - **FR4** The driver moves a ride through arrived, on the ride and finished; before pickup the rider can cancel, the driver can leave, which restarts the 5 minutes of looking, or the driver can end it as a no-show after 5 minutes within 200 m of the pickup (assumed).
> - **FR5** From acceptance to drop-off the rider sees the car and an arrival time; apart from what an offer shows, only the rider and current driver can read a ride.
> - **NFR1** Keep, but end: "and neither a crowd nor a failure in one city slows another (assumed)."
> - **NFR2** Whenever FR2 has a free driver for a waiting ride, 99% of offers go out within 5 seconds (assumed). *The old text failed for a rider correctly queued behind others.*
> - **NFR3** Keep; add "counting an offer from before it is sent".
> - **NFR4** A driver silent for 10 seconds gets no new offer until they report; while both phones are connected, 99% of positions shown are at most 10 seconds old, and of ride states 5 (assumed). *It named only the viewer's phone.*
> - **NFR5** Keep; add "as an exception to NFR2 and NFR4".
> - **EC1** An accept arrives late, twice, or as the rider cancels, or a request is repeated: the server picks one order, and every phone and retry hears the same answer.
> - **EC2** Keep; add "with a passenger aboard, the ride goes on".
> - **EC5** 3,000 riders ask in one place with 200 drivers in reach: the longest-waiting get them, the rest are told at 5 minutes, and NFR2 holds (assumed).
>
> "Going offline is refused during a ride" goes to the design.

### 3.9
Question: The deciding trade-offs, stated back, with the acceptance rate at which a ride would go to several drivers at once.
Asked: 12/30/26
Answer: "" (12/30/26)

> 1. One promise per driver, none ahead: idle minutes, for a rule without exceptions.
> 2. One driver asked at a time: slower than a race, but no losers. Below about 55% acceptance, three tries match under 90%, so switch to several.
> 3. Batch briefly, longest-waiting first when short: some longer drives, nobody starved.
> 4. Positions are disposable, rides are not.
> 5. Cities are walls: a missed car at the edge, for isolation.

### 3.10
Question: Is there anything else, that nobody asked?
Asked: 12/30/26
Answer: "Two things. The RFC should define "free" once: online, no live offer or ride, heard from within 10 seconds. And it should measure acceptance per city from day one, since line 2 rests on a guess." (12/30/26)

> With these edits I'd sign. Show me the final text first: I sign what I've read, and the record should say a persona signed.

## Conflict sweep

### C6 to C12
Question: Seven clashes a fresh reader found, each with options and a recommendation, and five wordings to confirm (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "C6 and C7: the rider decides after 3 minutes of silence; C8 to C12 agreed, C9 wider; signed with these nine rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C6, C7.** Neither (b) nor your (a) holds. A driver who loses signal on the way can arrive and pick the rider up without the server hearing either tap, so "arrived" can't be trusted any more than "on the ride". I'm reversing 2.11: silence never moves a ride by itself. After 3 minutes the rider chooses: look for another driver, or end the ride. That covers both cases without the server guessing who is in the car. Cost: a rider who isn't watching their phone waits longer.
>
> **C8.** Yes, all three, with an estimated drive time in the offer.
>
> **C9.** (a), but wider: nothing confirmed to a phone is lost except positions. A list will always miss one; this one also missed going offline. Only the run of three misses may restart. Which drivers missed a ride must survive, or FR3 breaks.
>
> **C10.** Yes.
>
> **C11.** Over 5 minutes: 10 a second, inside the city's 35. Cost: we make no promise for the same crowd inside one minute.
>
> **C12.** In FR3.
>
> **Wordings**
> - FR2: you read it right: choose who is served first, then pair for the least drive.
> - FR3: drop "final". I meant that the system never swaps a match (1.12), so say that.
> - FR4, EC2: yes to both. The ride keeps its place in line, and a silent driver who is replaced counts as having left.
> - NFR2: yes, from the moment both exist.
> - One driver at a time: a requirement, in NFR3. If acceptance falls below 55%, that's an amendment, not a designer's choice.
>
> | ID | Requirement |
> | --- | --- |
> | FR2 | Riders waiting together get free drivers within a 10-minute drive: when drivers are short the longest-waiting are chosen first, and those chosen are paired so that the total drive, as known then, is within 5% of the least possible (assumed). |
> | FR3 | An online driver with no ride gets one offer at a time, showing pickup, drop-off, fare and drive time, which is missed if their phone doesn't confirm it within 3 seconds or they don't answer within 15 more; the system never swaps an accepted driver for a better one, a ride never returns to a driver who declined, missed or left it, and three misses in a row take a driver offline (assumed). |
> | FR4 | The driver moves a ride through arrived, on the ride and finished; before pickup the rider can cancel, the driver can leave, which restarts the 5 minutes of looking but keeps the ride's place in line, or the driver can end it as a no-show after 5 minutes within 200 m of the pickup (assumed). |
> | NFR2 | **Offer speed.** 99% of offers go out within 5 seconds of the moment when both the waiting ride and the free driver FR2 gives it are there (assumed). |
> | NFR3 | **One promise.** By the server's record, whatever fails, a driver is promised to at most one ride at any moment and a ride to at most one driver, where a promise is an accepted ride or an open offer, counted from before it is sent. |
> | NFR5 | **Surviving a failure.** Losing any machine or zone loses nothing confirmed to a phone except positions, and everything works again within 1 minute, as an exception to NFR1, NFR2 and NFR4; open offers end without counting as misses, their rides keep their place in line, and a driver's run of misses may restart, as an exception to FR3 (assumed). |
> | EC2 | A driver is silent for 3 minutes during a ride: the rider can send it looking for another driver, as if the silent one had left, or end it, as an exception to FR4, and until then the ride stays as it is (assumed). |
> | EC3 | The travel-time service is slow or down: after 1 second matching and offers use drive times estimated from distance, and the rider sees the car without an arrival time, as an exception to FR2, FR3 and FR5 (assumed). |
> | EC5 | 3,000 riders ask in one place within 5 minutes, with 200 drivers in reach: the longest-waiting get drivers as they come free, the rest are told 5 minutes after they asked, and NFR2 holds (assumed). |
>
> **Signature.** I read the rest again: the Problem Statement, FR1, FR5, NFR1, NFR4, EC1, EC4 and LLD1 stand. With these nine rows pasted unchanged, **I sign it**, as the staff-engineer persona, on the user's delegated authority; the record should keep saying the user hasn't read it. If a later pass changes what a row means, the signature lapses and I need to see it again.
>
> In `scoping-record.md`, take the 3-second confirmation off the design's list and log 2.11 as reversed. Tell the RFC's author that acceptance and quiet city edges remain guesses.

### C13 to C17
Question: Five clashes the final check found, each with a recommendation, and four wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All five decided; signed with these six rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C13.** Yes, "as in FR1".
> **C14.** One phrase, limited to what the lost machine or zone served, or one dead machine would excuse everyone.
> **C15.** Yes, defined in the row.
> **C16.** Once the server knows the passenger is aboard, the rider can only end the ride. Before that, the rider picks either. "Look again" uses the original pickup; if they've moved, they end it and ask again. A ride nobody touches ends after 6 hours of driver silence (guess), the one case where silence acts alone. A returning driver is told it's over.
> **C17.** Yes, in FR3.
>
> **Wordings.** FR2's window: fine, the design's. FR4: yes, "before pickup" ends at "on the ride"; log it, no row change. NFR5: yes, only the offers it held. NFR2: not quite. A driver offered to an older rider first would start the next rider's clock too early, so the row now names the last condition met.
>
> | ID | Requirement |
> | --- | --- |
> | FR2 | Riders waiting together get free drivers, meaning those FR3 and NFR4 allow to be offered the ride, within a 10-minute drive: when drivers are short the longest-waiting riders are chosen first, and those chosen are paired so that the total drive, as known then, is within 5% of the least possible (assumed). |
> | FR3 | A driver can go online and, except during a ride, offline; online with no ride, they get one offer at a time, showing pickup, drop-off, fare and drive time, which is missed if their phone doesn't confirm it within 3 seconds or they don't answer within 15 more; the system never swaps an accepted driver for a better one, a ride never returns to a driver who declined, missed or left it, and three misses in a row take a driver offline (assumed). |
> | NFR2 | **Offer speed.** 99% of offers go out within 5 seconds of the ride waiting, its driver being free and the two being in reach, whichever came last (assumed). |
> | NFR5 | **Surviving a failure.** Losing any machine or zone loses nothing confirmed to a phone except positions, and whatever it served works again within 1 minute, until when only NFR3 holds there; open offers it held end without counting as misses, their rides keep their place in line, and a driver's run of misses may restart, as an exception to FR3 (assumed). |
> | EC2 | A driver is silent for 3 minutes after accepting: the rider can end the ride or, before pickup, send it looking for another driver as if the silent one had left, and otherwise it stays as it is until 6 hours of silence end it, as an exception to FR4 (assumed). |
> | EC5 | 3,000 riders ask in one place within 5 minutes, with 200 drivers in reach: the longest-waiting get drivers as they come free, the rest stop looking as in FR1, and NFR2 holds (assumed). |
>
> I checked these six against each other and the unchanged rows. **I sign the doc with them pasted unchanged**, as the staff-engineer persona on the user's delegated authority; the user hasn't read it.

### C18 to C21
Question: Four gaps the second final check found, each with a recommendation, and two wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All four decided, C20 reversing 1.6; signed with these five rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C18.** Agreed, plus EC1.
> **C19.** (a), but in FR3, so that FR2's "free" covers it.
> **C20.** The rider can end it at any time after pickup, reversing 1.6. Cost: a mistaken tap ends a live ride. EC2 shrinks.
> **C21.** Agreed.
>
> **Wordings.** The 5% holds for every round, whatever the window. EC5's riders are inside the 35.
>
> | ID | Requirement |
> | --- | --- |
> | FR3 | A driver can go online and, except during a ride, offline; online with no ride, they get one offer at a time, showing pickup, drop-off, fare and drive time, which is missed if their phone doesn't confirm it within 3 seconds or they don't answer within 15 more; the system never swaps an accepted driver for a better one, a ride never returns to a driver who declined, missed or left it, three misses in a row take a driver offline, and a driver whose ride ended or moved on without their tap, after pickup or while they were silent, gets no offer until they confirm the car is empty (assumed). |
> | FR4 | The driver moves a ride through arrived, on the ride and finished; before pickup the rider can cancel, the driver can leave, which restarts the 5 minutes of looking but keeps the ride's place in line, or the driver can end it as a no-show after 5 minutes within 200 m of the pickup; after pickup the rider can end it at any time (assumed). |
> | NFR2 | **Offer speed.** 99% of offers go out within 5 seconds of the ride waiting, its driver being free and the two being known to be in reach, whichever came last (assumed). |
> | NFR5 | **Surviving a failure.** Losing any machine or zone undoes nothing a rider or driver did that was confirmed to them, and whatever it served works again within 1 minute, until when only NFR3, EC1 and FR5's limit on who can read a ride hold there; open offers it held end without counting as misses, their rides keep their place in line, and a driver's run of misses may restart, as an exception to FR3 (assumed). |
> | EC2 | A driver is silent for 3 minutes after accepting: before pickup the rider can also send the ride looking for another driver, as if the silent one had left, and otherwise it stays as it is until 6 hours of silence end it, as an exception to FR4 (assumed). |
>
> Checked against each other and the rest. **I sign with these pasted unchanged**, as the persona, on the user's delegated authority; the user hasn't read it.
