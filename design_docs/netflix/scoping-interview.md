# Scoping interview: Netflix

Scoping record: design_docs/netflix/scoping-record.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/30/26. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. [1] to [8] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/30/26
Answer: "Build the playback path of a subscription video service: a member presses Play, video starts fast, and it keeps playing through failures. Behind that, put the right files on servers near viewers before they are wanted, because the evening peak is too big to haul across the internet." (12/30/26)

> Basis: judgment, plus the arithmetic below. Confidence: high.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/30/26
Answer: "For members watching on TVs, phones and browsers. Also affected: ISPs, whose links carry the traffic and who host some of our servers; the content team, who need a title live at its release moment; and operators." (12/30/26)

> Basis: ISP hosting and ISP-influenced routing [1][4]; the rest is judgment. Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/30/26
Answer: "I'd check five things, all targets (guess):" (12/30/26)

> - At 50M concurrent streams, 99% of Play calls are answered in 300 ms at the server, and 99% of plays show a first frame within 2 s on a 10 Mbps line.
> - At least 95% of peak bytes come from a server inside, or directly connected to, the viewer's ISP.
> - Losing any edge server or site doesn't stop playback for viewers with another path. Quality may drop.
> - Losing a whole control region leaves running streams alone, and new plays work again within 1 minute.
> - A title is playable everywhere it is licensed within 1 minute of release, and never before.
>
> Basis: my targets. Confidence: medium on the numbers, high on the list.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/30/26
Answer: "No deadline, vendor or existing system. I impose one thing: **we run our own edge servers** in ISPs and at internet exchanges. With a rented CDN, placement and steering belong to the vendor and the interesting half disappears. The cost is hardware, ISP relationships and a fleet to operate. Three things are existing services we call: sign-in, entitlement (plan and country) and DRM licences. Encoded files arrive finished." (12/30/26)

> Basis: the cost sum below. Confidence: high for the exercise.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/30/26
Answer: "Read [2] first, then [1], [3], [5]; they need the hosts allowed. For the interview angle, the "Design YouTube" chapter in Alex Xu vol. 1 (from memory, not opened). It leans on upload and transcoding, which I'm cutting. The repo has no concept note on CDNs or consistent hashing, and the design will want both." (12/30/26)

> Basis: search excerpts and a repo listing. Confidence: medium.

The dump that came with it, in the persona's words:

> **Load.** Members watched over 97B hours in the first half of 2026 [6]. 97B / 181 days = 536M hours a day; / 24 = 22M streams on average. Times 2.2 for peak (guess; time zones flatten it) is about 50M. The same company reported over 325M paid memberships in January 2026 [7].
>
> **Bandwidth.** 50M × 5 Mbps average (guess; Netflix recommends at least 5 Mbps for 1080p [8]) = 250 Tbps. This number is the design. At 200 Gbps a server [4] run at 70%, that is about 1,800 servers. The server count is modest; the hard part is having them in the right places with the right files.
>
> **Build or rent.** 5 Mbps is 2.25 GB an hour, so 536M hours is 1.2 billion GB a day. At $0.005/GB (guess) that's $6M a day, about $2.2B a year. That's why I own the edge.
>
> **Catalog.** 30,000 hours (guess) × 40 Mbps summed over all versions (guess) = 18 GB an hour, so 540 TB. A server holds up to 120 TB [4], so a one-server site holds about 22%. Small sites can never hold everything, so something must choose.
>
> **Control plane is small.** 50M streams / 1-hour sessions (guess) = 14,000 Play calls a second. I'd design for 30,000 to cover a big release (guess).
>
> **Progress writes are the biggest control-side load.** One a minute per stream is 830,000 a second; every 10 s would be 5M. Take one a minute, plus pause, stop and seek. Losing a minute of position is annoying, never fatal, so buy cheap writes, not strict durability.
>
> **Why the obvious version fails.** Obvious version: files in object storage behind a cache that pulls on a miss.
> - The usual argument, "a new release stampedes the origin", is weak, and I'd say so in the interview. If each site merges identical requests, a release costs one copy per site: 3,000 sites (guess) × 40 Mbps = 120 Gbps. That's nothing.
> - The long tail is what kills it. If 10% of peak bytes miss, 25 Tbps crosses upstream links in the busiest hour, while caches evict and rewrite disks they are serving from.
> - So: predict popularity per file, push off-peak, and use pull only as the fallback. Open Connect fills in off-peak windows [3] and predicts per file [2].
>
> **What a release does break: one server.** If half of an 800 Gbps site's demand is one title, that's 400 Gbps, two full servers. Hot files need a copy on every server in the site; cold files need one. Netflix describes a popularity cutoff with two weighted consistent-hash rings [2].
>
> **Fill is slower than people assume.** Flash servers reportedly fill at up to 300 Mbps in their window [3]. Over 6 hours (guess) that's 810 GB. New and re-encoded content at 100 hours a day (guess) is 1.8 TB, so not everything fits every night: rank it, start big titles days early, and copy between neighbours. A blank 120 TB server at that rate takes 37 days, so a replacement must refill from its peers.
>
> **Steering.** Play returns a ranked list of servers, not one. Netflix's docs describe about three or more, ranked with ISP route announcements [5]. The player measures throughput and switches server or bitrate itself, with no call home. That one choice keeps running streams alive when the control plane dies.
>
> **Fatal:**
> 1. Peak bytes crossing upstream links because placement was wrong.
> 2. Failover that cascades. Lose one of four servers and the others take 4/3 of their load, so past 75% busy the site falls over, then its neighbour. Needs headroom, load-aware steering, and lower bitrate before refusal.
> 3. The control plane as a single point for every new play. A 1-minute outage holds back 840,000 starts, which return together. Needs several active regions, jittered retries, and steering that runs on its last good data.
> 4. A title playable before release or outside its licensed country. Files arrive days early, so having the bytes must not mean being able to play them; the DRM key is the gate.
>
> **Only annoying:** resume position a minute off; a few seconds of lower quality; stale popularity data; a cold title starting slower from a distant site.
>
> **Two deep dives:** (a) placement and fill; (b) steering and failover, including control-region loss. I'd refuse a third.
>
> **Functional requirements I'd start from:** play a title you're entitled to; quality adapts and playback survives a server loss; resume on any device; the content team publishes a title with a release time and countries; an operator drains a server or site without interrupting viewers.
>
> **Left out, and why:**
> - Home page, search, recommendations: a separate system; members arrive with a title ID.
> - Transcoding: offline, with few inputs, so it can be slow without a member noticing. Cost: some interviewers want it, so keep a two-sentence answer ready.
> - Live: no time to pre-place anything, so it breaks the core idea. A different design.
> - Ads, downloads, billing, profiles, analytics.
> - The limit on simultaneous streams per household: it belongs to entitlement. It's the first thing I'd add back, and progress reports could carry it.
> - Choosing where to build sites: planning, not runtime. Sites are given.
>
> **Edge cases I smell:**
> - A title goes unexpectedly viral and sits on one server per site: copy it during peak, as an exception to off-peak filling.
> - Two devices report positions for one profile, one of them late from being offline: the latest viewing wins, not the latest arrival. Device clocks lie, so this needs care.
> - A licence ends mid-film: let the running session finish (guess at policy; legal might disagree).
> - The server list or its signed URLs expire during a long pause: the player renews without losing its place.
> - A corrupt or half-filled file: a server never advertises a file it hasn't verified.
> - An ISP's only site dies: neighbours can't absorb it all. Cap quality for everyone before refusing anyone.
>
> **What I don't know:** real peak-to-average ratio, average bitrate, catalog size and site count. I'd run with 2.2, 5 Mbps, 540 TB and 3,000. If average bitrate is really 3 Mbps, peak is 150 Tbps and no decision changes. If the catalog fit on one server, deep dive (a) would mostly vanish, so that is the assumption to attack. Excerpts also conflict on fill windows (2 to 6 AM in one, 2 AM to 2 PM in another); I use 6 hours as a guess.

## Round 1 of 3: Problem and core behavior

> **Restatement:** right, with one fix. "By deciding ahead of time which files sit where" is a mechanism, so by 1.6 it doesn't belong there. Say "by serving nearly all peak traffic from our own servers close to viewers". Collapsed items: fine.

### 1.1
Question: The boundary: what is out, and is there anything to add or bring back?
Default: out are browsing, search and recommendations; encoding; live; ads; downloads; billing and profiles; the limit on streams per household; choosing where to build sites; viewing analytics.
Asked: 12/30/26
Answer: "Keep the list. Two clarifications:" (12/30/26)

> - Out: the insides of entitlement and DRM, which we only call.
> - Viewing analytics stay out, but counting plays per file per area is in, because placement needs it. The forecasting maths is out: assume a daily forecast that is sometimes wrong.

### 1.2
Question: What does a Play call take, check and return, and who enforces "not allowed": the Play call, the DRM licence, or both?
Default: it takes the title, profile and device, checks plan, country and release time, and returns the files, a ranked list of servers and where to resume.
Asked: 12/30/26
Answer: "Right, plus: it returns only versions the device can play, and a refusal says why. Enforcement: **both, but one decider.** The Play call decides and issues a short-lived signed grant; the DRM service gives a key only against that grant. Files sit on servers days early, so the key is the real gate. Two services each judging country and time would eventually disagree." (12/30/26)

### 1.3
Question: Is the player ours to design?
Default: yes; it picks quality and switches servers itself.
Asked: 12/30/26
Answer: "Yes: choosing quality, choosing servers and reporting progress are ours. Decoding, screens and buttons aren't. Old TVs may run old players for years (guess), so what Play returns must stay backward compatible." (12/30/26)

### 1.4
Question: Where does a second device resume, and whose clock says which viewing is last?
Default: where the last viewing stopped, within 1 minute.
Asked: 12/30/26
Answer: "Correct the default: the viewing that **started** last wins, not the one that stopped last. The clock is ours, never the device's. Each Play, and each un-pause after more than 5 minutes (guess), gets a start time from our side. Within one viewing, the player numbers its reports. A late report from an older viewing therefore can't win. Cost: if two devices play the same title on one profile at once, the later start wins even if the other watches further. An un-pause that can't reach us keeps its old start time." (12/30/26)

### 1.5
Question: What can the content team do with a title, before and after release?
Default: submit it with a release time and countries, and see before release whether it is placed well enough.
Asked: 12/30/26
Answer: "Yes to both. They can change the time and countries until release, and the last accepted change wins. Moving a release earlier is allowed but warns if the title isn't ready. After release they can pull it, everywhere or per country, which stops new plays. Word the readiness check as "ready or not, per country", so placement stays out of the requirement." (12/30/26)

### 1.6
Question: "Files near viewers before they are wanted" is a mechanism. Is the requirement the share of peak bytes served inside or next to the viewer's provider?
Default: yes, as a quality row.
Asked: 12/30/26
Answer: "Agree. Use share of peak bytes. A daily average would hide the evening, the only hour that matters." (12/30/26)

### 1.7
Question: Is there an operator action beyond draining and returning a server or site that the design would change for?
Default: no.
Asked: 12/30/26
Answer: "Drain and return only. A bad file isn't an operator action: files never change once published, so the content team publishes a corrected version and new plays use it. A copy damaged on one server is that server's job to detect. Drain must also move running viewers off, not just stop new ones." (12/30/26)

### 1.8
Question: Where do finished files start?
Default: in a durable store that already exists.
Asked: 12/30/26
Answer: "Agree. Add that the store is durable but far away and not sized to serve viewers. Otherwise someone will "solve" this by streaming from it." (12/30/26)

### 1.9
Question: The null option is renting a CDN. Why does it lose, in one sentence?
Asked: 12/30/26
Answer: ""Renting a CDN is rejected as a premise: at about 1.2 billion GB a day, every tenth of a cent per GB costs about $440 million a year, and the vendor, not us, would decide which files sit where and which server a viewer gets (assumed)."" (12/30/26)

> The sum is 1.2B × $0.001 × 365. It replaces my $2.2B, which needed a guessed price. I haven't priced our own fleet, so this doesn't prove renting loses. Keep the word "premise".

### 1.10
Question: Which functions stay, at most five, and what check proves each?
Asked: 12/30/26
Answer: "Five functions:" (12/30/26)

> | Function | Check |
> | --- | --- |
> | Play a title you're allowed to | An allowed member gets a picture. Wrong plan, wrong country or before release each gets a refusal with its reason, and no key, even with the file's address in hand. |
> | Keep playing | Slow the connection mid-film: quality drops, play continues. Cut off the current server: the player moves to another by itself. |
> | Resume | Stop on the TV, open on the phone: same place, within a minute. Then deliver an old report late: nothing moves. |
> | Publish, reschedule, pull | Submit with a time and countries, see readiness, move the time, watch it open on the new time only in those countries, then pull it: new plays are refused. |
> | Drain and return | Drain a server with viewers on it: all move off, none stops, no new ones arrive. Return it: viewers come back. |

### 1.11
Question: A licence ends, or a title is pulled, in the middle of a film: what happens to the running session?
Options: (a) it finishes, costs legal exactness; (b) it stops within a minute, costs the viewer and a way to enforce it.
Asked: 12/30/26
Answer: "(a). , the session finishes, with a limit: a grant lasts 12 hours from Play (guess), then a new Play is needed and refused. Without the limit, a paused film never ends. Cost: up to 12 hours of exposure after a legal pull. If legal needs faster, shorten the grant." (12/30/26)

### 1.12
Question: Who moves a player to another server mid-stream?
Options: (a) the player alone, costs global balance; (b) the control side, costs a dependency; (c) the player alone, refreshing its list when it can.
Asked: 12/30/26
Answer: "(c). This refines what I said earlier, "no call home": the player never *needs* to call home, but uses fresh advice when it arrives. Drain in 1.7 is why I moved: with (a), the only way to clear a server is to cut viewers off. Cost: balance lags by one refresh, and we test two paths, with and without advice. A missed refresh must never stop a stream." (12/30/26)

### 1.13
Question: How often does the player report progress?
Options: (a) every minute plus pause, seek and stop, costs about 830,000 writes a second; (b) every 5 minutes, pause and stop, costs up to 5 minutes after a crash.
Asked: 12/30/26
Answer: "(a). Option (b) breaks the one-minute promise in 1.4 whenever a device crashes. The 830,000 writes a second are small overwrites that split cleanly by profile, so I'd pay for them. Pauses, seeks and stops come on top; I don't know how many, so assume 20% more, about 1 million a second (guess). The one-minute report can also carry the refresh in 1.12, so (c) needs no extra calls." (12/30/26)

## Round 2 of 3: Scale, failure and correctness

> Draft read; it matches what I said. Five rows: NFR1 scale (2.1), NFR2 speed and smoothness (2.2, 2.3), NFR3 locality (2.4), NFR4 surviving failure (2.5, 2.6, 2.8), NFR5 release and pull (2.7). Put 2.10, 2.11, 2.12 and the cut-off region in edge cases, and 2.9's meaning in FR4.

### 2.1
Question: Which scale numbers are requirements, which does the design derive, and is there growth to hold?
Default: 50M streams, 250 Tbps, 30,000 Play calls a second, 1M progress reports a second, 540 TB, 3,000 sites.
Asked: 12/30/26
Answer: "Requirements: 50M streams, 5 Mbps average, 30,000 Plays a second, 30,000 hours of titles (540 TB), 3,000 given sites. Add one: a single title can be half of a site's streams (guess), since that breaks placement. Derived: 250 Tbps, 1M reports a second. No growth to hold; the design says what breaks first at double." (12/30/26)

### 2.2
Question: How fast is Play, and is the time to a picture ours to promise at the 99th percentile?
Default: 99% of calls within 300 ms at the server; 99% of plays show a picture within 2 s on 10 Mbps.
Asked: 12/30/26
Answer: "I change my mind: the picture target isn't ours to promise on every device. Keep 300 ms at the server for 99% of Play calls. Promise 99% within 2 s only on a current reference device with a steady 10 Mbps line. Measure old TVs, promise nothing. Cost: the worst experiences sit outside the target." (12/30/26)

### 2.3
Question: What number does "unbroken" have?
Default: stalls under 1 second an hour on average, on a line that holds the lowest quality.
Asked: 12/30/26
Answer: "Reject the average: it hides one viewer stalled for minutes. Mine: 99% of viewing hours have no stall, on a line that holds twice the lowest quality (guess)." (12/30/26)

### 2.4
Question: What makes 95% served locally believable when a one-server site holds 22% of the files, and which exchange sites count?
Default: 95% of peak bytes from a site inside, or directly connected to, the viewer's provider.
Asked: 12/30/26
Answer: "Keep 95%, across all peak bytes, not per provider. A provider counts as connected only if its network links directly to ours, at an exchange or privately; being in the same city doesn't count." (12/30/26)

> The 22% is storage, not demand. If popularity follows a Zipf curve with exponent 1 (guess), the top 22% of files draw about 86% of viewing. So a one-server site **can't** reach 95% alone; a connected exchange site holding the whole catalog must cover the rest. Providers with neither will miss, so report the share per provider.

### 2.5
Question: What does losing a server or a site cost a viewer, how long may the move take, and how much failure at once must hold?
Default: a server costs no visible stall; a site costs at most lower quality.
Asked: 12/30/26
Answer: "Server: players move within 10 s, with no stall for anyone holding 10 s of video; just after Play or a seek, a short stall is allowed. Site: the same, at lower quality. Must hold: any one site, at peak. For a whole city I promise only containment: however many sites die, the overload never takes down one that's still up. Cost: a city-wide loss may refuse plays there." (12/30/26)

### 2.6
Question: What does losing a control region cost, and what happens when every region is unreachable?
Default: running streams don't notice, and new plays work again within 1 minute.
Asked: 12/30/26
Answer: "Agree on 1 minute, including the rush of returning players. If every region is unreachable, running streams continue to the end of the title, within the 12-hour grant. The next episode is a new Play and fails." (12/30/26)

### 2.7
Question: How exact are release and pull times, and what does a control region do while it is cut off from the others?
Default: playable within 1 minute of release and never before; refused within 1 minute of a pull.
Asked: 12/30/26
Answer: "Agree on both times. The cut-off region:" (12/30/26)

> - Titles already open: it keeps starting them on what it last knew. I already accept 12 hours of exposure after a pull; refusing everything would turn a network fault into an outage. Cost: a pull can be missed there until contact returns, so the content team sees "in force" only when every region confirms.
> - Titles not yet open: it refuses them until it has heard from the others after the release moment. Otherwise it could miss a postponement and break "never before". Cost: those releases open late there.

### 2.8
Question: How far behind may a resume point be, across regions and after losing one, and what may be lost for good?
Default: 1 minute, always.
Asked: 12/30/26
Answer: "Within 1 minute normally, across regions too. After losing a region, within 2 minutes, for viewings active or just ended at that moment. That extra minute may be lost for good; older positions may not." (12/30/26)

### 2.9
Question: What does "ready, per country" mean, so that someone can test it?
Default: the sites serving that country could deliver the expected first-evening demand at 2.4's share.
Asked: 12/30/26
Answer: "Yes, tightened: ready means checked copies are in place, at sites serving that country, to serve 95% of *that title's* forecast first-evening demand. Not ready warns; it doesn't block release." (12/30/26)

### 2.10
Question: What may happen when the popularity forecast is wrong?
Default: 2.4 may be missed for that title, and is back within 1 hour.
Asked: 12/30/26
Answer: "Agree on 1 hour. All versions of one title-hour are 18 GB, 8 minutes at the reported 300 Mbps fill rate. A ten-hour season takes 80 minutes, so copy the episodes being watched first. Until then, quality may drop." (12/30/26)

### 2.11
Question: A provider's only site dies at peak: what gives, and who measures "full"?
Options: (a) lower quality for everyone there; (b) refuse some new plays; (c) both, in that order.
Asked: 12/30/26
Answer: "Confirm (c). Lower the affected provider's viewers first, neighbours' own viewers second. Refuse only when even the lowest quality won't fit. Two measurers: each server knows its own load and turns away new streams when full; only players can see a full link into the provider, from their measured speed. Cost: some members get "try later" while others watch." (12/30/26)

### 2.12
Question: Entitlement or DRM is down or slow: what happens to new plays?
Options: (a) refuse them; (b) start them on the last known answer for a while, costs some plays that shouldn't have happened.
Asked: 12/30/26
Answer: "Split it." (12/30/26)

> - Entitlement: (b). Use a "yes" up to 24 hours old (guess), for the plan only, as an exception to FR1. Country and release time are always checked. Cost: someone who cancelled may watch for a day; someone with no recent answer is refused.
> - DRM: (a). No key, no picture, so there's nothing to fall back on. New plays stop, so DRM must be as available as Play. Say that in LLD2, or 2.6's minute isn't ours to promise.
>
> **Least sure: the 95%,** because it rests on a guessed curve. The top 22% of files draw 71% at exponent 0.8 and 96% at 1.2. If the curve is flat, small sites save little: storage and links move to big connected exchange sites, sites inside providers become an optimization, and deep dive (a) turns from "which files go where" into "how much link to the exchange". The API, resume and release rules don't change.

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: Losing any one site only holds if the given sites have spare room, and nobody promises that.
Options: (a) a premise: any one site's viewers fit elsewhere at the lowest quality; (b) the design states the headroom, and sites below it are a planning problem.
Asked: 12/30/26
Answer: "(a). , as a premise in LLD1, for running streams only; EC1 already refuses new plays when room runs out. Cost: planning must honour it, and the design should state the headroom it implies." (12/30/26)

### 3.2
Question: After a lost region, up to 840,000 held-back plays return at once on a system sized for 30,000 a second.
Options: (a) new plays work within 1 minute, and the backlog is spread over the next; (b) all of it inside the minute, sizes every region for about double.
Asked: 12/30/26
Answer: "(a). 840,000 assumes every region stopped; losing one of three (guess) holds back about 280,000. Even the full 840,000 clears in 52 s: 30,000 capacity less 14,000 normal leaves 16,000 a second. Count retries inside the 30,000. Cost: some members wait up to two minutes." (12/30/26)

### 3.3
Question: FR4 lets an unready title release, which then misses NFR3 on its first evening.
Options: (a) an exception named in FR4; (b) counted under EC4's hour; (c) the release is blocked.
Asked: 12/30/26
Answer: "(a). , with a floor: no release without one full checked copy at a serving site, since LLD3's store can't serve viewers. Cost: a rushed release can spoil an evening." (12/30/26)

### 3.4
Question: FR3's 1 minute against 2 minutes after losing a region: which row carries the exception?
Asked: 12/30/26
Answer: "In NFR4." (12/30/26)

### 3.5
Question: A cut-off region refuses titles it can't confirm: are its viewers dark while the cut lasts?
Options: (a) they are sent to another region; (b) dark until contact returns.
Asked: 12/30/26
Answer: "(a). Cost: the other regions carry the extra plays." (12/30/26)

### 3.6
Question: A viewer who pauses overnight must press Play again and may be refused: a consequence, or worth a word?
Asked: 12/30/26
Answer: "Two words in EC5: "pauses included"." (12/30/26)

### 3.6a, edge cases
Question: Does one of the left-out cases (two devices with late reports, a damaged copy, an address that expires in a pause, every region unreachable) deserve a row more than one that is in?
Asked: 12/30/26
Answer: ":. keep the five. FR3 covers two devices; damaged copies and expiring addresses are the design's. All regions unreachable fits in NFR4." (12/30/26)

### 3.7
Question: Every row: keep, reword or cut.
Asked: 12/30/26
Answer: "Keep FR1, FR2, NFR2, NFR3, EC3, EC4, LLD3 and the Problem Statement. Reword:" (12/30/26)

> | ID | Wording |
> | --- | --- |
> | FR3 | Any device on a profile can resume a title within 1 minute of where the viewing last started or un-paused, by the system's clock, had reached. |
> | FR4 | The content team can submit a finished title with a release time and countries, see for each country whether checked copies cover 95% of its first evening's forecast demand, change both until release, and pull it afterwards everywhere or by country. A release goes ahead with fewer copies, as an exception to NFR3, but waits for one full copy at a site serving the country, as an exception to NFR5. |
> | FR5 | An operator can drain a server or a site, which sends it no new viewers and moves the rest within 5 minutes without stopping them, and return it (assumed). |
> | NFR1 | In the row, "30,000 Play calls a second, retries included". |
> | NFR4 | Losing any one server or site at peak moves its viewers within 10 seconds, without a stall for anyone holding 10 seconds of video. Losing control regions, even all, leaves running streams alone; after losing one, new plays start again within 1 minute, the backlog clears within another, and up to 2 minutes of position may be lost, as an exception to FR3. |
> | NFR5 | A title is playable in each of its countries within 1 minute of its release time and never before, and new plays are refused within 1 minute of a pull. |
> | EC1 | A provider's only site dies at peak: quality drops for its viewers first, then at the sites taking over; once the lowest quality no longer fits, new plays are refused, as an exception to FR1; no other site fails under the load. |
> | EC2 | A control region is cut off from the others: it resumes from the positions it has and keeps starting titles already open, even if pulled since, as an exception to FR3 and NFR5, and sends players to another region for a title it can't confirm is open. |
> | EC5 | A title is pulled while someone watches: that viewing may go on, pauses included, until 12 hours after its Play, and the next Play is refused (assumed). |
> | LLD1 | We run our own edge servers, in providers' networks and at internet exchanges, rather than rent a CDN. Providers with 98% of viewing link directly to a site able to hold every file, and any one site's running streams fit elsewhere at the lowest quality (assumed). |
> | LLD2 | Sign-in, entitlement (the member's plan) and DRM licences are existing services, and DRM is as available as Play. A member's country is where they connect from (assumed). |

### 3.8
Question: The deciding trade-offs, stated back.
Asked: 12/30/26
Answer: "" (12/30/26)

> 1. Own the edge: control of placement, paid for with a fleet to run.
> 2. Push files ahead and pull only as fallback: a quiet peak, paid for with a forecast that can be wrong.
> 3. Players decide alone and take advice when it comes: streams outlive the control side, balance lags.
> 4. When cut off, keep playing what was open and never open early: some pulls land late.
> 5. When short of room, lower quality before refusing: more people watch, less sharply.

### 3.9
Question: Is there anything else, that nobody asked?
Asked: 12/30/26
Answer: "Five things nobody asked:" (12/30/26)

> - **An evidence row is wrong, or isn't mine.** The scoping record says a server serves "200 to 800 Gbps by model". My excerpt gave about 200 and about 80; 800 was my made-up *site*. Unless you have another source, correct it.
> - **Country moved.** I first put it in entitlement, but EC3 would then waive the country check during an outage. We check it, hence LLD2.
> - **FR3 had lost un-pause:** a TV paused, then continued after a phone was used, would have lost its place.
> - **FR5 had no deadline,** so a 12-hour drain would have passed.
> - **NFR3 depends on links the design can't create,** hence LLD1's 98% (guess).

## Conflict sweep

### C7 to C11
Question: Five clashes a fresh reader found, each with options and a recommendation, and seven wordings to confirm (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "C7 b; C8 to C11 agreed; four wordings corrected." (12/30/26, summed up by the lead; in full below)

> **C7 (b).** Cost: urgent work at peak means cutting the site off, which is EC1. One gap: a drain begun at night can last into the evening, so EC1 now covers a site that is down for any reason.
> **C8** Agree, plus NFR5's 1 minute: a release can fall inside the lost minute.
> **C9** Agree, in the row.
> **C10** Agree, "about twice" (2 × 14,000 = 28,000).
> **C11** Agree on both. Each country's time stays open until its own release.
>
> **Your wordings:**
> - FR3: corrected. "Behind" fails when someone seeks backwards; "out of date" covers both directions.
> - NFR3: confirmed.
> - EC1: corrected. A full site turning a player away isn't a refused Play, because the player tries the next site.
> - EC2: confirmed, plus "in the viewer's country", since a title can be open in one country and not another.
> - EC3: corrected. "The last yes" could be older than a later "no".
> - EC4: yes, the hour starts when demand passes the forecast.
> - EC5: confirmed.
>
> **Final rows:**
>
> | ID | Requirement |
> | --- | --- |
> | FR3 | Any device on a profile can resume a title from the position, at most 1 minute out of date, of the viewing that last started or un-paused, by the system's clock. |
> | FR4 | The content team can submit a finished title with a release time for each country, see for each whether checked copies cover 95% of its first evening's forecast demand, change a country or its time until that release, and pull the title afterwards everywhere or by country, for good unless submitted again; a release goes ahead with fewer copies, as an exception to NFR3, but waits for one full copy at a site serving the country, as an exception to NFR5. |
> | FR5 | An operator can drain a server or a site, which sends it no new viewers and moves the rest within 5 minutes without stopping them, and return it; a drain is refused, and the operator told, if its load wouldn't fit elsewhere at the lowest quality (assumed). |
> | NFR1 | **Scale.** All rows hold with 50 million streams at once at 5 Mbps on average, 30,000 Play calls a second (about twice the usual peak, retries included), 30,000 hours of titles (540 TB) and 3,000 given sites, where one title can be half of a site's streams (assumed). |
> | NFR3 | **Locality.** Across all viewers together, at least 95% of the bytes sent to players at peak come from a site inside the viewer's provider or one whose network links directly to it (assumed). |
> | NFR4 | **Surviving a failure.** Losing any one server or site at peak moves its viewers within 10 seconds, without a stall for anyone holding 10 seconds of video. Losing control regions, even all, leaves running streams alone. After losing one, new plays start again within 1 minute, the backlog clears within another, and positions may be 2 minutes out of date; while all are lost, no play starts and new positions may be lost; both as exceptions to FR1, FR3, NFR2 and NFR5's 1 minute. |
> | EC1 | A provider's only site is down at peak: quality drops for its viewers first, then at the sites taking over; a viewer's new play is refused, as an exception to FR1, only when no site they can use has room at the lowest quality; no other site fails under the load. |
> | EC2 | A control region is cut off from the others: it resumes from the positions it has and keeps starting titles that were open in the viewer's country when the cut began, even if pulled since, as an exception to FR3 and NFR5, and sends players to another region for any other title. |
> | EC3 | The entitlement service is down: if its last answer about a member's plan was "yes" and is at most 24 hours old, a play still starts, as an exception to FR1 (assumed). |
> | EC4 | A title is far more popular than forecast: it may miss NFR3, at lower quality, for up to 1 hour after demand passes the forecast. |
> | EC5 | A title is pulled while someone watches: that viewing may go on, pauses included, until 12 hours after its Play, and the next Play, on any device, is refused (assumed). |
>
> With these pasted unchanged, I sign as the persona. The user hasn't read it, and the doc should keep saying so.

### C12 to C18
Question: Seven clashes the final check found, each with options and a recommendation, and two wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "C12 a, the rest agreed; signed with these six rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C12 (a).** Cost: it forces at least three control regions, and if most are lost, the survivor behaves as cut off.
> **C13** Agree. Exactly one lost region gets times; with more lost, a short list of what still holds covers every case.
> **C14** Name them all, with an end: 24 hours (guess), then it starts nothing. By then a person should have acted. Cost: if most regions stay lost for a day, plays stop; a pulled title can run 36 hours at worst (24 + 12).
> **C15** Agree.
> **C16** EC1 covers it, starting from "sites run out of room"; EC4 points to it.
> **C17** Agree. EC4 drops the NFR3 exception: a surprise hit still comes from linked sites, just at lower quality. FR4 keeps its exception, because its one full copy may be at a site that isn't linked.
> **C18** Defined in FR1. Any start on a device is a Play, so reopening the app or moving to the phone is checked afresh; an un-pause isn't. Cost: after a pull, someone whose app crashes mid-film loses the ending.
>
> **Your two wordings:** "both" is gone. Two of several lost: no times are promised, only the list in NFR4.
>
> | ID | Final wording |
> | --- | --- |
> | FR1 | A member can play a title that their plan, their country and its release time allow, in a version their device supports; any other Play is refused with its reason, and no key is given; every start of a title or episode on a device is a Play, also after reopening the app or changing device, but an un-pause is not. |
> | NFR4 | **Surviving a failure.** Losing any one server or site at peak moves its viewers within 10 seconds, without a stall for anyone holding 10 seconds of video; losing one control region leaves running streams alone, and everything else works again within 1 minute, with held-back plays cleared within another at the usual peak and positions up to 2 minutes out of date, as an exception to FR1, FR3 to FR5, NFR2 and NFR5's 1 minute; with more regions lost, only running streams, EC2 and NFR5's "never before" are promised. |
> | EC1 | Sites run out of room at peak, as when a provider's only site is down: quality drops first for the viewers of the sites that are down or full, then at the sites taking over; a new Play is refused, as an exception to FR1, only when no site the viewer can use has room at the lowest quality; no other site fails under the load. |
> | EC2 | A control region can't reach most of all the regions, itself counted: for up to 24 hours it starts titles that were open in the viewer's country when the cut began, going by the positions, pulls and drains it knew then, as an exception to FR1, FR3 to FR5, NFR5's 1 minute and EC5, and it sends every other Play to another region; the regions that can reach most carry on as if it were lost (assumed). |
> | EC4 | A title is far more popular than forecast: for up to 1 hour after demand passes the forecast its quality may drop, and new Plays may be refused as in EC1 (assumed). |
> | EC5 | A title is pulled while someone watches: that viewing may go on, pauses included, until 12 hours after its Play, and any new Play is refused as in NFR5 (assumed). |
>
> **For the design, not the doc:** a region that can't reach most regions should accept no submission, pull or drain, so two sides never hold different truths. The content team should see a pull as complete only when every region has it.
>
> **Signature:** I sign as the persona with these six rows pasted unchanged and every other row as it stands now. The user hasn't read the doc, and it should keep saying so.
>
> If your last check finds only unclear wording, fix it and keep my signature, as long as no number, exception or refusal changes. If it finds two rows that can't both be met, the signature is off until I've decided that one.

### C19 to C22
Question: Four gaps the second final check found, each with a recommendation, and one wording (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "C19, C20 b and C22 agreed, C21 without NFR4; signed with these six rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C19** Agree. EC2 also needs NFR2 in its list, since sending a player to another region takes time.
> **C20 (b).** Cost: a resubmitted title starts with no saved positions.
> **C21** Partly. Name NFR2's 2 seconds and stalls, and NFR3, but **not NFR4**: LLD1 says any one site's running streams fit elsewhere, so they come first and new Plays give way. EC1 now also covers running out of room for a single title.
> **C22** Agree.
> **EC5** It must stop at 12 hours. FR1 has to match, or an un-pause the next day would count as no Play.
>
> | ID | Final wording |
> | --- | --- |
> | FR1 | A member can play a title that their plan, their country and its release time allow, in a version their device supports; any other Play is refused with its reason, and no key is given; every start of a title or episode on a device is a Play, also after reopening the app or changing device, but an un-pause within 12 hours of the last Play is not (assumed). |
> | FR4 | The content team can submit a finished title with a release time for each country, see for each whether checked copies cover 95% of its first evening's forecast demand, change a country or its time until that release, and pull the title afterwards everywhere or by country, for good, since a title submitted again is a new title; a release goes ahead with fewer copies, as an exception to NFR2's 2 seconds and NFR3, with any shortage handled as in EC1, but waits for one full copy at a site serving the country, as an exception to NFR5. |
> | EC1 | Sites run out of room, for one title or for all, as when a provider's only site is down at peak: running streams keep NFR4, and quality drops first for the viewers of the sites that are down or full, then at the sites taking over; a new Play is refused only when no site the viewer can use has room for it at the lowest quality; no other site fails under the load; all as an exception to FR1, NFR2's 2 seconds and stalls, and NFR3. |
> | EC2 | A control region can't reach most of all the regions, itself counted: for up to 24 hours it starts titles that were open in the viewer's country when the cut began, going by the positions, pulls and drains it knew then, and it sends every other Play to another region, or refuses it if it can reach none, as an exception to FR1, FR3 to FR5, NFR2, NFR5's 1 minute and EC5; the regions that can reach most carry on as if it were lost (assumed). |
> | EC4 | A title is far more popular than forecast: EC1 may apply to it for up to 1 hour after demand passes the forecast (assumed). |
> | EC5 | A title is pulled while someone watches: that viewing may go on, pauses included, but stops 12 hours after its Play, and any new Play is refused as in NFR5 (assumed). |
>
> I checked these against every other row and found no remaining clash. **I sign as the persona**, with these six pasted unchanged and the rest as it stands. The user hasn't read it.
