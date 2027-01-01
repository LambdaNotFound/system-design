# Scoping interview: URL Shortener

Scoping record: design_docs/url-shortener/scoping-record.md

## Frame

The user asked on 12/29/26 for a subagent to simulate the interviewee, so every answer in this log is a stand-in's. "(from v2 …)" marks an answer the user gave for v2, by its entry in the log at tag `url-shortener-v2`. "(guess)" marks one the user has not given: those are theirs to confirm at sign-off.

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/29/26
Answer: A distributed URL shortener: a long URL goes in, a short one comes back, and opening the short one leads to the original. The same URL always gives the same short URL, for every user. (from v2 F1) (12/29/26)

### F2
Question: Who is it for, and who else is affected?
Asked: 12/29/26
Answer: Any user, no login, no auth; and the people who open a short link and expect to land on the original site. (from v2 F2) (12/29/26)

### F3
Question: What does done look like: what would you check?
Asked: 12/29/26
Answer: An RFC to present and defend in a 45 to 60 minute interview, at most 5 FRs, 5 NFRs and 5 edge cases, about 1,500 words, two deep dives (from v2 F3 and the updated skills). Every row is something an interviewer would ask about, and the crate is a later step (guess). (12/29/26)

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/29/26
Answer: Rust for the core logic, long URL to short plus the dedup check; still out are logins, custom aliases, abuse controls and operator tooling (from v2 F4, 1.6, 4.3, 4.5). No deadline, no imposed database, and gRPC only is reopened (guess). (12/29/26)

### F5
Question: Any page, book chapter, file, or repo I should read first, including which of v2's files, and anything else I should know before I read the sources?
Asked: 12/29/26
Answer: v2's interview log, requirement doc and conflicts table; the RFC and review ledger only after the rounds, so the requirements don't bend toward the old design; no book (guess, after v2 F5). The first load was 1 million creates a day, and the 100x came later to make the design properly distributed (from v2 2.1, 6.2). (12/29/26)

### F6
Question: Why rework v2? What bothers you about it?
Asked: 12/29/26
Answer: To redo it with the updated skills: nobody gets through 9 FRs, 15 NFRs and three amendments in 45 minutes. No specific complaint about the v2 design itself (guess). (12/29/26)

### F7
Question: Where should v3's requirements start: from v2's rows cut down to the caps, or from this frame alone?
Asked: 12/29/26
Answer: From v2's answers, cut to the caps and not ported row by row: each row earns its place, and validation, error codes and normalization detail go to the design, which starts fresh. (guess) (12/29/26)

### F8
Question: Is the restatement right? Anyone turns a long URL into a short one, without an account, for places where the long one doesn't fit or must be typed. Opening the short one leads to the original, for good: links never change or expire. Everyone who submits the same URL gets the same short URL, even when two people submit it at once. It runs distributed, in one region.
Asked: 12/29/26
Answer: Yes, with two fixes: links never change, expire or get deleted (from v2 1.5, 3.5), and opening one means a browser landing on the original page, which brings back the redirect v2 dropped (guess). (12/29/26)

## Round 1 of 3: Problem and core behavior

### 1.1
Question: v2's 9 functional requirements come down to four things a caller can count on: (a) submit a long URL and get its short URL; (b) open a short URL and reach the long one; (c) submit the same URL again and get the same short URL; (d) a link is permanent. Are these the functional requirements, with the fifth slot left empty?
Default: yes, four rows.
Asked: 12/29/26
Answer: Yes, four rows, the fifth left empty (guess at the cut; the behaviors are from v2 F1 and 1.5). (c) must say what "the same URL" means in one clause, and (a) should bound how short "short" is; v2 ended at 9 characters (v2 6.3). (12/29/26)

### 1.2
Question: v2 spelled out which long URLs are accepted: absolute http or https, at most 2,048 bytes, not on the service's own domain (v2 1.3, 1.7). The spec now leaves validation to the design. Leave it there, and keep only the size, since it sizes storage?
Default: leave validation to the design; the size goes with the scale numbers in round 2.
Asked: 12/29/26
Answer: Yes, validation goes to the design (guess). 2,048 bytes is the cap (from v2 1.7) and shouldn't size storage: the average does, assumed at 200 bytes in v2's first amendment. (12/29/26)

### 1.3
Question: The core entity is one record, a link: its short code, its long URL, when it was created. Callers do two things to it, create and open, and nobody changes one. Anything missing?
Default: nothing missing.
Asked: 12/29/26
Answer: The operations are right, though create means "get the existing link or make one" (from v2 3.1). No requirement reads the creation time, so leave it to the design (guess). (12/29/26)

### 1.4
Question: The boundary, from v2: accounts and login; custom aliases; editing, expiring, deleting or disabling a link; abuse controls; operator tooling; more than one region. An interviewer often asks about click counts too, which v2 never settled. Keep the list and add click analytics to it?
Default: keep it, and put click analytics out of scope.
Asked: 12/29/26
Answer: Keep the list and add click analytics (guess). Web UI stays out (from v2 4.6). Bring the browser redirect back in, and ask permanent or temporary again, since takedown and click counts, v2's reasons for temporary (v2 1.8), are both out (guess). (12/29/26)

### 1.5
Question: Why is doing nothing not good enough? v2's reason: a long URL doesn't fit an SMS or a printed page, and nobody types one correctly. Does it still hold?
Default: yes, unchanged.
Asked: 12/29/26
Answer: Still holds, with QR codes added (from v2 1.1); "hard to type" is enough. A case-sensitive code works against typing, so the alphabet belongs in the trade-offs (guess). (12/29/26)

### 1.6
Question: People open a short link in a browser and expect the original page (F2), but v2 served only gRPC, which a browser can't follow (v2 4.6). Is the browser redirect back in scope?
Options: bring it back, the service answers a browser's request with an HTTP redirect and the create call's protocol is left to the design, costs a second kind of caller to serve; stay with gRPC resolve only, one interface, but FR2 then needs a front end nobody has scoped; HTTP redirect plus gRPC imposed for create, keeps v2's preference at the cost of two protocols fixed before the design starts.
Asked: 12/29/26
Answer: Bring it back: QR codes, SMS and print all end in a browser. The create call's protocol is the design's. If gRPC still matters, HTTP redirect plus gRPC create is the fallback. (guess; reverses v2 4.6) (12/29/26)

### 1.7
Question: FR3 gives the same URL the same short URL. When are two long URLs the same?
Options: same after changes that never alter the page (surrounding whitespace, the case of the scheme and host, a default port), so /a and /a/ stay two links, costs a second code for what many readers see as one page; v2's rule, which also ignores a trailing slash, costs a permanent link to the wrong page on a site that serves /a and /a/ differently; byte for byte after trimming, simplest, costs a new code for every variation in case.
Asked: 12/29/26
Answer: Same after changes that never alter which page it is; /a and /a/ stay two links, and the query and fragment stay as given. A link nobody can fix shouldn't be able to point at the wrong page. (guess; reverses v2 F7 and 5.2) (12/29/26)

### 1.8
Question: Is the redirect permanent (browsers may remember it) or temporary (every open reaches the service)?
Options: leave it to the design, which weighs load against keeping control of a link, costs nothing now; impose permanent, less load, but a remembered link can never gain a takedown or a click count later; impose temporary, every open is a request to serve.
Asked: 12/29/26
Answer: Leave it to the design, and size the reads as if every open reaches the service. (guess; loosens v2 1.8, which chose temporary) (12/29/26)

## Round 2 of 3: Scale, failure and correctness

### 2.1
Question: How many long URLs are submitted a day? v2 began at 1 million and was raised to 100 million so the design had to be distributed (v2 6.2).
Default: 100 million a day, about 1,160 a second on average and 5 times that, 5,800, at peak.
Asked: 12/29/26
Answer: Same, 100 million a day, counting every submission, repeats included. (from v2 6.2 and its first amendment) (12/29/26)

### 2.2
Question: How many opens per submitted URL? v2 said 100, unevenly spread: a few links draw most of them (v2 2.2).
Default: 100, so about 116,000 opens a second on average and 580,000 at peak, sized as if every open reaches the service.
Asked: 12/29/26
Answer: Same, 100 opens per submission, uneven (from v2 2.2, 6.2). How uneven was never a number: the design states one as an assumption (guess). (12/29/26)

### 2.3
Question: How much must it hold, given that links are permanent? v2: 5 years of creates, 182.5 billion links; the longest URL 2,048 bytes and the average an assumed 200.
Default: keep all three; the average stays marked as assumed.
Asked: 12/29/26
Answer: All three stay (from v2 5.3, 6.2, 1.7). 182.5 billion treats every submission as a new URL, so it is an upper figure; the 200-byte average is assumed, never measured. (12/29/26)

### 2.4
Question: How fast, measured at the service without the client's network?
Default: an open takes at most 50 ms at p99 and a create at most 200 ms (v2 2.8, 2.5).
Asked: 12/29/26
Answer: Same, 50 ms and 200 ms at p99 (from v2 2.8, 2.5). The 50 ms ends when the service sends the redirect: loading the target page isn't the service's. (12/29/26)

### 2.5
Question: What may never go wrong? v2: no long URL ever gets two short ones, even when two people submit it at once or a node fails partway (v2 3.1), and a link whose create returned survives the loss of any one node or disk (v2 3.2).
Default: keep both.
Asked: 12/29/26
Answer: Both stay (from v2 3.1, 3.2). "A code never points at a different URL" (v2 3.5) is already in FR4. (12/29/26)

### 2.6
Question: How soon must a new link open? v2: from the moment create returns, on every node (v2 3.3).
Default: keep it.
Asked: 12/29/26
Answer: Same (from v2 3.3). With it goes an edge case: a node that can't tell whether a code exists answers "try again later", never a wrong "not found" (from v2 3.6). (12/29/26)

### 2.7
Question: How available must each side be? v2: opens 99.99% a month and creates 99.9%, with opens still working while creates are down (v2 3.4).
Default: keep it.
Asked: 12/29/26
Answer: Same numbers, opens keep working while creates are down, and "try again later" answers count against the 99.99% (from v2 3.4, C5). Whether losing a whole zone counts was never asked: put it as a trade-off. (12/29/26)

### 2.8
Question: Someone opens a code that was never issued. v2 answered not found, and sized 10,000 of these a second (v2 1.4, 6.4). Keep the answer as an edge case and drop the number, leaving that load to the design?
Default: yes.
Asked: 12/29/26
Answer: Not found, as an edge case (from v2 1.4), and drop the number (guess; v2 3.7 chose to bound this load). (12/29/26)

### 2.9
Question: v2 promised to survive the loss of one node or disk, but 99.99% is about 4 minutes a month and never said what happens when a whole zone, one of the region's data centers, is lost. What must the service survive?
Options: a whole zone, for stored links and for opens, costs every create a write to a second zone before it returns and spare capacity in every zone; one node or disk only, cheaper, but one bad data center can use up years of the 99.99% and lose links; a zone for opens only, creates may stop and links made in the last moments may be lost with the zone.
Asked: 12/29/26
Answer: A whole zone, for stored links and for opens: a lost link can't be made again with the same code. Creates may pause while a zone is lost, counted against their 99.9%. (guess; raises v2 3.2) (12/29/26)

### 2.10
Question: v2 chose to bound the load of never-issued codes and set 10,000 a second (v2 3.7, 6.4). Where does that number live now?
Options: in the not-found edge case, which keeps the bound and uses no non-functional row, costs a longer row; dropped, the design picks a number or forgets it; its own non-functional row, takes one of five.
Asked: 12/29/26
Answer: In the not-found edge case, on top of the normal opens (number from v2 6.4 and its NFR13; the place is a guess). (12/29/26)

### 2.11
Question: Load, capacity, latency, one short URL per URL, durability, new links opening at once and availability make seven non-functional rows before code length and guessability, and the cap is five. How are they cut?
Options: one scale row for load and capacity, "opens from the moment it is returned" in FR1, and the race and the failed create as edge cases, which leaves latency, durability, availability and one free row, costs FR1 a second clause; the race goes into FR3 instead of the edge cases, which makes FR3 carry three ideas; drop durability or availability, which leaves a promise out.
Asked: 12/29/26
Answer: One scale row, the new-link promise in FR1, and the race and the failed create as edge cases, each stating the whole promise: one short URL, never two. FR1 keeps "wherever it is opened", since v2 meant every node. (promises from v2 3.1 and 3.3; the layout is a guess) (12/29/26)

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: How long is a code, and which characters may it use? It is typed by hand, and at NFR1's 182.5 billion links the length decides how often a random guess hits a real link.
Options: at most 9 case-sensitive letters and digits, 1 guess in about 74,000 hits, costs typing errors on case and on O and 0; at most 8 of the same, a shorter code, 1 guess in about 1,200 hits; at most 11 lowercase letters and digits without look-alikes, easy to type, 1 guess in about 139,000 hits, costs two more characters.
Asked: 12/29/26
Answer: At most 9 case-sensitive letters and digits: most people scan or tap, and nine characters by hand still beats the full URL. (from v2 1.9, 6.3) (12/29/26)

### 3.2
Question: What does "hard to guess" promise? No length above stops a scan: at the 10,000 bad codes a second the service must absorb, a 9-character code gives up a real link about every 7 seconds.
Options: knowing some codes never helps to find another, which leaves random, hashed and scrambled-counter codes open, costs a small leak if the design hashes (whoever holds a long URL can check whether it was shortened); v2's rule, which also forbids computing a code from its long URL, forces random codes and settles the design's main choice here; no promise, sequential codes are fine and anyone can walk every link.
Asked: 12/29/26
Answer: Knowing some codes never helps to find another; hash, counter or random is the argument to have in the interview. Say too that random guessing finds links, so a short link isn't a private one. (from v2 5.1; dropping v2 C6, which the user kept again in v2's first amendment, is a guess) (12/29/26)

### 3.3
Question: One link goes viral and draws a large share of the 580,000 opens a second. Is that an edge case of its own? Four are drafted and the cap is five.
Options: no row, since NFR1 already says most opens go to a few links and NFR2 binds them, and the RFC states its own figure for the hottest link; a fifth row with a number, for example one link at 100,000 opens a second, costs a number nobody has measured.
Asked: 12/29/26
Answer: No row: the RFC states a figure for the hottest link and calls it assumed. (guess) (12/29/26)

### 3.4
Question: The edge cases as they stand: two people submitting the same new URL at once (EC1), a submission that fails partway (EC2), a stream of codes that were never issued (EC3), and a code the service can't check (EC4). Do these match, with the fifth slot left empty?
Default: yes.
Asked: 12/29/26
Answer: Yes, those four, and the fifth stays empty (from v2 3.1, 3.3, 3.6, 6.1; stopping at four is a guess). (12/29/26)

### 3.5
Question: FR4 says a link lasts forever and NFR1 says the service holds 5 years of links. The reading is that 5 years is the size to design for, and past it storage grows and no link is dropped. Is that right?
Default: yes.
Asked: 12/29/26
Answer: Yes: 5 years is the size to design for, storage keeps growing after that, and no link is dropped. (from v2 1.5, 2.7, 5.3 and its first amendment, Q4) (12/29/26)

### 3.6
Question: The decided trade-offs: the browser redirect is back (1.6); /a and /a/ are two links (1.7); permanent or temporary redirect is the design's choice (1.8); links and opens survive a lost zone (2.9); 9 case-sensitive characters (3.1); codes may be computed from the long URL, as long as codes don't reveal each other (3.2). Anything here you'd take back?
Default: nothing.
Asked: 12/29/26
Answer: Nothing to take back, but only the 9 case-sensitive characters match v2; the other five change something the user decided there and are theirs to confirm (guess). (12/29/26)

### 3.7
Question: Is there anything else, any constraint not yet said?
Asked: 12/29/26
Answer: Say that a URL is submitted through an API, protocol left to the design, since web UI is out (guess). HTTPS isn't in the doc: the user said yes to it in v2 4.4, and the design can state it (guess). Make NFR1 easier to read. No other constraint known. (12/29/26)

## Decomposition

### D1
Question: One piece, routed to a design: `/new-design url-shortener`, with the Rust core built later by `/implement-design`. Agreed?
Default: yes.
Asked: 12/29/26
Answer: Yes, one piece, `/new-design` next (the user's request, 12/29/26). The Rust core comes later (guess). (12/29/26)

## Sweep

### S1
Question: C6: EC3 says a never-issued code gets "not found", and EC4 says that when the service can't tell whether a code exists the reader never gets "not found". A never-issued code opened during such a failure falls under both. Which wins?
Options: EC4 wins and names EC3 as a row it overrides, costs some readers a "try again later" for a code that never existed; EC3 wins, costs a wrong "not found" for a real link that was just created.
Asked: 12/29/26
Answer: EC4 wins and names EC3: a wrong "not found" on a real link is the worse mistake, and this holds only while something has failed. (from v2 3.6) (12/29/26)

### S2
Question: G1: `http://example.com` and `http://example.com/` always name the same page (RFC 3986, from memory), but FR3's list doesn't ignore an empty path, so they get two short URLs. Add it?
Options: add an empty path to FR3's list, costs a few words; leave it, costs a second code for the most commonly typed form of a site's address.
Asked: 12/29/26
Answer: Add it, worded as a missing / right after the host: v2's trailing-slash rule already merged these two. (from v2 F7) (12/29/26)

### S3
Question: G2: Links last forever, but the service runs in one region, and nobody said what happens if the whole region is lost. Is that in scope?
Options: out of scope, said in the boundary, costs a permanent loss in a rare disaster; an off-region backup becomes a requirement, costs a row and a copy pipeline in the design.
Asked: 12/29/26
Answer: Out of scope, and the boundary says which rows it overrides, since it is a real hole in "forever"; the RFC gives one line on what a backup elsewhere would cost. (guess; the user was never asked about losing the region) (12/29/26)

## Sign-off

### U1
Question: To the user, not the stand-in: do you sign off on the draft, including the six decisions listed (`/a` and `/a/` are two links; a code may be computed from its URL; the browser redirect is back; survive a lost zone; permanent or temporary redirect is the design's choice; losing the region is out of scope), click counts out, HTTPS stated by the design, and the Rust crate as a later step?
Default: keep all six.
Asked: 12/29/26
Answer: "yes" (the user, 12/29/26) (12/29/26)

### U2
Question: To the user: commit the scoping files and start `/new-design`, with the user confirming the API, data model and data flow after the first draft?
Default: yes, and the user confirms.
Asked: 12/29/26
Answer: "yes" (the user, 12/29/26) (12/29/26)
