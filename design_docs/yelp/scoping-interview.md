# Scoping interview: Yelp

Scoping record: design_docs/yelp/scoping-record.md

The answers here come from a persona, at the user's request on 12/29/26, and are not the user's approval. The exceptions are SO1 and SO2 under Sign-off, which the user answered. `(guess)` marks an answer the persona gave from judgment, with no source behind it. [1] to [6] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/29/26
Answer: (guess) "A service where someone gives a location, and optionally a category or words, and gets a ranked list of nearby businesses worth going to. They can read a business's reviews and leave their own. 'Recommendation' means the ranking, the same for everyone at that spot, with no personal taste model." Basis: judgment; [1] puts personal recommendations out of scope. Confidence: medium; the real user should confirm. (12/29/26)

### F2
Question: Who is it for, and who else is affected?
Asked: 12/29/26
Answer: (guess) "People deciding where to go, usually on a phone and soon. Also affected: reviewers, business owners (a wrong rating costs them customers), and the moderators whose decisions change which reviews count." Basis: judgment. Confidence: high. (12/29/26)

### F3
Question: What does done look like: what would you check?
Asked: 12/29/26
Answer: (guess, except the 500 ms, which is from [1]) "I'd check that: search returns in under 500 ms at p99 at 17,400 searches/s, in Manhattan and in a rural county; an accepted review is never lost, and its author sees it at once; everyone else sees the new rating within 1 minute, and a permanently closed business leaves results within 5 minutes; a person has at most one review per business; search and business pages keep working while review writing is down." Confidence: medium. (12/29/26)

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/29/26
Answer: "At most five FRs, five NFRs and five edge cases, presentable in 45 to 60 minutes. No deadline, required product or existing system. I know of no prior decision, but I opened nothing else in the repo." Basis: the brief. Confidence: high on size, medium on the rest. (12/29/26)

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/29/26
Answer: "[1], for its requirements only; challenge its solution. Then [2] and [3] for what hurt Yelp in production. Alex Xu vol. 2's proximity service chapter also matches (from memory, not read). [1] excludes recommendations while this request names them, so settle answer 1 first." Confidence: high. The dump that came with it, in the persona's words, where [n] marks a source and every other figure is assumed or arithmetic: (12/29/26)

> **Load, at a practice target of 100M daily users [1]. Real user should confirm.**
> - Searches: 100M × 5 = 500M/day = 5,800/s; × 3 at mealtimes = 17,400/s.
> - Business pages: 100M × 3 = 300M/day = 3,500/s; 10,400/s at peak.
> - Reviews: 1M/day = 12/s; 35/s at peak. Reads to writes: 800 to 1.
> - Real Yelp is far smaller: 28M app devices a month [4]; 22M reviews a year [5], 0.7/s.
>
> **Data**
> - 20M businesses × 1 KB = 20 GB. Yelp has 8.4M active claimed locations [6], plus unclaimed ones.
> - Reviews: 330M today [4] × 1 KB = 330 GB, plus 365 GB/year at our target.
>
> **What makes it hard** (not data size)
> - "Best nearby" mixes distance, rating, number of reviews, text match and open now. A 5.0 from one review shouldn't beat 4.6 from 2,000.
> - Density is lopsided: thousands of restaurants within 2 km in Manhattan, none within 10 km in a rural county. No fixed radius suits both.
> - Ratings move backwards. Of 2025's reviews, 17% were not recommended and 11% were removed [5]. A rating must correct itself when a review is edited, hidden or deleted.
>
> **What goes wrong**
> - A business goes viral and thousands of reviews land in an hour. Viral posts caused 75% of Yelp's 2025 US review alerts [5].
> - Load piles onto a few busy cities. Yelp has reported uneven load across its search machines [3].
> - A retry posts a review twice.
> - Updates reach search late: minutes, in Yelp's older system [2].
>
> **Why the simple version fails**
> One table, filtered by a latitude/longitude box and sorted by average rating, scans too much in dense cities, returns nothing in sparse ones, and recomputes averages on every search.
>
> **Kinds of wrong**
> - Fatal: losing an accepted review, or search being down.
> - Annoying: a rating one minute old, or slightly different orders for two people.
>
> **Out, and why**
> - Personal recommendations: a second system.
> - Detecting fake reviews: we only obey a visible/hidden decision.
> - Photos, ads, bookings, messaging, maps: they don't change the core.
> - Claiming a business: assume verified owners; their edits are in.

### F6
Question: Is this restatement right? Someone gives a spot, and optionally a category or words, and gets the businesses near it worth going to, best first, in an order that is the same for everyone there. They open one, read its reviews, and can leave a single review of their own. Owners' edits and moderators' decisions change what others see. The hard part is the ranking, not the data size. Two of your three reasons why one table fails have cheap fixes: a stored star total and count replaces averaging on every search, and a nearest-first query replaces the fixed box. What one table can't absorb is scoring thousands of matches in a dense city at mealtime load, and scoring is what limited Yelp's own search [2]. So the case for building this rests on that one.
Default: yes.
Asked: 12/29/26
Answer: "Yes, with two changes. Say 'one machine', not 'one table': 17,400 searches/s × 5,000 matches is up to 87M scorings a second, about 90 cores at 1 µs each if every search were dense, which means a fleet and nothing exotic. The case also has a second leg: search must stay up while review writing is down, and one database fails as a whole." For the draft: "'fails on all three' overstates it. Use the F6 reasons." Basis: arithmetic, with 5,000 matches and 1 µs as (guess); [2] on scoring; F3. Confidence: medium. (12/29/26)

### F7
Question: The request says "recommendation", and [1] leaves personal recommendations out. Which one is this system?
Options: (a) a ranked search, the same for everyone at a spot, where a search with only a location is the recommendation: costs any personal taste, so two people with different tastes see the same list; (b) an order that depends on who is asking: costs a taste profile read on each of 17,400 searches a second, results that can't be shared between people, a rule for newcomers with no history, and one of the five FRs; (c) the ranked search now, and personal recommendations as a second system scoped on its own later: costs a second scoping and a second RFC.
Recommendation: (a). It is a full system at interview size, and (b) can be added on top of it later.
Asked: 12/29/26
Answer: (guess) "(a). (c) is (a) plus a promise to do more work, so leave that promise out. If the answer turns out to be (b), FR1 and the load both change, so settle this before signing." For the draft: "'the same for everyone who searches there' should say the order doesn't depend on who asks. Two people may briefly see different orders while a change spreads." Basis: [1] puts personal recommendations out of scope. Confidence: medium; the real user should confirm. (12/29/26)
Confirmed by: SO1, the user

### F8
Question: The pages disagree with your dump in four places: [1] says 10M businesses, not 20M; [1]'s 500 ms names no percentile; [3] blames uneven load on where Elasticsearch placed shards, not on busy cities; and thousands of reviews in an hour is only about 1.4 writes a second at 5,000 an hour, while [5]'s figures come to about 58 removed reviews per viral alert. Do you correct them?
Asked: 12/29/26
Answer: "Business count: use [1]'s 10M. My 20M was a guess, and 10 GB or 20 GB leads to the same design. The 8.4M in [6] is a search excerpt and counts claimed locations only. 500 ms: [1] gives no percentile. The p99 is mine; keep it and label it (guess). Uneven load: conceded. [3] is about shard placement. That searches bunch up in a few busy cities is my (guess), so don't cite [3] for it. Viral business: conceded. 5,000 reviews an hour is 1.4 writes/s, so EC2 as drafted tests almost nothing. Replace it with what does hurt: one business drawing 1,000 page views/s (about 10% of peak, (guess)), then thousands of its reviews being hidden, with the page still working and the rating still correct within 1 minute." (12/29/26)

### F9
Question: The plan has no round for four coverage rows and gives each a default: why now, a design exercise; existing state, greenfield, with businesses arriving in one bulk load and then through owners; blast radius, the callers are the app and website, owners' tools and a moderation tool; operations, left to the RFC. Any objection?
Default: none.
Asked: 12/29/26
Answer: "Agreed: design exercise, greenfield, operations left to the RFC. Objection, callers: the moderation side is mostly a program, not a person with a tool. At [5]'s 28%, 1M reviews a day means about 280,000 hide decisions a day, or 3.2/s and about 10/s at peak. Add the outside review-checking service as a caller. 'Then owners' changes' holds only if owners can add a business (1.6). Otherwise the catalogue can only shrink." (12/29/26)

## Round 1 of 3: Problem and core behavior

### 1.1
Question: Five things callers do come out of your dump: (a) search from a spot; (b) open a business and read its reviews; (c) post, edit or delete one's own review; (d) an owner edits or closes a business; (e) a moderator hides a review or makes it visible again. [1] has only the first three. Are these the five FRs?
Default: yes. Without (d) nothing can take a closed business out of results, and without (e) nothing can hide a review, and your done checks and dump need both.
Asked: 12/29/26
Answer: "Yes, these five. Keep (d) and (e) thin, because the review will spend its time on (a) and on keeping the rating right." Basis: F3 needs both; [1] leaves (d) out. Confidence: medium; the real user should confirm (d) and (e). (12/29/26)

### 1.2
Question: What does a search accept as a location: only a latitude and longitude, or also a typed place such as "Mission District" or an address?
Default: only a latitude and longitude. The app turns a place name into coordinates first, using a service outside this one, as `design_docs/delivery-service/requirements.md` already does.
Asked: 12/29/26
Answer: "Default. A neighborhood becomes its center point and loses its shape, which is fine here." Basis: judgment; [1] treats place names as a follow-up. Confidence: high. (12/29/26)

### 1.3
Question: How would you check that the order is right? A formula is the design's to choose, but the doc has to fix what any formula must do.
Default: three checks, each with everything else equal: the nearer business ranks higher; with the same number of reviews, the higher rating ranks higher; and a 5.0 from one review ranks below a 4.6 from 2,000. There is one order, with no choice to sort by distance or by rating.
Asked: 12/29/26
Answer: "The three checks and the single order are right, but they miss search by name, which [1] lists first. Add a fourth: searching a nearby business's full name returns it first, whatever its rating, with ties settled by the other three." Basis: [1]; the rule itself is a (guess). Confidence: medium. (12/29/26)
Revised by: 2.13

### 1.4
Question: You list "open now" among the things the order mixes. As a weight in a mix, nobody can test it. Should it be a yes-or-no filter instead, and are there other filters, such as price or minimum rating?
Default: "open now" is a filter the person can switch on, judged by the business's posted hours in its own time zone; it does not affect the order; and there is no other filter besides category and words.
Asked: 12/29/26
Answer: "Default; I withdraw 'open now' from the mix. A business with no posted hours is left out when the filter is on." Basis: judgment; [2] does rank on hours, but a filter can be tested. Confidence: high. (12/29/26)

### 1.5
Question: What does a business page show, and in what order do its reviews come?
Default: name, category, address, hours, the rating as the plain average of the visible reviews, the number of visible reviews, and the reviews 20 at a time, newest first, with no other sort. A hidden review is shown to its author only.
Asked: 12/29/26
Answer: (guess) "Default, with two additions. The author sees their hidden review marked as hidden, because letting them think it is public is deceptive. The author sees their own review at once, but the average may lag by the same minute as everyone's." Confidence: medium. (12/29/26)

### 1.6
Question: What can an owner do, and what is left of a business once it closes for good?
Default: a verified owner can add a business, change its name, category, location, description or hours, and close it permanently. A closed business leaves search, its page stays readable and marked closed, and it takes no new reviews.
Asked: 12/29/26
Answer: (guess) "Default, including adding a business, so FR4 needs 'add'. Three additions: every owner change reaches search within the same 5 minutes as a closing; an owner can undo a mistaken closing; and on a closed business authors can still edit or delete their reviews, and moderators can still hide them." Confidence: medium. (12/29/26)
Revised by: 2.6

### 1.7
Question: Who needs an account?
Default: nobody needs one to search or read. Review, owner and moderator calls arrive with a verified person and role from a sign-in service outside this system.
Asked: 12/29/26
Answer: "Default." Basis: judgment. Confidence: high. (12/29/26)

### 1.8
Question: You put out: personal recommendations, detecting fake reviews, photos, ads, bookings, messaging, maps and claiming a business. Should these go out too: accounts and sign-in, turning place names into coordinates, owners' replies to reviews, votes on reviews, saved lists and check-ins, suggestions while typing, and merging duplicate listings of one business?
Default: yes, all out.
Asked: 12/29/26
Answer: "Yes, all out. Leaving out merging has a price now that owners can add: a duplicate listing splits a business's reviews, so state it as a known gap." Basis: judgment. Confidence: high. (12/29/26)

### 1.9
Question: Which text do a search's words match?
Options: (a) the business's name, category and description: "ramen" works, but "patio good for dogs" finds only the places that say so themselves; (b) review text as well: finds the dog patio, but search then covers about 330 GB of reviews instead of 10 to 20 GB of businesses, every review write changes it, and a hidden review must stop matching; (c) name, category and description, plus the common terms from each business's reviews, refreshed once a day: finds most of what (b) does up to a day late, and costs a daily job over all reviews, with a hidden review's words matching until the next run.
Recommendation: (a). It leaves the ranking as the hard part, and (c) can be added without changing what callers see.
Asked: 12/29/26
Answer: (guess) "(a). Every word typed has to match somewhere in the name, category or description; otherwise '20 matches' in 1.10 has no fixed meaning." Confidence: medium. (12/29/26)
Revised by: 2.9

### 1.10
Question: In a rural county the nearest match may be 30 km away. What does the person get?
Options: (a) the caller sets the radius and may get an empty list: costs the person a second and third search to widen it; (b) the service widens the area by itself until it has 20 matches or reaches 40 km, and each result shows its distance: costs a limit we have to pick, and results that may be farther than the person wants to go; (c) the service widens by itself unless the caller sets a maximum distance: costs a second behavior to build and test.
Recommendation: (b). One behavior serves Manhattan and the county, and the distance shown lets the person judge. The 40 km is a guess.
Asked: 12/29/26
Answer: "(b), but not as worded. Stopping at 20 matches returns the nearest 20, so in Manhattan a great place 500 m away loses to 20 mediocre ones within 100 m, which defeats the ranking. Instead, every match within 2 km always competes, and the search widens past that only when there are fewer than 20, up to 40 km; if nothing matches by then, the person gets an empty list that says how far it looked." Basis: judgment; 2 km, 100 m and 40 km are (guess). Confidence: high on the flaw, low on the distances. (12/29/26)
Revised by: 2.11

### 1.11
Question: Someone who already reviewed a business posts another review of it. What happens?
Options: (a) refused, and they are pointed to editing the first: costs an error path, and a retry after a timeout looks just like a second review, so the service has to tell the two apart; (b) the new one replaces the old: costs the old text, which a person can overwrite without meaning to, but a retry is harmless because saving twice leaves the same review; (c) the new one is shown and the old one is kept as history: costs a second kind of review to store and hide, and a rule for which one counts.
Recommendation: (b). Posting and editing become one operation, "save my review of this business".
Asked: 12/29/26
Answer: "(b), but a retry isn't harmless as claimed. If a post times out, the author edits it, and the old retry then lands, it overwrites the edit; after a delete, it brings the review back. So a late retry must not undo a later edit or delete (widen EC1), and a hide must survive the author saving again, or deleting and reposting, until a moderator lifts it." Basis: working through the order of events; the hide rule is a (guess). Confidence: high. (12/29/26)

### 1.12
Question: Does a new review count before the moderators' side has judged it? In 2025, 28% of Yelp's reviews ended up not recommended or removed by staff [5].
Options: (a) it counts at once and stops counting if hidden: costs a rating that includes reviews later judged bad, more than one in four at Yelp's rates, until each decision arrives; (b) it waits for a decision: costs your 1-minute check, because the wait then belongs to a service we don't control, and if that service stops, no new review appears to anyone but its author.
Recommendation: (a). It is the only one that lets this system keep the 1-minute promise by itself.
Asked: 12/29/26
Answer: "(a). State the 1-minute bar both ways: a hide, edit or delete reaches everyone's rating as fast as a new review does." Basis: judgment; [5] for the 28%. Confidence: medium. (12/29/26)

## Round 2 of 3: Scale, failure and correctness

### 2.1
Question: How fast must each call be, and measured where? You have one bar, search under 500 ms at p99. [1] gives the 500 ms but no percentile and no measuring point, and nothing yet covers opening a business or saving a review.
Default: at p99 and at peak load, measured at the server, so the phone's network time doesn't count: a search within 500 ms, a business page within 200 ms, and a saved review confirmed within 1 second. The last two are guesses.
Asked: 12/29/26
Answer: "Keep only the search bar: 500 ms at p99, at peak, measured at the server. Leave the 200 ms page and the 1 second save to the design, because no design we'd consider would miss them." Basis: [1] for 500 ms; the p99 is a (guess). Confidence: high. (12/29/26)

### 2.2
Question: A mealtime peak of 3 times the average assumes everyone eats at the same hour, so one country. Is it one country served from one region, and how many years of reviews must the design hold? Your 1M reviews a day is also about five times what [4] and [5] suggest: 22M reviews a year from 28M monthly app devices is under one a year each, or about 215,000 a day from 100M people.
Default: one country and one region; keep the 3 times and the 1M, since both err on the high side and 35 writes a second is small either way; and size for five years, which is 10M businesses and about 2.2 billion reviews (330M today plus 5 × 365M), or 2.2 TB at 1 KB each.
Asked: 12/29/26
Answer: "One country, one region, 3 times and 1M: yes. Your 215,000 divides by monthly devices and multiplies by daily people; at two monthly users per daily one (guess) it is about 430,000 a day, so 1M is roughly double. Say 'about 2 billion reviews, 2 TB, after five years', and drop the 330M, which is Yelp's history and not ours: 5 × 365M is 1.8 billion." Basis: arithmetic on [4] and [5]; F9 loads businesses only. Confidence: medium; the real user should confirm the load and the single country. (12/29/26)
Confirmed by: SO2, the user, for the load and the single country

### 2.3
Question: How right does a rating have to be once its minute has passed? A stored total can drift a little each time a change is missed or counted twice, and nobody notices until an owner recounts.
Default: exactly right. One minute after the last change, the rating and the number of reviews equal what a fresh count over the visible reviews gives.
Asked: 12/29/26
Answer: "Yes, exact, but reword it: 'one minute after the last change' never comes for a business under constant review. Say the rating and count equal a fresh count over the visible reviews as they stood at most 1 minute ago." Basis: judgment. Confidence: high. (12/29/26)

### 2.4
Question: If the updates that feed search stop arriving, does search go on with old data, or fail? NFR3 promises 1 minute and NFR5 promises that search stays up, and both can't hold then. You called search being down fatal and an old rating annoying (F5). `design_docs/delivery-service/requirements.md` chose the opposite in its EC3, because old stock counts there could mislead a buyer.
Default: search and business pages go on with the data they have, however old, as an exception to NFR3. The staff who run the service are alerted once the data is more than 1 minute old, and the person searching is told nothing.
Asked: 12/29/26
Answer: "Default: go on with old data, as an exception to NFR3. Put it in NFR5's row and leave the alert and what the person is told to the design." Basis: F5, search being down is fatal and an old rating is annoying. Confidence: high. (12/29/26)

### 2.5
Question: What counts as accepted, what must it survive, and what does a reviewer see while review writing is down?
Default: a review, edit, delete, hide or owner's change is accepted once its caller gets a success, and from then on it survives losing any one machine or zone. Losing the whole region is out of scope. While review writing is down, a save is refused with an error and nothing is queued, so nothing looks accepted that isn't.
Asked: 12/29/26
Answer: "Default for what 'accepted' means and for surviving any one machine or zone; NFR4 should cover every confirmed change, not only reviews. Leave out 'refused, nothing queued': the definition already forbids confirming what isn't safe." Basis: judgment. Confidence: high. (12/29/26)

### 2.6
Question: Do your 5 minutes cover everything about an owner's change, on the business page as well as in search? And what happens to a review that arrives just after the business closes?
Default: yes, search and page both, and the owner sees their own change at once. A review that arrives in those 5 minutes may still be accepted, and if it is, it is kept and counted.
Asked: 12/29/26
Answer: "Search and page both, but drop the 5 minutes: use one bar, 1 minute, for every change. 2.14 already needs a 1-minute path into search, and owners' changes are few, about 4/s at one per business a month (guess), so a second number buys nothing. Leave the review that lands just after a closing, and the owner's own view, to the design." Basis: arithmetic; judgment. Confidence: medium; the real user should confirm the single bar. (12/29/26)

### 2.7
Question: The review-checking service can't judge a review it never sees. Does this system hand reviews to it, and whose word wins when it and a moderator disagree?
Default: every new or edited review is handed to the checking service, and none is skipped: if that service is down, reviews still appear and count, and wait their turn to be checked. The latest decision wins, whoever made it, because who outranks whom is the moderation side's business.
Asked: 12/29/26
Answer: "Default, as one clause in FR5: every saved review is handed to the checking service, and the latest decision stands. 'Latest' means latest made, not latest to arrive, or a delayed hide undoes a newer decision; how to ensure that is the design's job." Basis: same reasoning as EC1. Confidence: high. (12/29/26)

### 2.8
Question: How far down the list can a person go? Manhattan can have 5,000 matches within 2 km.
Default: 20 results at a time, up to the best 200. To see others, the person narrows the search.
Asked: 12/29/26
Answer: "Leave it to the design. Twenty a page with a cap near 200 is sensible, but no requirement depends on the cap." Basis: judgment. Confidence: high. (12/29/26)

### 2.9
Question: Under your rule that every word must match (1.9), "best ramen near me" finds nothing, because no business has "best" or "near me" in its name, category or description. It is also the costliest kind of search, since it widens all the way to 40 km to find nothing. Should the service help with the words?
Default: a little. It ignores a short fixed list of filler words ("best", "good", "near me", "the") and treats singular and plural, capitals and accents as the same. It does not correct spelling, so "ramne" gets an empty list.
Asked: 12/29/26
Answer: "Changed: every word must match except filler such as 'best' and 'near me'. Leave the word list, plurals, accents and spelling to the design. The reason is the empty list, not the cost: a word that no business uses can be ruled out without searching 40 km." Basis: judgment. Confidence: high. (12/29/26)

### 2.10
Question: Owners can add businesses (1.6), so some have no reviews at all. Your four ranking checks don't say where those rank. Where do they?
Default: such a business shows "no reviews yet" and ranks as if it had a typical rating: at the same distance, below a 4.6 from 2,000 reviews and above a 2.0 from 500.
Asked: 12/29/26
Answer: "Leave it to the design. The check that 5.0 from one review loses to 4.6 from 2,000 already forces any formula to treat few reviews as weak evidence, and zero reviews is the end of that scale. The RFC should say where new businesses land." Basis: judgment. Confidence: medium. (12/29/26)

### 2.11
Question: You widen the search when there are fewer than 20 matches within 2 km (1.10). The flaw you found is still there past 2 km: the search stops at the nearest 20, all 20 are shown, and the ranking only sorts them. In a suburb with 20 mediocre places within 2 km, a great one at 3 km never shows up. How many matches should compete before the search stops widening?
Options: (a) 20: costs exactly that, since outside dense areas the first page is simply the nearest 20; (b) 100: the first page is the best 20 of 100, and costs 80 more matches to score, which is little next to 5,000, plus results that are farther away and a rural search that reaches 40 km more often.
Recommendation: (b). Everything within 2 km still always competes. The 100 is a guess.
Asked: 12/29/26
Answer: "(b), and keep the 2 km rule: with 5,000 matches within 2 km, the nearest 100 all sit within about 300 m. Write both as one rule in FR1, 'ranks every match within 2 km, and at least the nearest 100, looking up to 40 km out'. Then EC3 is no longer an exception and shrinks to the empty list." Basis: arithmetic; 100, 2 km and 40 km are (guess). Confidence: medium. (12/29/26)

### 2.12
Question: Under F7, a search with only a location is the recommendation, so with no category every business in the area matches, dentists and plumbers included. Your 5,000 matches fits one popular category. Manhattan has about 100,000 businesses on 59 km² (from memory, not read), so about 21,000 within 2 km, four times your number. What does a search with only a location cover?
Options: (a) every business: costs up to 21,000 matches to score in the densest spot, 365M scorings a second instead of 87M if every search were like that, and a dentist can come first; (b) only categories people go out to, such as food, drink, shops and sights: costs a list of categories that somebody has to keep, and a rule that callers must know; (c) nothing, because a category or words become required: costs the very search F7 calls the recommendation.
Recommendation: (a). It needs no extra rule, a hungry person picks a category, and the dense case is then written down as 20,000 matches.
Asked: 12/29/26
Answer: "(a), with 20,000 matches as the dense case, but don't accept a dentist on the front screen. The app's opening screen sends a broad category such as food and drink, so a category must be able to be a group; the service then needs no list and no hidden rule." On F6: "the number is conceded, the conclusion isn't. At 20,000 matches the ceiling is 348M scorings a second, so the case for more than one machine gets stronger. One such search is about 20 ms of scoring at 1 µs each (guess), so 500 ms still holds." Basis: F7; judgment. Confidence: medium; the real user should confirm what the opening screen shows. (12/29/26)

### 2.13
Question: Your fourth ranking check puts a business first when the search is its full name, whatever its rating (1.3). Owners can rename their business (1.6), and nobody checks the names. An owner who renames theirs to "Ramen" comes first in every "ramen" search in the area. What should give?
Options: (a) keep the check as it is: costs a ranking that any owner can beat with a rename; (b) keep it, except when the words are also the name of a category: costs a business really named "Pizza" its first place, and one more condition to test; (c) drop it and let a name match be one factor among several: costs your check, because a full name can then return a better-rated partial match first.
Recommendation: (b). "Nearby" then means within the area the search covered.
Asked: 12/29/26
Answer: "(c), in a testable form. (b) leaves the hole open: 'Late Night Food' isn't a category, and a rename to it still takes first place. Make it the same shape as the other three: everything else equal, a business whose name is the words searched ranks above one that only mentions them. A rename then earns a nudge, and since every word must match, a distinctive name still has few rivals." Basis: judgment. Confidence: medium. "The cost is that a better-rated partial match can come first." (12/29/26)

### 2.14
Question: "Everyone sees the new rating within 1 minute" (F3): does that cover search results as well, both the rating shown there and the place in the order?
Options: (a) yes, all of it within 1 minute: costs a steady flow of about 45 changes a second at peak (35 saves and 10 hide decisions) into every copy of the data that search reads; (b) the business page within 1 minute, and search within 5, like an owner's change: costs a business that shows two different ratings on two screens for up to 5 minutes, and an unfair review that keeps its effect on the order for longer.
Recommendation: (a). 45 changes a second is small next to 17,400 searches, and results that ran minutes late were one of the things you listed as going wrong.
Asked: 12/29/26
Answer: "(a). Otherwise a hidden pile-on keeps pushing a business down after its page is already right." Basis: 45 changes/s against 17,400 searches/s. Confidence: high. (12/29/26)

### 2.15
Question: A data center zone fails at mealtime. Must search still meet its 500 ms at full load?
Options: (a) yes: costs about half as much capacity again, because with three zones any two have to carry the whole peak; (b) it must stay up, but may be slower than 500 ms until the capacity is replaced, as an exception to NFR1: costs slow searches at the busiest hour, and the risk that machines already at their limit fall over and take search down.
Recommendation: (a). You called search being down fatal, and (b) is how an outage in one zone becomes an outage everywhere.
Asked: 12/29/26
Answer: "(a). Allow a short burst of errors while traffic moves off the failed zone; how short is the design's to state." Basis: F5; judgment. Confidence: high. (12/29/26)
Revised by: 3.4

### 2.16
Question: The ranking checks (1.3) need a row of their own, and both the FR and NFR tables already hold their five. What makes room?
Options: (a) merge search latency (NFR1) and scale (NFR2) into one row, "at this peak load, a search returns within 500 ms", and give the ranking the free row: costs one row with many numbers in it; (b) merge durability (NFR4) and availability (NFR5): costs one row holding two different failures, a lost review and a search that is down; (c) leave the ranking checks to the design: costs the doc its only test of "worth going to", so nothing signed says that a 5.0 from one review loses to a 4.6 from 2,000.
Recommendation: (a). The latency bar means little without its load, so the two read well as one sentence.
Asked: 12/29/26
Answer: "(a)." On the whole doc: "Leave the fifth edge case row empty. EC1, EC2 and EC4 earn their place, and EC3 is now small. FR1 is too long to say aloud. Move the ranking checks to their own row, and the detail on words to the design. The review's time should go to ranking a dense city at peak, and keeping a rating exact through edits and hides. A rule that touches neither belongs in the RFC, or nowhere." Basis: judgment. Confidence: high. (12/29/26)

## Round 3 of 3: Trade-offs and walk-back

The rows were renumbered after round 2: the old NFR1 (latency) and NFR2 (scale) are now NFR1, and NFR2 holds the ranking checks.

### 3.1
Question: Three of your answers multiply. You called the scoring "a fleet and nothing exotic" at 90 cores (F6). The 20,000 matches of 2.12 make that about 350, and the spare capacity for a lost zone (2.15) makes it about 520, if every search named only a location in the densest spot. Do all matches within 2 km still compete there?
Options: (a) yes: costs up to about 520 cores of scoring at that ceiling, though the real mix sits far below it, because the opening screen sends a category; (b) at most the nearest 5,000 compete: brings the ceiling down to about 130 cores, and costs any great place more than about 1 km away in the densest spot, which then never shows in a search with only a location.
Recommendation: (a). The ceiling is not the expected load, and a design that finds the same best 20 without scoring everything is free to.
Asked: 12/29/26
Answer: "(a). The 520 cores are a ceiling for a mix of searches that won't happen, and (b) hides great places a kilometer away to save machines we may not need." Basis: arithmetic (20,000 × 17,400 × 1 µs × 1.5; the 1 µs is a (guess)). Confidence: high. (12/29/26)

### 3.2
Question: EC1 protects reviews from a late retry, but not an owner's "add a business" (FR4). If that call times out and is sent again, the business is listed twice, its reviews split, and merging duplicates is out of scope, so nobody can repair it. Should EC1 cover it?
Default: yes, by widening EC1 rather than adding a row: "A retried request arrives late: it never undoes a newer change, and never creates a second review or a second business."
Asked: 12/29/26
Answer: "Default, with your wording. It changes the design: adding a business needs a way to recognize a repeat, which saving a review gets for free from 'one per person per business'." Basis: judgment. Confidence: high. (12/29/26)

### 3.3
Question: EC4 makes the system remember that a review was hidden after its author deletes it. A person's legal right to have their data erased pulls the other way, and [1] leaves that law (GDPR) out. Do we too?
Default: yes. Add "legal requests to erase a person's data" to the out of scope line.
Asked: 12/29/26
Answer: "Default. What EC4 has to remember is that this person's review of this business is hidden, not the deleted text." Basis: [1] leaves GDPR out. Confidence: medium; the real user should confirm. (12/29/26)

### 3.4
Question: Walk-back: read the rows of `requirements.md` as they stand. Does each say what you meant? Three things to check: EC2 now says 5,000 hidden reviews where you said thousands; "searching the text of reviews" is on the out of scope line, so that 1.9 (a) binds the design; and a category group (2.12) does need a list of which categories belong to it, which I left to the design.
Default: yes to all.
Asked: 12/29/26
Answer: "Yes to your three checks: 5,000 is fine, review text stays out, and the group list is the design's. No to the rows as a whole." FR2, NFR4 and EC4 were fine as they stood. The rest, in the persona's reasons: Problem Statement, add the legal requests of 3.3. FR1, "the range rule can't be followed in one hearing", it "never says where words are looked up", and "'one ranking of every match' reads as returning all 20,000"; the widening moves to EC3. FR3, it "doesn't say what a second post does". FR4, "add their business", because "as written, any owner can change any business". FR5, "'the decision made last standing' trips the reader". NFR1, "if few searches are dense, a p99 over all of them can pass while every dense one is slow". NFR2, "a nearest-first list, with rating only breaking ties, passes every check, and so does a best-rated-first list with distance breaking ties. One reference business against three rivals rules out both, and the raw average too"; its new numbers are a (guess). NFR3, it "covers ratings, counts and owners' changes, but not the reviews themselves, so a hidden review could stay on the page". NFR5, "the burst has no number, business pages have no bar in NFR1 to meet, and nothing says when saving works again after a zone is lost. I left the burst to the design in 2.15; that was wrong"; its 1 minute is a (guess). EC1, as in 3.2. EC2, "still opens". EC3, "deleting it as written changes nothing in the design; the sparse case does"; the empty list joins the agreed points without a row. "Leave the fifth edge case empty." Basis: reading each row as a test. Confidence: high on the flaws, low on the new numbers. (12/29/26)

### 3.5
Question: Is there anything else: a constraint, a fear, a caller, or a promise already made that no row mentions?
Asked: 12/29/26
Answer: "No missing caller or promise, but one fear: the case for more than one machine rests on the 100M practice load. At a tenth of it, the worst case is about 35 cores, which one large machine can do, leaving only the outage argument. If the real user cuts the load, rewrite the Problem Statement first." Basis: arithmetic (1,740 searches/s × 20 ms). Confidence: medium; the real user should confirm the load. (12/29/26)

## Decomposition

### D1
Question: Is this one piece? The parts share one set of data, and the hard problem, keeping the ranking fresh and right, crosses all of them, so splitting search from reviews would cut through the middle of it.
Default: one piece, `yelp`, route `design`, handed to `/new-design yelp`.
Asked: 12/29/26
Answer: "One piece, `yelp`, route `design`." Basis: ranking reads what reviews, owners and moderators write. Confidence: high. (12/29/26)

## Sign-off

The user answered these, not the persona.

### SO1
Question: Does "local recommendation" mean one ranked list that is the same for everyone at a spot, with no personal recommendations (F7)?
Default: yes.
Asked: 12/29/26
Answer: "keep": one ranked list, the same for everyone at a spot, with no personal recommendations. (the user, 12/29/26)

### SO2
Question: Is the load a practice target of 100 million people a day in one country, with the figures that follow from it (F5, 2.2, 3.5)?
Default: yes.
Asked: 12/29/26
Answer: "keep": that is the size to design for. It is still an assumption about the world, so the `(assumed)` tags stay. (the user, 12/29/26)

### SO3
Question: Do you sign off? The user was shown every row in short form, with the doc's path, and six guesses by name: owners and moderators are in scope; search leaves out review text; the ranking test and the 2 km, 100 and 40 km limits; one minute for both freshness and recovery from a lost zone; old data stays up when updates stop, just-hidden reviews included; and legal erasure requests are out of scope. The smaller guesses were pointed to in the scoping record.
Default: yes to all.
Asked: 12/29/26
Answer: "yes" (the user, 12/29/26)

### SO4
Question: Who confirms the API, data model and data flow in the design loop, the persona or the user?
Default: the persona, with anything it is unsure about brought to the user.
Asked: 12/29/26
Answer: "the persona" (the user, 12/29/26)
