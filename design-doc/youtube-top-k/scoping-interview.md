# Scoping interview: YouTube Top K

Scoping record: design-doc/youtube-top-k/scoping.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/31/26. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. Numbers in brackets are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/31/26
Answer: "Build the service that answers "which K videos have the most views in the last hour, the last 24 hours, the last 30 days, or ever", K up to 1,000, worldwide, with each video's count." (12/31/26)

> - The windows slide: a new list every minute for the hour and the day, every hour for the 30 days.
> - The lists are exact over the views received so far, not estimates.
> - This isn't a trending page. Ranking by speed, freshness or taste is a scoring problem on top of this one. YouTube itself retired its Trending page in July 2025 in favor of category charts [1].
> - It isn't "any window the caller names" either. That is an analytics database.
>
> Basis: my choice. Fixed windows keep this one stream problem that can be presented in 45 to 60 minutes. Confidence: high on the shape, medium on 1,000.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/31/26
Answer: "It is for viewers opening a charts page and for the internal teams that place those lists. Also affected:" (12/31/26)

> - Creators, whose rank is public and worth money, so they will dispute a wrong one.
> - The team that judges fake views, whose late rulings must change our lists.
> - Operators.
> - Owners who make a video private: it must leave the list.
>
> Basis: reasoning, plus withdrawal in the youtube design (its FR5 and NFR5). Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/31/26
Answer: "Done means these checks pass:" (12/31/26)

> - Record a day of views, recount them offline, and compare. Every published list matches the recount of the views received by its cutoff, in IDs, order and counts, with ties broken by video ID.
> - A list is out within 1 minute of the minute it covers, 99% of the time.
> - Kill a counting machine, then a zone, at peak. No view is lost or counted twice, reads go on, and fresh lists return within 5 minutes.
> - Stall one slice of the counters. No list goes out with its videos missing. The last complete list stays up and shows its age.
> - Retract 50 million fake views of one video. It drops in every window that held them.
> - Send 30% of all views to one video. Freshness holds.
> - Make a listed video private. It is gone within 1 minute and the next one moves up.
>
> Basis: the thresholds are guesses. Confidence: high on the checks, medium on 1 and 5 minutes.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/31/26
Answer: "Given:" (12/31/26)

> - Views come from the youtube design: 280,000 plays start a second at peak. Each accepted view arrives with a unique ID, a video ID and the server's start time.
> - An existing judge accepts views and may retract one up to 30 days later (guess).
> - Another service says which videos are public.
> - One region with three zones. Losing the region is out.
>
> Must not:
> - Approximate counts may not reach a published list. A sketch may help inside.
> - "Use a stream processor" isn't an answer. The design must say how state and input position survive a crash together.
>
> No vendor, language or deadline is imposed.
>
> Basis: design-doc/youtube/requirement.md, where public view counts are out of scope, so nothing there counts views yet. Confidence: high.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/31/26
Answer: "Read these first:" (12/31/26)

> - design-doc/youtube/requirement.md and its scoping-interview.md, for the load.
> - Apache DataSketches on frequent items [2], for what a sketch promises.
> - Flink on event time [3] and Kafka's design page [4], for late events and for saving offsets with output.
>
> Two books fit, both from memory: the stream processing chapter of *Designing Data-Intensive Applications*, and the ad click aggregation chapter of *System Design Interview*, vol. 2. concepts/ has no note on stream processing or sketches, so the RFC must explain both briefly.
>
> Before the sources, know that the reflex answer, count-min plus a heap, is what I want challenged. The arithmetic below says exact is affordable.
>
> Basis: read this session, except the books. Confidence: high.

The dump that came with it, in the persona's words:

> **Load**
> - 12 billion views a day (youtube's log: 5 minutes a view, a guess) ÷ 86,400 = 139,000/s average. Peak is 280,000/s.
> - At 100 bytes a view (guess): 28 MB/s at peak, 1.2 TB a day, 36 TB for 30 days before copies. The bytes are small. The number of keys and the correctness are hard.
>
> **State, if exact**
> - All time: 20 billion videos × 16 bytes = 320 GB, and 912 GB at 57 billion. Over 64 slices that is 5 to 14 GB each.
> - Hour: 12 billion ÷ 24 = 500 million views, perhaps 150 million distinct videos (guess), × 16 bytes = 2.4 GB.
> - Day, in minute buckets: at most 12 billion (video, minute) pairs × 16 bytes = 192 GB.
> - 30 days, in hour buckets: 150 million × 720 = 108 billion pairs × 12 bytes = 1.3 TB. That is flash, not memory.
> - A few dozen machines before copies (guess).
>
> **Why not a sketch**
> - Assume views follow Zipf with exponent 1. In the hour, rank 1,000 has 500 million ÷ (19.4 × 1,000) = about 25,800 views, and rank 1,001 has about 26 fewer.
> - DataSketches states a worst-case error of 3.5/M of the stream [2]. An error under 26 needs M = 3.5 × 500 million ÷ 26 = 67 million entries. At 18 bytes that is 1.2 GB, against 2.4 GB exact.
> - So a sketch saves half of something small, and it handles expiry and retractions badly. Typical error is much lower than worst case, so sketches win when "roughly the top" is enough. The RFC should give that as the rival.
>
> **Why the obvious version fails**
> - One counter row per video and `ORDER BY views LIMIT 1000`: a hot row takes tens of thousands of writes a second, the sort covers billions of rows, and it only answers all time.
> - A heap of the top K breaks once windows slide. When an old minute expires, a listed video falls, and its replacement is one the heap threw away. This is the heart of the problem.
> - Tumbling windows dodge that: "the last day" becomes "since midnight". Rejected, because the list is empty at 00:01.
>
> **Fatal**
> - A crash between saving counts and saving the input position. Either order loses or repeats views, for good in the all-time count.
> - Publishing while one slice is behind. The list looks normal and lacks 1/64 of all videos. Nobody notices, so the design must make it impossible.
> - Expiry that doesn't subtract exactly what was added. The error never heals.
>
> **Only annoying**
> - A list a few minutes old, if it says so.
> - Reads. There are four lists of 1,000, tens of KB each, changing once a minute. Cache them. Don't spend a deep dive here.
>
> **Where depth belongs**
> 1. Sliding windows and exact top K: slice by video ID so each video lives in one slice, take each slice's top K, and merge. That merge is exact, with no approximation argument needed. Then expiry, late views and retractions as dated +1 and −1.
> 2. Counting once through failures: duplicates, saved state plus replay, and the rule for when a minute is complete.
>
> **Hot video**
> - 30% of peak is 84,000/s on one slice. Add up views per video and minute before they reach the slice, and the hot key becomes a few rows a second. That must not break duplicate removal, so the order of the two steps matters.
>
> **Duplicates**
> - Senders retry, so IDs repeat. A day of IDs is 12 billion × 16 bytes = 192 GB. An hour is about 16 GB at peak. My lean is a stated limit, not forever.
>
> **Late views**
> - A view belongs to the minute its play started, by the server's clock. If it arrives after that list is out, it joins the next list whose window still covers it. Published lists aren't rewritten. A late view and a retraction are the same operation: a change dated in the past.
>
> **What counts as a view**
> - YouTube reportedly began counting from the start of playback in August 2026 [5]. That suits us: a play start is a view, and the judge removes fakes later. We don't design the judge.
>
> **Edge cases I smell**
> - The judge retracts millions at once.
> - One video gets a third of the traffic.
> - Total traffic triples for ten minutes.
> - A listed video goes private, then public again: its counts were kept. Hold more than K candidates so removals don't leave holes. A mass removal could still exhaust them.
> - One zone's log is delayed 20 minutes. Do we wait or publish? I'd wait, with the old list and its age.
> - After an hour's outage, catch-up needs spare capacity. At twice the input rate, an hour's backlog takes an hour.
> - Ties at rank 1,000.
> - A new video has no all-time row.
>
> **Starting up**
> - All-time counts need a first value. Assume existing totals as of a cutoff are given, and count from there.
>
> **Left out, and why**
> - Countries, categories and languages: more keys, not a new mechanism. A country list means each view adds to two counters, at most doubling window state.
> - Trending scores and personalization: a different problem.
> - Arbitrary windows and past charts: analytics.
> - The counter on the watch page: we hold the number, but serving 280,000 lookups a second is another design.
> - Unique viewers and watch time.
> - Fraud detection.
> - Losing the region.
>
> **Least sure**
> - Distinct videos per hour. At 400 million instead of 150 million, the 30-day state goes from 1.3 to 3.5 TB: more flash, same design.
> - How late retractions come. If never, old buckets become read-only and half of the first deep dive goes away.

## Round 1 of 3: Problem and core behavior

> Your restatement is right, with one addition: "exact over the views **and rulings** received by the list's cutoff". The collapsed themes are fine.

### 1.1
Question: Boundary. What is out besides your frame's list?
Default: your list (countries and categories, trending scores, personal lists, arbitrary windows, past charts, the counter on the watch page, unique viewers, watch time, judging fakes, losing the region), plus channels' and playlists' charts, live viewers now, and showing how a rank changed.
Asked: 12/31/26
Answer: "Agreed. Also out: titles and thumbnails (the page service adds them), and how the judge decides. Nothing to bring back." (12/31/26)

### 1.2
Question: Reading a list: what does a caller ask for and get?
Default: a window and a K up to 1,000; the video IDs in order with their counts, and the time the list is complete up to. Whole lists only, or pages?
Asked: 12/31/26
Answer: "Whole lists, no pages. A thousand IDs and counts is tens of KB, and pages could straddle two lists. The answer also carries the window's start and end, so a late list shows its age." (12/31/26)

### 1.3
Question: The four windows exactly.
Default: hour: the last 60 full minutes; day: the last 1,440 full minutes; 30 days: the last 720 full hours; ever: everything up to the last full minute.
Asked: 12/31/26
Answer: "Take it. A view or ruling reaches the 30-day list only at its next hourly list, so a fake hit can stay there up to an hour longer than in the others. I accept that." (12/31/26)

### 1.4
Question: What is one view, and when is a repeat the same view?
Default: an accepted view with its own ID, counted once however often it is sent; the same person playing again is a new view.
Asked: 12/31/26
Answer: "Take it. Replays are new views, and the judge handles loops. A stored view holds its ID, video and start time, and nothing about the viewer." (12/31/26)

### 1.5
Question: Which minute does a view belong to, and what of one that comes after its list is out?
Default: the minute its play started by the server's clock; a late one joins every later list whose window still covers that minute; published lists aren't rewritten. How late may it still come?
Asked: 12/31/26
Answer: "Take the default, with a limit: a view may arrive up to 24 hours after its start (guess). Later ones are dropped, and the number dropped is reported. The limit makes "once" provable: we remember IDs for the same 24 hours, 192 GB, and anything older is refused, so no late repeat slips in. Cost: a sender cut off for over a day loses those views." (12/31/26)

### 1.6
Question: Views taken back: what does the judge send?
Default: a view ID each, or a video, a minute and a number? For how long after the view, and do they drop out of all four lists?
Asked: 12/31/26
Answer: "I'm changing my mind. The frame had the judge retracting single views; now it sends a **ruling**: its own ID, one video, and how many views to take back from each minute." (12/31/26)

> - Why: checking single IDs means keeping 30 days of them, 12 billion × 16 bytes × 30 = 5.8 TB. A ruling on 50 million fakes has at most 43,200 minute entries.
> - It comes up to 30 days after the view (guess), applies whole or not at all, and counts once however often it's sent.
> - It leaves every list whose window covers those minutes, and "ever" always.
> - A ruling that would take any count below zero is refused and reported.
> - Cost: we trust the judge not to take the same view back in two rulings. We can't detect that unless the count goes negative.
> - Rulings are final. Reinstating views is out.

### 1.7
Question: Videos that disappear.
Default: a private or deleted video leaves every list and the next one moves up; its views go on counting while it's private, so it comes back at its true place. Is a deleted one's count forgotten?
Asked: 12/31/26
Answer: "Take it, blocked videos included. A video made public again returns at the rank its count gives it. A deleted one never returns: its counts are erased within 30 days (guess, matching the youtube design's FR5), and later views of it are ignored." (12/31/26)

### 1.8
Question: Ties.
Default: the lower video ID first, always the same.
Asked: 12/31/26
Answer: "Take it. It's arbitrary but repeatable, which the recount needs." (12/31/26)

### 1.9
Question: Dispute: a creator says a rank is wrong. What can an operator do?
Default: recount one video in one window from the stored views and compare. Is that a function of this system, and how long are views kept for it?
Asked: 12/31/26
Answer: "Yes, it's a function of this system, because an exact list nobody can check is only a claim. An operator picks a video and a published list up to 5 days old and gets the count recomputed from stored views and rulings, beside the published one." (12/31/26)

> - Keep views and rulings 35 days: 30 for the window plus 5 to dispute. That's 42 TB at 1.2 TB a day, before copies. Keep published lists 5 days.
> - "Ever" can't be recounted from birth, only from the given totals or a saved total onward, and the answer must say so.
> - The recount reports a difference. It never changes a count by itself.

### 1.10
Question: Start-up: where does the first count of "ever" come from, and what do the windows show in their first hours?
Default: given totals as of a cutoff; a window that isn't full yet says since when it counts.
Asked: 12/31/26
Answer: "Take it. Views that started before the cutoff are already in the given totals, so they're refused. A ruling on such views changes "ever" only." (12/31/26)

### 1.11
Question: For each function you'd keep (at most five), name the check that proves it. No loads, latencies or outages here, those are round 2.
Asked: 12/31/26
Answer: "Five functions:" (12/31/26)

> 1. **Read a list.** Ask for each window with K = 10 and K = 1,000. The first is the head of the second when both name the same end time, and order and ties are right.
> 2. **Count each view once.** Send a recorded day twice, shuffled, some of it hours late. Every list equals an offline recount as of its cutoff, and a view 25 hours late is dropped and reported.
> 3. **Take views back.** Send one ruling twice, covering minutes inside and outside the last hour. Each window falls by exactly its own share, once.
> 4. **Hide withdrawn videos.** Make rank 3 private: rank 4 moves up and the list still has 1,000. Make it public: it returns with the views it gained meanwhile. Delete it: it never returns.
> 5. **Recount.** Corrupt one stored count on purpose. The recount shows the difference.

### 1.12
Question: Exact or approximate?
Options: exact over the views received by the list's cutoff, costs state for every video seen in the window; approximate with a stated error, a fraction of the memory for a loose list, but near ties at the bottom are in the wrong order and creators dispute them; exact later, a quick approximate list corrected by a recount, two systems to run.
Asked: 12/31/26
Answer: "(a). Cost: roughly twice the sketch's memory for the hour (2.4 GB against 1.2), and 1.3 TB of flash for the 30 days. (b) gets ranks near 1,000 wrong, where creators will argue. (c) means two pipelines and two answers to explain." (12/31/26)

### 1.13
Question: What does a list promise when views are still on their way?
Options: publish on time and let late ones join later lists; wait until everything has arrived, one slow machine holds up every list; publish on time and correct the published list, so a rank seen may change.
Asked: 12/31/26
Answer: "(a), with a condition: "on time" covers views that hadn't reached us, never a slice of counters that is behind. If a slice hasn't processed everything received by the cutoff, that list waits and the last complete one stays up. Cost: a published list can be slightly low, permanently, and one stuck slice does hold up the lists. I prefer late to wrong. (c) would change a rank after someone screenshotted it." (12/31/26)

### 1.14
Question: Sliding or fixed windows?
Options: sliding by the minute, and by the hour for 30 days: costs buckets for the whole window and taking old ones off; since midnight or the first of the month: simple counters, but empty at 00:01.
Asked: 12/31/26
Answer: "(a). Cost: every bucket is kept until it expires, and subtracted exactly. (b) needs one running count per window but is empty just after midnight." (12/31/26)

> **Least sure:** 1.6. If the real judge can only send view IDs, we need those 5.8 TB or someone in between to total them up.
