# Scoping interview: Distributed Cache

Scoping record: design_docs/distributed-cache/scoping-record.md

The answers here come from a persona, at the user's request on 12/29/26, and are not the user's approval. The same day the user left the questions that shape the system to the persona ("let the staff engineer persona to make a call for these design questions"), so those answers are the persona's decisions at the user's request, not the user's own. Later that day the user left the signing to it as well (SO1). The Rust question (1.8) stays the user's. `(guess)` marks an answer the persona gave from judgment, with no source behind it. [1] to [13] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/29/26
Answer: "A shared in-memory key-value cache that runs on many machines and looks like one cache to the services that call it. It holds more data and takes more traffic than one machine can, and it keeps read load off the origin. We are designing the cache itself, the thing Redis Cluster or a Memcached fleet is, not how one app uses a cache." The origin is the database or service behind the cache. Basis: judgment, and the usual interview reading [6]. Confidence: high on the shape, medium on "the cache itself", which the real user should confirm. (12/29/26)
Revised by: F7

### F2
Question: Who is it for, and who else is affected?
Asked: 12/29/26
Answer: "Backend engineers in one company whose services read the same data far more often than it changes. They call get, set and delete. Also affected: the origin's owners, who go down first when the cache fails; the on-call engineer who replaces, adds and restarts nodes; end users, who never see the cache, only slow pages, errors or old data." Basis: judgment; [1] and [2] show the origin failing behind the cache. Confidence: high. (12/29/26)

### F3
Question: What does done look like: what would you check?
Asked: 12/29/26
Answer: "Six checks, all at peak load. (1) 10 million operations a second, with p99 under 2 ms for a single-key get, measured at the caller in the same region (guess). (2) Kill one node, then in a second run one whole zone: origin load stays under 2 times normal both times, and the lost keys are cacheable again within 10 seconds (guess). (3) Send 500,000 reads a second to one key: no node falls over, and p99 for other keys holds. (4) Let that same key expire: the origin sees a handful of reads for it, not thousands. (5) Add a node: only about its fair share of keys miss, not most of them. (6) Fill memory: sets still succeed, and no expired value is ever returned." Confidence: high on the list, medium on the thresholds and the zone run, which the real user should confirm. (12/29/26)

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/29/26
Answer: "No deadline, no existing system to fit, and no prior decision that I know of. One thing I do impose: 'run Redis Cluster' or 'use ElastiCache' is not an accepted answer, though comparing against them is welcome. The design should also be explainable without a vendor's settings." Basis: judgment, from the goal of learning and interview practice. Confidence: medium; the real user should confirm the no-product rule. (12/29/26)

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/29/26
Answer: [1] to [6], with [7] and [8] for figures only, and the two papers [9] and [10] if they can be opened. "I disagree with source 6 on three points: 100,000 requests a second is too small, 10 ms is too slow, and LRU is a mechanism." Confidence: high. The dump that came with it, in the persona's words: (12/29/26)

> The cache is not there to make things a bit faster. It is there because the origin can't carry the reads. The MIT notes say so directly: it is about "protecting the DB servers from massive overload". So the worst thing this system can do is not lose data. It is to stop absorbing reads all at once.
>
> Which kinds of wrong matter. Fatal: a drop in hit rate big enough to take the origin down. Serious: an old value that comes back and stays. Annoying: a miss, an early eviction, a lost set. We can trade the annoying ones for simplicity.
>
> Traffic. 300 million daily users (assumed) x 40 requests a day (assumed) = 12 billion a day. Divided by 86,400 that is about 139,000 a second on average. Times 3 for peak (assumed) is about 417,000. Times 24 keys per request (assumed) is 10 million cache operations a second. The MIT notes say one client request at Facebook fetches 20 to 500 keys, so 24 is at the low end.
>
> Why not the usual 100,000 a second: one Redis process does about that. The Redis benchmark page shows 72,000 SETs a second on random keys and 180,000 in another run, both without pipelining. At 100,000 total, sharding is only about memory, and a hot key is never a problem. The two best parts of the interview vanish.
>
> Data. 10 billion live items (assumed) x 1 KB = 10 TB. The 1 KB is assumed too. In the Twitter table the median cluster has 224-byte values and 36-byte keys. The plain average of the 53 listed value sizes is about 2.8 KB because a few clusters are huge. 1 KB sits between. Cap a value at 1 MB (guess).
>
> Feasibility only, not a design: 10 TB at 50 GB usable per node (assumed) is 200 nodes for one copy. 10 million / 200 = 50,000 operations a second per node. That is half of a 100,000 planning figure, so memory sets the node count, not traffic.
>
> Mix. About 10 reads per write. At 95% hits, 9.1 million gets a second give 455,000 misses, so 455,000 sets to refill. Add about 455,000 deletes or updates (assumed) and you get 10 million. The 95% is assumed. The median miss ratio in the Twitter table is 3.75%, so it is a fair planning value. Not every workload looks like this: the summary of the Twitter paper says more than 35% of its clusters are write-heavy, meaning over 30% writes. I would not design for those.
>
> Don't make hit rate a requirement. It depends on what callers store and how much memory they pay for. What we can promise is how much of it is lost when something breaks.
>
> Losing one node of 200. Misses go from 5% to about 5.5%, so origin load rises about 10%. That is survivable. But a request that reads 24 keys has an 11% chance of touching the dead node (1 - 0.995^24). So until callers stop waiting on it, one dead machine slows one page in nine. Fast detection and short timeouts matter more than the lost data.
>
> Losing a third of the nodes, say one zone. Misses go to about 37%, which is 7 times the normal origin load. If the origin is built for 2 times (assumed), it goes down. Surviving this means the data exists somewhere else, and that doubles memory from 10 TB to 20 TB. This is the most expensive question in the scope. My lean: yes, survive one zone, because a zone loss is exactly when the origin is weakest. Real user should confirm.
>
> Losing everything. If the origin has 455,000 spare reads a second at 1 KB each, that is 455 MB/s, and 10 TB takes about 6 hours to refill. The popular part returns much sooner. Lesson: never let it all go at once, planned restarts included. Slack's trigger was a routine agent upgrade, not a crash. The same step size had been fine twice the week before. It failed at peak.
>
> It doesn't heal by itself. When the origin is overloaded, queries time out, so the cache can't refill, so the origin stays overloaded. Slack had to throttle users to get out.
>
> The obvious simple version is hash(key) mod N. Going from 200 to 201 nodes moves about 99.5% of keys. Nearly everything misses, and the origin sees about 20 times normal load. Adding capacity causes the outage.
>
> The next simple idea is a cache inside each app server. Every server holds its own copy, so memory is wasted, a delete has to reach every server, and each deploy starts cold. One big machine fails too: 10 TB and 10 million a second don't fit, and it is a single point of failure.
>
> Hot keys. Splitting keys over nodes does nothing for one popular key. If popularity follows Zipf with exponent 1.0 over 10 billion keys, the top key gets 1 / 23.6, about 4% of traffic, so about 400,000 a second. In the Twitter table 31 of the 51 clusters with a figure are above 1.0, so this is not extreme. I would plan for 500,000 reads a second on one key, 5 times my per-node figure. Fair warning: AWS advertises over 1 million a second on one large node. I saw that in a search result for https://aws.amazon.com/blogs/database/achieve-over-500-million-requests-per-second-per-cluster-with-amazon-elasticache-for-redis-7-1 and could not read the page. So a big node might absorb it. The need still holds, because that node also serves its other keys.
>
> Size makes it worse. 500,000 reads a second of a 10 KB value is 40 Gbit/s. In Twitter's April 2018 incident hot keys filled the network cards on the hot nodes, and the detector missed it because it sampled 1% of requests (danluu.com page).
>
> Hot writes to one key (counters, likes) are a different problem. Out.
>
> Stampede. A key at 500,000 reads a second expires. If the origin takes 20 ms (assumed), about 10,000 identical reads leave before the first answer returns. One would do. I want this in the scope as behavior: when a popular key is missing, few callers go to the origin and the rest wait briefly or get the old value. It changes the API, and an API is hard to change later, so decide it now. The usual interview scope leaves it out. If you have to cut one functional requirement, this is the one to argue about. My lean is to keep it.
>
> Latency. 10 ms p99 is too loose. A database read by primary key is only a few milliseconds (assumed), so a 10 ms cache earns little. Fan-out also punishes the tail: with 24 keys in parallel, 21% of requests hit at least one read slower than p99 (1 - 0.99^24). I want p99 under 2 ms and p50 under 1 ms in the same region (guess).
>
> Staleness. Callers accept data a few seconds old. The MIT FAQ on Facebook says the same: a few seconds is fine, hours is not. After a set or delete is acknowledged, every reader should see it within 1 second in normal operation (guess). No strong consistency. Permissions and balances should be read from the origin, not from here.
>
> The old value that stays. A reader misses and reads x=42 from the origin. Someone changes x to 43 and deletes the key. The slow reader then stores 42. Meta's post describes this race and says the cache stays wrong indefinitely. An expiry on every entry puts a limit on it. My lean: every entry must have a TTL, default 1 hour, at most 24 hours (guess). Some clusters in the Twitter table commonly use days, one up to 92, so a cap will annoy someone.
>
> Lost writes on failover. Say a node dies with 10 ms of deletes not yet copied (assumed). 455,000 / 200 nodes is about 2,300 a second, so about 23 deletes are lost. 23 stale keys until their TTL is annoying, not fatal. I accept it. Redis Cluster accepts the same kind of loss in its spec.
>
> A node that comes back is different. Ten minutes away means about 1.4 million missed deletes. It must never serve what it held before. Slack flushes returning nodes for this reason. This is worth an edge-case row.
>
> Availability. 99.99% of requests get a hit or a clean miss in time (guess), which allows 4.3 minutes a month. A caller must never hang on a dead node. During a network split I prefer answering, perhaps with slightly old data, over refusing.
>
> Retries make things worse. In the Twitter write-ups, clients retried into overloaded nodes, or each decided alone that a node was dead and pushed the load onto the database.
>
> Full memory. Drop entries that are less likely to be read again. Never refuse a set because memory is full. Which policy is up to the design. The Twitter paper's abstract says plain FIFO does well on many workloads, so writing LRU into a requirement would be a mistake.
>
> Growth. Assume 2 times in two years (guess). Nodes are added and removed live, at peak if needed.
>
> Boundary. The caller reads the origin on a miss and writes the result back. The cache never talks to the origin. But finding the right node, and what happens when it is dead, is our problem and not the caller's.
>
> Candidate functional requirements: get, set, delete by key. Expiry on every entry. Evict when full. Add and remove nodes live. Limit the stampede on a missing popular key.
>
> Out, and why:
> - Durability and backups. The origin has the data. This is a cache, not a store.
> - Several regions. Another design's worth of consistency questions. One region, several zones.
> - Lists, sets, counters, transactions, queries. They don't change how the data is spread out.
> - Multi-key get as a server feature. A caller can send single gets in parallel.
> - Pushing database changes into the cache. Belongs to the caller's side.
> - Calling the origin on a miss. It ties the cache to every team's schema.
> - Quotas and isolation between teams. Real at this size, but it is a third deep dive that crowds out the first two. Assume trusted internal callers.
> - Encryption, auth and dashboards. Needed in real life, but they don't change the design.
>
> The two deep dives I would spend the hour on: one key too hot for one node, stampede included, and losing or adding nodes without hurting the origin.
>
> What the real user should confirm, most important first:
> 1. 10 million operations a second and 10 TB, not the usual 100,000 and 1 TB.
> 2. Surviving the loss of a zone, at twice the memory.
> 3. Stampede protection as a functional requirement.
> 4. The cache itself is designed, no product as the answer.
> 5. A TTL on every entry, with a cap.

### F6
Question: Is this restatement right? An in-memory key-value cache that many services in one company share, spread over many machines and used as one. Callers get, set and delete entries by key, read the origin themselves on a miss, and store what they read. Its job is to keep reads off the origin: at 95% hits the origin serves 455,000 of 9.1 million gets a second. Losing one value does no harm, since the origin has it; losing many at once is the worst failure, because the origin gets up to 20 times its usual reads and can't recover by itself. The two hard parts are one key read too often for one machine, including the moment it goes missing, and losing or adding machines without flooding the origin.
Default: yes.
Asked: 12/29/26
Answer: "Yes, with one word changed: losing one ordinary value does no harm. Losing the hot value does harm: it sends up to 500,000 reads a second to an origin used to 455,000." Basis: arithmetic. Confidence: high on the restatement; the load figures under it are still assumed. (12/29/26)

### F7
Question: F1 and the dump say the data and the traffic don't fit on one machine. The sources don't support that as written: one Redis process does 1.5 million SETs and 1.8 million GETs a second with 16 commands per batch [8], the lecture notes give about 1 million a second for one memcached server [3], and clouds rent machines with more than 10 TB of memory (from memory; please look one up and cite it). What survives is failure: one machine lost sends 9.1 million gets a second to an origin used to 455,000, and refilling 10 TB at 455 MB a second takes about 6 hours. Does memory or request rate also force more than one machine, or is failure the reason?
Default: failure is the reason the Problem Statement gives, and 10 TB and 10 million calls a second are given as the size, with no claim that no machine can hold them.
Asked: 12/29/26
Answer: "Failure. You are right and my claim was wrong. Default accepted." One machine can hold it: AWS lists machines with 13.2 TB and up to 35 TB of memory [11] and a 100 Gbit card, against 73 Gbit a second of reads, and a research system reports 65.6 to 76.9 million operations a second on one machine [12]. "But failure alone only proves two machines, not many." What argues for many small ones: one machine may hold at most 1/19 of the cached reads if losing it, before callers move away, is to keep the origin under twice normal: (0.10 - 0.05) / 0.95; two machines that split the reads would mean 10.5 times normal. Copying 10 TB to a replacement takes about 49 minutes over the 27 Gbit a second that reads leave free, against about 40 seconds for a 50 GB machine at 10 Gbit a second, and a second failure in that time loses everything. Every planned restart of a huge machine leaves the whole cache on one copy. "If callers switch to the other machine at once, the first point goes away. The other two stay. So the pair belongs in the design's alternatives. The requirement doc should not rule it out." New second sentence for F1: "It is spread over many machines so that no single failure takes away more than a small part of it, and it keeps read load off the origin." Confidence: high that size doesn't force it; medium on many machines over a pair. (12/29/26)

### F8
Question: The hot key check is 500,000 reads a second, "5 times my per-node figure" of 100,000. By the sources a server can do that: the Facebook paper's example server answers 500,000 requests a second [9, page 389], and the notes say about 1 million [3]. At 1 KB it is 4 Gbit a second, which a 10 Gbit card carries, so a design that does nothing about hot keys may pass. At 10 KB it is 40 Gbit a second. Which do you want: a larger value named in the row, a higher rate, or something else that a plain sharded design fails?
Default: the same 500,000 reads a second, of a 10 KB value.
Asked: 12/29/26
Answer: "Take your default, the same 500,000 reads a second of a 10 KB value, and add one clause: losing a machine that serves that key must also stay within NFR2. I withdraw '5 times my per-node figure'." Why not a higher rate: about 417,000 user requests a second arrive at peak, so a key that every request reads once gets 417,000. Why 10 KB: 40 Gbit a second is more than the 30 of the largest machine in AWS's ordinary memory family [13], and in [7] 3 of 53 clusters have mean values above 10 KB. Why the size alone is not enough: "a 100 Gbit/s card carries 40, so a plain sharded design can still buy its way out. The second clause closes that at any machine size." If the one machine holding the key dies and callers read the origin, its reads go from 455,000 to at least 955,000 a second, 2.1 times normal. (guess) on 10 KB. Confidence: high that a plain sharded design fails the pair of clauses, medium on 10 KB, which the real user should confirm. (12/29/26)

The persona added three remarks on the draft for round 1: NFR2's "never" covers the seconds before anyone notices a dead zone, and it means it that way, since "a short flood is what starts the collapse"; NFR3 clashes with the deletes it accepted losing when a machine dies; and NFR3 also covers the late store that puts an old value back. They are asked as 1.11 to 1.13 and 2.4.

## Round 1 of 3: Problem and core behavior

The persona opened its answers with one clash in the questions themselves: 1.2's default, that the caller decides whether to read the origin on "unavailable", undoes 1.3 and 1.11, since 10,000 callers that time out and then read the origin are the stampede again. Its rule for the whole round: "Only a 'not found' sends a caller to the origin, and one caller at a time gets it per key. 'Unavailable' is not permission to read the origin."

### 1.1
Question: A caller's day, as I understand it. It asks for a key and gets the value, or a clear "not found". On "not found" it reads the origin and stores the value with a lifetime. When the origin's data changes, the service that changed it deletes the key, rather than storing the new value, because two changes racing can store in the wrong order and leave the older one ([3], the FAQ). Is anything missing, and may a caller still overwrite a value directly?
Default: nothing is missing. Overwriting is allowed, the later store to arrive wins, and which one is right is the callers' business.
Asked: 12/29/26
Answer: "Yes to the default." Three things are missing: an overwrite is a change, like a delete, so it must also cancel a fetch in progress (1.12); overwriting is the right tool for a very hot key, because the key never goes missing, so it has to stay; and if the origin has nothing for the key, the caller stores a short-lived "nothing there" value, or every reader of that key waits for a value that never comes. "The caller does this. No row needed." Confidence: high. (12/29/26)

### 1.2
Question: What does a caller see when the cache can't answer, because a machine is slow, unreachable or being replaced? A cache that says "not found" then sends the caller to the origin, which is the flood you call fatal. In Slack's outage the callers could not tell the two apart.
Default: a third answer, "unavailable", never "not found", within a fixed short time, and never a hang. The caller decides whether to read the origin.
Asked: 12/29/26
Answer: Yes to "unavailable", never "not found", within a fixed short time, never a hang. No to "the caller decides": "on 'unavailable', fail or show the page without that data. A caller that still reads the origin does it under its own cap, and NFR2 does not count those reads. We can't enforce this, since callers are trusted. We can state it." It also corrected the question: in Slack's outage the replacement nodes were empty, so callers got true misses, and the page doesn't say they confused misses with errors. The page was read again and the persona is right; the claim is dropped. "A third answer does not help when an empty machine takes over and honestly says 'not found' for everything. NFR2 has to cover that case too." Confidence: high on the answer, medium on callers behaving. (12/29/26)

### 1.3
Question: For a popular key that is missing (FR3), "a few callers" can't be marked pass or fail. How many callers may be sent to the origin for one missing key, what if the one that was sent never comes back, and does the rule cover every key or only popular ones?
Default: every key, so nobody has to decide what is popular; one caller at a time; and if it stores nothing within 1 second, the next one that asks is sent.
Asked: 12/29/26
Answer: Yes to all three: every key, one caller at a time, the next one sent after 1 second (guess). Shorter sends more reads to an origin that is already slow; longer blocks a hot key when its fetcher crashes, and Facebook's 10 seconds [9] is too long for a key on every page. One allowance: if the machine that tracks the fetch dies, a second caller may be sent. "Pass or fail: delete a key read 500,000 times a second. The origin gets 1 read, or 2 if a machine dies in the middle." Confidence: high on one at a time, medium on 1 second. (12/29/26)

### 1.4
Question: What do operators do? I have: add a machine, remove one on purpose, and replace one that died, all while callers go on. Is there anything else a person does to the cache, such as emptying it, or dropping every key of one team at once?
Default: nothing else. Dropping keys in bulk is out: a caller can put a version in its keys instead.
Asked: 12/29/26
Answer: "Yes, plus one: restart a machine for an upgrade. It is the most common operation and it started Slack's outage [1]. FR4 should say add, remove or restart. Bulk drop is out, and so is emptying the cache, which sends the origin 20 times its reads." Confidence: high. (12/29/26)

### 1.5
Question: One cache shared by many teams: a team that stores a lot pushes out the others' values, and the paper has separate pools because of it [9, page 389]. You leave quotas out. Do you accept that one team can lower another's hit rate, and with it raise the load on the other's origin?
Default: yes, accepted and said in the out of scope line; separate caches for separate teams are the way out.
Asked: 12/29/26
Answer: "Yes, accepted. Say it in the out of scope line. A team that can't live with it runs its own cache." Confidence: high for this scope. (12/29/26)

### 1.6
Question: You rule out "run Redis Cluster". Does that also rule out Memcached or Redis as the program that runs on each machine, with our own routing, copying and stampede control around it, which is what Facebook did [9]?
Default: yes. The RFC designs the machine's own store too, as far as the requirements force it, and may compare itself with both products. It lands as a Low-level Design Preference.
Asked: 12/29/26
Answer: "Yes. Decided: no Redis or Memcached inside the machine either. Comparing with them is welcome. One limit: the store on one machine gets a paragraph in the RFC, not a deep dive." What the rule costs: stock Memcached already offers versions of 1.3 and 1.12 [14], and in a real company the persona would start from that. "The other choice would have meant an RFC about routing, copies and recovery around a bought store, with the stampede part mostly given." Confidence: medium. (12/29/26)

### 1.7
Question: The boundary. Out: keeping data the origin doesn't have, so no backups; several regions; anything but one value per key (lists, counters, transactions, queries); fetching many keys in one call; reading the origin for the caller; carrying database changes to the cache; quotas between teams; sign-in and encryption, since callers are trusted internal services; hot writes to one key. Anything to add or take back?
Default: that list.
Asked: 12/29/26
Answer: That list, plus emptying the cache or dropping keys in bulk, and data where a one second old answer is unsafe, such as permissions and balances, which are read from the origin. "In the doc, name only the ones a reviewer would ask about: durability, several regions, richer types, reading the origin for the caller, quotas, security. The rest can stay in the scoping record." Confidence: high. (12/29/26)

### 1.8
Question: Should the cache's core be built in Rust later, as the repository's other crates were? This is the real user's to say. It gets a default and no row.
Default: yes, one core mechanism, after the design is approved.
Asked: 12/29/26
Answer: "No objection to the default. It is the real user's to say, and nothing in the scope should bend for it." (12/29/26)

### 1.9
Question: The first of the two choices that decide what this system is. When a machine is lost, may the values it held be lost with it?
Options: (a) yes, it is a cache: the origin has every value, and copies exist only to keep the origin's reads down (NFR2): costs a promise callers might expect, since any value can vanish at any time; (b) no, a confirmed value survives the loss of any one machine or zone: costs a wait for a second zone on every store, two copies of everything, no dropping of values when memory is full, and refused stores when the other copy can't be reached, so it is an in-memory store, a different system; (c) the caller chooses per key: costs building both.
Recommendation: (a). It matches "the worst thing this system can do is not lose data", and (b) contradicts EC2, where a full cache drops values.
Asked: 12/29/26
Answer: Decided: (a). "A lost machine may lose its values. The promise is about the origin's reads (NFR2), not about any one value. The other choice, (b), would have meant an in-memory database: it waits for a second zone on every store, refuses stores when full or cut off, and is a different interview question." Two consequences: FR1 needs the exception that a value may disappear before its lifetime ends; and "losing a value is harmless, but losing a delete brings an old value back", which is left to round 2. Confidence: high. (12/29/26)

### 1.10
Question: The second. After a set or a delete is confirmed, may a reader briefly see the old value?
Options: (a) yes, for up to 1 second: costs callers that need the newest value a read of the origin; (b) no, every read that starts after the confirmation sees the change: costs either one machine answering all reads of a key, which a 40 Gbit a second hot key (EC1) and a lost zone (NFR2) both rule out, or a change that waits for every copy and stalls when one can't be reached; (c) the caller that made the change sees it at once and the others within 1 second: costs tracking who changed what, for a caller that already knows the new value.
Recommendation: (a). The paper's users accept a few seconds ([3], the FAQ).
Asked: 12/29/26
Answer: Decided: (a). "The other choice, (b), would have meant that one unreachable copy stalls every change to its keys, or that reads of a hot key all go to one machine, which EC1 rules out. What the user sees: someone edits their name, reloads at once, and may see the old name for a second. The service that made the change already has the new value and can show it. That is why (c) isn't worth its cost. This is the promise while machines are healthy. What it becomes when one dies is round 2." Confidence: high on (a), medium on 1 second (guess). (12/29/26)

### 1.11
Question: While one caller fetches a missing key, what do the others get? Your answer in the dump, "wait briefly or get the old value", collides with your check 6, "no expired value is ever returned", and with NFR3 after a delete.
Options: (a) they wait, and get the new value or "unavailable" when a short time limit runs out: costs latency for up to one origin read, about 10,000 callers held at 500,000 reads a second and 20 ms, and errors when the origin is slow; (b) they get the old value, marked as old: costs an exception to FR2 and NFR3 and a wider answer format, and lets deleted data show, but a slow origin hurts no reader; (c) each caller says which it wants: costs both paths and a choice in every call.
Recommendation: (a). It keeps every other row free of exceptions. The design can still refresh a popular key shortly before its lifetime ends, so that waiting is rare.
Asked: 12/29/26
Answer: Decided: (a). "The others wait, then get the new value or 'unavailable' at the time limit. The other choice, (b), would have meant that a deleted post or a changed privacy setting could still show, for as long as the origin is slow." What (a) costs: if the one fetcher crashes, readers of that key get "unavailable" for up to 1 second. Two things make that rare: one caller can be told to refresh a popular value before its lifetime ends, and a service that changes a hot key can overwrite it instead of deleting it. Waiting readers miss NFR1's 2 ms, so FR3 must name that exception. Confidence: high on (a) after a delete, medium that waiting stays rare. (12/29/26)

### 1.12
Question: The late store. A caller misses and reads x = 42; someone changes x to 43 and deletes the key; the slow caller then stores 42. You first accepted this until the lifetime ends, and your F8 remarks now want it covered.
Options: (a) refuse the late store: costs the cache remembering, per key being fetched, that a delete came in, and the caller handing back what it was given with the miss; (b) accept it: costs an old value for up to 24 hours, which your own source calls not acceptable ([3], the FAQ).
Recommendation: (a), as an edge case row. The paper's one token does this and 1.3 together [9, page 388].
Asked: 12/29/26
Answer: Decided: (a). "Refuse the late store, as an edge case row. The other choice, (b), would have meant a wrong value for up to 24 hours from an ordinary race, not from a failure." Refuse it if the key was deleted, overwritten or refilled since the miss, and also when the cache no longer knows, for example after a machine died: a wrong refusal costs one more origin read, a wrong acceptance up to 24 hours of old data. Only about 9,100 fetches are in progress at any moment (455,000 a second of 20 ms each), so remembering them is cheap. What the cache can't catch: a caller that reads a lagging copy of the origin and stores the old value in good faith, so callers commit the change before they delete the key and fetch from a copy that has it. Confidence: high. (12/29/26)

The persona asked that four things open round 2: NFR2 doesn't cover adding or restarting machines, though going from 200 to 201 with hash(key) mod N gives the origin about 20 times its reads; an empty machine that takes over answers "not found" for many different keys, which one caller per key doesn't stop; what a lost delete costs; and the time limits. It also asked for one more default metric: how long a change takes to reach every copy.

## Round 2 of 3: Scale, failure and correctness

The persona opened its answers with two more holes in the rows. "Normal" had no number in NFR2, so a cache that forgets everything after a minute has a very high "normal" and passes: name it, 455,000 a second in all. And NFR2 said "the origin" when there are many: with each team's keys on its own machine, losing one raises the total by about 10%, but gives that team's origin up to 20 times its reads, so the row must hold for each origin.

### 2.1
Question: The load, as the size to design for: at peak 9.1 million reads and 910,000 stores and deletes a second, 10 billion values averaging 1 KB, so 10 TB before any second copy, with 95% of reads finding a value. Is that the peak today, with your doubling in two years met by adding machines (FR4), or must the first version carry twice as much?
Default: it is the peak to design for, and growth is met by adding machines.
Asked: 12/30/26
Answer: Yes. "It is the peak to design for, and growth is met by adding machines. One at a time still works: 200 more machines at about 7 minutes each is one day." Confidence: high on the rule, medium on the load. (12/30/26)

### 2.2
Question: NFR1's "99% of reads within 2 ms" passes with one machine of 200 dead, since that machine serves only 0.5% of the reads. It also passes when a hot key ruins every key stored beside it. How should the row be worded so that one bad machine shows?
Default: NFR1 stays a bar over all reads, and EC1 names the keys stored on the same machines as the hot one.
Asked: 12/30/26
Answer: "Your counterexample holds. Default accepted, with one addition: 99% of reads in any minute. Without a window, a bad hour hides in a good month. EC1 names the neighbors, and NFR4 (2.4) covers the dead machine." Confidence: high. (12/30/26)

### 2.3
Question: One time limit for everything that goes wrong: a dead machine, a machine too busy to answer, and a reader waiting for another caller's fetch (FR3). What is the longest a call may take before it says "unavailable"? An origin read is about 20 ms, so the limit has to leave room for one.
Default: 100 ms, for every call, whatever is broken. Stores and deletes get no latency bar of their own; the design proposes one.
Asked: 12/30/26
Answer: Yes, 100 ms for every call (guess). Keys are read in parallel, so a page loses 100 ms once, not 24 times. Stores and deletes get no other bar. "Unavailable" on a change means "unknown", not "didn't happen": the caller retries with a delete, which is safe to repeat, since repeating an old overwrite could wipe out a newer one. "This belongs in the RFC, not a row." Confidence: medium on the number. (12/30/26)

### 2.4
Question: NFR2 and "unavailable" together leave a hole. Since "unavailable" never sends anyone to the origin, a cache that answers "unavailable" for a third of the keys after a zone loss, for hours, passes NFR2. How soon after losing a machine or a zone must every read get a value or "not found" again, inside NFR1?
Default: within 10 seconds, from your check 2, and 99.99% of calls a month get something other than "unavailable".
Asked: 12/30/26
Answer: "Your counterexample holds. Yes to both numbers (guess), as a new NFR4. Together with NFR2 it closes the hole: 'unavailable' is banned after 10 seconds and 'not found' is capped, so the values have to be there." Losing a machine means any machine, also one that only keeps track of the others. "Don't count readers who time out because an origin is slow. That is not the cache failing." Confidence: high on having both, medium on the values. (12/30/26)
Revised by: 3.2

### 2.5
Question: Planned work. Does NFR2's limit, twice the normal reads, also hold for adding, removing and restarting a machine at peak? And is one event at a time enough, so that losing a machine while a zone is out, or restarting two at once, is not promised?
Default: yes to both. The RFC says how soon after an event the next one is safe.
Asked: 12/30/26
Answer: Yes to both, with two additions. Planned work gets no 10 seconds of grace, since the operator knows it is coming, so it stays inside NFR1 too. And the pace needs a ceiling, or "after a day" passes: every machine can be restarted within 24 hours, which for 200 machines is 7 minutes each. "No row needed. Put it in the record." Confidence: high. (12/30/26)

### 2.6
Question: How suddenly can a key become hot? In Twitter's 2018 outage the detector noticed too late [2]. If operators list hot keys by hand, a plain design passes EC1.
Default: without warning, from nothing to 500,000 reads a second at once, and NFR1 holds again within 10 seconds (guess).
Asked: 12/30/26
Answer: Yes: without warning and at once, with NFR1 back within 10 seconds (guess). "NFR2 holds the whole time. That is free, because 'unavailable' sends nobody to the origin." Confidence: high on no warning, medium on 10 seconds. (12/30/26)

### 2.7
Question: "Values less likely to be read again are dropped" (EC2) can't be marked pass or fail: dropping at random would claim it too. At 910,000 stores a second of 1 KB, a full 10 TB turns over in about 3 hours, so a value nobody reads lives about that long. What would you check?
Default: a value read in the last minute is never dropped to make room while one unread for an hour remains (guess). That rules out plain first in, first out, which you wanted left open.
Asked: 12/30/26
Answer: "Your counterexample holds: random dropping could claim the row. But the default fails sound designs too." The hour is judged over the whole cache while a machine sees only its own values, and "never" rules out comparing a small sample, a normal way to do this. The turnover figure was off too: overwrites reuse their own room, so only the 455,000 refills a second need new room and 10 TB turns over in about 6 hours or more, not 3. Instead: "fewer than 1 in 1,000 values dropped for room had been read in the last minute (guess)". At most 5.5% of the values are read in a minute, so random dropping would hit about 1 to 5 in 100 and fails, picking the least recently read of 5 random values hits about 5 in 10 million and passes, and plain first in, first out fails: "I give that up: it only has to remember that a value was read." Confidence: high on the two flaws, medium on the number. (12/30/26)

### 2.8
Question: FR3 stops many callers fetching one key. It doesn't stop many different keys from ending together: a job that stores 5 million values in a minute with a lifetime of 1 hour makes 5 million misses an hour later, 83,000 a second for that minute, and 100 million values would make 1.7 million a second, nearly 4 times normal. Is that the cache's problem or the caller's?
Default: the caller's, by varying its lifetimes, which is what Twitter's callers do [10, section 4.4]. The design may offer it.
Asked: 12/30/26
Answer: "Yes, the caller's problem. The design may offer help." The question's 1.7 million a second is the ceiling, not the likely case: a miss happens when the key is next read, and an average key is read once in 18 minutes, so 100 million average values ending together give about 90,000 misses a second. Confidence: high. (12/30/26)

### 2.9
Question: A zone is lost. What must the cache do about the third of the values it held?
Options: (a) they are still there: every value has a second copy in another zone, so reads go on within 10 seconds and the origin sees nothing new: costs 20 TB of memory instead of 10; (b) one copy, and missing values come back at the rate the origin can spare: costs about 2 hours for 3.3 TB at 455 MB a second, though the popular part returns first, with "unavailable" for the rest; (c) promise it for one machine only, and accept that a zone loss takes the origins down: costs the promise at the moment the origins are weakest.
Recommendation: (a), written as the behavior, not the copies: the 10 seconds of 2.4 cover a zone.
Asked: 12/30/26
Answer: Decided: (a), as behavior. "Losing a zone is covered by NFR4's 10 seconds and by NFR2, and the row says nothing about copies. (b) would have meant 'unavailable' on less popular data for about two hours. (c) would have meant dropping the promise at the moment it matters most." A second copy of everything is not forced: NFR2 allows 455,000 extra misses, 5.3% of the cached reads, so values that get up to 15.8% of the reads can go without one, and with a Zipf exponent of 1.0 copying the most read 2.4% of values would be enough. One cost to state: the machines left must carry 1.5 times their usual load inside NFR1. Confidence: high. (12/30/26)

### 2.10
Question: A machine dies just after it confirmed a delete. You accepted about 23 lost deletes per machine; for a zone it is about 1,500 (455,000 a second, a third of them, 10 ms). Each leaves an old value for up to 24 hours, and your source calls hours not acceptable ([3], the FAQ).
Options: (a) accept it, as an exception to NFR3 bounded by the lifetime: costs deleted or changed data showing again for up to a day after a crash, which is what Redis Cluster accepts [5]; (b) no exception: a change is confirmed only once losing a machine or a zone can't undo it: costs about 1 ms on each change to reach another zone, and changes to the affected keys get "unavailable" for up to 10 seconds after a loss, until the lost copy is out of use; the caller then retries; (c) accept it but shorten the longest lifetime to about 1 hour: costs more origin reads for data that rarely changes.
Recommendation: (b). Values may vanish, but an old one never comes back, which is a rule a reviewer can test. It doesn't stall changes for long, since the wait ends when the lost copy is dropped.
Asked: 12/30/26
Answer: Decided: (b), for deletes and overwrites only. "I take back the lost deletes I accepted. (a) would have meant that a deleted post can show again for up to a day after a crash, and nobody is told. (c) would have meant more origin reads and still an hour of wrong data." The price: after losing one machine, up to about 23,000 changes get "unavailable" and a retry within 10 seconds, against about 23 silent old values; for a zone, up to 3 million against about 1,500. "A loud failure that heals in seconds beats a silent one that lasts a day." Refills are left out: losing one is losing a value, which 1.9 allows, and making them wait would keep missing keys missing. What stays with the caller: if the service dies before its delete is confirmed, the old value lives until its lifetime ends. Confidence: medium to high. (12/30/26)

### 2.11
Question: A machine or a zone is cut off from the others, but some callers still reach it. Your dump prefers "answering, perhaps with slightly old data, over refusing". It can't know what was deleted elsewhere.
Options: (a) it stops answering within 1 second: costs "unavailable" for callers that reach only that side; (b) it goes on answering: costs an exception to NFR3 with no limit but the lifetime, and two sides that both take changes.
Recommendation: (a). NFR3 then holds without exceptions, and EC3 covers both the machine that is cut off and the one that comes back.
Asked: 12/30/26
Answer: Decided: (a). "A machine that is cut off stops answering within 1 second. I take back 'answering over refusing'. (b) would have meant two sides that both take changes, and old values for up to 24 hours on one of them." Under the round 1 rule "unavailable" doesn't hurt the origin, so refusing is only annoying and an old value is serious. The danger for the design: "if every machine needs one referee to know it is not cut off, losing the referee silences the whole cache in 1 second. NFR4 covers this through 'any machine'." Confidence: high. (12/30/26)

### 2.12
Question: The whole cache is empty, on its first day or after two zones are lost. Then the origins get up to 20 times their reads, the failure you call fatal, and NFR2 as worded doesn't cover it.
Options: (a) not covered: callers are moved over gradually on the first day, and losing two zones is out of scope: costs the promise in the worst case; (b) the cache limits how many "not found" answers it gives out a second for each origin, and says "unavailable" beyond that: costs a limit that somebody sets and keeps right for each origin, and pages that fail while the cache fills, but no failure of the cache can then take an origin down.
Recommendation: (a) for this scope, though (b) is the stronger system: it adds per-origin settings, and it is a third deep dive.
Asked: 12/30/26
Answer: Decided: (a), said in the out of scope line. "(b) would have meant the cache guarding a limit for every origin. Set too low, that limit is an outage the cache causes itself." The better reason: only the origin's owner knows what it can take, so the limit belongs there, and an origin that refuses the excess still answers the rest, so the cache can refill. On the first day callers move over gradually. "This is the likeliest hard question in the review." Confidence: medium. (12/30/26)

For round 3 the persona raised whether a crashed fetcher's "unavailable" answers count against the 99.99%, who counts "normal" for a new origin with no history, and leaving the fifth edge case empty.

## Round 3 of 3: Trade-offs and walk-back

The persona opened its answers with two gaps it would not sign over. NFR4 brings only reads back, so after a zone loss a cache that refuses every overwrite and delete passes it, and the monthly figure takes about 95 minutes to notice: changes must succeed again within the same 10 seconds. And a zone cut off for more than about 13 minutes breaks the monthly figure too, so EC3 must name NFR5 as well as NFR4. It added one exception for FR3: a second caller may be sent when the machine that tracks the fetch is lost (1.3).

### 3.1
Question: Two answers of yours no longer reach a row. F1, as revised by F7, says the cache is spread out "so that no single failure takes away more than a small part of it", and nothing in the rows says so: two huge machines, one per zone, pass every row, and for up to 10 seconds after losing one, every overwrite and delete would fail, 4.5% of all calls, or half of all calls if callers don't switch at once. And the clause you added to EC1 in F8, that losing a machine which serves the hot key stays within NFR2, tests nothing since round 1: a lost key now sends one caller to the origin, not 500,000, so one machine with a 100 Gbit card holding the hot key passes, and its loss blanks that key on every page for 10 seconds.
Options: (a) one clause in NFR4 for both: losing one machine never makes more than 2% of calls "unavailable" (guess), and EC1 points at NFR4 instead of NFR2: costs a guessed number, and it moves the pair from open to rejected; the hot key is 5% of calls, so one machine can't be its only home, while 200 machines lose about 0.5%; (b) a 100 KB hot value, 400 Gbit a second, which no card carries: costs a less usual value size, and the pair still passes; (c) leave both: costs a doc whose rows two machines can meet.
Recommendation: (a).
Asked: 12/30/26
Answer: Decided: (a), at 2% of calls in any second (guess). "Your arithmetic holds. You are right that my clause in EC1 tests nothing since round 1." The window matters: "without 'in any second', 10 bad seconds disappear in a month." If callers wait until the dead machine is noticed, about 52 machines are needed to pass, and if they switch at once 5 can: "it rejects the pair without dictating a machine count, which is what I want." It covers any machine, also one that decides who is alive. "(b) would have meant testing a network card, not a behavior, and (c) would have meant a doc called distributed cache that two machines satisfy." The pair of huge machines moves from open (F7) to rejected by NFR4, and still belongs in the design's alternatives. Confidence: high on (a), medium on 2%. (12/30/26)

### 3.2
Question: The 99.99% a month. In 2.4 you don't count readers who time out because an origin is slow, and for round 3 you do count those who wait on a crashed fetcher. The cache sees the same thing in both cases, a store that doesn't come, so it can't tell them apart.
Options: (a) count neither: "99.99% of calls a month get something other than 'unavailable', apart from FR3's waiters", as a row of its own, NFR5, since NFR4 would pass 45 words: costs the fifth and last NFR slot; (b) count both: costs the cache's target to every slow origin; (c) drop the monthly figure: costs a hole, since NFR1 lets 1 call in 100 be refused for ever, 100,000 a second.
Recommendation: (a), and NFR1 says "get a value or 'not found'", so that a quick "unavailable" doesn't count as a fast read.
Asked: 12/30/26
Answer: Decided: (a), as NFR5. "The cache sees a missing store in both cases. I take back counting the crashed fetcher. (b) would have meant that one team's slow origin puts the cache in breach. (c) is worse than you wrote": NFR1 covers only reads, so every overwrite, delete and refill could be refused for ever. Yes to "get a value or 'not found'" in NFR1. Confidence: high. (12/30/26)

### 3.3
Question: NFR3 while keys move. When a machine is added, a delete can go to a key's new machine while a caller that hasn't heard yet still reads the old one. Your wording covers "no failure", not planned work, and every machine is restarted.
Default: NFR3 holds through planned work too: "no read that starts more than 1 second after a confirmed overwrite or delete returns an older value, whatever is lost, moved or restarted". No edge case row of its own.
Asked: 12/30/26
Answer: Yes, with one addition, "unless a caller stores it again", since a caller that refills from a lagging copy of the origin breaks the row and the cache can't see that. Confidence: high. (12/30/26)

### 3.4
Question: EC3 against NFR4. A zone that is cut off answers "unavailable" for as long as the cut lasts, so callers who reach only that side never get their reads back in 10 seconds.
Default: EC3 names NFR4 as its exception, for those callers only.
Asked: 12/30/26
Answer: Yes, with NFR5 added. Callers on the good side see a normal zone loss, so NFR4 holds for them. Confidence: high. (12/30/26)

### 3.5
Question: The longest lifetime, 24 hours. After 1.12, 2.10 and 2.11 no failure or race leaves an old value behind, so the cap only limits callers' own mistakes: a service that dies before its delete, or a refill from a lagging copy of the origin. It costs a refetch a day for data that never changes. Keep it?
Default: keep it, as the only thing that ends such a mistake.
Asked: 12/30/26
Answer: Yes, keep 24 hours (guess), as the only thing that ends a caller's mistake. It costs at most 116,000 reads a second, a quarter of normal, if all 10 billion values never changed. "I drop the 1 hour default lifetime from my dump: FR2 makes the caller give one." Confidence: high on having a cap, medium on 24 hours. (12/30/26)

### 3.6
Question: Your last two points. "Normal" for a new origin with no history, and the empty fifth edge case. The candidates left were values that end together (2.8, the caller's), an empty cache (2.12, out), and a crashed fetcher (inside FR3).
Default: how normal is measured is the design's to say, with no row, and the fifth edge case stays empty.
Asked: 12/30/26
Answer: Yes to both. A new origin is the empty cache case (2.12): its callers move over gradually, and normal is what it gets once its values are cached. Confidence: high. (12/30/26)

### 3.7
Question: The walk-back. The draft in requirements.md now has every decision in it. Read each row as it stands. Is it what you decided, and does any pair of rows fail to hold together? I changed your wording in five places. FR3 says what the waiting readers get. NFR3's exception is "unless a later fetch from the origin brings it back", because "unless a caller stores it again" would also excuse the late store that EC4 refuses. NFR4 says "stores and deletes" for "changes". EC1 names its 10 seconds as an exception to NFR1. The out of scope line has the second loss before the first is repaired (2.5).
Default: yes to all.
Asked: 12/30/26
Answer: "The decisions are all there. But I found five lazy designs that pass the rows and would embarrass us. I would want these closed before signing." (1) NFR4 promises nothing about one dead machine's keys: one machine of 200 is 0.5% of reads, so NFR1 is never broken, its keys can stay dark for about 14 hours before NFR5 notices, and a machine that is slow, not dead, passes for ever. (2) Nothing says the cache has to keep anything: FR2 lets a design drop everything after 5 minutes. (3) A full cache can freeze: dropping each new value as it is stored passes EC2. (4) Repair can take for ever, since a second loss is out of scope with no time limit: 10 minutes for a machine (guess), left open for a zone. (5) Planned work can blank a machine's keys: at most 1 call in 10,000 "unavailable" meanwhile (guess). One rule was missing too: "NFR2 only works if 'unavailable' sends nobody to the origin, and no row says so. Put it in FR1." The wording changes: yes to four; the fifth is hole 4. No two rows contradict each other, during the 10 seconds after a loss or during planned work. Each of the five, and the rule, is now in a row. Confidence: high on the holes, medium on 10 minutes and 1 in 10,000. (12/30/26)

### 3.8
Question: Is there anything else: something you know, expect a reviewer to ask, or would be sorry to find missing after signing?
Asked: 12/30/26
Answer: Nothing that needs a row. For the record: with a second copy of everything it is nearer 400 machines than 200, so restarting them all in 24 hours leaves 3.6 minutes each, and "I would allow 48 hours (guess)"; about 5,000 caller machines (guess), which decides the connections per machine; NFR1's 10 million calls include no retries, and the RFC should say how callers retry, since retries at once can double the load at the worst moment [2]; 1 MB is a validation limit. Questions it expects in the review: an empty cache (2.12), why not two huge machines (NFR4), why not Redis (LLD1), what the second copy costs. Its regret: "the rows are tight enough to test but hard to say aloud", so the presenter should open with the two hard parts and use the rows as the checklist. (12/30/26)

## Decomposition

### D1
Question: One piece or several? I see one design piece: the hot key, the copies and the recovery share one idea of where a key lives, so none can be designed alone.
Default: one piece, route `design`, handed to `/new-design distributed-cache`.
Asked: 12/30/26
Answer: "Yes, one piece, route `design`. Who may fetch a key, who may refuse a late store, where the hot copies are and who takes over after a loss all follow from where a key lives. Splitting them would mean designing that twice." Confidence: high. (12/30/26)

## Sweep

A fresh reader answered ten builder's questions from the doc alone and then listed contradictions and ambiguities. S1 to S5 put its contradictions, and S6 and S7 two gaps found beside them. The new wording is already in the draft.

### S1
Question: C20, FR3 against itself. "One caller at a time" and "the next after 1 second" can't both hold when an origin takes 3 seconds, since three callers are then fetching.
Default: one caller is sent, and no other for 1 second unless the key changes meanwhile, because a delete cancels the fetch in progress (1.12) and the next reader must be able to fetch the new value. The exception for two callers covers a lost zone as well as a lost machine.
Asked: 12/30/26
Answer: Yes to the default, but the wording lost half of it: "no other does for 1 second" never says that another one is sent afterwards, so when the first caller crashes the key can stay dark for ever, and no row notices. "The next is sent after 1 second, or at once if the key changes." With a 3 second origin that gives three callers fetching, as intended; the first to store wins and EC4 refuses the others. Confidence: high. (12/30/26)

### S2
Question: C21, FR4 against FR3. FR3's waiting readers get "unavailable" whatever the operator is doing, and one popular missing key would use up FR4's 1 in 10,000 in a second.
Default: FR4 counts only the "unavailable" answers that the planned work causes, as 3.2 did for NFR5.
Asked: 12/30/26
Answer: Yes to the default, with a window: "in any minute". Without one, a design can refuse every store and delete for one machine's keys during a 7 minute restart, about 0.05% of calls while it lasts, and close to nothing over a month. Confidence: high. (12/30/26)

### S3
Question: C22, NFR1 against NFR4 and EC1. NFR1 is judged over a minute, so losing a third of the keys for 10 seconds fails about 5.6% of that minute's reads and breaks it even when recovery is on time. And NFR1 over all keys says nothing about one machine's keys, which is what "its keys outside NFR1" needs, and what tells "slow" from normal.
Default: NFR4 and EC1 name NFR1 as the rule they relax, and NFR1 holds for all keys and for any one machine's keys, each over a minute.
Asked: 12/30/26
Answer: Yes. "NFR1 for any one machine's keys is a good rule: it says what slow means, and it closes the planned work hole for reads. My worry was that one short stall would break it. NFR4 already excuses that, up to 10 seconds." NFR4 should say "calls on its keys", because NFR1 is only about reads and a design could say that refused deletes don't count; and in EC1 "slow" alone shuts out sound designs, since a machine with a 10 Gbit card can't send 40 and must refuse some reads for a few seconds. Confidence: high. (12/30/26)

### S4
Question: C23, EC2 and EC4. "A store still succeeds" when memory is full, but EC4 refuses some stores and NFR4 closes keys for up to 10 seconds. EC4 could also be read as refusing any refill of a key that was ever deleted.
Default: EC2 says no store fails because memory is full, and EC4 counts changes since the caller got "not found".
Asked: 12/30/26
Answer: Yes to both. EC4 also covers a cache that lost track of a key after a machine died: it refuses when unsure (1.12). Confidence: high. (12/30/26)

### S5
Question: C24, EC3 and NFR1. A cut-off zone breaks NFR1 for its callers as well as NFR4 and NFR5, and "stops giving values" leaves open whether it goes on taking stores.
Default: it answers only "unavailable", to every call, and EC3 names all three rows.
Asked: 12/30/26
Answer: Yes, "unavailable" to every call and all three rows named, but the row must keep "callers who reach only it": otherwise one machine cut off for an hour could excuse "unavailable" for callers who can reach the rest. Confidence: high. (12/30/26)

### S6
Question: G2. A machine dies while another is being restarted for an upgrade. An upgrade of 400 machines takes up to 48 hours, so this will happen, and "a second loss within 10 minutes of the first" could be read as leaving it out.
Options: (a) planned work is not a loss, so NFR2, NFR3 and NFR4 still hold when a machine is lost during it: costs handing a machine's values over before it stops, so that every value that needs two copies keeps them; (b) it is out of scope like any second loss: costs every promise for 48 hours at each upgrade.
Recommendation: (a), as a clause in FR4.
Asked: 12/30/26
Answer: Decided: (a), for a lost zone as well as a lost machine. "Planned work is not a loss. (b) would have meant that all promises are off for up to 48 hours at every upgrade. That is when things break, as Slack showed [1]." A machine hands its values to others in its own zone before it stops, so the cache is as well covered as on any day; each zone needs spare room for one machine, under 1% if it has about 133. It fits the pace: 7.2 minutes a machine for 400 in 48 hours, and about 80 seconds to hand 50 GB over and take it back at 10 Gbit a second. The clause names NFR2, NFR3 and NFR4. Confidence: high. (12/30/26)

### S7
Question: G3. Three facts the design needs were nowhere in the doc: how many zones there are, whether 10 TB counts copies, and whether the hot key's reads come on top of the 10 million calls. All your arithmetic uses three zones, 10 TB before copies, and the hot key inside the load, as 5% of it.
Default: NFR1 says "before copies", NFR4 says "one of three zones", and EC1 says "500,000 of NFR1's reads".
Asked: 12/30/26
Answer: Yes to all three. "Three zones is my assumption (guess), and so far it was only in my arithmetic." Confidence: high. (12/30/26)

The persona also settled two things that had been left to the design. NFR4's 10 seconds start at the fault, not when somebody notices it, or a design may take 5 minutes to notice. And NFR2's "never" means in any second, since a flood of 20 times for three minutes disappears in an hourly average; for an origin with only a few reads a second, a minute is fair. Its new wordings are in the rows, each cut to one sentence.

### S8
Question: C25, EC1 against NFR4, from a second fresh reader. EC1 lets the hot key, 5% of calls, be "unavailable" for up to 10 seconds while the cache adapts, and also says that losing a machine serving it stays within NFR4's 2% in any second. If the machine is lost inside those 10 seconds, both can't hold.
Default: the 2% holds once those 10 seconds are over: "losing a machine serving it later stays within NFR4". A key that turns hot in the same 10 seconds as a crash gets the longer of the two allowances, 10 seconds from the later event.
Asked: 12/30/26
Answer: Decided: the default. Holding the 2% always would have meant keeping every value on three or more machines before anyone knows which one turns hot (5% divided by 2% is 2.5), about 30 TB; raising 2% above 5% would have let the two huge machines back in, since they lose 4.55%. One limit, for the record: the 10 seconds start again only for a loss that has nothing to do with the hot key. "If the key itself knocks a machine over, EC1's first 10 seconds go on counting. Otherwise a key that kills one machine after another gets a new allowance each time." Wording: "and later losing a machine serving it". Confidence: high. (12/30/26)

### S9
Question: C26, FR3 against NFR4 and FR4. Only NFR5 leaves out FR3's waiting readers. After a loss, or during a restart, a missing hot key with an origin that takes 300 ms gives nearly 5% of calls "unavailable", over NFR4's 2% and FR4's 1 in 10,000, for as long as the origin is slow, which 3.2 said is not the cache's failure.
Default: FR3 names all four rows it relaxes: FR4, NFR1, NFR4 and NFR5. The 100 ms still covers the waiting readers, as NFR5 says. "When the key changes" became "or a delete", since an overwrite fills the key.
Asked: 12/30/26
Answer: Decided: the default. "The other choice would have meant that one slow origin puts the cache in breach, which 3.2 rejected." One limit, for the record: a waiting reader is one whose key a caller has already been sent to fetch. Otherwise a design can call every key of a lost machine "missing" and be excused from NFR4 and NFR5 without sending anyone. It corrected the arithmetic: one 300 ms fetch blanks the key for about 200 ms, 100,000 calls, which is 1% of that second and inside NFR4's 2%, but 1.7 in 10,000 of a minute and over FR4's limit; NFR4 breaks when a fetch takes longer than about 500 ms. Confidence: high. (12/30/26)

## Sign-off

### SO1
Question: The final text is in requirements.md. A third fresh reader found nothing that needs a decision; its two wording fixes are in FR4 and EC1. Every coverage row is settled or collapsed, with a default for each collapsed one. The three highest risks, as I rank them:
(1) FR1 tells callers not to read the origin on "unavailable", and nothing enforces it. If they do it anyway, losing a zone sends the origins up to 3.3 million reads a second, 7 times normal, while the cache passes every row.
(2) An empty cache is out of scope. If a bad rollout or a bug empties it, the origins get up to 20 times their reads, and nothing in the doc stops that.
(3) The load is assumed: 10 million calls a second, 10 TB and 95% hits. At a tenth of it one server carries the traffic and the hot key is harmless, so the two hard parts disappear; and at 99% hits NFR2 is about 5 times stricter than at 95%.
The choices that would change the system most: a cache, not a store (1.9); an old value for at most 1 second and never after a failure (1.10, 2.10, 2.11); one caller at a time to the origin, the others waiting (1.3, 1.11); surviving a zone (2.9); the size (2.1); no cache product inside (1.6).
Do you sign, or what stops you?
Asked: 12/30/26
Answer: Signed by the persona, at the user's request of 12/29/26 ("let the persona sign the requierments too"). "I sign, as the persona. No row stops me." The sentence it wants recorded: "Signed on 12/30/26 by the staff engineer persona, at the user's request as relayed to it; this is not the user's own review, and the load and every number marked (assumed) are still unverified." It agrees with the three risks and would put the empty cache first: no row says anything about it, it is bigger (20 times against 7), it lasts hours instead of 10 seconds, and nobody has to break a rule for it to happen. Callers who read the origin on "unavailable" come second, the load third. It adds a fourth: the rows ask for three hard parts and the RFC has room for two deep dives. (12/30/26)
