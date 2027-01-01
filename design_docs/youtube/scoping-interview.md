# Scoping interview: YouTube

Scoping record: design_docs/youtube/scoping-record.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/30/26. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. Numbers in brackets are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/30/26
Answer: "Build the path from a creator's file to a stranger's screen. Anyone can upload a video, it becomes watchable quickly and in better quality later, and anyone allowed can play it, whether it has 3 viewers or 3 million. The two deep dives:" (12/30/26)

> - **Turning uploads into playable versions** on a fleet that is too small to do everything at once.
> - **Serving a catalogue nobody can place in advance.** Most of it is almost never watched, and any of it may go viral in minutes.
>
> Taken as given from netflix: our own edge sites, steering players between sites, failover, and quality switching in the player. Not given: what those sites hold, and what happens when they don't hold it. That is new here, because netflix places 540 TB of finished titles ahead of demand.
>
> Basis: netflix/requirements.md LLD1 and LLD3; sources 1 to 4. Confidence: high.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/30/26
Answer: "It is for creators, who have files of any format on bad connections, and for viewers, mostly not signed in. Also affected:" (12/30/26)

> - Rights holders and the policy team, whose existing checking service decides what may be public.
> - Operators, who pay for encoding, storage and bytes.
> - Every other creator, when one channel floods the queue.
>
> Basis: judgement. Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/30/26
Answer: "Done means I could check these. Every number is a guess." (12/30/26)

> - Cut the connection at 95% of a 10 GB upload. It resumes within the hour and re-sends only what the server never confirmed.
> - 99% of videos up to 10 minutes long are watchable by their owner in a low quality within 1 minute of the last byte, at peak. The full standard set follows within 30 minutes.
> - Kill workers, or a zone, mid-encode. Nothing confirmed is lost, and no viewer ever gets a video with pieces missing or mixed from two attempts.
> - Send a video nobody has watched in a year to 1 million people in 5 minutes. It plays, and the store behind the edge sees thousands of fetches, not a million.
> - Delete a video, or make it private. New plays stop within 1 minute, and running ones within 5.
> - 99% of plays show a picture within 2 seconds when the edge has the video, and within 4 when it doesn't.
>
> Basis: guesses. YouTube Help's order is low quality first, higher later (source 5). Confidence: medium on numbers, high on the list.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/30/26
Answer: "No deadline, vendor or product. Constraints I impose:" (12/30/26)

> - The encoding fleet is fixed for the day, so priority is a real decision.
> - The rights and policy checker is an existing service. It takes a low-quality copy and answers allow or block. Sign-in exists.
> - Public waits for the checker's answer. If the checker is down, videos wait and the creator is told why. The cost is that its outage stops publishing. I accept that, because the owner can still watch and the alternative is publishing unchecked material to everyone.
> - The original is kept for the life of the video, because better versions are made from it later.
>
> Basis: my decisions. Confidence: high, except keeping originals (medium: it is the biggest storage line).

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/30/26
Answer: "Read source 4 (the tus protocol) for resumable upload, source 7 for how YouTube outgrew one MySQL server, and netflix/requirements.md so we don't redo it. The VCU paper (source 6) is the best primary source on YouTube's transcoding, but I couldn't open it: only search excerpts, so nobody should cite its details from me. blog.youtube, developers.google.com and the PDF host I tried are blocked here. Alex Xu's volume 1 has a YouTube chapter (from memory, not read this session). It covers upload and transcoding, so our value is in priorities, the long tail and failure." (12/30/26)

> Basis: this session's fetches. Confidence: high.

The dump that came with it, in the persona's words:

> **Load**
> - Over 20 million uploads a day (1) is about 230 a second, and I'd plan for 460 at peak (2x, guess). At 3 minutes on average (guess) that is 1 million hours a day, or 694 hours a minute. The older public figure is 500 a minute (2), so the order is right.
> - At 10 Mbps originals (guess): 1M h x 3,600 s x 10 Mbps = 4.5 PB a day, 417 Gbps on average, and 1.6 EB a year for one copy.
> - Watching: 1 billion hours a day (from memory, treat as a guess) is 42 million streams on average, 83 million at peak at 2x. At 2.5 Mbps that is about 208 Tbps.
> - At 5 minutes a view (guess): 12 billion plays a day, about 280,000 a second at peak.
> - Catalogue: 20 billion videos (1) x 3 min x 8 Mbps for all standard versions = 180 MB each, 3.6 EB. That is about 6,700 times netflix's 540 TB. No site holds it.
>
> **Encoding, in core-hours per hour of video (all guesses)**
> - Low-quality first version 1, whole standard set 8, efficient codec 40 more.
> - Standard set: 333,000 cores on average, 667,000 at peak. Efficient codec for everything: 1.67 million more. For 4% of videos: 67,000.
> - Fix the fleet at 500,000 cores. Average work is 400,000, so it keeps up over a day but not at peak. First versions need only 83,000 at peak, a sixth of the fleet. So first versions always go first, the rest waits for the trough, and the efficient codec goes only to what gets watched.
> - After a 1-hour outage at peak, 83,000 core-hours of first versions wait. With 417,000 cores spare, that clears in about 12 minutes, if nothing else is in the way.
>
> **The skew that decides everything (3)**
> - The median video has 39 views. About 13% pass 1,000 and about 4% pass 10,000. The top sixteen in that sample had over half its views.
> - So spending equally on every video is the wrong design, for encoding and for caching.
>
> **Why the obvious version fails**
> - One POST of the file: a phone drops at 95% and starts over.
> - One worker per video: an hour of video at 1 core-hour is an hour before anyone sees it. Cut into 10-second pieces it is 360 tasks of about 10 core-seconds, so well under a minute given the cores.
> - One first-come queue: a short clip waits behind somebody's 4K lecture.
> - Edge cache with no merging: 1 million viewers at 2.5 Mbps is 2.5 Tbps at the store. If each of 3,000 sites fetches each piece once, all versions together are about 23 Gbps.
> - Pushing every new video to every site: most of those copies are never watched.
>
> **Fatal**
> - Losing a file we said we had.
> - Showing a private, deleted or blocked video to a stranger.
> - A stitched video with a missing piece, or two attempts mixed.
> - One bad file that crashes every worker that retries it.
> - First versions starved by the backlog.
>
> **Only annoying**
> - 4K arriving an hour late. A tail video starting in 4 seconds. An efficient version made a bit late, after the peak of interest.
>
> **Edge cases I smell**
> - A worker presumed dead finishes late and overwrites the good piece.
> - The owner deletes while pieces are still encoding. Nothing may bring the video back.
> - "Finish upload" is sent twice, or two devices resume the same upload. One video results.
> - A file that is corrupt, or not a video, or a tiny file that decodes to something enormous. Give up after 3 tries and say so.
> - One channel uploads 50,000 videos at once. Others must not notice.
> - Some files carry their index at the end, so encoding during the upload can't be relied on. Treat it as an optimisation, not a promise.
> - A video goes viral before its better versions exist. Its encoding jumps the queue.
> - The checker blocks a video that is already public. Same path as a delete.
> - An edge site still holds a deleted video's bytes. Permission has to expire, not only the cache.
>
> **Left out, and why**
> - Search, recommendations, home feed: another system, and yelp covers ranking.
> - Live streaming: different latency, different pipeline.
> - Comments, likes, subscriptions, notifications: ordinary, and they would eat the hour.
> - Public view counts, and the fraud filtering that makes them hard: a good problem, but a third deep dive. I keep a rough internal count, minutes old, only to choose what to encode better and cache. This is the cut I'd expect an interviewer to challenge.
> - Ads, payouts, captions, thumbnails, editing, downloads, DRM, resume position (netflix has it).
> - How the checker works, codec internals, choosing sites, loss of a whole region.
>
> **Doubts**
> - The core-hour figures are the weakest numbers and they carry the priority argument. If the fleet could cover peak, priority becomes simple. The order of work would still be right.
> - I don't know the real edge hit rate. My default is 90% of bytes from the edge, which leaves 21 Tbps for the regional layer. That number sizes the second deep dive.

## Round 1 of 3: Problem and core behavior

> The restatement is right, with one addition: a video must also stop being served when it is withdrawn. The collapsed themes are fine, and so is logging the cited numbers as assumed.

### 1.1
Question: The boundary: what is out, and is there anything to add or bring back?
Default: out are search, recommendations and feeds; live; comments, likes, subscriptions and notifications; public view counts; ads and payouts; captions, thumbnails, editing and downloads; DRM; resume position; how the checker works; codecs' insides; choosing sites; losing the region.
Asked: 12/30/26
Answer: "Agree with the list, nothing to bring back. View counts stay out because an exact, fraud-filtered counter is a separate write-heavy system that changes nothing about how a video is made or served. We need only a rough internal one." (12/30/26)

### 1.2
Question: What does an upload take, how long may it pause, and what limits does a file have?
Default: any format up to a size limit, resumed from where the server had confirmed it, on any device.
Asked: 12/30/26
Answer: "Any common format, up to 100 GB and 12 hours of video. An unfinished upload can pause for 7 days, then it is dropped (all guesses). I correct "from any device": the promise covers the app that started the upload and still has the file. We can't cheaply prove that a second device holds the same bytes. If two do send, they still end in one video, never a mix. "Finished" is said only once every byte is safely stored." (12/30/26)

### 1.3
Question: What is promised about the first version and the later ones, and what does the owner see on the way?
Default: a low quality first, the standard set later, and a state for each.
Asked: 12/30/26
Answer: "Agree: a low quality first, then the standard set, never above the source's own quality. The owner sees one state per version: waiting, ready or failed. For an unreadable file, the video is marked failed with a reason, "we can't read this file", after 3 tries. That is kept apart from "delayed on our side", which needs nothing from the owner. A file damaged in the middle fails as a whole. The cost is refusing some files we could have salvaged; the gain is that nobody gets a video with a hole in it." (12/30/26)

### 1.4
Question: Who can watch, and what kinds of visibility are there?
Default: private to the owner, or public once the checker allows it.
Asked: 12/30/26
Answer: "Private or public, nothing between. With search and feeds out, "anyone with the link" is the same as public in this design: same checker, same play path. A release time is netflix's problem, so out. The owner can watch a private video before the checker answers." (12/30/26)

### 1.5
Question: What does delete or going private do to plays under way, and to the stored bytes?
Default: new plays stop, running ones stop soon after, and the bytes go later.
Asked: 12/30/26
Answer: "Agree. Going private keeps the bytes and can be undone, and the checker's last answer still holds because the file hasn't changed. Delete can't be undone: every copy, the original included, is gone within 30 days (guess)." (12/30/26)

### 1.6
Question: The checker blocks a video, before or after it is public: what do the owner and viewers see?
Default: the same as a delete for viewers; the owner is told why.
Asked: 12/30/26
Answer: "Agree that viewers see the same as a delete. Three additions:" (12/30/26)

> - A block beats the owner's setting, and stops the owner's own playback too, since the material may be illegal to serve to anyone.
> - The bytes stay while a video is blocked, so the checker can reverse itself. The last decision counts.
> - The owner can still delete a blocked video.

### 1.7
Question: Can a video's file be replaced, or a published video change in any way?
Default: no.
Asked: 12/30/26
Answer: "Agree: a new file is a new video. Files that never change make caching and retries much simpler. The cost is that a creator who fixes a typo loses the link." (12/30/26)

### 1.8
Question: Better versions for what gets watched: a requirement, or the design's?
Default: the design's, unless a viewer would notice.
Asked: 12/30/26
Answer: "The design's own business, so no functional row. A viewer on a slow line would notice a better picture at the same speed, but nobody is promised it. What belongs in the requirements is the constraint that forces it: all encoding fits the fixed 500,000 cores. Raise that in round 2." (12/30/26)

### 1.9
Question: What does an operator do that the design would change for?
Default: nothing beyond what is given.
Asked: 12/30/26
Answer: "Agree, none. The checker's block covers takedowns." (12/30/26)

### 1.10
Question: Which functions stay, at most five, and what check proves each?
Asked: 12/30/26
Answer: "Five functions:" (12/30/26)

> - **Upload and resume.** Cut the connection at 95%, resume, and compare the stored file with the source byte for byte. Only unconfirmed bytes were sent again, and one video exists.
> - **Versions.** Upload one file in each of several formats, plus one damaged file. The low quality becomes ready first, the rest follow, each plays from start to end at the source's length, and the damaged one shows failed with its reason.
> - **Who can watch.** A stranger is refused a private video and an unchecked one, and can play it once it is both public and allowed. The owner can play it before that.
> - **Play.** A stranger opens an allowed public video, seeks to any point, and quality follows the line speed among the versions ready at that moment. The same works for a video nobody has opened in a year.
> - **Withdraw.** Delete one video, make one private and have the checker block one, each during a viewing. New plays are refused, the running ones stop, and a saved link to the bytes stops working. Deleted bytes are gone by day 30.

### 1.11
Question: The checker is down.
Options: (a) new videos wait and the creator is told; (b) they go public and are checked afterwards.
Asked: 12/30/26
Answer: "(a). The cost is that a checker outage stops all new publishing. Videos already allowed keep playing." (12/30/26)

### 1.12
Question: A creator wants the full quality before anyone sees the video.
Options: (a) public as soon as the first version is allowed; (b) the creator picks which version to wait for.
Asked: 12/30/26
Answer: "(a). A creator who wants full quality first uploads as private and switches to public when the state says ready. That gives most of (b) with no new function. The cost is a manual step, and early viewers of everyone else's videos see low quality." (12/30/26)

### 1.13
Question: One channel uploads 50,000 videos at once.
Options: (a) all accepted, that channel's own videos wait; (b) refused past a limit.
Asked: 12/30/26
Answer: "(a), up to a limit on bytes. 50,000 clips of 3 minutes at 10 Mbps are about 11 TB, which is harmless. 50,000 files of 100 GB are 5 PB, more than the whole site's 4.5 PB a day. So a channel may upload 20 TB a day (guess), and is told before it sends anything past that. Its videos wait behind other channels' only when the fleet is busy. The cost is that a large archive takes days to move in." (12/30/26)

## Round 2 of 3: Scale, failure and correctness

> Row objections:
> - **FR5** needs "as an exception to FR3" beside the owner's block.
> - **FR2's** "standard set" should say "up to 1080p". My core-hours never covered 4K. Anything above is made only for watched videos and is not promised.
> - **The 20 TB** goes in an edge case (2.7).

### 2.1
Question: Which scale numbers are requirements, which does the design derive, and is there growth to hold?
Default: 460 uploads a second at peak, 83 million streams, 20 billion videos, 500,000 encoding cores.
Asked: 12/30/26
Answer: "Requirements: 460 uploads a second at peak (230 on average, 3 minutes each), 280,000 play starts a second, 83 million streams at 2.5 Mbps, 500,000 cores, and a catalog that holds 5 years of growth. At 7.3 billion a year, 20 billion becomes about 57 billion. Upload rate stays flat. Derived: storage, Tbps, backlog. All assumed." (12/30/26)

### 2.2
Question: How soon is a video watchable, for which videos, and what about long ones?
Default: 99% of videos up to 10 minutes have a low quality within 1 minute, and the standard set within 30.
Asked: 12/30/26
Answer: "I change my mind on 30 minutes: the arithmetic breaks it." (12/30/26)

> - The standard set needs 667,000 cores at peak and we have 500,000. If load swings like a sine wave over the day, demand exceeds the fleet for 8 hours and the backlog reaches about 870,000 core-hours, 1.75 hours of the whole fleet.
> - New promise: 99% have the standard set within 3 hours.
> - For the low quality: 99% within 1 minute or a tenth of the video's length, whichever is longer. A 12-hour video gets 72 minutes.
> - Both count from the last byte to the owner being able to watch. The checker's time is its own; a video is public within 1 minute of being both allowed and made public.

### 2.3
Question: How fast does a play start, when the edge has the video and when it doesn't?
Default: 99% within 2 seconds, and within 4.
Asked: 12/30/26
Answer: "A current device on a steady 10 Mbps line, as in netflix. Yes, the 4 seconds is ours: our store, our network. Seeks get the same times." (12/30/26)

### 2.4
Question: The viral case: what must hold when a million people open a video that nobody has watched in a year?
Default: it plays at 2.3's speed, and the store behind the edge sees thousands of fetches.
Asked: 12/30/26
Answer: "The fetch count is a mechanism. The requirement is an edge case: they all play within the 4 seconds, and nobody watching anything else notices." (12/30/26)

### 2.5
Question: What does "the server confirmed it" survive, and what does losing a zone cost?
Default: a zone; uploads and encoding go on within 1 minute.
Asked: 12/30/26
Answer: "The upload pauses, the app retries by itself, and no confirmed byte is sent again. Running plays go on, and new plays work again within 1 minute. Losing a zone leaves about 333,000 cores, just the standard set's daily average. So first versions keep their time, and the standard set may miss 3 hours until the zone is back, as an exception." (12/30/26)

### 2.6
Question: How soon does a withdrawal take hold, for new plays and running ones?
Default: 1 minute and 5 minutes.
Asked: 12/30/26
Answer: "Yes, everywhere, including a cut-off site: permission to fetch runs out by itself, so no message has to arrive. The clock starts when the owner or checker is told it is done. Video already in the player's buffer doesn't count." (12/30/26)

### 2.7
Question: One channel against the others: what is promised?
Default: nobody else's first version is late because of it.
Asked: 12/30/26
Answer: "Agree, for the standard set too. Edge case: "One channel uploads 50,000 videos at once: only its own wait, and past 20 TB a day it is refused before sending, as an exception to FR1 and NFR2."" (12/30/26)

### 2.8
Question: What share of bytes must come from the edge?
Default: 90% at peak.
Asked: 12/30/26
Answer: "Yes, a requirement, because it sizes the layer behind. It needs a given to be fair: 3,000 sites with 500 TB each (guess). That is about 2.8 million videos in all standard versions, while a site sees about 4 million plays a day (12 billion / 3,000). So a site can hold very roughly a day of what it plays, and 90% means at most one byte in ten is for something not played there lately." (12/30/26)

### 2.9
Question: A viewer never gets a version with a missing piece or pieces from two attempts: how would someone test it?
Asked: 12/30/26
Answer: "I was loose before. Pieces from different attempts may sit side by side. What is forbidden is one piece built from two attempts, or a version changing after it is shown as ready. Test: upload a video with a number drawn on every frame, and have each attempt add its own mark. Kill workers, and freeze some and wake them after their replacement has finished. Play every ready version: the numbers run from first to last with no gap or repeat, each piece carries one mark, sound stays in step, and a second play is identical." (12/30/26)

### 2.10
Question: What may be lost for good, and what may be out of date for a moment?
Asked: 12/30/26
Answer: "Lost for good: unconfirmed bytes and the rough view counts. Never lost: a finished upload's original, the owner's settings, the checker's decisions. Encoded versions can be remade, so losing one is a delay. Stale: version states by up to 1 minute, popularity by minutes." (12/30/26)

### 2.11
Question: The fleet falls behind.
Options: (a) first versions keep their time and the rest wait, however long; (b) uploads are slowed or refused past a backlog.
Asked: 12/30/26
Answer: "(a). First versions alone fit until uploads reach 6 times peak (500,000 / 83,000). The cost is that the standard set can run past 3 hours, and the owner sees "waiting"." (12/30/26)

### 2.12
Question: The service that decides who may play is down.
Options: (a) no new plays; (b) public videos go on from the last known answer for a while.
Asked: 12/30/26
Answer: "(b), for up to 1 hour, and only for videos last known to be public and allowed; anything else is refused. The cost is that a video withdrawn around the outage may play for up to that hour, as an exception to 2.6. A dark site for everyone is worse." (12/30/26)

> **Least sure:** 8 core-hours per hour of video for the standard set. At 4, the fleet covers peak and the first deep dive shrinks to retries and stitching. Above about 10.4 ((500,000 - 67,000) / 41,700 hours arriving each hour), the backlog never clears. Then we couldn't encode the full set for everyone, and unwatched videos would get only the low quality until someone plays them. The design should state that break-even. The 90% is second.

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: A cut-off edge site and a decider that is down look the same from the site: NFR5 stops plays within minutes, EC4 goes on for an hour. Which?
Asked: 12/30/26
Answer: "Nobody at the site can tell, so the site never tries: when a permission runs out, it stops serving. EC4's hour is granted only by the control side, from last known answers, and reaches a site through the viewer's player. A cut-off site therefore still serves viewers who can reach us. The cost: viewers who can reach only that site stop within 5 minutes. EC4 must also cover running plays, or they die at 5 minutes." (12/30/26)

### 3.2
Question: The million of EC1 all miss the edge at first: does NFR3's 90% still hold, and does "nobody else notices" need room kept free?
Asked: 12/30/26
Answer: "90% holds: with fetches merged, the million cost about 24 Gbps behind the edge, against 21 Tbps allowed. Room matters at the sites. Spread over all 3,000, it is about 330 extra streams on 28,000. Squeezed into 100 sites it is 10,000 extra, or 36%. I promise only the spread case. The cost: a craze in one city may lower quality there." (12/30/26)

### 3.3
Question: After a lost zone 333,000 cores just carry the average: does the backlog ever clear before the zone is back, and is that said?
Asked: 12/30/26
Answer: "Not quite, and your reading needs a correction. With 333,000 cores against that average, the backlog swells by day to about 2.5 million core-hours (nearly 8 hours' work) and shrinks back by night, never gaining ground. "Until the zone is back" is also wrong: the backlog then has to drain. Say "until a day after", with efficient-codec work paused." (12/30/26)

### 3.4
Question: Deleted bytes are gone within 30 days, also at a site that is cut off or a disk that is out for repair?
Asked: 12/30/26
Answer: "Promise the result, not the disk: after 30 days no copy can be recovered. Destroying a per-video key would meet that at a cut-off site or on a shelved disk. The cost is managing those keys." (12/30/26)

### 3.5
Question: The checker reverses itself, or the owner makes a video public again: does NFR2's 1 minute hold, and NFR5's order of decisions?
Asked: 12/30/26
Answer: "They are two separate facts, the owner's setting and the checker's decision. For each, the last one the server accepted wins. Strangers need both to say yes, so an unblock never makes a private video public. One minute holds, from the latest change. Delete is final." (12/30/26)

### 3.6
Question: An upload is under way when its channel passes 20 TB, or its owner deletes it.
Asked: 12/30/26
Answer: "The limit counts declared sizes when an upload starts, so one already accepted finishes. After a delete, the next send is refused and nothing brings the video back." (12/30/26)

### 3.7
Question: Which five edge cases earn a row?
Asked: 12/30/26
Answer: "Yes, the unreadable or crashing file. It replaces EC5, which mostly follows from FR3. The cost is losing "is told why", so I put that in FR3. The late worker stays in NFR4." (12/30/26)

### 3.8
Question: Every row: keep, reword or cut.
Asked: 12/30/26
Answer: "NFR1, EC3 and LLD3: keep." (12/30/26)

> | Row | Wording |
> | --- | --- |
> | FR1 | A creator can upload a file in any common format, up to 100 GB and 12 hours, and after a break of up to 7 days the app goes on from what the server had confirmed, making one video (assumed). |
> | FR2 | An uploaded video becomes watchable in a low quality first and in the standard set, up to 1080p, later, never above its source, and its owner sees each version as waiting, ready or failed, with the reason. |
> | FR3 | A video's owner can watch it once a version is ready, and anyone else only while the owner has it public and the checker allows it; the owner sees which is missing. |
> | FR4 | Anyone allowed can play a video, seek to any point, and get the best ready version their connection holds. |
> | FR5 | A video stops playing for everyone else when its owner makes it private, and for everyone when its owner deletes it or the checker blocks it, as an exception to FR3; only a delete is final, and after 30 days no copy can be recovered (assumed). |
> | NFR2 | Keep, but "99% of readable videos". |
> | NFR3 | Keep. |
> | NFR4 | Losing any machine or zone loses no confirmed upload byte, setting or decision, leaves running plays alone, and has uploads, encoding and new plays working within 1 minute, though the standard set may miss NFR2 until a day after a lost zone returns; a version shown as ready is whole and never changes. |
> | NFR5 | Within 1 minute of a withdrawal being confirmed no new play starts, and within 5 running ones stop, also at an edge site that is cut off (assumed). |
> | EC1 | A million people, spread over the sites like other viewers, open a video within 5 minutes that nobody has watched in a year: 99% start within NFR3's 4 seconds, and nobody watching anything else notices (assumed). |
> | EC2 | One channel uploads 50,000 videos at once: only its own wait, and an upload that would take it past 20 TB a day is refused before sending, as an exception to FR1 and NFR2 (assumed). |
> | EC4 | The service that decides who may play is down: videos last known to be public and allowed go on starting and playing for up to 1 hour, as an exception to NFR5, and other plays are refused (assumed). |
> | EC5 | A file can't be read, or crashes the workers that try it: after 3 tries it shows as failed, and no other video misses NFR2 because of it. |
> | LLD1 | Split the 3,000 sites of 500 TB into their own sentence. |
> | LLD2 | The encoding fleet is fixed at 500,000 cores over three zones of one region; an hour of video takes 8 core-hours for the standard set, 1 of them for the low quality (assumed). |
> | LLD4 (new) | The original is kept until the video is deleted. |

### 3.9
Question: The deciding trade-offs, stated back, with the core-hours at which the design would change.
Asked: 12/30/26
Answer: "" (12/30/26)

> - First versions always go first; the standard set pays, up to 3 hours.
> - Spend follows views: extra encoding and edge space go to what is watched.
> - Unchecked means unseen; a checker outage stops publishing.
> - Permission expires by itself; an outage of the decider may stretch that to 1 hour.
> - At about 5 core-hours the fleet nearly covers peak ((500,000 - 67,000) / 83,000) and priority stops mattering. Above 10.4 the backlog never clears, and unwatched videos can't all get the standard set.

### 3.10
Question: Is there anything else, that nobody asked?
Asked: 12/30/26
Answer: "Keeping originals was my decision and was in no row; LLD4 fixes that. It costs about 13 EB per copy at 57 billion videos (225 MB each), more than the 10 EB of standard versions. The core-hours were missing too, and without them the design can't be checked." (12/30/26)

> I confirm the doc with these changes. I'll sign after reading the corrected text.

## Conflict sweep

### C6 to C10
Question: Five points a fresh reader found, each with a recommendation, and six wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All five agreed, EC3 bounded at twice the peak; signed with these nine rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C6.** Agree. Under a daily swing the longest wait is about 2.1 hours, not my 1.75: first versions go ahead, so the standard set's backlog drains on 417,000 cores, not 500,000. Three hours still holds. EC3 then needs a bound, because no fleet keeps first versions on time at any load. I pick twice NFR1's peak.
>
> **C7.** Agree, in EC4.
>
> **C8.** Agree, and FR5 too: a video withdrawn during the outage may play on.
>
> **C9.** Agree. The cost is paying twice for the same file.
>
> **C10.** Agree.
>
> **Wordings**
> - Withdrawal: confirmed, now in NFR5.
> - Seek: confirmed. Reconnect: corrected. A player that reconnects while its permission is still valid continues the same play. Reopening the video is a new one. NFR5's limits hold either way.
> - EC4's hour: confirmed. It runs from the start of the outage, and running plays stop at its end.
> - NFR4's first minute: confirmed, now in the row.
> - 30 days: confirmed, an erasing deadline and no undo.
> - Starts private: confirmed, now in FR3.
>
> | ID | Requirement |
> | --- | --- |
> | FR1 | A creator can upload a file in any common format, up to 100 GB and 12 hours, and after a break of up to 7 days the app goes on from what the server had confirmed; each upload a creator starts makes one video, even if the same file was uploaded before (assumed). |
> | FR3 | A video starts private: its owner can watch it once a version is ready, and anyone else only while the owner has it public and the checker allows it; the owner sees which is missing. |
> | FR5 | A video stops playing for everyone else when its owner makes it private, and for everyone when its owner deletes it or the checker blocks it, as an exception to FR3; only a delete can't be undone, and within 30 days of it every copy is beyond recovery (assumed). |
> | NFR1 | **Scale.** All rows hold while uploads, 3 minutes long on average, rise to 460 a second, twice the daily average, and fall again within each day, with 280,000 plays started a second, 83 million streams at 2.5 Mbps, and a catalog that grows from 20 to 57 billion videos in five years (assumed). |
> | NFR4 | **Surviving a failure.** Losing any machine or zone loses no confirmed upload byte, setting or decision, leaves running plays alone, and has uploads, encoding and new plays working within 1 minute, which NFR2 and NFR3 don't count, though the standard set may miss NFR2 until a day after a lost zone returns; a version shown as ready is whole and never changes. |
> | NFR5 | **Withdrawal.** Within 1 minute of a video being confirmed as private, deleted or blocked, no new play starts for those who lost it, and within 5 minutes their running ones stop, also at an edge site that is cut off (assumed). |
> | EC3 | Uploads run above NFR1's daily pattern, up to twice its peak: low-quality versions keep their time, and the standard set waits past its 3 hours, as an exception to NFR2 (assumed). |
> | EC4 | The service that decides who may play is down: for up to 1 hour from the start, videos last known to be public and allowed go on starting and playing, on permission that only the control side gives and never an edge site by itself, and other plays are refused, as an exception to FR3, FR4, FR5, NFR2 and NFR5 (assumed). |
> | EC5 | A file can't be read, or crashes the workers that try it: after 3 tries that failed because of the file, not because a machine or zone was lost, it shows as failed, and no other video misses NFR2 because of it. |
>
> I read the whole doc again. With these rows pasted unchanged, I sign it: **signed, 12/30/26**, by the staff engineer persona on the user's delegation. The user has not read it.
>
> What I still doubt: the 8 core-hours, and the 90% from the edge. Both are guesses, and the design should say what breaks if they are wrong.

### C11 to C14
Question: Four clashes the first final check found, each with a recommendation or options, and four wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All four decided, C13 with a smooth wave, C14 pending until the decider is back; NFR4 keeps ready versions; signed with these seven rows unchanged." (12/30/26, summed up by the lead; in full below)

> **C11.** Agree, NFR4 wins. EC4 is for outages that losing one machine or zone doesn't explain.
>
> **C12.** Agree. I name FR3 as well, since an owner at that site loses their own private video.
>
> **C13.** Your point holds: a flat 12-hour peak gives about 2 million core-hours, or 4.8 hours. I choose the smooth wave, because it fixes the whole shape and two people compute the same 2.1 hours. The cost: a flatter peak with the same average belongs to EC3, where the standard set may be late.
>
> **C14.** The owner is never told "done" while it isn't. The change shows as pending, and is confirmed once the decider is back, which starts NFR5's clock. EC4 still needs its exception to NFR5 for a withdrawal confirmed just before the outage.
>
> **Wordings**
> - EC5: confirmed. A file damaged in the middle still fails completely, because making the low quality reads all of it.
> - EC2: confirmed, low quality included.
> - NFR4: corrected. Dropping a standard version would be noticed, because the next viewer gets worse quality. So the low quality and the standard set stay until the video is deleted. A lost copy may be remade from the original if no viewer can tell. Extra versions beyond the standard set may come and go. The cost is storing about 10 EB per copy by year five, mostly unwatched.
> - FR4: confirmed, no sign-in for public videos.
>
> | ID | Requirement |
> | --- | --- |
> | FR4 | Anyone allowed, without signing in if the video is public, can play a video, seek to any point, and get the best ready version their connection holds. |
> | NFR1 | **Scale.** All rows hold while uploads, 3 minutes long on average, follow a smooth daily wave (a sine) that peaks at 460 a second, twice its average, with 280,000 plays started a second, 83 million streams at 2.5 Mbps, and a catalog that grows from 20 to 57 billion videos in five years (assumed). |
> | NFR4 | **Surviving a failure.** Losing any machine or zone loses no confirmed upload byte, setting or decision, leaves running plays alone, and has uploads, encoding and new plays working within 1 minute, which NFR2 and NFR3 don't count, though the standard set may miss NFR2 until a day after a lost zone returns; a version shown as ready is whole and never changes, and the low quality and the standard set, once ready, stay until the video is deleted. |
> | NFR5 | **Withdrawal.** Within 1 minute of a video being confirmed as private, deleted or blocked, no new play starts for those who lost it, and within 5 minutes their running ones stop, also at an edge site that is cut off, which stops every play whose permission it can't see renewed, as an exception to FR3 and FR4 (assumed). |
> | EC2 | One channel uploads 50,000 videos at once: only its own versions wait, low quality included, and an upload that would take it past 20 TB a day is refused before sending, as an exception to FR1 and NFR2 (assumed). |
> | EC4 | The service that decides who may play is down, and not because one machine or zone was lost, which NFR4 covers: for up to 1 hour from the start, videos last known to be public and allowed go on starting and playing, on permission that only the control side gives and never an edge site by itself, other plays are refused, and a withdrawal made meanwhile shows as pending until the service is back, as an exception to FR3, FR4, FR5, NFR2 and NFR5 (assumed). |
> | EC5 | A file can't be read, or crashes the workers that try it: after 3 tries that failed because of the file, not because a machine or zone was lost, the versions that can't be made show as failed, any ready one still plays, and no other video misses NFR2 because of it. |
>
> With these pasted unchanged, I sign: **signed, 12/30/26**, by the staff engineer persona on the user's delegation. The user has not read it.

### C15 to C19
Question: Five gaps the second final check found, each with a recommendation or options, and three wordings (the Conflicts table in the scoping record).
Asked: 12/30/26
Answer: "All five decided, C15 a day after a surge of at most 3 hours, C19 as LLD5; signed with these seven rows and LLD5 unchanged." (12/30/26, summed up by the lead; in full below)

> **C15.** A day after, with the surge capped at 3 hours in any 2 days. At twice the peak, wherever those hours fall in the wave, I get the backlog gone about 21 hours after the surge at worst, with extra-codec work paused. A longer surge isn't promised.
>
> **C16.** Agree, both named.
>
> **C17.** Agree. The cost is refusing a few files whose better versions might have worked.
>
> **C18.** Agree: 225 MB, which is 3 minutes at 10 Mbps.
>
> **C19.** A share of all videos wouldn't settle it; what counts is how often a site replays what it recently played. An average site plays 375 TB a day (a billion hours at 2.5 Mbps, over 3,000 sites). If 7% of that is new to the site, ten days of new bytes take about 260 TB of its 500. So I give 93% as LLD5. It is a guess and it largely grants the 90%, so the design must say what happens below it.
>
> **Wordings**
> - EC4: confirmed, now in the row.
> - NFR2: confirmed. "Ready" there means the low quality.
> - NFR4: confirmed, now in the row.
>
> | ID | Requirement |
> | --- | --- |
> | NFR1 | **Scale.** All rows hold while uploads, 3 minutes and 225 MB on average, follow a smooth daily wave (a sine) that peaks at 460 a second, twice its average, with 280,000 plays started a second, 83 million streams at 2.5 Mbps, and a catalog that grows from 20 to 57 billion videos in five years (assumed). |
> | NFR2 | **Ready soon.** From the last byte, 99% of readable videos are watchable by their owner in a low quality within 1 minute or a tenth of their length, whichever is longer, and in the standard set within 3 hours; a video is open to everyone within 1 minute of its low quality being ready, the checker allowing it and its owner making it public, whichever comes last, and the checker's own time counts toward no limit (assumed). |
> | NFR4 | **Surviving a failure.** Losing any machine or zone loses no confirmed upload byte, setting or decision, leaves running plays alone, and has uploads, encoding and new plays working within 1 minute, which NFR2 and NFR3 don't count, though the standard set may miss NFR2 until a day after a lost zone returns; a version shown as ready is whole and never changes, a better one being added beside it, and the low quality and the standard set, once ready, stay until the video is deleted. |
> | NFR5 | **Withdrawal.** Within 1 minute of a video being confirmed as private, deleted or blocked, no new play starts for those who lost it, and within 5 minutes their running ones stop, also at an edge site that is cut off, which stops every play whose permission it can't see renewed, as an exception to FR3, FR4, NFR2 and NFR4 (assumed). |
> | EC3 | Uploads run above NFR1's daily wave, up to twice its peak for up to 3 hours in any 2 days: low-quality versions keep their time, and the standard set may miss its 3 hours until a day after the surge ends, as an exception to NFR2 (assumed). |
> | EC4 | The service that decides who may play is down, and not because one machine or zone was lost, which NFR4 covers: for up to 1 hour from the start, videos last known to be public and allowed go on starting and playing, on permission that only the control side gives and never an edge site by itself, other plays are refused, after the hour every play is refused or stopped until the service is back, and a withdrawal made meanwhile shows as pending until then, as an exception to FR3, FR4, FR5, NFR2 and NFR5 (assumed). |
> | EC5 | A file can't be read, or crashes the workers that try it: after 3 tries that failed because of the file, not because a machine or zone was lost, the versions that can't be made show as failed, the whole video fails if the low quality is one of them, any ready version otherwise still plays, and no other video misses NFR2 because of it. |
> | LLD5 (new) | At an average site, 93% of the bytes played are of pieces, in the same version, that the site also played in the ten days before (assumed). |
>
> I checked these against every other row. With them pasted unchanged, I sign: **signed, 12/30/26**, by the staff engineer persona on the user's delegation. The user has not read it.
