# Scoping interview: YouTube Top K

Scoping record: design_docs/youtube-top-k/scoping-record.md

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
> Basis: design_docs/youtube/requirements.md, where public view counts are out of scope, so nothing there counts views yet. Confidence: high.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/31/26
Answer: "Read these first:" (12/31/26)

> - design_docs/youtube/requirements.md and its scoping-interview.md, for the load.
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

## Round 2 of 3: Scale, failure and correctness

> **Objections to the draft**
> - **FR2:** "published after it arrived" should be "whose cutoff came after it arrived". Judge the 24-hour limit when we accept the view, not when we count it, or an outage of ours drops views.
> - **FR3:** the 30 days run from the view's start, not "after they were counted".
> - **FR4:** hiding changes a published list, so add "as an exception to FR2".
> - **Lost from 1.10, for an LLD row:** "ever" starts from given totals at a start moment, older views are refused, and a window not yet full says since when it counts.

### 2.1
Question: Scale, one row: which numbers are requirements?
Default: 280,000 views a second at peak, 12 billion a day, 20 billion videos, 150 million of them viewed in an hour, up to 30% of all views on one video. What growth must hold, and how many reads?
Asked: 12/31/26
Answer: "Requirements: 280,000 views/s at peak, 12 billion a day, 150 million different videos an hour, 30% of views on one video, a catalog growing from 20 to 57 billion videos, and twice the views by adding machines without stopping (guess). Reads: 100,000/s (guess). If all 83 million streaming viewers opened a chart every 15 minutes, that would be 92,000." (12/31/26)

### 2.2
Question: Freshness: from what to what, for which lists?
Default: 99% of the hour's, day's and "ever" lists are out within 1 minute of the minute they end with, and the 30 days' within 5 minutes of its hour. Until when does a view have to arrive to be in the list of its own minute?
Asked: 12/31/26
Answer: "Take it. The cutoff is 10 seconds after the minute ends (guess): anything accepted by then is in. Each stored view and ruling shows which side of the cutoff it fell on, or FR5 can't reproduce a list." (12/31/26)

### 2.3
Question: Reading.
Default: 99% of reads within 100 ms, 99.99% answered, also when no new list can be made: the last complete one, with its age.
Asked: 12/31/26
Answer: "Take it, 99.99% a month, measured at our servers. With no new list, the last complete one is served, with its age, for as long as it takes." (12/31/26)

### 2.4
Question: Losing a machine or a zone.
Default: no accepted view, ruling or total is lost or counted twice; new lists are out again within 5 minutes; reads go on. What must have happened before a view counts as accepted by us, and who sends again what we didn't answer?
Asked: 12/31/26
Answer: "Take it, but split the 5 minutes: new lists within 5, on time within 15." (12/31/26)

> - **Accepted** means saved so that losing any machine or zone can't lose it, and only then do we answer. Until then the sender keeps the view and sends it again. Views lost inside a dead sender aren't our promise.
> - Minutes missed are skipped: the next list is for the newest minute we can complete.

### 2.5
Question: A slice of the counters is behind.
Default: no list is published without it; the last complete one stays up and shows its age. After how long is that an alert, and is there a point where a list without the slice is better than none?
Asked: 12/31/26
Answer: "No, never. A list without 1/64 of videos looks normal and gets quoted. A stuck slice pages someone. Cost: one bad slice freezes all four lists until it's fixed." (12/31/26)

### 2.6
Question: Catching up after an outage.
Default: after an hour without counting, lists are on time again within an hour, and no view is lost meanwhile.
Asked: 12/31/26
Answer: "Take it." (12/31/26)

### 2.7
Question: A burst: the whole load at three times the peak for 10 minutes.
Default: nothing is lost, lists may be late, and are on time again within 30 minutes.
Asked: 12/31/26
Answer: "Take it. In multiples of the peak, with C the counting capacity:" (12/31/26)

> - 2.6: an hour's backlog cleared in an hour needs C − 1 ≥ 1, so **C = 2**.
> - 2.7: (3 − C) × 10 min ≤ (C − 1) × 30 min gives C = 1.5.
> - 2.4: C = 2 leaves 1.33 without a zone. A 2-minute stall clears in 2 ÷ 0.33 = 6 minutes, so about 8 in all, inside 15.
>
> So 2.6 sets counting at twice the peak. The burst sets **intake**, which must save 840,000 views/s, or 84 MB/s. We don't promise two of these at once.

### 2.8
Question: Rulings: how many, how big, and how soon do they show?
Default: 1,000 a minute, up to 43,200 minutes each; in the next list made after they arrive.
Asked: 12/31/26
Answer: "Your default multiplies out to 1,000 × 43,200 = 43 million changes a minute, or 720,000/s, more than the views. Instead: 1,000 rulings and 1 million minute entries in all per minute (guess). Beyond that we refuse, and the judge sends again. A ruling accepted before a list's cutoff is in that list." (12/31/26)

### 2.9
Question: Hiding a video: how soon?
Default: gone within 1 minute of the public-or-not service saying so, also when no new list can be made. How many may leave at once before a list may have fewer than 1,000?
Asked: 12/31/26
Answer: "Take it. Up to 1,000 videos may leave a list before the next one is made. Past that it may be shorter than K and says so. That means keeping 2,000. Videos made public again return with the next list, not within the minute. If the service that says what is public is down, we go on with its last word, since the player refuses hidden videos anyway." (12/31/26)

### 2.10
Question: How would someone prove "exact" in operation, not only in a test?
Default: a daily recount of the published lists' top videos from the stored views, with an alert on any difference. A requirement, or the design's?
Asked: 12/31/26
Answer: "A requirement, since an exactness failure is otherwise invisible. But recounting only the *listed* videos misses the worst error: a video that should be listed and isn't. So once a day, one published list per window is worked out again over **all** videos, and any difference raises an alarm. "Ever" runs from a saved total. How is the design's choice." (12/31/26)

### 2.11
Question: The store or log that views wait in is down.
Options: refuse views and let the senders keep them for up to 24 hours, asks them for room; take them unsaved, and lose them in a crash; a second place to write, two systems to reconcile.
Asked: 12/31/26
Answer: "(a). Cost: senders need disk, about 100 GB between them for an hour at peak, and a sender that dies takes its unsent views along." (12/31/26)

> It also exposes a hole in my 1.13. While intake is down, lists would go out on time and nearly empty for those minutes, with nothing showing it. So each sender also says "you have everything of mine up to this time". If senders carrying more than 1% of views are behind at the cutoff, the list waits. A sender silent for 2 minutes while intake works is treated as gone (both guesses). This amends 1.13: a few slow senders still never hold up a list.

### 2.12
Question: Views by the server's clock: a server whose clock is an hour ahead sends views from the future.
Options: refuse what is more than a minute ahead, loses its views until the clock is fixed; count them in the minute they arrived, against FR2's rule; hold them until their minute comes.
Asked: 12/31/26
Answer: "(a), refused for good and counted as dropped, with an alarm. Cost: that server's views are lost until its clock is fixed. (b) would make a view's minute depend on delivery. A clock that runs *behind* isn't caught: its views land in the wrong minute, unless they look over 24 hours old. I accept that, taking as given that clocks agree within 100 ms." (12/31/26)

> **Least sure:** the senders' "up to this time" in 2.11, which I just invented as a duty on someone else's service. If they can't do it, we could only compare each minute's volume with a usual one. That is a guess: it would hold back real quiet minutes and pass moderate losses. "Never silently incomplete" would then cover our own counters, not what feeds them, and the doc would have to say so.

## Round 3 of 3: Trade-offs and walk-back

### 3.1
Question: A ruling can reach us before the views it takes back: they may wait up to 24 hours at a sender (EC2), and FR3 then refuses it because the count would fall below zero. What happens?
Options: refused, and the judge sends it again until it fits, so fakes may show for hours; kept and applied as the views come, costs a list of open debts for each video and minute; the judge only rules on views it knows we accepted, a duty on the judge.
Asked: 12/31/26
Answer: "None of the three. A ruling applies at once and whole, and a minute's count may stay **below zero** until its views arrive. Adding and subtracting work in any order, so nobody has to send anything again. This replaces the refusal I chose in 1.6: one straggling sender could have blocked a ruling on 50 million fakes. A count still below zero 24 hours after the ruling is reported, since no view can still come. Cost: a mistaken ruling stays applied, where a refusal would have kept some out." (12/31/26)

### 3.2
Question: NFR3 makes a list wait for senders of more than 1% of views. In EC2 all senders are behind, so no list goes out, and afterwards a day-old backlog arrives: do lists wait until all of it is in?
Default: while intake is down, and until senders of 99% of views have sent everything up to the list's end; the minutes in between are skipped (2.4).
Asked: 12/31/26
Answer: "Take it, and yes. "Everything up to its end" includes every earlier minute, so a hole in an old one holds the list too. Cost: after an hour's outage, up to another hour without a new list. The doc also lost my rule on silent senders. Without it, losing a zone silences a third of them and NFR3 blocks every list, breaking NFR4." (12/31/26)

### 3.3
Question: A deleted video's counts are erased within 30 days (FR4), but its views are stored for 35 days and the published lists for 5 (FR5). Is a stored view of a deleted video a count? And may a recount show a list with a video that is now hidden?
Default: stored views hold no text and go after 35 days, named as FR4's exception; an operator sees hidden ones.
Asked: 12/31/26
Answer: "No exception, one number instead: everything we hold about a deleted video is erased within 40 days (guess), which covers the 35 with slack for purging. Until then an operator's recount shows it, and hidden ones too. Cost: 10 days longer than the video itself." (12/31/26)

### 3.4
Question: FR1's exact counts against the 1% of views whose senders are behind (NFR3), and against dropped views (FR2, EC3). What does exact mean on the page?
Default: exact over what was accepted by the cutoff, said in FR1.
Asked: 12/31/26
Answer: "Take it, in FR1. Cost: the count can be slightly low, and we say so." (12/31/26)

### 3.5
Question: Freshness: is on time measured from the end of the window, and is a skipped minute a miss in NFR2's 99%?
Default: yes to both; a zone loss or a burst then breaks NFR2 unless named: NFR4 and EC1 name it.
Asked: 12/31/26
Answer: "Take it, measured over a month." (12/31/26)

### 3.6
Question: Growth: twice the views by adding machines without stopping. Do lists stay exact and on time while the counters are divided anew?
Default: exact always, late for up to 15 minutes as in NFR4.
Asked: 12/31/26
Answer: "Take it." (12/31/26)

### 3.7
Question: Edge cases. In now: the burst, intake down, a clock ahead, a mass hiding, too many rulings. Left out: one video with 30% of views (NFR1 has it), a ruling sent twice (FR3), a ruling before its views (3.1), a video that comes back (FR4), an empty window at the start (LLD4). Does one deserve a row more than one that's in?
Default: a ruling before its views replaces too many rulings.
Asked: 12/31/26
Answer: "Take it. The limit on rulings moves to NFR1; refusing beyond it is the design's." (12/31/26)

### 3.8
Question: Every row: keep, reword or cut, with a shorter wording for anything longer than a breath.
Asked: 12/31/26
Answer: "Keep FR2, EC3, EC4, LLD1 and LLD3. The daily recount moves from NFR3 to FR5." (12/31/26)

> | Row | Wording |
> | --- | --- |
> | FR1 | After "exact counts", add "of the views and rulings accepted here by the list's cutoff". |
> | FR3 | The judge can take back a number of views of one video in each of some minutes, up to 30 days after they started, in one ruling that applies whole, and once however often it is sent, to every list with a later cutoff that covers those minutes (assumed). |
> | FR4 | End with "made public again, it returns with the next list at the rank of its count, which went on growing, while a deleted one never returns and everything held about it is erased within 40 days (assumed)." |
> | FR5 | An operator can have one video's count in a list of the last 5 days worked out again from stored views and rulings, and once a day one list per window is worked out again over all videos, with an alarm on any difference; "ever" starts from the given or a saved total, and a recount changes nothing (assumed). |
> | NFR1 | Add "1,000 rulings a minute with 1 million minutes in all". End with "and twice the views by adding machines without stopping, while lists stay exact but may be 15 minutes late, as an exception to NFR2 (assumed)." |
> | NFR2 | **Freshness.** In a month, 99% of the hour's, day's and "ever" lists are out within 1 minute of their window's end and of the 30 days' within 5, a skipped list counting as a miss, each with everything accepted up to 10 seconds after that end (assumed). |
> | NFR3 | **Never silently incomplete.** A list is skipped, not published, while any part of the counting has not handled everything accepted before its cutoff, or while senders of more than 1% of views, leaving out those silent for 2 minutes while views could be saved, have not said that they sent everything up to its end (assumed). |
> | NFR4 | After "without counting", add "or saving views". End with "as an exception to NFR2 (assumed)." |
> | NFR5 | End with "and that service's last word holds while it is down (assumed)." |
> | EC1 | Add "as an exception to NFR2". |
> | EC2 | Add "and lists are skipped until NFR3 allows one, as an exception to NFR2". |
> | EC5 | A ruling comes before the views it takes back: it applies at once, a count may be below zero until they come, and one still below zero 24 hours later is reported and left as it is (assumed). |
> | LLD2 | Add "each sender keeps a view until we answer, for up to 24 hours, and says up to what time it has sent everything". |
> | LLD4 | Add "and a ruling on them changes only 'ever'". |

### 3.9
Question: The deciding trade-offs, stated back, at most five lines.
Asked: 12/31/26
Answer: "" (12/31/26)

> - Exact over a sketch: about twice the memory for the hour, for ranks nobody can dispute.
> - Late over wrong: one stuck slice stops all lists.
> - Sliding over calendar windows: every bucket is kept and subtracted exactly.
> - Late views join later lists: published counts can be slightly low for good.
> - Rulings as numbers, not view IDs: 5.8 TB saved, and we trust the judge.

### 3.10
Question: Is there anything else, that nobody asked?
Asked: 12/31/26
Answer: "Two things." (12/31/26)

> - **Repair.** The recount finds an error but nothing fixes it. The windows heal as they slide; "ever" never does. No new row, but the RFC's failure section must say how counts are rebuilt from stored views and a saved total.
> - **The senders' duty in LLD2** is an assumption about someone else's service. It belongs in the RFC's open questions, with what breaks without it.
>
> With these edits I confirm the doc. I'll sign once I've read the final text.

## Sweep

### C8 to C13
Question: Six clashes and gaps from the reader test, each with options or a recommendation: silent senders against NFR3's title (C8), FR2 against EC3 and LLD4 (C9), who repairs a wrong count (C10), what the cutoff is and whether a list may come out late (C11), which misses count (C12), which list FR1 gives and how often (C13); then eight wordings, and the full wording of every changed row.
Asked: 12/31/26
Answer: in the staff engineer's words, below. (12/31/26)

> **C8** (a), for late and silent senders alike: one number on every list. I also found a worse hole. If the network between senders and us breaks, all of them look silent, and after 2 minutes we'd publish nearly empty lists. So silent senders may carry at most 40% (guess): losing a zone is a third and passes. Cost: a larger loss stops the lists.
>
> **C9** Yes, both.
>
> **C10** (a), reversing "a recount changes nothing". The correction shows from the next list on. Until then readers see the wrong count, unmarked, for a day or more.
>
> **C11** The cutoff is fixed, and the senders are checked **at** the cutoff. If they fail, that list is skipped for good. If only our counting is behind, the list comes out late, but never after a newer one. The 30 days' list can't work that way, since one bad minute would cost it an hour: it takes the first minute's cutoff after its hour that passes.
>
> **C12** Misses under a row that names itself an exception don't use up the 1%. Cost: the 99% describes ordinary days only.
>
> **C13** Yes.
>
> **Wordings.** All eight confirmed, with one correction: under EC5 it may also be an hour's count, since a day-old view is only kept by the hour. NFR1 already says its reading ("while"), so it stays.
>
> | ID | Requirement |
> | --- | --- |
> | FR1 | A caller can ask for the K most viewed public videos, K up to 1,000, in the latest list of the last 60 full minutes, the last 1,440 full minutes or ever, each made every minute, or of the last 720 full hours, made every hour, and gets their IDs in order with exact counts of the views and rulings accepted here by the list's cutoff, ties by lower video ID, and the window's start and end. |
> | FR2 | Every view that the judge accepted, except those EC3 and LLD4 refuse, counts once however often it is sent, in the minute its play started: it is in every list whose window covers that minute and whose cutoff came after it was accepted here, published lists are not rewritten, and a view or repeat that reaches us more than 24 hours after its start is dropped and its number reported (assumed). |
> | FR3 | The judge can take back a number of views of one video in each of some minutes, in one ruling that applies whole, and once however often it is sent, to every list with a later cutoff that covers those minutes, and is refused whole if any of them is more than 30 days old (assumed). |
> | FR5 | An operator can have one video's count in a list of the last 5 days worked out again from stored views and rulings up to that list's cutoff, "ever" starting from the given or a saved total, and can correct a wrong count from the next list on, and once a day one list per window is worked out again over all videos, with an alarm on any difference (assumed). |
> | NFR2 | **Freshness.** In a month, 99% of the hour's, day's and "ever" lists are out within 1 minute of their window's end, with a cutoff 10 seconds after it, and of the 30 days' within 5, with the first minute's cutoff after it that passes NFR3, where a skipped list is a miss, but misses under a row that is an exception to this one don't count (assumed). |
> | NFR3 | **Never silently incomplete.** A list is skipped for good if, at its cutoff, senders of more than 1% of recent views had not said that they sent everything up to the minute that had just ended, leaving out those silent for 2 minutes while views could be saved, or if those left out carry more than 40%, and otherwise comes out once everything accepted before its cutoff is counted, unless a newer one is out, and says what share the late and silent senders carry (assumed). |
> | NFR4 | **Surviving a failure.** Losing a machine or a zone loses no accepted view, ruling or total and counts none twice, new lists are out within 5 minutes and on time within 15, and after up to an hour without counting or saving views they are on time within another hour, as an exception to NFR2 (assumed). |
> | EC1 | Views come at three times the peak for 10 minutes: all are accepted, lists may be late, and are on time again within 30 minutes of its end, as an exception to NFR2 (assumed). |
> | EC5 | A ruling comes before the views it takes back: it applies at once, one video's count in a minute or hour may be below zero until they come, a video whose count in a window is zero or less isn't listed there, and a count still below zero 24 hours later is reported and left as it is (assumed). |
>
> **Sign-off.** I read the doc again. With these rows pasted unchanged, I sign it, as the staff engineer deciding on the user's delegation; the user has not read it.
>
> What I'd still doubt: that the senders can say "everything up to this time" (LLD2, NFR3), 150 million different videos an hour, and the 40%.

### Final check, C14 to C19
Question: Six points from the first final check, each with a recommendation: the 30 days' list against "skipped for good" (C14), NFR3's five conditions (C15), "complete" lists (C16), a zone's senders over 40% (C17), what makes a list short (C18), what a correction changes (C19); then eight wordings, and the full wording of every changed row.
Asked: 12/31/26
Answer: in the staff engineer's words, below. (12/31/26)

> **C14** Yes. The 30 days' list is lost only if every minute's cutoff before the next hour fails.
>
> **C15** Yes, split. Both shares are of **all** recent views. A sender with no plays still speaks, so "silent" means broken.
>
> **C16** Yes.
>
> **C17** NFR3 wins, and LLD2 now assumes no zone's senders carry over 40%, so the two meet only if that assumption fails.
>
> **C18** (a), but with the reasons named. "For whatever reason" would excuse a builder's bug.
>
> **C19** Yes. Cost: the operator must know which minutes were wrong, so the recount has to show them.
>
> **Wordings.** All eight confirmed. Not worth a row: NFR1's million, and FR3's repeat, which "once however often it is sent" covers. What you leave to the design is fine.
>
> **Four replacements in rows not listed below, exactly these:**
> - FR1: "accepted here" becomes "saved here".
> - FR2: "the judge accepted" becomes "the judge approved", and "was accepted here" becomes "was saved here".
> - EC1: "all are accepted" becomes "all are saved".
> - EC2: "they are not accepted" becomes "they are not saved".
>
> | ID | Requirement |
> | --- | --- |
> | FR4 | A video that becomes private, blocked or deleted leaves every list, published ones included, as an exception to FR2, and the next one moves up; made public again, it returns with the next list at the rank of its count, which went on growing, while a deleted one never returns and everything held about it but its ID is erased within 40 days (assumed). |
> | FR5 | An operator can have one video's count in a list published in the last 5 days worked out again from stored views and rulings up to that list's cutoff, "ever" starting from the given or a saved total, and can correct the minutes or hours that were wrong, and "ever" with them, or "ever" alone, from the next list on, and once a day one list per window is worked out again over all videos, with an alarm on any difference (assumed). |
> | NFR3 | **Never silently incomplete.** As an exception to FR1, a list is skipped if, at its cutoff, silent senders, who said nothing for 2 minutes while views could be saved, carry more than 40% of all recent views, or late ones, who are not silent but had not said that they sent everything up to the last full minute, more than 1%, though the 30 days' list tries again at each minute's cutoff until the next hour. Any other list comes out once everything saved before its cutoff is counted, unless a newer one is out, and says what share the late and the silent carry (assumed). |
> | NFR4 | **Surviving a failure.** Losing a machine or a zone loses no saved view, ruling or total and counts none twice, new lists are out within 5 minutes and on time within 15, unless NFR3 skips them, and after up to an hour without counting or saving views they are on time within another hour, as an exception to NFR2 (assumed). |
> | NFR5 | **Reading.** 99.99% of reads in a month are answered, 99% within 100 ms at our servers, from the last published list, with its age, and a hidden video is gone from all lists within 1 minute of the other service saying so, and that service's last word holds while it is down (assumed). |
> | EC4 | A list has fewer than K videos to show, because its window began a short while ago, because too few have a count above zero, or because more than 1,000 of its videos and their replacements were hidden since it was made: it is shorter and says so, as an exception to FR1 (assumed). |
> | EC5 | A ruling comes before the views it takes back: it applies at once, one video's count in a minute or hour may be below zero until they come, a video whose count in a window is zero or less isn't listed there, and a minute's or hour's count still below zero 24 hours after the ruling is reported and left as it is (assumed). |
> | LLD2 | Views come from the YouTube design's play starts, each with its own ID, a video ID and the server's start time, and only once an existing judge has approved them; the senders are the servers that pass them on, each keeps a view until we answer, for up to 24 hours, and says every few seconds, also when it has nothing to send, up to what time it has sent everything, and no zone's senders carry more than 40% of views; the judge may later take views back by video and minute, and another service says which videos are public (assumed). |
> | LLD4 | "Ever" starts from given totals as of a start moment, which its lists give as their window's start, views that started before it are refused and a ruling on them changes only "ever", and a window that isn't full yet says since when it counts. |
>
> **Sign-off.** With these rows and the four replacements made unchanged, I sign, as the staff engineer deciding on the user's delegation; the user has not read it. If the last reader finds a clash that lets a wrong list out, bring it back. Wording alone shouldn't hold it.
>
> My doubts are the same: the senders' duty in LLD2, 150 million videos an hour, and the 40%.

### Last points and sign-off, C20 to C23
Question: Four points from the second and last final check, each with a recommendation: what "sent everything" means and how fast the judge is (C20), a silent sender's share that fades (C21), refused and dropped views on no list's figure (C22), 30 days against 720 full hours (C23); five known limits; then the sign-off, and the three assumptions that matter most if wrong.
Asked: 12/31/26
Answer: in the staff engineer's words, below. (12/31/26)

> **C20** Yes. The judge decides within 5 seconds of the start. An undecided view passes as approved, since a ruling can take it back. Otherwise one slow verdict per sender makes every sender late.
>
> **C21** Yes, but not the 24 hours: a sender cut off yet still running holds fresh views after that. It stays silent until caught up or retired by an operator. Cost: someone must retire dead servers.
>
> **C22** (a), more simply: a sender with a fast clock counts as silent, since its "up to" is worthless too. An alarm alone would let a list lacking a zone say 0%.
>
> **C23** Yes, 31 days. The oldest disputable list reaches 35 days and about an hour back, so stored views, and rulings by the minutes they cover, are kept **36** days (43 TB). FR4's 40 still fits.
>
> **Known limits:** agreed, but a wrong list stays up until the next one after the *correction*, not the alarm. What you leave to the design is fine.
>
> | ID | Requirement |
> | --- | --- |
> | FR3 | The judge can take back a number of views of one video in each of some minutes, in one ruling that applies whole, and once however often it is sent, to every list with a later cutoff that covers those minutes, and is refused whole if any of them is more than 31 days old (assumed). |
> | NFR3 | **Never silently incomplete.** As an exception to FR1, a list is skipped if, at its cutoff, silent senders carry more than 40% of all recent views, or late ones, who are not silent but had not said that all their views started up to the last full minute were saved here, more than 1%, though the 30 days' list tries again at each minute's cutoff until the next hour. A sender is silent once it has said nothing for 2 minutes while views could be saved, and stays so, at the share it had when last heard, until it has caught up or an operator has retired it. Any other list comes out once everything saved before its cutoff is counted, unless a newer one is out, and says what share the late and the silent carry (assumed). |
> | EC3 | A view comes from a server whose clock is more than a minute ahead: it is refused for good and counted as dropped, with an alarm, and its sender counts as silent under NFR3 until the clock is right (assumed). |
> | LLD2 | Views come from the YouTube design's play starts, each with its own ID, a video ID and the server's start time, and only once an existing judge has approved them, which it does within 5 seconds of the start or lets them pass; the senders are the servers that pass them on, each keeps a view until we answer, for up to 24 hours, and says every few seconds, also when it has nothing to send, up to what start time every view it will ever pass on has been saved here, and no zone's senders carry more than 40% of views; the judge may later take views back by video and minute, and another service says which videos are public (assumed). |
>
> **What matters most if wrong**
> 1. **The senders' "all saved up to here" (LLD2).** Without it, a list missing views looks complete, and NFR3 covers only our own counting.
> 2. **The judge's 5 seconds, or letting views pass.** If it's slower, senders are late at every cutoff and no list comes out until the cutoff moves, and NFR2 with it.
> 3. **150 million videos an hour.** At 400 million, the 30 days' counts grow from 1.3 to 3.5 TB: more machines, same design.
>
> **Signed**, with these four rows pasted unchanged, as the staff engineer on the user's delegation; the user has not read it.
