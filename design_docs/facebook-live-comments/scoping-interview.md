# Scoping interview: Facebook Live Comments

Scoping record: design_docs/facebook-live-comments/scoping-record.md

The answers here come from a persona, a FAANG staff software engineer run as a subagent at the user's request on 12/31/26. The user asked that it make the design decisions. `(guess)` marks an answer it gave from judgment, with no source behind it. Numbers in brackets are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/31/26
Answer: "Comments streaming beside a live video. Viewers type while they watch, and everyone watching sees a moving list of comments within a couple of seconds. The hard part is that on a big broadcast almost nothing written can be shown: at 10,000 comments a second and about 3 readable, each viewer sees 0.03% of them. So we are building the thing that decides which few comments each viewer gets, sends them, and can take one back." (12/31/26)

> This leaves out comments appearing under any ordinary post. There the hard problem is tracking who is looking at which of billions of quiet posts, which is a routing problem close to WhatsApp's.
>
> Whatnot pushes one identical, skippable value to everyone. WhatsApp delivers every message to a few people. Neither has to choose, and neither has to un-show.
>
> Basis: two repo requirement docs, my decision; load arithmetic in the dump. Confidence: high on the choice, medium on the numbers.

### F2
Question: Who is it for, and who else is affected?
Asked: 12/31/26
Answer: "For viewers, on two very different kinds of broadcast:" (12/31/26)

> - **Quiet:** twelve relatives watching a birthday. Every comment must reach everyone.
> - **Huge:** a match with 8 million watching. A selection is the only sane product.
>
> Also affected:
> - commenters, who must see their own comment stick
> - the broadcaster, who reads comments and removes abuse
> - platform moderators, who remove through the same path
> - people who have blocked each other
> - every other broadcast sharing machines with the huge one
>
> Basis: product reasoning. Confidence: high.

### F3
Question: What does done look like: what would you check?
Asked: 12/31/26
Answer: "I would check these (targets are guesses unless noted):" (12/31/26)

> 1. With 20 million viewers on 200,000 broadcasts, 8 million on one, and 10,000 comments a second there, 99% of chosen comments are on connected screens within 2 seconds of being accepted, and other broadcasts are no slower.
> 2. On a broadcast at or under 3 comments a second, every connected viewer gets every comment, unless a block hides it.
> 3. On the huge one, a viewer sees a friend's comment although the shared selection skipped it.
> 4. A removed comment leaves 99% of connected screens within 2 seconds and all of them within 10, and never comes back, not on reconnect, on history, or if the removal overtakes the comment.
> 5. Kill a machine, then a zone: no confirmed comment is lost, and viewers are back within 5 and 30 seconds.
> 6. Someone joining sees recent comments within 1 second, during the join rush too.
>
> Basis: 2 seconds is my judgement of when a reaction to a goal goes stale; 5 and 30 match Whatnot's NFR5. Confidence: medium.

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/31/26
Answer: "No deadline, and no vendor or product imposed. My constraints:" (12/31/26)

> - One region, several zones. Far viewers pay perhaps 150 ms (guess), small against 2 seconds. It costs us surviving a region loss.
> - Existing services: video delivery, sign-in, the friend and block graph, and the abuse classifier. The classifier calls our removal; we don't design it.
> - Text only.
> - Ranking is a simple given score. I design where selection runs, not the model.
>
> Don't re-derive Whatnot's gateway fan-out or its reconnect drill. Cite it and spend the words elsewhere.
>
> Basis: repo precedent, my decision. Confidence: high.

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources?
Asked: 12/31/26
Answer: "Read `design_docs/whatnot/rfc.md` (Fan-out) first, then the Bladerunner paper (SOSP 2021), Facebook's own system for pushing live updates, with live video comments as an example. **I could not open it.** Every external page I tried except one GitHub note was blocked, so outside facts here are search excerpts. If you can get the paper, check how it picks comments per viewer: I decided that part without it." (12/31/26)

> Facebook's 2011 "Live Commenting" post is about the *other* system, comments under posts. Many interview write-ups cite it for this one. Don't import its numbers.
>
> Basis: excerpts only. Confidence: medium.

The dump that came with it, in the persona's words:

> **Size of the biggest broadcast.** An excerpt puts the 2020 Champions League final at 7.2 million concurrent on Facebook; a second search didn't confirm it. I round to 8 million (assumed). In total, 20 million viewers on 200,000 broadcasts (guess), so 100 on average and most far smaller.
>
> **Comment rate, from two anchors that disagree.**
> - One 2016 broadcast: over 800,000 concurrent and over 300,000 comments (excerpt). Over roughly 45 minutes (my memory): 300,000 / 2,700 s = 111 a second, or 1 per 7,200 viewers a second. At 8 million that is about 1,100 a second. It may include comments made after the broadcast.
> - Bladerunner: over a million a second at peak for 100 million viewers (excerpt), 1 per 100. At 8 million: 80,000 a second.
>
> So 10,000 a second sustained and 80,000 for a 30-second goal burst (guess). All other broadcasts together: 30,000 a second (guess).
>
> **Why the obvious version fails.** Send everyone everything: 10,000 × 8 million = 80 billion deliveries a second, and nobody could read it. Polling every 2 seconds: 20 million / 2 = 10 million reads a second, mostly empty on quiet broadcasts. One database partition for the hot video: 10,000 to 80,000 inserts a second on one key.
>
> **After choosing, fan-out is easy.** 3 × 8 million = 24 million comments a second. Packed into one frame a second per viewer, that is 8 million frames × 7.9 µs (Whatnot's measured cost) = 63 cores. At 300 bytes a comment (guess), 7.2 GB/s, about 58 Gbit/s. At 50,000 connections a gateway: 160 gateways for this broadcast, 400 in all.
>
> **Where the real cost hides: personal choice.**
> - From the viewer's side: a gateway testing 10,000 comments against 50,000 viewers' friend lists does 500 million checks a second. Times 160 gateways, 80 billion. Dead.
> - From the author's side: 10,000 comments × 300 friends (guess) = 3 million "is this friend watching?" checks a second. Fine.
> - Friends watching: 8 million of 3 billion people is 0.27%, × 300 = 0.8, × 10 because friends watch the same things (guess) = 8. That is 80,000 friend deliveries a second, one per viewer every 100 seconds. Rare, cheap, and the comment people care about most.
>
> So: one shared selection for everyone, plus a thin personal lane for friends. That is my leading deep dive. The lane may drop under pressure; the shared selection may not stop.
>
> **Second deep dive: taking a comment back.** Comments can be lost; removals can't. Best-effort push is fine for one and wrong for the other. A removal must reach every screen that might show the comment, including phones that were disconnected, and must beat a comment still in flight.
>
> **Broadcasting everything to every gateway** worked for Whatnot's 5,000 shows. Here 30,000 comments a second × 400 gateways = 12 million a second, mostly to gateways with no viewer of that video. It needs subscriptions or placement by video. Let the design choose.
>
> **Fatal:**
> - a removed comment staying up or coming back
> - a confirmed comment lost
> - a blocked person's comment shown
> - the big broadcast slowing the small ones
> - a quiet broadcast silently dropping grandma's comment
>
> **Only annoying:**
> - two viewers seeing different selections
> - slightly different order on a busy broadcast
> - a skipped comment on a huge one
> - the comment count being seconds late
> - a comment spoiling a goal for someone whose video lags
>
> **What I'd keep as features:**
> 1. Post a comment; you see your own at once.
> 2. Watch the stream: everything when quiet, a selection when busy, with friends and the broadcaster favoured and blocked people never shown.
> 3. Join late and see recent comments at once.
> 4. Page back through every comment not removed, during and after.
> 5. Remove: by its author, the broadcaster or moderation. The broadcaster can also bar someone from commenting on this broadcast.
>
> **What I'd leave out, and why:**
> - Reactions and viewer counts: sums, a different and easier problem.
> - Replies, threads, mentions, pinning, editing: other products.
> - Choosing by language: a real need, but the same mechanism with a language added to the key.
> - Lining comments up with each viewer's video delay, or with the replay: needs the player.
> - Notifications, translation, paid comments, co-hosts.
> - The ranking model and abuse classifier.
> - Rate-limiter internals: that design exists. We only state a per-person limit, say 1 comment every 2 seconds (guess).
> - Private audiences: the video service already decides who may watch.
> - Region loss.
>
> **Edge cases I smell:**
> - A removal overtakes its comment, or arrives while a phone is offline.
> - The app resends after a timeout: one comment, not two.
> - A burst of 80,000 a second: confirmation may slow to 2 seconds, nothing confirmed is lost, and the selection on screens stays on time. Past that, refuse openly.
> - A broadcast crosses 3 a second again and again: it mustn't flicker between "everything" and "a selection".
> - A viewer drops for 20 seconds: on a quiet broadcast fill the gap; on a busy one jump to now.
> - The friend and block graph is down: the friend lane stops. People already watching keep the block list they loaded. New arrivals see no comments until theirs loads. I choose hiding over showing a blocked person; the cost is a silent list for newcomers.
> - The broadcast ends with comments in flight: accept those already received, then close.
>
> **Join rush.** A notification at kickoff brings 8 million in 5 minutes: 27,000 joins a second on average, maybe 100,000 at worst (guess). First screens must come from memory, not the store.
>
> **Storage is dull.** 40,000 a second × 300 bytes = 12 MB/s at peak. The hot key is the issue, not the volume.
>
> **What I doubt most:** the 10,000 rate, the 3 readable a second, and the friend clustering factor of 10. If clustering is 100, the lane carries 800,000 a second: still fine. If the comment rate is really 1,000, most of this survives, but the hot-key work is overbuilt.

## Round 1 of 3: Problem and core behavior

> Restatement: right, with one addition. "For good" includes phones that were offline when the comment was removed.

### 1.1
Question: What is out besides your frame's list (reactions and counts, replies, mentions, pinning, editing, language, video delay and replay, notifications, translation, paid comments, co-hosts, the ranking model, the classifier, rate-limiter internals, private audiences, the loss of the region)?
Default: that list, plus pictures and stickers, searching comments, exporting them, and showing who is watching.
Asked: 12/31/26
Answer: "Yes to your additions. Also out: new comments after the broadcast ends (that is the ordinary comment system, though paging back stays), turning comments off, and followers-only commenting." (12/31/26)

### 1.2
Question: Posting: who may, when, how long, and what does the commenter see and know?
Default: any signed-in viewer of a broadcast that is live, at most 500 characters and one every 2 seconds; their own comment shows at once and is marked failed if it's refused; a resend is one comment. On a busy broadcast, are they told that few others will see it?
Asked: 12/31/26
Answer: "Default. A resend is recognised by an ID from the app, so the same words typed twice are two comments. No message per comment that few will see it: that punishes the writer. Instead, whenever something is being left out, everyone sees a "showing some comments" label." (12/31/26)

### 1.3
Question: When is a broadcast quiet, and what is the promise then?
Default: at most 3 comments a second: every connected viewer gets every comment, in the same order. Measured over how long, and does a small burst (ten relatives at once) still show everything, a little late?
Asked: 12/31/26
Answer: "Measure it over 10 seconds. If no more than 30 comments arrive in any 10 seconds, every connected viewer gets all of them, in one order, except blocked ones. Ten relatives at once all show, and on time: delivery stays within 2 seconds, and the phone may pace the scrolling." (12/31/26)

### 1.4
Question: On a busy broadcast, which comments are favoured, and which are certain to arrive?
Default: the broadcaster's always; a friend's nearly always; the rest by the given score, about 3 a second in all. How many friends' comments may one viewer get when 50 of them watch together?
Asked: 12/31/26
Answer: "Correction: the friends' lane sits on top of the 3 a second, not inside it, or friends would hollow out a selection everyone shares." (12/31/26)

> - **Shared:** up to 30 per 10 seconds, the broadcaster's first, then by score.
> - **Friends:** up to 10 more per 10 seconds, by score. With 50 friends watching, the rest are found by paging back.
> - **"Nearly always":** 99% of friends' comments within that cap.
>
> The cost is up to 4 a second on screen, at the edge of readable (guess).

### 1.5
Question: Blocks: which way do they work, and from when?
Default: neither person sees the other's comments, live or on paging back; a block made while watching takes effect at once for new comments and at the next load for old ones. Does a block or an unfriending made elsewhere have to reach a viewer who is already watching?
Asked: 12/31/26
Answer: "Yes, it must reach them. I called showing a blocked person's comment fatal, so a block by either side, made anywhere, stops new comments within 10 seconds. Old ones go at the next load. The cost is following block changes for 20 million connected viewers." (12/31/26)

### 1.6
Question: Joining late and coming back after a gap.
Default: the last 50 comments the viewer could have been shown, then live; after a gap a quiet broadcast fills it and a busy one jumps to now.
Asked: 12/31/26
Answer: "Correction: 100, not 50, and one rule for joining and returning: the last 100 comments of the shared selection, then live. At the quiet limit of 3 a second that covers 33 seconds, enough for the 30 I allow for a zone loss; 50 would cover 17. After a longer gap, a "load earlier" marker leads to paging back, so nothing is silently missing. This replaces my "quiet fills, busy jumps". The cost is about 30 KB per join (100 × 300 bytes)." (12/31/26)

### 1.7
Question: Paging back.
Default: every comment that isn't removed or blocked, newest first, while live and for as long as the video is kept; the order never changes. On a match with 50 million comments, is a plain list by time enough?
Asked: 12/31/26
Answer: "Not enough. Keep the list by time, but let people jump to any moment of the broadcast: at 50 a page, 50 million comments is a million pages. No search, and no "top comments"." (12/31/26)

### 1.8
Question: Removing: who, what disappears, and can it be undone?
Default: its author, the broadcaster or moderation; it vanishes from screens without a trace, is kept for moderators, and isn't undone. Is a comment removed because of the person (a ban by the platform) one removal, or all their comments at once?
Asked: 12/31/26
Answer: "Default, and it vanishes for its author too, without a notice. A removal names either one comment or one person on this broadcast. Naming a person removes everything they wrote there and is one action, not thousands: at one every 2 seconds, three hours allows 5,400. A platform-wide ban is moderation sending that for each broadcast." (12/31/26)

### 1.9
Question: Barring someone from a broadcast.
Default: the broadcaster can bar a viewer from commenting on this broadcast; earlier comments stay unless removed; the barred person is told.
Asked: 12/31/26
Answer: "Default, with the option to remove all their earlier comments in the same step. A comment confirmed before the bar stays unless that is chosen. A bar lasts for this broadcast only." (12/31/26)

### 1.10
Question: What does the broadcaster see: the same as viewers, or their own selection to moderate from?
Default: the same as viewers.
Asked: 12/31/26
Answer: "Same view, with remove and bar on each comment. On a busy broadcast, what viewers see is what most needs removing. The cost is that a broadcaster can't watch the full flow live, only page through it." (12/31/26)

### 1.11
Question: For each function you'd keep (at most five), name the check that proves it. No loads, latencies or outages here, those are round 2.
Asked: 12/31/26
Answer: "" (12/31/26)

> 1. **Post:** send, lose the answer, resend. One comment exists, and its author saw it at once.
> 2. **Watch:** at 30 per 10 seconds, all test viewers hold identical lists. Well above it, each holds the shared selection plus their friends' within the cap, and never a blocked person's.
> 3. **Join or return:** the first screen equals the last 100 of the shared selection, with no repeat or hole where live begins.
> 4. **Page back:** walking every page while comments arrive gives each unremoved, unblocked comment exactly once. A jump lands at the right moment.
> 5. **Remove or bar:** deliver the removal before its comment, and to an offline phone. The comment shows nowhere afterwards, and the barred person's next comment is refused with the reason.

### 1.12
Question: How much of the choice on a busy broadcast is personal?
Options: one shared selection plus a friends' lane, cheap, two viewers mostly see the same; a selection for each viewer, better comments, but its cost grows with comments times viewers; one shared selection only, simplest, friends are missed.
Asked: 12/31/26
Answer: "(a). (b) costs 80 billion checks a second and buys little: beyond friends, strangers' comments are interchangeable. (c) loses the one comment a viewer cares about. The cost of (a) is two paths to run, and no taste beyond friendship." (12/31/26)

### 1.13
Question: Is a comment checked before others see it, or shown first and removed if bad?
Options: shown first, fast, but abuse is on screens for a while; checked first, costs the classifier's time inside the 2 seconds, and comments stop when it is down; checked first only on busy broadcasts, where one bad comment reaches millions.
Asked: 12/31/26
Answer: "My own, and a change from the frame, where the classifier only called removal. Post first, but on a busy broadcast a comment needs its score to enter the shared selection. With 10,000 to choose from, waiting for a score loses nothing. Quiet broadcasts and friends' comments show at once and are removed if bad." (12/31/26)

> If scores stop coming, the shared selection goes on with unscored comments. The cost is abuse reaching millions until a person removes it. I accept that over silence for 8 million, but it's the answer here I'm least sure of.

### 1.14
Question: A broadcast that crosses the quiet limit back and forth.
Options: switch late in both directions, some seconds of comments too fast to read; stay in selection once entered for the rest of the broadcast, simple, but a calm hour after one burst drops comments for no reason; no modes at all, one rule that shows everything until the budget is spent.
Asked: 12/31/26
Answer: "(c). 1.3's budget is the rule: show everything until 30 in 10 seconds is spent, then choose for what's left. With no modes there is nothing to flicker, so my flicker edge case goes. The cost is that near the limit viewers may miss one or two comments, which the label admits." (12/31/26)

## Round 2 of 3: Scale, failure and correctness

> I read the draft. Two objections:
> - **FR5** lost that a barred person is told so.
> - **FR2** needs 2.4's order: scored before unscored.

### 2.1
Question: Scale, one row: which numbers are requirements?
Default: 20 million viewers on 200,000 broadcasts, 8 million of them on one, 10,000 comments a second there and 30,000 on all the others together, and 80,000 a second there for 30 seconds.
Asked: 12/31/26
Answer: "Requirements: 20 million, 200,000, 8 million, 10,000 and 30,000. The burst goes to an edge case. All assumed." (12/31/26)

### 2.2
Question: Who else is never slowed, and by what?
Default: no broadcast slows another, whatever its load or its failure, except those on the same lost machine.
Asked: 12/31/26
Answer: "Default. A machine that is merely busy gets no exception, only a lost one." (12/31/26)

### 2.3
Question: Speed: from what to what, for which comments?
Default: 99% of posts are confirmed within 500 ms, and 99% of a quiet broadcast's comments, of the chosen ones and of friends' within the cap are on connected screens within 2 seconds of being confirmed; joining shows its first screen within 1 second, at 100,000 joins a second.
Asked: 12/31/26
Answer: "Default, for working connections; first screens and confirmations are measured at the server." (12/31/26)

### 2.4
Question: Selection has to wait a moment to compare. A budget spent by the first 30 to arrive picks by arrival, not by score: at 10,000 a second they are the first 3 ms of the window. What does by score mean?
Default: each second's best 3 of what arrived and was scored in the last few seconds, which on a quiet broadcast is everything. When may a comment be shown without a score, and what is busy, if there are no modes?
Asked: 12/31/26
Answer: "Your default, made exact. Once a second:" (12/31/26)

> 1. Take the comments confirmed in about the last second and not yet shown.
> 2. If they all fit in what is left of 30 for the last 10 seconds, show them all, scored or not.
> 3. If not, pick up to 3 within what is left: the broadcaster's, then scored by score, then unscored.
>
> So "busy" needs no definition. An unscored comment gets in only when everything fits or scored ones run out, which also covers a dead classifier. What isn't picked in its second is passed over for good. The cost: at 4 or 5 a second, an unscored one can slip in.

### 2.5
Question: A removal: how fast, counted from what, and on which screens?
Default: gone from 99% of connected screens within 2 seconds of being confirmed and from all of them within 10; nobody who connects or pages after the confirmation gets it at all. The same for everything one person wrote?
Asked: 12/31/26
Answer: "Yes to 2 and 10 seconds, and the same for everything one person wrote. But I reject "nobody who connects after the confirmation gets it at all". That makes every removal wait for some 400 gateways. Instead:" (12/31/26)

> - Whenever a live screen was loaded, the comment is off it within 10 seconds of confirmation and never returns.
> - Pages read from the store never include it once confirmed.
> - After the broadcast ends, a page already open drops it at its next load, as an exception to FR5.

### 2.6
Question: A phone that has lost its connection still shows the comments it had. What is the promise there?
Default: after 10 seconds without contact it hides them until it is back.
Asked: 12/31/26
Answer: "Default, with "contact" meaning word that the gateway itself is up to date on removals. A gateway cut off from the rest, still chatting to its phones, must not count." (12/31/26)

> In a zone loss about a third of viewers, 6.7 million, keep their video but see no comments for up to 20 seconds. I accept that.

### 2.7
Question: Losing a machine or a zone.
Default: no confirmed comment, removal or bar is lost; viewers are back within 5 seconds for a machine and 30 for a zone, and posting goes on within the same times. How is a removal that was confirmed just before the loss kept from being undone?
Asked: 12/31/26
Answer: "I change my 5 seconds to 10 for a machine; a zone stays 30. That covers 99% of its viewers, and posting, choosing and removing. Noticing a silent machine takes seconds, and 10 matches 2.6, so few screens go blank. The cost is up to 5 more frozen seconds." (12/31/26)

> Removals: one already confirmed keeps its 10 seconds through any failure, because a screen that can't be told hides. Only the 2 seconds lapses. One not yet confirmed may have to be sent again, and repeating it is harmless.
>
> Losing a zone also means the other two carry everyone, so my 400 gateways become 600.

### 2.8
Question: How long are comments kept, and what of the removed ones?
Default: as long as the video; removed text is kept for moderators for 90 days, then deleted.
Asked: 12/31/26
Answer: "Default. Removed text is kept 90 days (guess), then deleted, even if the video goes sooner." (12/31/26)

### 2.9
Question: Paging back: how fast, and how many at once?
Default: 99% of pages within 500 ms, 50,000 pages a second (a guess), and never slower for viewers watching live.
Asked: 12/31/26
Answer: "Default: 50 comments a page, so 2.5 million comments a second, 750 MB/s. Under strain, paging slows first." (12/31/26)

### 2.10
Question: What may be lost for good, and what may be out of date for a moment?
Default: lost: what was never confirmed, and live copies of comments missed in a gap; out of date: friends lists, scores, counts.
Asked: 12/31/26
Answer: "Lost for good:" (12/31/26)

> - a post never confirmed
> - a comment's turn in the selection during a failure
> - friends' comments past the cap, or during the burst
>
> Never lost: a confirmed comment, removal or bar.
>
> Briefly out of date:
> - blocks, 10 seconds
> - new friendships, until the next join
> - the "some left out" label, a few seconds
>
> Your own unchosen comment stays on your screen after a reconnect: the phone keeps it and asks whether it has been removed. On another device you find it by paging back.

### 2.11
Question: The burst, 80,000 a second for 30 seconds, and past it.
Options: confirm slower, up to 2 seconds, and refuse beyond that; confirm all as fast as ever, which means owning eight times the capacity for seconds a week; keep only a sample of a burst, cheap, but a confirmed comment is lost.
Asked: 12/31/26
Answer: "(b) in capacity, with (a)'s 2 seconds as slack. This changes my frame, where slowing down was meant to save something. It barely does: to clear 80,000 a second for 30 seconds with at most 2 seconds' wait needs 80,000 × 30 / 32 = 75,000 a second." (12/31/26)

> The real increase is from 40,000 to 110,000 in all, 2.75 times, and 33 MB/s of text. Past 80,000, or past 30 seconds, refuse openly at once; other broadcasts don't notice. The cost is capacity idle most of the week. (c) breaks "confirmed means kept".

### 2.12
Question: The friend and block graph is down.
Options: newcomers see no comments until their block list loads; newcomers see the shared selection without block checks, which may show a blocked person; comments go on, but from a copy of block lists that may be minutes old.
Asked: 12/31/26
Answer: "(a), as in the frame. (c) is tempting, but it means a second store of everyone's blocks, kept fresh, for a rare outage. The cost is real: an outage at kickoff shows millions of arrivals an empty list. They can still post, and people already watching carry on. Block changes made meanwhile count their 10 seconds from when the graph reports them." (12/31/26)

> **Least sure:** still 1.13, letting unscored comments reach 8 million screens when the classifier is down. If it's wrong, the fix is small: step 3 stops at scored ones, and the shared selection shows only the broadcaster until scores return.
>
> **Costliest if wrong:** 2.6. If blank comments after 10 seconds prove unacceptable on poor mobile networks, "gone from every screen" can't be promised. FR5 would then have to say "every connected screen", and the removal deep dive loses its strongest guarantee.

## Round 3 of 3: Trade-offs and walk-back

> I read the doc whole. I don't confirm it as it stands. With the rows below I would, once I've read the final text.

### 3.1
Question: 2.4 passes over for good what isn't picked in its second, so a score has under a second to come. If the classifier takes 1.5 seconds, nearly every comment on the big broadcast competes unscored. Which gives way?
Options: the classifier must answer 99% within 500 ms, a promise we'd impose on another system; comments compete for a few seconds, and the 2 seconds count from the choice, so what is shown is older; accept unscored picks, and the shared selection is random and unchecked.
Asked: 12/31/26
Answer: "(b). When not everything fits, a comment competes for up to 3 seconds, and an unscored one may be picked only after waiting those 3. A 1.5-second classifier then does no harm. The cost: chosen comments may be 5 seconds old, 3 more than a quiet broadcast's. I'd rather see that than unchecked text on 8 million screens. This replaces 2.4's "passed over in its second"." (12/31/26)

### 3.2
Question: FR2 says never a blocked person's comment, but a new block takes up to 10 seconds, old comments stay until the next load, and in EC3 a new block isn't known at all. How should the rows say it?
Default: FR2 gets 'within 10 seconds of the block', and EC3 is named as an exception to FR2.
Asked: 12/31/26
Answer: "Default." (12/31/26)

### 3.3
Question: FR5 says gone from every screen for good; NFR3 and EC2 give 10 seconds, and a page open after the end keeps it until its next load. Is a phone that's off, or a stopped app, a screen?
Default: a screen that shows comments while disconnected hides them after 10 seconds, live or replay, so no exception is needed for the end.
Asked: 12/31/26
Answer: "Too much for a page nobody pushes to. The exception goes in FR5, only for removals made after the end; one confirmed while live keeps its 10 seconds." (12/31/26)

### 3.4
Question: FR2 against EC1 and NFR4: friends' comments left out in a burst, and comments missed in a gap that no longer fit in the last 100. Exceptions to name?
Default: name EC1's; a gap is FR3's mark.
Asked: 12/31/26
Answer: "Default." (12/31/26)

### 3.5
Question: Removing everything a person wrote, without a bar: what of the comment they send a second later, and of one on its way?
Default: removed: everything confirmed before the removal; later ones stand, unless barred.
Asked: 12/31/26
Answer: "Default. When both are asked for, the bar takes effect first, so nothing slips between them. The cost: removing without barring can miss a comment in flight." (12/31/26)

### 3.6
Question: On joining, the last 100 of the shared selection: does it hold friends' comments, or the viewer's own that wasn't chosen?
Default: friends' no; their own yes, on the same phone (2.10).
Asked: 12/31/26
Answer: "FR1. It is behaviour people notice." (12/31/26)

### 3.7
Question: Edge cases. In now: the burst, a phone out of contact, the graph down, scores stopping, the end of the broadcast. Left out: a resend (FR1 has it), a removal that overtakes its comment (NFR3 has it), a comment confirmed just before a bar, a viewer with 50 friends watching (FR2 has it), millions joining at once (NFR2 has it). Does one deserve a row more than one that's in?
Default: keep the five.
Asked: 12/31/26
Answer: "Keep the five. The others are held by the rows you name; a comment confirmed just before a bar stands, by 3.5. EC5 gains the resend that arrives after the end." (12/31/26)

### 3.8
Question: Every row: keep, reword or cut, with a shorter wording for anything longer than a breath.
Asked: 12/31/26
Answer: "Keep FR3, FR4, NFR1, NFR5, LLD1 and LLD3. Cut none. Reword:" (12/31/26)

> | ID | Wording |
> | --- | --- |
> | FR1 | A signed-in viewer can post a comment of up to 500 characters on a live broadcast, at most one every 2 seconds; they see it at once and for as long as they watch on that device, marked failed if refused, and a resend stays one comment. |
> | FR2 | A viewer sees every comment, in one order, while at most 30 arrive in any 10 seconds; beyond that, a label says some are left out, and they see 30 per 10 seconds that everyone shares (the broadcaster's first, then by a given score) plus up to 10 of their friends'; from 10 seconds after either blocks the other, no new comment passes between two people. |
> | FR5 | A comment's author, the broadcaster or moderation can remove it, and the latter two can remove everything a person has written on the broadcast so far, bar them from commenting on it again, which they are told, or both; what is removed is gone from every screen for good, its author's included, except that a page open when something is removed after the broadcast keeps it until its next load. |
> | NFR2 | **Speed.** 99% of comments are confirmed within 500 ms, 99% of those FR2 shows are on connected screens within 2 seconds of that, or 5 for the shared ones when some are left out, and 99% of first screens are answered within 1 second at 100,000 joins a second, measured at the server (assumed). |
> | NFR3 | **Taking back.** A removal leaves 99% of connected screens within 2 seconds of being confirmed and every live screen within 10, through any failure; pages read after it never hold what it removed, whose text is kept 90 days for moderators only (assumed). |
> | NFR4 | **Surviving a failure.** Losing a machine or a zone loses no confirmed comment, removal or bar, and 99% of its viewers see live comments, and can post and remove, within 10 seconds, or 30 for a zone, as an exception to the speeds in NFR2 and NFR5 and to NFR3's 2 seconds (assumed). |
> | EC1 | Comments on one broadcast jump to 80,000 a second for 30 seconds: all are confirmed, 99% within 2 seconds, and friends' may be left out, as exceptions to NFR2 and FR2; past that load or time, comments are refused at once (assumed). |
> | EC2 | A phone can't be sure it knows every removal confirmed over 10 seconds ago, because it or its server is cut off: it hides the comments until it can. |
> | EC3 | The friend and block graph is down: people watching keep the block list they have and get no friends' comments beyond the shared ones, and people arriving or returning see no comments until their list loads, but can post, as an exception to FR2, FR3, FR4 and NFR4. |
> | EC4 | Some must be left out and a comment has no score: it waits 3 seconds for one, then may be shown only if scored ones run out, so the selection goes on when scores stop (assumed). |
> | EC5 | The broadcast ends with comments on their way: those received are kept, later ones are refused, and a resend of a kept one is still confirmed. |
> | LLD2 | Add: "the graph answers 350,000 block lists a second and reports changes, and the classifier keeps up with NFR1 (assumed)". |

### 3.9
Question: The deciding trade-offs, stated back, at most five lines.
Asked: 12/31/26
Answer: "" (12/31/26)

> 1. One shared choice plus a friends' lane: no personal taste, two paths.
> 2. Chosen comments wait for a score: safer, up to 5 seconds old.
> 3. A cut-off screen goes blank: removals hold, some viewers see nothing.
> 4. A comment confirmed is kept: we buy 2.75 times the capacity.
> 5. No block list, no comments: outages show newcomers an empty list.

### 3.10
Question: Is there anything else, that nobody asked?
Asked: 12/31/26
Answer: "Yes, two." (12/31/26)

> - **A zone loss outruns the join rate.** 6.7 million viewers returning in the 20 seconds left after noticing is 333,000 a second, each needing a block list. At 100,000 a second it takes 67. Hence LLD2's 350,000, a real demand on another team. If they refuse, we must keep copies of connected viewers' lists in a second zone.
> - **The 90 days** from 2.8 were in no row; now in NFR3.

## Sweep

### C8 to C15
Question: Eight clashes and gaps from the reader test, each with options and a recommendation: EC4's wait against FR2 and NFR2 (C8), EC2 against FR1 to FR3 (C9), what "so far" counts from (C10), a new block and what is on screen (C11), a page opened while live (C12), whose viewers NFR4 means (C13), what LLD2 asks of the graph (C14), scores in a burst (C15); then six wordings, and the full wording of every changed row.
Asked: 12/31/26
Answer: in the staff engineer's words, below. (12/31/26)

> **C8** Yes. The broadcaster's and friends' never wait.
>
> **C9** Hide everything, the viewer's own too, since it may have been removed. The row names its exceptions, FR4 included.
>
> **C10** Yes.
>
> **C11** Name it in FR2.
>
> **C12** Yes, as you recommend.
>
> **C13** Both.
>
> **C14** I withdraw the 350,000. Another team shouldn't size for our worst 20 seconds when the lists were in our hands moments before. The row states the normal load; the design must bring 6.7 million back without reloading every list. The cost: we hold copies, and must check them for changes. EC3 now follows whose list we hold.
>
> **C15** Leave the row, but it matters in the design. Send 110,000 a second to a classifier sized for 40,000, and after 30 seconds it is 70,000 × 30 / 40,000 = 52 seconds behind, for every broadcast. The design must send it only what it can take.
>
> **Wordings**
> - Sliding window: yes.
> - Friends' 10 on top: yes, and no comment shows twice.
> - Late score counts: yes, while it competes.
> - Unscored: may be picked from 3 to 4 seconds after confirmation. All competing now ends at 4, not 3.1's 3, which leaves 1 second for delivery.
> - Blocked ones aren't replaced: yes. Someone who blocks many sees fewer.
> - Sign-in: needed. Signed-out viewers get the video without comments. Add "comments for signed-out viewers" to Out of scope.
>
> | ID | Wording |
> | --- | --- |
> | FR2 | A signed-in viewer sees every comment, in one order, while at most 30 arrive in any 10 seconds; beyond that, a label says some are left out, and they see 30 per 10 seconds that everyone shares (the broadcaster's first, then by a given score) plus up to 10 more of their friends'; from 10 seconds after either of two people blocks the other, neither is shown or loads the other's comments, which aren't replaced, though those already on screen stay until the next load. |
> | FR5 | A comment's author, the broadcaster or moderation can remove it, and the latter two can remove every comment of one person's confirmed so far on the broadcast, bar them from commenting on it again, which they are told, or both; what is removed is gone from every screen for good, its author's included, except that a page open when something is removed after the broadcast keeps it until its next load. |
> | NFR3 | **Taking back.** A removal confirmed during the broadcast leaves 99% of connected screens within 2 seconds and every screen within 10, older pages included, through any failure; pages read after any removal never hold what it removed, whose text is kept 90 days for moderators only (assumed). |
> | NFR4 | **Surviving a failure.** Losing a machine or a zone loses no confirmed comment, removal or bar, and 99% of the viewers connected through it, or watching a broadcast it handled, see live comments, and can post and remove, within 10 seconds, or 30 for a zone, as an exception to the speeds in NFR2 and NFR5 and to NFR3's 2 seconds (assumed). |
> | EC2 | A phone can't be sure it knows every removal confirmed over 10 seconds ago, because it or its server is cut off: during the broadcast it hides every comment, the viewer's own included, until it can, as an exception to FR1, FR2, FR3 and FR4. |
> | EC3 | The friend and block graph is down: people whose block list the system still holds see comments by it, but no friends' beyond the shared ones, and everyone else sees none until their list loads, but can post, as an exception to FR2, FR3, FR4 and NFR4. |
> | EC4 | Some must be left out and a comment competing by score has none: it waits 3 seconds for one, then for 1 more may be shown only if scored ones run out, so the selection goes on when scores stop (assumed). |
> | LLD2 | Video delivery, sign-in, the friend and block graph and the abuse classifier are existing services: each second the graph answers 100,000 block lists, both directions, and 40,000 friend lists, and it reports a new block within 5 seconds, while the classifier keeps up with NFR1, scores comments and can call this system's removal (assumed). |
>
> I read the doc once more. With these rows and the Out of scope addition pasted unchanged, I'd sign it. I would still doubt three things:
> - the comment rates, which are guesses
> - hiding everything after 10 seconds on poor mobile networks
> - the graph's 5 seconds for a new block, which nobody has promised

### C16 to C22
Question: Seven findings of the first final check, each with a recommendation: FR1 against FR5 (C16), EC3 against NFR2 (C17), what NFR2 measures where (C18), the order on a crowded screen (C19), what is refused after a burst (C20), how the other broadcasts' load is spread (C21), whether a reconnect is a load (C22); then four wordings, and the full wording of every changed row.
Asked: 12/31/26
Answer: in the staff engineer's words, below. (12/31/26)

> **C16** Yes.
>
> **C17** Yes.
>
> **C18** Yes. Screens are measured on the phone, over working connections.
>
> **C19** Yes, and it belongs in the rows, because people see it. The cost: after a reconnect the list may be arranged slightly differently from what the viewer remembers.
>
> **C20** Only the excess, over 80,000 during the 30 seconds and over 10,000 after them. I also limit it to one broadcast bursting at a time.
>
> **C21** One giant. None of the others has more than 2 million viewers or 2,500 comments a second, the giant's ratio of 1 comment per 800 viewers (2 million / 800). The cost: two finals at once isn't promised.
>
> **C22** Yes, a reconnect counts.
>
> **Wordings:** all four confirmed. A refused comment doesn't count toward the one every 2 seconds.
>
> | ID | Wording |
> | --- | --- |
> | FR1 | A signed-in viewer can post a comment of up to 500 characters on a live broadcast, at most one every 2 seconds per person across their devices; they see it at once and, unless it is removed, for as long as they watch on that device, marked failed if refused, and a resend stays one comment. |
> | FR2 | A signed-in viewer sees every comment, in FR4's order, while at most 30 arrive in any 10 seconds; beyond that, a label says some are left out, and they see 30 per 10 seconds that everyone shares, in the same sequence (the broadcaster's first, then by a given score), plus up to 10 more per 10 seconds of their friends', each added at the end as it comes; from 10 seconds after either of two people blocks the other, neither is shown or loads the other's comments, which aren't replaced, though those already on screen stay until comments are next loaded, by a reconnect too. |
> | FR3 | A viewer who joins or returns sees the last 100 comments of the shared selection, in FR4's order, and then live ones added at the end, with no repeat and no hole where live begins, and a mark where earlier ones can be loaded. |
> | FR5 | A comment's author, the broadcaster or moderation can remove it, and the latter two can remove every comment of one person's confirmed so far on the broadcast, bar them from commenting on it again, which they are told, or both; what is removed is gone from every screen for good, its author's included, except that a page open when something is removed after the broadcast keeps it until comments are next loaded. |
> | NFR1 | **Scale and isolation.** All rows hold with 20 million viewers on 200,000 broadcasts, 8 million of them and 10,000 comments a second on one, 30,000 a second on the others together and at most 2 million viewers and 2,500 a second on any of those, and no broadcast, busy or failing, slows another, except those on the same lost machine or zone as in NFR4 (assumed). |
> | NFR2 | **Speed.** 99% of comments are confirmed within 500 ms and 99% of first screens answered within 1 second at 100,000 joins a second, both measured at the server, and 99% of the comments FR2 shows are on screens with a working connection within 2 seconds of being confirmed, or 5 for the shared ones when some are left out (assumed). |
> | EC1 | Comments on one broadcast at a time jump to 80,000 a second for 30 seconds: all are confirmed, 99% within 2 seconds, and friends' may be left out, as exceptions to NFR2 and FR2, while only the excess over that load, or over NFR1's once the 30 seconds end, is refused, at once (assumed). |
> | EC3 | The friend and block graph is down: people whose block list the system still holds see comments by it, but no friends' beyond the shared ones, and everyone else sees none until their list loads, but can post, as an exception to FR2, FR3, FR4, NFR2 and NFR4. |
> | EC4 | Some must be left out and a comment competing by score has none: it waits 3 seconds for one, then until the 4th may only fill a place that scored ones leave empty, and after that is no longer picked, so the selection goes on when scores stop (assumed). |
>
> With these pasted unchanged, I'd sign. My three doubts from last time stand: the guessed comment rates, hiding everything after 10 seconds on poor networks, and the graph's 5 seconds for a new block.

### C23 to C27, and the sign-off
Question: Five findings of the second final check, each with options or a recommendation: EC3 against FR1 (C23), moderating someone you have blocked (C24), what "any failure" covers (C25), a burst on a smaller broadcast (C26), what "by a given score" compares (C27); two wordings; the full wording of every changed row; then: do you sign, and which three assumptions matter most if wrong?
Asked: 12/31/26
Answer: in the staff engineer's words, below. (12/31/26)

> **C23** Shown. It needs no block list, and a removal still takes it off.
>
> **C24** (a). The cost: a broadcaster sees people they blocked, or who blocked them, on their own broadcast. (b) lets someone abuse a broadcaster unseen by blocking them first, and leaves it to moderation. (c) turns a private block into a public ban, and a graph outage would then stop posting. The other direction stays: someone who blocked the broadcaster isn't shown the broadcaster's comments.
>
> **C25** Say it, so nobody designs for a double failure any other way.
>
> **C26** Any one, then back to NFR1's number for it. If a smaller one bursts beside the giant, the total is 80,000 + 10,000 + 27,500 = 117,500 a second, not 110,000: 2.9 times normal. I also change "is refused" to "may be refused", since a system with room to spare shouldn't refuse.
>
> **C27** The row says "of the same few seconds"; the exact timing is the design's.
>
> **Wordings:** both confirmed. In the Problem Statement, "within a couple of seconds" becomes "within seconds".
>
> | ID | Wording |
> | --- | --- |
> | FR2 | A signed-in viewer sees every comment, in FR4's order, while at most 30 arrive in any 10 seconds; beyond that, a label says some are left out, and they see 30 per 10 seconds that everyone shares (picked the broadcaster's first, then by a given score among those of the same few seconds, and shown in one sequence as picked), plus up to 10 more per 10 seconds of their friends', each added at the end as it comes; from 10 seconds after either of two people blocks the other, neither is shown or loads the other's comments, which aren't replaced, though those already on screen stay until comments are next loaded, by a reconnect too, and the broadcaster and moderation still see everyone's. |
> | FR4 | A viewer can page back through every comment that isn't removed, or hidden from them by FR2's blocks, in one unchanging order, from now or from any moment of the broadcast, while it is live and for as long as its video is kept. |
> | NFR3 | **Taking back.** A removal confirmed during the broadcast leaves 99% of connected screens within 2 seconds and every screen within 10, older pages included, through any failure, if need be by EC2's hiding; pages read after any removal never hold what it removed, whose text is kept 90 days for moderators only (assumed). |
> | EC1 | Comments on any one broadcast at a time jump to 80,000 a second for 30 seconds: all are confirmed, 99% within 2 seconds, and friends' may be left out, as exceptions to NFR2 and FR2, while only the excess over that load, or over NFR1's for that broadcast once the 30 seconds end, may be refused, at once (assumed). |
> | EC3 | The friend and block graph is down: people who need no block list, or whose list the system still holds, see comments but no friends' beyond the shared ones, and everyone else sees none but their own until their list loads, but can post, as an exception to FR2, FR3, FR4, NFR2 and NFR4. |
>
> I read the whole doc again. **Signed**, with these rows and the Problem Statement change pasted unchanged. I sign as the persona the user delegated to; the user has not read it.
>
> **Assumptions that matter most if wrong**
> 1. **Phones rarely lose contact for 10 seconds.** If they often do, EC2's blank lists become unbearable. "Every screen" shrinks to "every connected screen", and the removal deep dive loses its guarantee.
> 2. **One giant, at 10,000 comments a second.** At 1,000, spreading one broadcast's writes is overbuilt. With several giants at once, gateways and write capacity grow with each.
> 3. **The graph's promises:** 40,000 friend lists a second, and a block reported in 5 seconds. Without them we keep our own copies of friends and blocks, a new store to keep fresh, or drop the friends' lane.
