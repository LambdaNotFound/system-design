# Scoping interview: YouTube

Scoping record: design-doc/youtube/scoping.md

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
> Basis: netflix/requirement.md LLD1 and LLD3; sources 1 to 4. Confidence: high.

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
Answer: "Read source 4 (the tus protocol) for resumable upload, source 7 for how YouTube outgrew one MySQL server, and netflix/requirement.md so we don't redo it. The VCU paper (source 6) is the best primary source on YouTube's transcoding, but I couldn't open it: only search excerpts, so nobody should cite its details from me. blog.youtube, developers.google.com and the PDF host I tried are blocked here. Alex Xu's volume 1 has a YouTube chapter (from memory, not read this session). It covers upload and transcoding, so our value is in priorities, the long tail and failure." (12/30/26)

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
