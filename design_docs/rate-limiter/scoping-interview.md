# Scoping interview: Rate Limiter

Scoping record: design_docs/rate-limiter/scoping-record.md

The answers here come from a persona, at the user's request on 12/29/26, and are not the user's approval. On the same day the user left the shaping choices to the persona too. `(guess)` marks an answer the persona gave from judgment, with no source behind it. Letters such as [S] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/29/26
Answer: (guess) "A server-side rate limiter for the public HTTP API of a large consumer company. It decides, for each request, whether this client is still within its limit, and turns the request away before it reaches a backend if not. The hard part is that one client's requests land on hundreds of gateway servers, so no server alone knows the client's count, and the decision has only a few milliseconds." Basis: the one-line ask, and judgment on which kind of limiter; server-side matches [X]. Confidence: high on server-side, medium on the public API. (12/29/26)
Revised by: F7, for the number of servers

### F2
Question: Who is it for, and who else is affected?
Asked: 12/29/26
Answer: (guess) "For: the teams that own the backend services, who need one client's burst not to hurt everyone else. For: the platform operators who set the limits. I assume about 50 people and about 10 rule changes a day. Affected: every API client. That is third-party developers with an API key, logged-in users of our own apps, and anonymous callers known only by IP address. Affected most when it goes wrong: well-behaved clients who get rejected, and the on-call engineer." Confidence: high on the groups, low on the counts. (12/29/26)

### F3
Question: What does done look like: what would you check?
Asked: 12/29/26
Answer: "I would check six things: 1. A client that sends 10 times its limit, spread over all gateway servers, gets about its limit through and no more than 10% over. 2. A client that stays under its limit is not rejected, even while another client is flooding. 3. The check adds at most 5 ms at p99, at 1M requests a second. 4. Kill whatever holds the counts in the middle of a load test. The API keeps answering. 5. Change a limit without a deploy, and see it enforced everywhere within 60 seconds. 6. A rejected client gets a 429 that says when to retry, and a retry at that time works if it sent nothing else." Basis: (guess) for 1, 2, 3 and 5; [S] and [G] for 4; [R] for 6. Confidence: high on the list, medium on the numbers. (12/29/26)

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/29/26
Answer: "Given: a fleet of stateless API gateway servers already exists. Every public request passes through it, and it has already authenticated the caller. The design may rely on that. I do impose this one. Given: rejections use HTTP 429. Not imposed: the algorithm, the store, any product, or whether the limiter is a library in the gateway or its own service. Must not: become a new way for the whole API to go down. No deadline that I know of." Basis: (guess) for the gateway; [R] for the 429. Confidence: medium. (12/29/26)

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/29/26
Answer: [S], [C], [G] and [H] first, then [X], [P], [B], [F], [A], [L], [O], [E], [R] and [D] for single facts. "[S] and [H] disagree on what to do when the limiter breaks. Stripe lets requests through, Hello Interview rejects them. I side with Stripe." Confidence: high. The dump that came with it, in the persona's words, shortened; every figure without a letter is assumed or arithmetic: (12/29/26)

> - **Fairness, not capacity.** "If 100M users each used a limit of 100 a minute, that is 167M requests a second, against a peak of about 1M. So per-client limits can all be respected while the system still falls over. Protecting capacity is load shedding, a separate system" [S], [O].
> - **Traffic.** 100M daily users × 200 requests = 20B a day, 231k a second on average, × 4 at peak: 1M a second. Three regions, the busiest taking half: 500k a second.
> - **Why each server can't count alone.** One gateway server handles about 10k requests a second. If each keeps its own full count, a limit of 100 a minute can become 20,000. If each gets an equal share, good clients get rejected because their requests don't spread evenly [L]. Pinning a client to one server is "neither scalable nor flexible" [X].
> - **Size isn't the problem, the rate is.** 20M clients active in the peak hour × 2 rules × 100 bytes = 4 GB. 500k requests × 2 rules = 1M checks a second in the busiest region, 10 to 20 store nodes by [H].
> - **The hot client.** 400,000 requests a second [C] against one client's count is 4 to 8 times what one node takes. "The client we most need to limit is the one that can knock over the thing doing the limiting."
> - **Latency.** At most 5 ms added at p99, and a hard stop at 20 ms, Envoy's default [E]. "A slow limiter is worse than a dead one", because every request waits on a slow one.
> - **When the limiter is broken, let traffic through** [S], [G]. If 1% of requests are normally rejected, that adds about 1% load. The weak spot is an outage during an attack: 400k on top of 1M is 40% more load. "I accept that, and load shedding is the backstop."
> - **Fatal:** the limiter makes the API fail or hang; it rejects many clients who did nothing wrong [P]. **Annoying:** 10% over a limit, a fresh allowance after a crash, a rule change that takes a minute.
> - **Accuracy.** At most 10% over, or one request if that is more, for a client sending 10 times its limit; at most 0.01% of requests from clients under their limit rejected.
> - **A limit is N requests in any rolling window W,** from 1 second to 1 hour, not per calendar minute [F]. A client may spend the whole of it at once. "I don't care which algorithm the design picks, but it has to meet the sentence we sign."
> - **A client is** the API key if there is one, else the user, else the IP address. (Reversed in 1.3.)
> - **Rules.** A kind of client, an endpoint or all, N and W; a named client can have its own limit; a request must pass every rule it matches; about 1,000 rules.
> - **Changing rules is the dangerous part.** No deploy, live within 60 seconds, a bad rule never replaces the last good one, and a watch-only mode [S], [L].
> - **The client sees** a 429, which limit it hit and how long to wait. No remaining count on responses in version one [B], [D]. Rejected requests don't count.
> - **Regions** are counted separately, so a client that uses all three gets up to 3 times the limit [A].
> - **Availability.** The gateway promises 99.99% and the limiter must not use any of it up; enforcement may be weaker, 99.9%.
> - **Out:** load shedding, network-level attacks, concurrent requests, requests with different costs, billing quotas, developer dashboards, bot detection, internal calls, queueing instead of rejecting.
> - **The two deep dives I expect:** counting one client across many servers within 5 ms, hot client included, and what happens when the counts are slow, gone or wrong.

### F6
Question: Is this restatement right? The teams behind a public API need no single client to take more than its share. The gateway in front of them has to decide, for every request and within milliseconds, whether this client is over its limit, and a client's requests reach all of the region's servers, so they need one count between them. The limiter protects clients from each other, not the API from its total load. And it must never be the reason the API is down: a limiter that lets a few extra requests through is a nuisance, one that hangs or refuses the wrong people is an outage.
Default: yes.
Asked: 12/30/26
Answer: "Yes, with one word changed: they need one limit between the servers, not one count. 'One count' already sounds like a central store, and that belongs to the design." Basis: judgment. Confidence: high. (12/30/26)

### F7
Question: Four figures in the dump don't fit your own numbers or the pages. Do you accept the corrections? (1) You count per region, so the servers that share a count are the busiest region's 500,000 ÷ 10,000 = 50 flat out, 100 at half load, not 200, and a limit of 100 a minute becomes 10,000, not 20,000. (2) The 20M clients and 4 GB are worldwide too; the busiest region has 10M clients and 2 GB. (3) An attack hits one region: 400,000 on top of 500,000 is 80% more load, not 40%. (4) [C] doesn't show that 10% is reachable: 6% is an average difference, and three sources got through at up to 15% above their limit.
Default: yes to all four, and the 10% stays as your choice, not Cloudflare's result.
Asked: 12/30/26
Answer: "Yes to all four. I checked them. 400,000 / 500,000 = 80%, if the whole attack lands in the busiest region at its peak. And '10% looks reachable' was more than [C] shows, so the 10% is my choice and the design has to prove it." Confidence: high. (12/30/26)

### F8
Question: The plan has no round for four coverage rows and gives each a default: why now, a design exercise with no live system; existing state, no limiter today, so nothing to migrate, but the gateway is given (F4); blast radius, the limiter's one caller is the gateway, and the backend teams, the operators and every client feel what it does; operations, left to the RFC, with an alert when the share of 429s jumps or limits stop being enforced, since nobody at PostHog had one [P]. Any objection?
Default: none.
Asked: 12/30/26
Answer: "No objection. The alert can stay in the RFC, but it must be there: it is the only guard against the second fatal wrong, rejecting good clients without anyone noticing." Basis: [P]. Confidence: high. (12/30/26)

## Round 1 of 3: Problem and core behavior

### 1.1
Question: Five things come out of your dump: (a) pass or reject each request against every rule it matches; (b) know which client a request belongs to; (c) set rules; (d) change them live, with a watch-only mode; (e) tell a rejected client what it hit and how long to wait. Are these the five FRs?
Default: yes.
Asked: 12/30/26
Answer: "Yes, those five." Confidence: high. (12/30/26)

### 1.2
Question: A request can match several rules and must pass them all. Say it passes "1,000 a minute overall" and fails "10 a second on search". Does it still use up one of the 1,000?
Default: no. A rejected request uses up nothing under any rule, so a retry loop on search can't lock the client out of everything else. This has a price: the design must decide on all of a request's counts together, not one after the other.
Asked: 12/30/26
Answer: "Default. The price is smaller than you say: every count a request touches belongs to the same client (1.4), so the design is free to keep them together and decide once." Basis: judgment. Confidence: high. (12/30/26)

### 1.3
Question: You count per API key. GitHub shares one limit across all of a person's tokens and apps [U], because otherwise a developer gets a second allowance by making a second key. Should the client be the account that owns the key?
Default: yes: the account behind the key or login, and the IP address when there is neither. The gateway knows the account, because it has authenticated the caller (F4).
Asked: 12/30/26
Answer: "Yes to the account instead of the key, but the draft doesn't say who the client is when a request carries both a user and an API key." Our own mobile apps would all send the same app key (assumed): "if the key won there, up to 100M users would share one limit, which is the PostHog failure again. So the order is: the user the request acts for, else the account that owns the key, else the IP address." The price: "a badly written third-party app can use up its user's allowance. That hurts one user, not everyone. The IP address must be the caller's, never one of our own proxies'." Basis: [U], requests an app makes for a user count toward that user's limit; [P] for the proxy. Confidence: high. (12/30/26)

### 1.4
Question: Does a rule ever add up requests from different clients, such as "search takes 10,000 a second from everyone together"?
Default: no. That protects capacity, which you put out. Each count belongs to one client and one rule, and a named client's own limit replaces N in one rule for that client.
Asked: 12/30/26
Answer: "Default. No rule adds up different clients. It is a capacity limit, and it would also put all of an endpoint's traffic on one count, all the time." Basis: judgment, F6. Confidence: high. (12/30/26)

### 1.5
Question: Is the watch-only mode a choice for the operator, or a step that every new rule must go through?
Default: a choice. In an attack an operator needs a rule to work now.
Asked: 12/30/26
Answer: "Default, a choice. One thing to hold the design to: watch-only must count as if the rule were in force. If it counts every request that really passed, a client at twice its limit shows up as rejected nearly all the time, when the live rule would reject half. FR4's 'what it would have rejected' already says this." Basis: arithmetic. Confidence: high. (12/30/26)

### 1.6
Question: You leave the remaining count out of successful responses, because it forces an exact count. [H] makes it a core requirement, [X] returns it, and [D] says that a client must not take it as a guarantee, so an approximate number would be allowed. Is it out of scope, or left to the design?
Default: left to the design, which may add it if its way of counting makes it free. The 429 needs only the limit it hit and the wait.
Asked: 12/30/26
Answer: "Default, left to the design. You are right that my reason was too strong. My other reason stands: a public header is hard to take back. If the design adds one, it has to show it at the API checkpoint and call it approximate." Basis: [D]. Confidence: medium. (12/30/26)

### 1.7
Question: Are these out of scope: shedding total load; network-level attacks; password guessing; limits on concurrent requests; requests that cost different amounts; billing and quotas longer than an hour; one count across regions; calls between internal services?
Default: yes, all out. Bot detection, developer dashboards and queueing need no mention, since no row suggests them.
Asked: 12/30/26
Answer: "Default, all eight out." Basis: judgment. Confidence: high. (12/30/26)

### 1.8
Question: What does "N requests in any window W" have to mean, for the client that sends everything at once? You want at most N in any window, and no good client rejected. The cheap ways of counting each break one of the two. A bucket of N that refills at N per W lets almost 2N through in the first window. The two-counter estimate turns away a client that sends its N at the start of every window: just after the boundary it still counts almost all of the last N.
Options: (a) exact both ways: at most N in any window, and a client under N is never rejected: costs remembering when each passed request happened, about 480 MB in the busiest region for one-minute windows and 29 GB for one-hour ones (500,000 a second × 2 rules × 8 bytes); (b) at most N in any window, but the service may take up to a tenth of a window longer to forget old requests: costs a batch job that runs every 60 seconds on a one-minute limit some rejections until it waits 66, and needs only about 11 small counters per client and rule; (c) a bucket: N at once, then N per W: costs a real maximum of almost 2N in one window, so "100 a minute" can be 200, but takes two numbers per client and rule, and it's what Stripe [S] and AWS [A] do.
Recommendation: (b). It keeps the promise that the backend teams size for, and still leaves the design a choice of how to count.
Asked: 12/30/26
Answer: "I decide (c), written as a promise with two sides, not as an algorithm. The cheap ways can't keep both halves, so one has to give. Rejecting a good client is the fatal kind, letting extra through is the annoying kind. (b) gives up the wrong half": a job that sends 100 every 60 seconds, "exactly what we published", is rejected in every cycle and "settles at 100 every 66 seconds, 9% less than we promised". And (b)'s benefit contradicts F6: "nobody can size from per-client limits, since together they allow 167 times the peak. (c) never rejects a client that stays within N in every window W. (c)'s real cost: a client that was idle can get almost 200 through in its first minute on '100 a minute'. It is not twice for ever: at full push for an hour it gets 6,100, which is 1.7% over 6,000." For FR1: "Under every rule it matches, a client within N requests in each window W is never rejected, and in any time t gets at most N + N x t / W through; a rejected request uses up nothing." A bucket and an exact log both meet this; calendar windows, the two-counter estimate and (b) don't. Basis: arithmetic; [S] and [A] both run on token buckets. Confidence: high on the arithmetic, medium-high on the choice. (12/30/26)

### 1.9
Question: How far over its limit may a client go? This is the first of the two choices that decide what this system is.
Options: (a) not at all: costs a wait for one agreed count on every request, and a request must be refused when that count can't be reached, which rules out letting traffic through (1.11); (b) at most 10% over, or one request if that is more, for a client that sends 10 times its limit: costs backend teams a margin of 10%, and lets the design answer from slightly old counts; (c) up to twice the limit: costs a limit that means little, and lets every server count alone and exchange totals once in a while.
Recommendation: (b), your own number. No page shows that it's reachable (F7), so the design has to prove it.
Asked: 12/30/26
Answer: "I decide (b), at most 10% over, or one request if that is more, at 10 times the limit. Exactly zero would force us to refuse when the count can't be reached, which 1.11 rules out. The 10% is measured against what FR1 allows, not against N, or it contradicts 1.8." It buys very little with 1-second windows: "it is slack for long windows, for a count that moves to another machine, and for the client that floods." Basis: (guess) for the 10%. Confidence: high on (b), medium on 10%. (12/30/26)

### 1.10
Question: What is the shortest window? It decides more than it seems. At 10 times the limit, a count that is d old lets through an extra 10N × d ÷ W. To stay within 10%, d can be at most W ÷ 100: 600 ms for a one-minute window, but 10 ms for a one-second one.
Options: (a) 1 second with the 10%: costs the design its choice, because servers can't exchange totals every 10 ms, so almost every request has to ask a shared count and take that trip out of its 5 ms; (b) 1 minute: costs any limit on bursts, since a client may spend its whole minute in one second, and lets servers count locally and exchange totals a few times a second; (c) 1 second, but only windows of 10 seconds and more have to meet the 10%: costs a second bar, and a one-second limit that nobody can test.
Recommendation: (a). Public limits are often per second (AWS states its own that way [A]), your answer to bursts is a second rule with a shorter window, and one trip inside a region fits in 5 ms.
Asked: 12/30/26
Answer: "I decide (a), 1 second, with the 10%. With a 1-minute minimum, a partner on 60,000 a minute could send all of it in one second, 12% of the region's peak, and no rule could stop it. The cost is one trip to a shared count for almost every request, one per request and not per rule, since the counts belong to one client." That the trip fits in 5 ms at p99 is assumed, "and the design should show its budget". Basis: arithmetic, [A]. Confidence: medium-high. (12/30/26)

### 1.11
Question: What happens to requests when the limiter can't answer? This is the second of the two choices. Your weak spot is an outage of the limiter during an attack, and the attack is worse than you said: 80% more load in the region (F7). [H] refuses requests for that very reason: limiters tend to fail during traffic spikes.
Options: (a) let everything through: costs every limit while the outage lasts, so one client can add 80% to the region's load; (b) refuse everything: costs an outage of the whole API whenever the limiter has one, the thing you called fatal; (c) let requests through, but each gateway server goes on limiting clients by what it sees itself: costs a second, simpler way of counting to build and test, and a client can still get up to 100 times its limit, but the 400,000-a-second client on a limit of 100 a minute is cut to about 170 a second; (d) let through by default, with a switch per rule for refusing: costs operators a choice that they will only find out about in an outage.
Recommendation: (c). It never turns away a good client, and it takes the attacker out of your weak spot for the price of a counter in memory.
Asked: 12/30/26
Answer: "I decide (c), pass the request, but each server still rejects a client that it has itself seen go over. With plain fail open, an attacker can switch off its own limit: 400,000 requests a second on one client's count is more than one store node handles, its checks time out, and a timeout lets it through. So (a) breaks EC1, not only NFR4. It answers the reason [H] gives for refusing, without refusing good clients. Each server allows the full N, so a client within its limit is never rejected." The benefit depends on the limit: 167 a second on 100 a minute, but a partner on 1,000 a second could still get 100,000 a second through, 20% extra load. "I accept that, since we know who our partners are. No to (d): a switch nobody uses until an outage is a switch nobody has tested." Basis: arithmetic, [H], [S], [G]. Confidence: high. (12/30/26)

### 1.12
Question: Should the core, deciding on a request and counting it, be built in Rust later with `/implement-design`, as url-shortener's was? This one is about the user's own plans, so it isn't the persona's to answer.
Default: yes, later and optional, with no row in the doc.
Asked: 12/30/26
Answer: left for the user; the default stands until then. (12/30/26)

## Round 2 of 3: Scale, failure and correctness

### 2.1
Question: Is this the load to design for: 500,000 requests a second at peak in the busiest region, 10 million clients active in that hour, 2 rules a request out of 1,000, and about 100 gateway servers? The other two regions are smaller copies.
Default: yes, all assumed. The numbers that shape the design are the 500,000 and the 100 servers; the 2 GB of counts doesn't.
Asked: 12/30/26
Answer: "Default. The 10 million is the softest number, and it can double without changing anything: 4 GB instead of 2." Basis: arithmetic on assumed figures. Confidence: high. (12/30/26)

### 2.2
Question: You accepted that the 5 ms can't hold in an outage (gap 9 of round 1). Where is it measured, and does it hold with one zone gone?
Default: it is the time the check adds to a request, measured in the gateway server. It holds at peak while the limiter answers, also with one zone gone once EC2's takeover is over, which costs half as much capacity again over three zones.
Asked: 12/30/26
Answer: "Default, measured in the gateway server, over each minute, so that a bad minute can't hide in a good day. The gateway servers fit too: 500,000 / 67 = 7,500 each, against 10,000. But a flood and a lost zone together don't fit: 900,000 / 67 = 13,400 each. So the rows have to say that they hold through one failure at a time." Basis: arithmetic; the one minute is a (guess). Confidence: high. (12/30/26)

### 2.3
Question: "At most 1 in 10,000 requests from clients within their limits is rejected" has a hole. With 10 million clients, 1,000 of them could be locked out completely and the row would still pass, which is what PostHog did to its customers, on a smaller scale. Per client it doesn't work either: a client that sends 10 requests can't lose one ten-thousandth of them. And FR1 already says "never".
Default: drop it, and let FR1's "never" stand, in an outage too: every fallback you chose lets more through, never less. The check is then a load test with good clients and zero 429s. "N requests in each window W" is judged by when they arrive at the gateway, since the limiter can't see when the client sent them.
Asked: 12/30/26
Answer: "Default, drop it. Your counterexample is right. 'Never' is not free, though, and a plain bucket fails it": a client on 1,000 a second sends 1,000 at 0 s and 1,000 at 1 s; if the first checks take 20 ms longer to reach the count, it has refilled only 980 and rejects 20 good requests. "The design can add a little grace, here 2% of N, and pay for it out of NFR3's 10%." Two more ways to reject a good client that the design must avoid: "counting a request twice because its check was retried, and handing servers shares of the limit that sit unused". Basis: arithmetic. Confidence: high. (12/30/26)

### 2.4
Question: While NFR4 applies, does NFR3's 10% apply too? At 10 times the limit no single server sees the client go over (each sees a tenth of N), so a client on 100 a minute gets all 1,000 through.
Default: no. NFR4 is an exception to NFR3 as well. While the limiter works, NFR3 then has a consequence that the design has to meet: fewer than 1 in 100 checks may give up, or those alone use up the 10%.
Asked: 12/30/26
Answer: "No, not as worded. If every request that NFR4 passes is exempt from NFR3, then 'fewer than 1 in 100 may give up' doesn't follow, and a design whose checks time out half the time still meets every row. My decision: requests that NFR4 lets through do count toward the 10%. Only EC2's 10 seconds are exempt. If the whole limiter is down for longer, NFR3 is broken, and that is the honest reading. NFR4 still says what happens to requests." Basis: arithmetic. Confidence: high. (12/30/26)

### 2.5
Question: EC2 while the counts are gone: does it cover a whole zone, or only one machine? And do your two availability numbers, 99.99% for the gateway and 99.9% for enforcement, still need a row?
Default: any one machine or zone. No row for the two numbers: NFR2's 20 ms and NFR4 already forbid the limiter from failing a request, and EC2's time to take over says more than a monthly share does.
Asked: 12/30/26
Answer: "Default on both: any one machine or zone, and no row for my two availability numbers. Any unenforced time outside EC2 is already a breach of NFR3. One addition: 'lost' must include 'too slow to answer'. With 10 to 20 machines holding counts, one that hangs is 5% to 10% of all checks, and it is harder to notice than a dead one." Basis: arithmetic. Confidence: high. (12/30/26)

### 2.6
Question: A rule arrives that can't be read, or the place where rules are kept is down. What do the gateway servers do, one that has just started included?
Default: a new row: every server goes on with the last rules that worked, and so does one that has just started. The second half costs a copy of the rules that doesn't depend on the place they are kept, and without it a restart during that outage gives a server with no limits, or one that can't start.
Asked: 12/30/26
Answer: "Default, both halves, as a new row. 'Can't be read' is too narrow: Google's policy could be read, and the service crashed when it used it. Say 'can't be applied'. The row is also an exception to FR4, since no change can go live while the rules' home is down." Basis: [G]. Confidence: high. (12/30/26)

### 2.7
Question: An operator lowers a limit from 100 to 50 a minute while a client has already used 80. Is it rejected at once, or does it get a fresh 50?
Default: left to the design, with what the client has used counting against the new limit. Whichever way it goes, FR1 holds again within one window.
Asked: 12/30/26
Answer: "Default, left to the design, no row. What the client has used counts against the new limit. The other direction matters more. When a limit is raised, or a bad rule removed, the servers must also forget the rejections they remember from the old rule. On a limit of 10 an hour the wait is 360 seconds, so a remembered 'no' would outlive FR4's 60 seconds. 'In force' in FR4 covers this." Basis: arithmetic. Confidence: high. (12/30/26)

### 2.8
Question: The client can be an IP address, and one attacker can hold a huge range of IPv6 addresses. Every new address is a new client with its own allowance and its own count, so 400,000 new ones a second would fill 40 MB a second at 100 bytes each. Is that this system's problem?
Default: partly. The design says how it groups IPv6 addresses (by the block a customer is given) and what it drops when the space for counts is full, and dropping a count only ever gives a fresh allowance. A flood from very many real addresses is a network-level attack, which is out.
Asked: 12/30/26
Answer: "Default, with three corrections. FR2 should say 'IPv4 address or IPv6 block'. With 2 rules a request it is 80 MB a second, not 40, so the 2 GB doubles in 25 seconds: full space is something that will happen. What gets dropped matters: a flood of new addresses must not push out the counts of users and API keys, or one attacker switches off everyone's limits. No row for it; the design should answer it." Basis: arithmetic; [B], whose old limiter lost active counts because it shared memory with other data. Confidence: medium-high. (12/30/26)

### 2.9
Question: What does EC1 have to promise about the client that sends 400,000 requests a second? "Still held to its limit" needs a number (your gap 2).
Options: (a) NFR3's bar, written for any push up to 400,000 a second and not only for 10 times the limit: costs the design a way to stop asking the shared count about a client that is already over, since 400,000 checks a second don't fit on one count, and Cloudflare does this by remembering the verdict in each server [C]; (b) no more than NFR4 lets through, N from each server, 167 a second on a limit of 100 a minute: costs a client that gets 100 times its limit by flooding, though that is 0.03% of the peak; (c) twice its limit: costs a third bar to test, with no reason for the number.
Recommendation: (a). One bar for every client, and flooding never pays. EC1 then says that NFR3 holds for this client, and NFR2 for everybody else.
Asked: 12/30/26
Answer: "I decide (a). One bar for every client. Flooding must never pay better than behaving." With 2.4 it also closes a loophole: "otherwise a flood that overloads its own count makes NFR4 apply, NFR4 excuses NFR3, and EC1 passes while the attacker has switched off its limit". A server may hold a verdict for as long as the wait it told the client. "The hard part is the start, before any server has a verdict. In the first 20 ms, 8,000 requests arrive, and a node at 50,000 a second needs 160 ms to answer them. The design has to show those 20 ms." Basis: arithmetic, [C], [H]. Confidence: high on (a), medium on how hard the start is. (12/30/26)
Revised by: S5, for how long a verdict is remembered

### 2.10
Question: What is the largest limit one client may have? A client over its limit can be turned away from memory, but every request of a client within its limit has to be counted. So the largest limit, times the 10 of your test, is the most that one count must take.
Options: (a) 1,000 a second, your example of a partner: 10,000 checks a second on one count, a fifth of what [H] gives one store node at the low end: costs any partner that needs more a second look, such as several accounts; (b) 10,000 a second: 100,000 checks a second, all of a node at the high end of [H]: costs the design a way to split one client's count over several places and still stay within 10%; (c) no ceiling: costs a row that nobody can test.
Recommendation: (a), as a ceiling in FR3. 1,000 a second is already 0.2% of the region's peak, and (b) makes the hardest part of the design serve a handful of clients.
Asked: 12/30/26
Answer: "I decide (a), 1,000 a second, for a different reason, and with a second half. The real reason is the fallback": in an outage each of 100 servers allows the full limit, so 1,000 a second is 100,000, or 20% more load, and 10,000 would be twice the region's peak. And "a ceiling on the rate alone doesn't cover long windows. 60,000 a minute is 1,000 a second, but all of it may come at once. In an outage each server would then allow 60,000 at once, 6 million in total, so a flood of 400,000 a second passes untouched for all of EC2's 10 seconds. So: a standing rule holds every client to 1,000 a second, on top of whatever else it matches." During EC2 a flood then gets 1.1 million through in 10 seconds, 22% extra load. That 1,000 a second is enough for every partner is a (guess). Confidence: high on the shape, medium on the number. (12/30/26)

### 2.11
Question: The machine or zone that holds a client's count is lost. How soon must its limit be shared again, and from what count?
Options: (a) within 10 seconds, from zero: costs up to 10 seconds in which the client gets N from each server (NFR4), then one fresh allowance; (b) within about a second, with the count intact: costs a second copy of every count in another zone, kept up to date at 500,000 requests a second inside the 5 ms or a little behind it; (c) no time stated: costs a row that a system passes by never recovering.
Recommendation: (a). You called a fresh allowance after a crash annoying, not fatal. The 10 seconds is a guess: long enough to be sure that a machine is gone, short next to a one-minute window.
Asked: 12/30/26
Answer: "I decide (a), within 10 seconds, from zero, as the worst allowed. The design may keep a copy that runs a little behind and do better, but no row should force it to." The price: a client on 100 a minute that floods gets about 11,700 through in those 10 seconds, then one fresh 100. A rule like 10 an hour suffers most, 1,000 at once, "one more reason why this isn't a security control". And "shared again" must mean one count: "if the old machine was only slow and comes back, a client must not keep two allowances for good". Basis: arithmetic; the 10 seconds is a (guess). Confidence: medium-high. (12/30/26)

### 2.12
Question: "In force everywhere within 60 seconds" is close to what took Google down: bad policy data, worldwide within seconds [G], and its report promises to spread such data in steps. How fast may a rule spread?
Options: (a) within 60 seconds in the region the operator names, one region at a time: costs a worldwide change three steps, and rules that differ between regions for a while, which is harmless since each region counts by itself; (b) within 60 seconds everywhere: costs every region at once when a rule is wrong; (c) by itself in stages, watching the share of 429s before it goes on: costs minutes in the one case where speed matters, an attack, and an automatic judge to build.
Recommendation: (a). Undoing a rule is a change like any other, so it takes the same 60 seconds.
Asked: 12/30/26
Answer: "I decide (a). Each region has its own rules, and nothing spreads by itself. An operator changes one region, looks, then changes the next. Undoing is three such changes, and nothing stops the operator from making them at the same moment. No to (c): the automatic judge is one more thing that can be wrong during an attack." Basis: [G]. Confidence: high. (12/30/26)

### 2.13
Question: Anything else about the rows, now that they are drafted? (asked as an open invitation with the round)
Asked: 12/30/26
Answer: A new row, NFR5, since the rows can't all hold when two things fail together: "At NFR1's peak every row holds during any one of EC1 to EC3, except where that row names an exception; two at once are not promised." NFR4 should end with "unless its gateway server has itself seen, or been told, that the client is over its limit", so that a remembered verdict still counts when the shared limit can't be reached. "A good client is never rejected" holds in every failure the persona went through; the 5 ms and the 10% don't hold in EC2's 10 seconds. "I see no need for an EC4 or EC5." Confidence: high. (12/30/26)

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: What still holds when two things fail at once? Your NFR5 promises nothing then. But [H]'s whole argument is that a limiter tends to fail during a flood, so EC1 with EC2 is the likely pair, and "nothing" would allow the two things you called fatal just then.
Options: (a) nothing is promised: costs a row that excuses an outage of the API during an attack; (b) the two promises that keep the API safe always hold, FR1's "never rejected" and NFR2's 20 ms, and only the 5 ms, the 10% and the 10 seconds need one failure at a time: costs nothing that NFR4 doesn't already force, since both work inside one gateway server without any answer from elsewhere; (c) everything holds for EC1 and EC2 together: costs spare capacity in the counting machines for a flood and a lost zone, while the gateway servers can't take that load anyway (13,400 a second each, 2.2).
Recommendation: (b), as NFR5 now reads.
Asked: 12/30/26
Answer: "I decide (b). You are right and my version was wrong: it excused the two fatal wrongs in the one pair of failures that is likely. Add NFR4 to what always holds. Flood plus lost counts is exactly when each server's own limit matters. Without it the flood adds 80%, with it about 22%, and it needs no answer from elsewhere either." Basis: arithmetic from 2.10. Confidence: high. (12/30/26)

### 3.2
Question: You count what NFR4 lets through toward the 10% (2.4). Then one server whose check goes unanswered during a flood is enough to break NFR3 on a small limit: it sees 4,000 requests a second from that client, 80 in the 20 ms, hasn't seen it go over 100 by itself, and passes all 80, where the 10% allows about 10. Does the bar stand?
Options: (a) it stands: costs the design a second ask inside the 20 ms, which has room if a trip takes about a millisecond (assumed), and a way not to count twice; (b) it holds in 99 of 100 windows: costs a longer row, and a tester who needs many runs; (c) a server without an answer passes only its share: costs good clients, whose bursts can land on one server, and that breaks FR1.
Recommendation: (a). A bar needs no words for every packet that gets lost, and (b) can still be added if the design shows that it can't be met.
Asked: 12/30/26
Answer: "I decide (a), the bar stands. The second ask must carry the same identity as the first, or a good client gets counted twice, which breaks FR1. No to (c), for your reason. No to (b): 1 window in 100 is a hole that a flooder can sit and wait for." Basis: arithmetic; that a trip takes about 1 ms is assumed. Confidence: medium-high. "If the design shows that it can't be met, come back to this one first." (12/30/26)

### 3.3
Question: What is "one kind of client" in FR3? A builder could read it as FR2's three kinds (user, account, IP address) or as plans such as free and paid.
Default: FR2's three kinds. A plan with its own limit is a list of named clients, and how operators name many at once is left to the design.
Asked: 12/30/26
Answer: "Yes to FR2's three kinds, no to the second half. Plans are not supported in version one. 'A plan is a list of named clients' invites a design for millions of names. Named clients are for partners, about 1,000 of them (guess)." Confidence: medium-high. (12/30/26)

### 3.4
Question: Your standing rule of 1,000 a second is one more count for every client. Does "2 rules a request" become 3?
Default: yes: 3 of 1,000 rules in NFR1, and 3 GB of counts instead of 2. It stays one trip, because all three belong to one client.
Asked: 12/30/26
Answer: "Yes, 3 rules and 3 GB, still one trip. It is the upper end: a client whose rule for all endpoints has N of 1,000 or less can never reach the fixed limit, so the design may skip that count." Basis: arithmetic. Confidence: high. (12/30/26)

### 3.5
Question: Walk-back: read the whole of `requirements.md` as it stands, as someone who will be held to it. Does each row say what you meant? The decisions to check: a good client is never rejected, and an idle one may get almost 2N through in its first window (FR1); at most 10% over that, however hard it pushes (NFR3, EC1); requests pass when the limiter can't answer, except where the server itself knows better (NFR4); nobody gets more than 1,000 a second (FR3); each region has its own limits and its own rules (FR4); a lost machine or zone costs at most 10 seconds and one fresh allowance (EC2). Three edge cases of five are used.
Default: yes to all.
Asked: 12/30/26
Answer: Yes to the decisions, with one correction: 1,000 a second is a rule like any other, so an idle client can get almost 2,000 through in its first second. FR4, NFR1, NFR3, EC1, EC3 and the Problem Statement stand. New words for the rest, in the persona's reasons. FR1, "a good design fails it": requests sent in time can arrive 950 ms apart, so arrival must count. FR2, "a bad result passes it, and it is the fatal kind": our own apps send one shared key, so all their signed-out users would share one limit; our own key must not count as a client, and the row should say that the gateway has checked who is calling. FR3, "one kind of client" has two readings, and the standing rule reads as a hard cap that FR4 could remove. FR5, a bad design passes it, one that "bans a client for an hour after one request too many"; a good one fails it, when the next request goes to another endpoint whose limit is used up. NFR2, "a good design fails it" on any pause of the server itself; what is meant is the hard stop on waiting. NFR4, a bad design passes it: "unless its gateway server has itself seen" is met "by a server that never looks". NFR5, "several at once" leaves out worse cases, "such as every counting machine gone after a bad release". EC2, the fresh allowance also breaks NFR3, and "stops answering in time" excuses a design whose machines pause for 30 ms every second. Two weak spots accepted without a row: the size of an IPv6 block, and the many people who can share one IPv4 address, which "the RFC should name as a known limit". Basis: arithmetic and judgment. Confidence: high on FR2, FR5, NFR4 and NFR5, medium-high on the rest. (12/30/26)
Revised by: S1 to S4, for the wording

### 3.6
Question: Is there anything else: a constraint, a fear, a caller, or a promise already made that no row mentions?
Asked: 12/30/26
Answer: "One caller was missing: the signed-out user of our own app, now in FR2. No other constraint or promise. For the RFC and not a row: the two alerts (F8), and a record of who changed which rule and when, because the first question in an incident is what changed." Basis: judgment, [P]. Confidence: medium-high. (12/30/26)

## Decomposition

### D1
Question: Is this one piece? The rules side could be designed alone, but the two deep dives (one limit across many servers, and what happens when the counts are slow, gone or wrong) are both about the check.
Default: one piece, `rate-limiter`, route `design`, handed to `/new-design rate-limiter`.
Asked: 12/30/26
Answer: "Default: one piece, `rate-limiter`, route `design`. Both deep dives are about the check, and the rules side alone is too small for a design." Confidence: high. (12/30/26)

## Sweep

A fresh reader read only the requirement doc and then listed its contradictions. What it found is under Reader test in the record. The rows below are already reworded in `requirements.md`, for the persona to accept or change.

### S1
Question: C15, NFR4 against NFR3. NFR4 lets a request through when nobody answers, and NFR3 caps what gets through, "including what NFR4 lets through". The reader couldn't tell which one wins. You settled it in 2.4 and 3.2: both bind, and only EC2 is exempt. May NFR4 say so, "as an exception to FR1 but not to NFR3"?
Default: yes. In a failure bigger than EC2, NFR5 already says what is still promised, and NFR3 isn't on that list.
Asked: 12/30/26
Answer: "Yes. It does create one new trip wire: NFR5 says that NFR4 holds whatever fails, and NFR4 now says that NFR3 isn't excused. So NFR5 should say that NFR3 may not hold then." Basis: 2.4, 3.2. Confidence: high. (12/30/26)

### S2
Question: C16, FR5 against FR4 and EC2. FR5 promises that the same request passes after the wait, but an operator can lower the limit during a wait of up to an hour, and in EC2 the retry can reach another server with its own count. Which gives way?
Options: (a) FR5: "unless another did or a rule changed", and EC2 names FR5 among its exceptions: costs a client a second rejection now and then; (b) a wait once told is always kept: costs servers that remember every promise, and an operator who can't tighten a limit for clients already waiting.
Recommendation: (a).
Asked: 12/30/26
Answer: "I decide (a). An operator who can't tighten a limit during an attack is worse than a second 429. (b) would also need every server to know every promise ever made." Basis: judgment. Confidence: high. (12/30/26)

### S3
Question: G1, what a client over its limit is owed. In 3.5 you closed the ban with "at most W; after it the same request passes". A bad design still gets by: after each wait it passes one request and then rejects for another W, so a client in a retry loop gets 1 request a window instead of its N. You said from the start that it "still gets its normal limit's worth through". Which floor goes into FR5?
Options: (a) it still averages 90% of N per window: costs some designs that are otherwise fine: a server that remembers a verdict for the whole seconds it told, with a log of request times, got 80% of N on 1,000 a second in a simulation; (b) half of N per window: costs a floor that sounds low, but every honest design meets it and the bad one doesn't; (c) no row, left to the design: costs the only promise to a client in a retry loop.
Recommendation: (b), as FR5 now reads.
Asked: 12/30/26
Answer: "I decide (b), half of N, and it is not a random number. FR5 lets a client wait at most W. A client that sends more than N per window uses up its N within the next W. So a design that hands out the full N gives at least N every 2W, which is half. 90% would forbid designs that every other row allows. But the words in FR5 fail good designs, twice": a job on 100 a minute that sends 300 every three minutes averages 33, and a client held by a second, tighter rule can't get half of the looser one. "Two EC rows are free. So FR5 loses the floor, and a new row takes it", EC4. Basis: arithmetic. Confidence: high. (12/30/26)

### S4
Question: Six places where the reader found two readings, and your answers had already picked one. Do the new words say it? FR1 now speaks of one request at a time, so that a window is a rolling one, and a client that was over is protected again once it slows down (a bucket and a log both met this wording in a simulation). FR3: "all" endpoints share one count, and the fixed 1,000 covers named clients too. NFR1: the 10 million are active in an hour. NFR5: "in the limiter", since nothing holds if the gateway itself fails. EC1: the 5 ms is measured over the other clients' requests alone, or the flood's own quick rejections would hide the slow ones. EC2: "restart from zero at most once" for "one fresh allowance", which could be read as one in all, the 10 seconds included.
Default: yes to all six.
Asked: 12/30/26
Answer: NFR1 yes; NFR5 yes, with S1's words. New words for four. FR1, two holes: "at most N have arrived from its client" counts calls that the rule doesn't cover, and it "says nothing about a limiter that rejects for another reason, such as no space left for a new client's count". FR3: the fixed 1,000 could be read as 1,000 on each endpoint, and "a flood over 50 endpoints would get 50 times as much". EC1: "taken alone" can be read as each request alone. EC2: "'each client's counts' lets a design stop limiting everyone for 10 seconds, and wipe every count, because one machine died"; it must be only the clients whose counts were on it. Basis: arithmetic. Confidence: high. (12/30/26)

### S5
Question: Four consequences of agreed rows, with no words in the doc: (1) a third-party app that acts for many users has no limit of its own in total; (2) one person can hold two allowances, signed in and signed out; (3) a zone that holds both counts and rules is one failure, so EC2 and EC3 both hold through it; (4) a server forgets "over its limit" when the wait it told has passed, or a client that has slowed down would stay rejected in an outage. Any of them wrong, or worth a row?
Default: all four stand, and go into the record for the design to read.
Asked: 12/30/26
Answer: "(1) and (2) stand, and (3) stands: one zone is one event. (4) is wrong, and so was my answer in 2.9. The wait we tell is rounded up to whole seconds, and FR1 now protects single requests." On 10 a second, 10 requests pass at 0 s; of 6 more at 0.5 s the last is told to wait 1 second, though the real wait is 0.1 s; at 1.2 s only 7 have arrived in the last second, so the next one must pass, and a server that remembers the verdict until 1.5 s rejects it. "FR1 is right and the memory has to give": a server may turn a client away from memory until the exact moment the next request could pass, and for longer "only while it knows that more than N requests have arrived in the last W, and never past the wait it told. EC1 still works." Basis: arithmetic. Confidence: high. (A simulation agreed: remembering for the told seconds rejected good requests, and the persona's rule rejected none.) (12/30/26)

## Sign-off

### SO1
Question: Do you sign the requirement doc in its final text, in the user's place and at the user's request? If not, what stops you? You will be held to it: a yes by default is worth nothing. The three assumptions that matter most if they are wrong: (1) one trip to a shared count fits in 5 ms at the 99th percentile, with room for a second ask inside the 20 ms (1.10, 3.2); if not, one-second windows, NFR2 and NFR3 can't all hold, and the design has to let servers count alone, with longer windows or a looser bar. (2) About 100 gateway servers share a client's traffic (F7, 2.1); with a handful, a share of the limit for each might do and this design is too much, and with 1,000 of them each server sees only 400 of a flood's 400,000 requests a second, under the fixed 1,000, so on a large limit the whole flood passes while the shared counts are gone. (3) Something behind the limiter sheds load when it has to (F5, out of scope); if nothing does, letting requests through in a long outage can bring the API down, and [H]'s choice, refusing, would be the better one. The choices that would change the system most are at the top of the record's Open questions.
Default: none.
Asked: 12/30/26
Answer: "Not signed as it stands. One row blocks, FR1. With the words below in its place, and nothing else changed, I sign, and you don't need to come back to me." FR1 said that a request is rejected only if more than N arrived, and it said so of each rule: a request over "10 a second on search" but far below "1,000 a minute overall" could then not be rejected, and "a tester who writes the row down as a check fails every correct design". New FR1: "Each rule allows a client N matching requests per window W: one is rejected only if, for some rule, more than N arrived in the last W, counting it; at most N + N×t/W pass in any time t, and rejections use up no allowance." On the other rows: "they say what I meant." Weak spots "I will defend and not fix here": many people behind one IPv4 address, the size of an IPv6 block, no total limit for a third-party app, and a 10% bar that no page shows to be reachable. On the risks: a new first one, that the gateway hands over the right identity (F4, FR2), "I imposed this in the frame, and nobody has questioned it since"; then one trip in 5 ms with room for a second ask; then something behind the limiter that sheds load, though refusing would not be better even without it, since "refusing makes every limiter outage an API outage for certain" and passing adds about 22% for one flooding client. The number of servers drops to fourth. On its decisions: the record's list lacked who the client is (1.3). Confidence: high that FR1 needs the change, high on the other rows, medium on the order of the risks. (12/30/26)

### SO2
Question: Is the condition of SO1 met, and who signed?
Asked: 12/30/26
Answer: Yes. FR1 carries the persona's own words, no other row changed after it read them, and a simulation with two rules on one request, which it asked for, rejected no request that FR1 protects, while the old text would have failed almost half of the correct rejections. The doc is signed off by the persona, at the user's request. The user's words, as the coordinating session passed them on, are "let the persona sign the requierments too" (12/29/26). The user has not read or approved the doc. (12/30/26)
