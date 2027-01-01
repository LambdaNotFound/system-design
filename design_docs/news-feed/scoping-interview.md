# Scoping interview: News Feed

Scoping record: design_docs/news-feed/scoping-record.md

The answers here come from a persona, at the user's request on 12/29/26, and are not the user's approval. On the same day the user left the shaping questions, 1.1 and 1.2 among them, to the persona to call. `(guess)` marks an answer the persona gave from judgment, with no source behind it. [1] to [16] are the pages listed under Evidence in the scoping record.

## Frame

### F1
Question: What are we trying to change or build, in one or two sentences?
Asked: 12/29/26
Answer: "The service that takes a post from a person or a Page and shows it in the feeds of that person's friends or that Page's followers, newest first, a page at a time (newest first is a guess). The hard part is deciding how much of that work happens when someone posts and how much when someone opens the app, at 2 billion daily users. Real user should confirm the order: Facebook's Home tab is ranked [2], and its separate Feeds tab is chronological [9]." Basis: [2], [9], judgment. Confidence: high on the problem, low on the order. (12/29/26)

### F2
Question: Who is it for, and who else is affected?
Asked: 12/29/26
Answer: "Readers first: people who open the app many times a day and post rarely. Then authors, in two very different sizes: a person with a few hundred friends, and a Page with up to 205M followers [8]. Also affected are the on-call engineers, because one big Page's post can slow everyone else's." Basis: [7], [8], judgment. Confidence: high. (12/29/26)

### F3
Question: What does done look like: what would you check?
Asked: 12/29/26
Answer: "For the system, I'd check four things: the first page loads in under 500 ms at p99 at peak (guess), an ordinary friend's post shows up within a minute (guess), a post from the largest Page doesn't push anyone else's past that minute, and an accepted post is never lost. For the document, I'd check that the user can present it in 45 to 60 minutes and defend the split between post-time and read-time work with arithmetic." Basis: 500 ms and one minute match [1]; the rest is judgment. Confidence: medium. (12/29/26)

### F4
Question: Anything that must or must not be used: a deadline, a tool, an existing system, a prior decision?
Asked: 12/29/26
Answer: "Must: interview size, with at most five rows of each kind. I impose no product or mechanism, and I know of no existing system or prior decision to fit. Real user should confirm that there's no deadline, and whether a Rust crate follows, since that would favor a smaller core." Basis: the brief, judgment. Confidence: medium. (12/29/26)

### F5
Question: Any page, book chapter, file, or repo I should read first, and anything else I should know before I read the sources? And everything you have on this, unorganized.
Asked: 12/29/26
Answer: "Read [1] to [4], in that order; [5] to [10] each back one number or claim. The thing to know first is that the usual interview answer and Facebook's own published design differ: [1] mostly builds feeds when people post, while [2] and [3] describe gathering recent posts when the app opens. So don't let the requirements assume either one. I opened no book chapter, so nothing here rests on one." Confidence: high. (12/29/26)

The dump, in the persona's words:

> 2.11B people used Facebook daily in December 2023, the last Facebook-only figure I found [5]. Call it 2B. Assume 10 opens a day and 2 pages per open: 40B page loads a day, 463K/s on average, about 930K/s at an assumed 2x peak. I couldn't open a source for opens per day.
>
> Assume 0.2 posts per daily user: 400M a day, 4.6K/s, 9.3K/s at peak. So 100 page loads per post. In 2014, 10% of US adult users updated their status daily [7], so 0.2 is the right order of magnitude, no better.
>
> Mean friends 338, median 200 [7], old and US only. Friend cap is now 6,000 [6]; [1] still says 5,000. Pages have no cap I know of.
>
> Simple version one, ask every friend for recent posts on each load: 930K x 338 = 313M lookups/s at peak, and the slowest one sets the load time. Simple version two, copy each post to every friend: 400M x 338 = 135B copies a day, 3.1M/s at peak, 100 times less work. But one post to 205M followers is over a minute of that entire peak rate, and everyone else's posts wait behind it. Twitter hit this around 2013: 3.5 s at p50 to reach 1M followers, up to 5 minutes at p99, and replies showing up before the original [4].
>
> A number that doesn't fit: Facebook says 1,000+ eligible posts per user per day [2]. Mine gives about 45 from friends. Theirs counts Groups and Pages, or my post rate is low. Push me on it.
>
> About 1B people come monthly but not daily (3.07B less 2.11B [5]). Work done ahead for them is mostly wasted.
>
> Fatal: losing an accepted post. Showing a post to someone who shouldn't see it, including after a delete or an unfriend. A blank feed for everyone. Annoying: a post a minute late, slightly wrong order, a rare duplicate while scrolling. Facebook says of its graph store that losing consistency is a lesser evil than losing availability [10]; I'd say the same here, except for visibility.
>
> One staleness exception: you must see your own post at once, or you'll post it again.
>
> Goes wrong in practice: a viral post gets read far more than any other. New posts arrive while someone scrolls, so page two repeats or skips. Someone follows a Page and expects its posts. Someone returns after six months. Someone has 6,000 friends. Feed data gets lost and must be rebuilt without taking the site down.
>
> Out: the ranking model (a machine-learning system of its own), ads, suggested posts, Stories and Reels, Groups, likes and comments, photo and video upload (a post carries a link), notifications, live updates without a refresh, search, editing, custom audience lists. Each is its own system or doesn't change how posts reach feeds. I'd keep two audiences, friends and public, because visibility does change the design. [1] leaves privacy out; I wouldn't.
>
> If the user wants ranking, treat the scorer as a given service. It still changes the design: gather candidates, score inside the latency budget, keep order stable across pages.

### F6
Question: Is this restatement right? A person opens the app and gets the recent posts of their friends and of the Pages they follow. People and Pages publish posts and take them down, and friendships and follows change what each person sees. The hard part is that one post belongs in anything from a few to 205 million feeds, while each feed gathers from hundreds of authors, so the work can be done when someone posts or when someone opens the app, and each choice is cheap for one kind of author and expensive for the other.
Default: yes.
Asked: 12/29/26
Answer: "Yes, except the last clause. Copying gets expensive with the size of the author's audience; gathering gets expensive with the number of authors a reader follows. So the second cost belongs to a kind of reader, not a kind of author." Basis: arithmetic, [3]. Confidence: high. (12/29/26)

### F7
Question: Two things in your dump don't follow from your sources. First, your "simple version one", asking for every friend's posts on each load, comes to 313M lookups a second, but [3] describes Facebook doing the gathering at read time with 20 requests a load, from memory. So reading at load time is costly, not impossible, and the Problem Statement can't say that it fails. Second, your 400M posts a day are people's only. Pages are in scope, and nothing yet says how many a person follows or how often Pages post. If you follow 50 Pages that post 5 times a day, that is 250 posts a day against 44 from friends, so Pages, not friends, make up most of the feed and most of the copies. What do you put in for Pages?
Default: the doc says neither way fails, only that each is cheap for one kind of author. A person follows 50 Pages, and a Page posts 5 times a day. Both numbers are guesses. The 1,000 a day of [2] stays out, because it counts Groups.
Asked: 12/29/26
Answer: "You're right on the first point, and I withdraw 'fails': at 20 requests a load, gathering is 18.6M requests a second (930K x 20), which is costly but possible. On Pages, keep 50 follows (guess) but use 2 posts a day, not 5 (guess). The industry averages I found run from 0.4 to 2.3 a day ([11] 3.0 a week, [12] 35 a month, [13] 4.8 to 16.1 a week), and 2 sits near the top because people follow busy media Pages. Keep the 1,000 a day of [2] out, as you say. What that changes: A feed gets 144 new posts a day: 100 from Pages and 44 from friends. Pages are still about 70% of it. Copying everything is 3.07B x 144 = 442B copies a day, 10.2M a second at peak. My 3.1M covered friends only, so don't use it as the total. As a check, Twitter's 30B deliveries for 150M users is 200 per user per day [4], so 144 is the right size. The ten largest Pages hold 1.5B of about 154B follows (3.07B x 50), or 1%. They cause bursts, but ordinary Pages cause the volume. NFR1's 9,300 posts a second leaves out Pages. Use 15,000 (guess), which covers an average Page of about 1,200 followers." Basis: [2], [3], [4], [8], [11] to [13], arithmetic. Confidence: high on the first point, medium on 2 a day, low on 50. I only saw 40 and 70 Pages per person in search extracts of 2013-era figures, and couldn't open either page. (12/29/26)

### F8
Question: The plan has no round for four coverage rows and gives each a default: why now, a design exercise; existing state, greenfield, with people, friendships and follows loaded in bulk and no old posts; blast radius, the callers are the app and website, used by people and by those who run Pages; operations, left to the RFC. Any objection?
Default: none.
Asked: 12/29/26
Answer: "No objection to the four defaults or the round plan. Round 2 needs two things the draft lacks: a bar for availability, since a blank feed for everyone is on my fatal list and has no row, and a bar for how fast a delete or an unfriend takes effect." Basis: judgment. Confidence: high. (12/29/26)

## Round 1 of 3: Problem and core behavior

### 1.1
Question: In what order do posts come? This is the first of the two choices that decide what the system is. Facebook's Home tab is ranked [2]; its Feeds tab is chronological [9]; [1], the usual interview version, is newest first.
Options: (a) newest first: costs the likeness to the feed most people mean by "News Feed", and a Page that posts often buries a friend who rarely does; it buys an order anyone can check and paging that stays put, and the review's time goes to getting posts to feeds; (b) ranked by relevance, with the score coming from a scoring service outside this system: costs fetching about 500 candidates for each open [2] and having them scored inside the 500 ms, 232 million scores a second at your load, plus remembering the order while someone scrolls, and "a post shows up within a minute" stops being a check, since a low score hides it; (c) both, as two tabs: costs two read paths in 45 to 60 minutes.
Recommendation: (a). It is a real Facebook feed, it leaves the hard part of F6 in full view, and ranking can later be a step between gathering and showing.
Asked: 12/29/26
Answer: "(a), newest first. Real user should confirm. The burying cost is smaller than you say: 144 new posts over 10 opens is about 14 an open, which fits on one page of 20, so only someone away for days loses friends among Pages. Two corrections to the options: under (b) freshness could still be checked, as 'is considered for ranking within a minute'; and ranking later isn't only a step in between, because paging would then have to remember the order." Basis: [1], [9], arithmetic (your 232M scores a second is right). Confidence: medium. (12/29/26)

### 1.2
Question: Are accounts with millions of followers in scope? This is the second.
Options: (a) yes, Pages with no limit on followers, 205M today [8]: costs a design that treats large and small authors differently, or pays for the peak of the large ones; (b) no, only friends, at most 6,000 each [6]: costs the hardest part, because one post then goes to 6,000 feeds at most and copying it to each always works; (c) yes, but posts from the largest Pages may arrive later than a friend's: costs a second freshness bar and a line between large and small that the doc has to draw.
Recommendation: (a), with one bar for everyone. Without it the review has nothing to go deep on.
Asked: 12/29/26
Answer: "(a), Pages with no limit on followers, one bar for everyone. Real user should confirm. Your cost line assumes copying: a design that gathers everything on open treats all authors alike. The missing limit is on the reader's side, so add one: at most 6,000 friends [6] and 5,000 followed Pages (guess; my only source is from 2010 [14]). That reader has 11,000 authors against an average of 388, and [3] describes requests like that destabilizing servers, so it's my candidate for an edge case." Basis: [3], [6], [8], [14], arithmetic. Confidence: high on (a), low on 5,000. (12/29/26)

### 1.3
Question: You'd keep two audiences, friends and public, because visibility changes the design. Who would see the difference? A person's posts reach only their friends, a Page's reach only its followers, and nobody can follow a person who isn't their friend. So in every feed, "public" and "friends" give the same result. The setting would only show on a profile page, which isn't in the scope.
Default: no audience setting. Who sees a post follows from friendship and follows alone: a person's posts go to their friends, a Page's to its followers. A person who wants a public following runs a Page. What stays, and does change the design, is that a post disappears after a delete or an unfriend.
Asked: 12/29/26
Answer: "default. You're right and I withdraw the audience setting: with no way to follow a non-friend, it changes nothing in any feed. The part I care about is the delete and the unfriend, which your default keeps." Basis: your argument holds against the draft's rows. Confidence: high. (12/29/26)

### 1.4
Question: Which operations are the functional rows? From your dump: (a) publish a post, as a person or a Page; (b) delete one's own post; (c) open the feed and page back through it; (d) add and remove a friend; (e) follow and unfollow a Page. [1] has (a), (c), and following without unfollowing.
Default: all five, in four rows: (d) and (e) are one row. This system records friendships and follows itself, and a friendship arrives already accepted: requests and answers to them are another system.
Asked: 12/29/26
Answer: "default, four rows. Unfriending works in both directions: each disappears from the other's feed. Leave the fifth row empty; nothing I cut deserves it." Basis: judgment. Confidence: high. (12/29/26)

### 1.5
Question: What exactly is in a feed? Without a rule, two designs can both claim to be right.
Default: a feed is what a full search would find at that moment: every post, not deleted, by the person's current friends, by the Pages they currently follow, and by themselves, newest first. So a new friend's older posts appear in their place, not only the ones they write from now on, and an ex-friend's disappear, old ones included.
Asked: 12/29/26
Answer: "change the wording. 'A feed holds the newest posts by the person, their current friends and the Pages they currently follow. It can be up to 1 minute behind on new posts, new friends, follows and unfollows, but never behind on the person's own posts, on deletes, or on unfriending.' Yes to a new friend's older posts appearing in their place: someone who follows a Page expects to see its posts. 'Never behind' means any page loaded after the delete or unfriend is confirmed (guess), so push on its cost in round 2." Basis: clash A, judgment. Confidence: high on the clash, medium on "never behind". (12/29/26)
Revised by: 2.5, 2.11

### 1.6
Question: How far back can someone scroll?
Options: (a) to the first post ever: costs keeping every feed's whole history within reach, about 146 TB of people's posts a year, for scrolling almost nobody does; (b) through the newest 500 posts: at 294 a day (F7) that is under 2 days, so someone back from a week away misses 5 days; (c) through the last 30 days: costs about 8,800 posts for a feed at F7's averages, and ends early for someone away for six months, whose first page may be all Pages.
Recommendation: (b). [1] stops at about 200 and Twitter stopped at 800 [4]. The 500 is a guess.
Asked: 12/29/26
Answer: "(b), as 'at least the newest 500, counted from when they opened the feed'. At 144 a day that is 3.5 days, so someone back from a week away misses about half of it. That is annoying, not fatal. Your price for (a) is wrong: the 146 TB a year is paid under every option, because NFR3 keeps the posts anyway. What (a) really costs is keeping every feed's order, or rebuilding it, years deep." Basis: [1], [4], arithmetic. Confidence: medium; 500 is a guess. (12/29/26)

### 1.7
Question: Posts arrive while someone scrolls. What must paging promise?
Default: going from page to page, the reader sees no post twice, and misses none that was in the feed when they opened it, unless it has been deleted or its author unfriended. Posts that arrive meanwhile show after a refresh, not in the pages below.
Asked: 12/29/26
Answer: "default, with two changes. Add 'or its Page unfollowed' to the exceptions. Make the promise cover the posts the feed could show when it was opened, for one sitting of up to an hour (guess), or a tab left open for a week holds the system to it." Basis: clashes A and B, judgment. Confidence: high on the promise, low on the hour. (12/29/26)

### 1.8
Question: What does a post hold?
Default: text and at most one link, about 1 KB in all, with the author and the time. A photo or video is a link to another system. Nothing about a post changes after it is published, except that it can be deleted. So no like counts are shown.
Asked: 12/29/26
Answer: "default, but 1 KB is the average for sizing, not the limit. As a limit it would stop a post in Chinese or Hindi at about 330 characters, at 3 bytes each. Leave the real limit to the design." Basis: arithmetic. Confidence: high. (12/29/26)

### 1.9
Question: You put out: the ranking model, ads, suggested posts, Stories and Reels, Groups, likes and comments, photo and video upload, notifications, live updates without a refresh, search, editing, and custom audience lists. Should these go out too: sign-in; friend requests; sharing someone else's post; blocking, muting and hiding posts; profile pages; taking down a post by a moderator; and legal requests to erase a person's data?
Default: yes, all out. Leaving out sharing has a price: with it goes the usual way an ordinary person's post becomes hugely popular, so the only posts read by millions are those of large Pages.
Asked: 12/29/26
Answer: "yes, all out. With sharing gone I withdraw 'viral post' from my dump: the hot post is a large Page's, up to your 62,000 loads a second. A moderator's takedown can use the same delete, so it needs no row. With profile pages out, posts older than the newest 500 are found somewhere else in the app, and this system only has to accept the delete." Basis: arithmetic, judgment. Confidence: high. (12/29/26)

## Round 2 of 3: Scale, failure and correctness

The draft was rewritten after round 1, and NFR3 is now the bar for deletes and unfriending. The figures below use F7's corrected load: 144 new posts a day in an average feed, and 10.2 million copies a second at peak if every post were copied to every feed.

### 2.1
Question: Is this the load to design for? 2 billion people a day, 930,000 feed pages and 15,000 posts a second at peak, 388 authors for an average reader and at most 11,000, and 205 million followers for the largest Page. The peak of twice the average only holds if the readers are spread over the world's time zones: one country would peak higher.
Default: yes, worldwide.
Asked: 12/29/26
Answer: "default, worldwide. It also assumes no moment when everyone opens the app at once. Leave that out, and say that 930,000 a second is the ceiling." Basis: arithmetic. Confidence: medium; the 10 opens a day is assumed. (12/29/26)

### 2.2
Question: Those 2 billion people are everywhere. From how many regions is the feed served? A region is a group of data centers in one part of the world; a zone is one of several separate sites inside it.
Options: (a) one region, with the 500 ms measured at the server and losing the whole region out of scope: costs a reader on another continent 100 to 300 ms of network time on top (from memory), and a regional outage takes everything down; (b) several regions, each serving the readers near it: costs copying posts, friendships and deletes between regions, a rule for reading your own post when your request lands in another region, and a delete that takes a round trip across the world before anyone can promise it is gone.
Recommendation: (a). Several regions is a topic of its own and would take the time meant for getting posts to feeds. As with the other designs here, the RFC can say in a line what would change.
Asked: 12/29/26
Answer: "(a), one region. Real user should confirm, because a reviewer will ask about it first. The rows survive a later move to several regions: 10 seconds and 1 minute leave room to copy between them, and only the 'at once' promises would need rework. Put losing the whole region out of scope by name, since it is a blank feed for everyone." Basis: judgment, arithmetic. Confidence: medium. (12/29/26)

### 2.3
Question: "99% of feed pages load within 500 ms" can pass while whole groups of people never see a fast feed, because the slowest 1% is allowed to be the same people every time. Two groups fit in it: someone with 11,000 authors, 28 times the average; and someone who comes back after weeks away. If the 1 billion people who come monthly but not daily each return every 15 days, they make 0.3% of all opens. Twitter kept no timeline in memory for people away 30 days, and quotes about 2 seconds from a cold cache [4]. What do these two get?
Options: (a) the same 500 ms at p99 for each group taken by itself: costs either feeds kept ready for a billion people who mostly don't come, 3.2 million of the 10.2 million copies a second, or a way to gather a feed from hundreds of authors inside 500 ms; (b) 2 seconds for both: costs a slow first screen at the moment you most want the person to stay, and a second bar in the doc; (c) no promise: costs exactly the two groups, unseen by any test.
Recommendation: (a). It is the row that stops a design from doing all its work when people post, and [3] gathers at read time for everyone.
Asked: 12/29/26
Answer: "(a), counted separately for each group. Your reason is off, though: (a) doesn't stop a design from doing all its work when people post, because that design passes by copying to absent people too, for your 3.2M a second. The case for (a) is that it needs one bar instead of two. Also, my '1B people' are those absent on a given day, not a fixed group who stay away for weeks, so define returning as 'away 30 days or more'." Basis: [3], [4], arithmetic. Confidence: medium. (12/29/26)

### 2.4
Question: Your third check says a post from the largest Page must not delay anyone else's. One post to 205 million followers in 1 minute is 3.4 million copies a second, a third on top of the 10.2 million that a copying design needs anyway. So a design that copies everything passes by buying a third more machines, and the check proves little. What should EC1 test?
Options: (a) the largest Page alone, as now: costs a test that nearly any design passes; (b) the ten largest Pages posting in the same minute, as they might at the end of a World Cup final: about 1.5 billion followers together [8], so 25 million copies a second, 3.4 times the peak in all; it costs a design that has to treat such posts differently or pay for hardware that stands idle all year.
Recommendation: (b), with every post still inside NFR2, the ten included. It is a load the published figures allow, and it makes the split between the two ways of working something the reviewer can check.
Asked: 12/29/26
Answer: "(b), but with the fifty largest Pages. With ten, a design whose cut-off sits just below the tenth Page passes, and still copies for the forty below it, each with 60M followers or more. Fifty is at least 3.9B followers, or 65M copies a second on top of 10.2M, 7.4 times the peak. Drop the World Cup story: the top of the list includes Netflix and Samsung, and posts scheduled for the same minute are a likelier cause (assumed)." Basis: [8], arithmetic. Confidence: high on the hole, medium on fifty. (12/29/26)
Revised by: 3.6

### 2.5
Question: You want feeds never behind on a delete or an unfriending. For each page that means checking every post, and the reader's friend list, against the newest state there is: 18.5 million posts a second at peak, with no use of a copy that may be a few seconds old, unless every such copy is told before the delete is confirmed. How late may a removal be?
Options: (a) not at all once it is confirmed: costs the above, and one slow or lost copy then either holds up the delete or serves a wrong page; (b) 10 seconds: costs a short window in which a deleted post, or an ex-friend's, still shows to someone who loads a page in it; that person could have seen it seconds earlier anyway; the author and the person who did the unfriending see the change at once; (c) 1 minute, the same as everything else: costs a minute of showing a post someone is urgently trying to take back, and buys one bar less.
Recommendation: (b). The 10 seconds is a guess. It keeps the promise people care about, that a delete works, and it leaves room for ordinary copies of the data.
Asked: 12/29/26
Answer: "(b), 10 seconds, with one exception I won't give up. You've convinced me on deletes, and on posts an ex-friend could already see. But a post published after an unfriending is confirmed must never reach the ex-friend, not even within the 10 seconds. This is a known failure, old access rules applied to new content [15]. It should cost much less than (a), because it only orders two events by the same person instead of checking 18.5M posts a second. Real user should confirm the 10 seconds." Basis: [15], judgment. Confidence: high on the exception, low on 10. (12/29/26)

### 2.6
Question: Two of your fatal outcomes collide, as you said yourself. Deletes and unfriendings are still being confirmed, but news of them can't reach the machines that serve feeds. What does a feed do?
Options: (a) it goes on, and may show a post that was deleted or an ex-friend's until the news gets through, as an exception to NFR3: costs a wrong post shown, for as long as the fault lasts; (b) it leaves out whatever it can't check, which in this fault is everything: costs a blank feed for everyone behind the fault; (c) the system stops confirming deletes and unfriendings instead, and tells the person to try again: costs a delete button that doesn't work for a while, and a design in which every serving machine must have heard of a removal, or been taken out of service, before it is confirmed.
Recommendation: (a). It is what Facebook says of its graph store: losing consistency is a lesser evil than losing availability [10]. When the store that records deletes is itself down, nothing new is confirmed, so the last known state is still right; (a) only bites when the store works and the news of it doesn't get out.
Asked: 12/29/26
Answer: "(a), and I take back 'except for visibility'. Two limits. It applies only when the fault reaches more than one zone, because a single cut-off zone can be treated as a lost one (2.8). And the exception in 2.5 still holds: a feed that hasn't heard of an unfriending must not show posts made after it. The price is that new posts may stop too, so the feed freezes instead of going wrong. Real user should confirm." Basis: [10], judgment. Confidence: medium. (12/29/26)

### 2.7
Question: The part that gets new posts to feeds stops, or falls behind, for an hour. What do readers see, and can people still post?
Default: feeds still load inside NFR1 with the posts they have, as an exception to NFR2, until delivery catches up; people can still post, and see their own post at once. How long catching up takes is the design's to say.
Asked: 12/29/26
Answer: "default, for a fault and not for load (clash G). Removals still meet NFR3 while posts are late, and a post deleted while it waits never appears. Leave catch-up to the design, with a default of one hour: an hour's backlog at peak is 36.7B copies, which takes two hours to clear on the spare capacity of an average hour, so a design that copies has to plan for it." Basis: arithmetic. Confidence: medium. (12/29/26)
Revised by: 3.1

### 2.8
Question: A zone is lost at peak. What must still work?
Default: every call works again within 1 minute, with feeds back inside NFR1 at full load. That costs about half as much capacity again, because with three zones any two must carry the peak. A minute of errors for part of the readers is allowed, a blank feed never is: a feed that can't be read says so.
Asked: 12/29/26
Answer: "default, plus a monthly number. 99.99% of feed pages load over a month (guess), about 4 minutes of full outage. A page that leaves out an author it couldn't reach counts as failed. AWS commits to 99.99% for servers spread over two or more zones of one region [16], so it's ambitious but not absurd. Posts may also run late during the minute of the zone loss." Basis: [16], arithmetic, judgment. Confidence: medium. (12/29/26)
Revised by: 3.2

### 2.9
Question: What does "accepted" mean in the durability row, and does it cover more than posts? A lost delete brings a post back, and a lost unfriending brings an ex-friend back.
Default: from the moment the caller gets a success, a post, a delete, a friendship change or a follow survives the loss of any one machine or zone.
Asked: 12/29/26
Answer: "default. The stored feeds themselves aren't covered: they can be lost if they can be rebuilt from posts, friendships and follows." Basis: judgment. Confidence: high. (12/29/26)

### 2.10
Question: A request times out and is sent again, perhaps late. You raised the double post. There are two worse ones: a repeated publish arrives after the author has deleted the post, and brings it back; a repeated "add friend" arrives after an unfriending, and restores the friendship. Does one row cover all of them?
Default: yes. "A request is repeated, even late: it never makes a second post, and never undoes a newer delete, unfriending or unfollow."
Asked: 12/29/26
Answer: "one row, worded the other way round. Yours misses a repeated unfollow that arrives after the person has followed again. Say 'the outcome is as if only the first had arrived'. Leave how late a repeat can be to the design, default 24 hours (guess), so it doesn't have to remember every request forever." Basis: judgment. Confidence: high. (12/29/26)

### 2.11
Question: How old can a post in the newest 500 be? For the average reader, 3.5 days. For someone with 10 friends and no Pages, about a year: 10 friends at 0.2 posts a day, 69% of them daily users, is 1.4 posts a day. So a design that keeps only the last 30 days of posts within reach breaks FR2 for exactly the people whose feeds are quietest. Do we mean that?
Options: (a) yes, the newest 500 whatever their age: costs reaching posts of any age, though only for readers with few authors; (b) the newest 500 no older than 30 days: costs the quiet reader most of their feed, 41 posts instead of 500, and buys a store of recent posts, about 20 TB, that is all a feed ever needs.
Recommendation: (b), written as "the newest 500 posts of the last 30 days". A feed is for what is new, and the older posts are still kept.
Asked: 12/29/26
Answer: "(b), you've convinced me. Newest first already says a feed is for what is new, the older posts are still kept, and one bounded store is a real simplification. The price is a nearly empty feed for someone with fewer than about 5 friends and no Pages (5 x 0.138 x 30 = 21 posts, one page). The app should then say there is nothing newer, not look broken. Real user should confirm." Basis: arithmetic. Confidence: medium. (12/29/26)

### 2.12
Question: Does the most-read post need a row? A post from the largest Page is on up to 6.7% of feed pages, about 62,000 loads a second. That is a lot for one record, but one machine serving small records from memory can do about that (from memory), and it already counts in NFR1's 99%, since slow loads of it would be 6.7% of all.
Default: no row. The design says how it serves it.
Asked: 12/29/26
Answer: "default, no row. The post is on 6.7% of pages, so NFR1's 99% can't be met while it is slow." Basis: arithmetic. Confidence: high. One more on NFR2: if you add a percentage, count feed pages, not posts. The ten largest Pages make about 20 of 646M posts a day, so "99% of posts within a minute" passes with every one of them late. (12/29/26)

## Round 3 of 3: Trade-offs and walk-back

The draft now holds the rows of round 2, inside a size limit set on 12/29/26: at most 550 words over all rows, 45 a row, and 130 for the Problem Statement.

### 3.1
Question: EC3 promises that people can still publish when a fault keeps news from the feeds in more than one zone. One such fault is a network split that leaves each zone alone. NFR4 then forbids confirming a post, since it can't be stored in a second zone. So as worded, EC3 and NFR4 can't both hold. Which gives?
Options: (a) EC3 covers only a stop of delivery: storing works, and what stops is getting posts and removals from there to the feeds; costs a doc that says nothing of a split between all zones, though one zone cut off is still a lost zone (NFR5); (b) EC3 covers every fault, and publishing may stop in it: costs the promise that forces publishing not to wait for delivery; (c) every fault, and publishing goes on: costs NFR4, since a confirmed post could be lost with its zone.
Recommendation: (a). A stopped delivery is the common fault, and the one that separates a design where publishing waits for delivery from one where it doesn't.
Asked: 12/29/26
Answer: "(a). Good catch, and it's my row. EC3 should say that storing still works. For a split that leaves every zone alone, put a default on the design's list: publishing is refused and feeds keep loading, because losing an accepted post is fatal and a refused one is only annoying." Basis: NFR4 against EC3, judgment. Confidence: high. (12/29/26)

### 3.2
Question: You had NFR5 count a page that leaves out an author it couldn't reach as failed. I left that out. NFR2 already says that a page loaded more than 1 minute after a post shows it, with no share of pages excused, so a page that quietly drops a slow author's posts breaks NFR2. Is NFR2 meant to be that strict?
Options: (a) yes, no share is excused outside NFR5's minute and EC3: costs a bar that one late post in a billion breaks, so the design has to repair late deliveries and not only make them rare; (b) 99.9% of feed pages: costs 40 million pages a day with something missing, which may be the same people's every time, and lets a design drop slow authors after all.
Recommendation: (a), without your clause in NFR5.
Asked: 12/29/26
Answer: "neither. Put it inside NFR5's 99.99%. Under (a), an error page is allowed 0.01% of the time, but a page with 387 of 388 authors is never allowed. That pushes a design to show an error where a nearly full feed would be better. So make it one budget: 99.99% of feed pages load with everything NFR2 promises. It doesn't let a design drop slow authors to meet 500 ms. That would have to happen on about 1% of pages, 100 times the budget. It still forces repair or very reliable delivery. With 20 posts a page, it allows about 5 missing deliveries in a million. The cost is up to 4M incomplete pages a day, against 40M under (b), and they could be the same people's each time." Basis: arithmetic. Confidence: high on the flaw in (a), medium on the number. (12/29/26)

### 3.3
Question: While EC3 lasts, feeds show old posts. Do those pages count as loaded in NFR5's 99.99%? If not, an hour of EC3 spends 14 months of the 4.3 minutes a month that 99.99% allows.
Default: yes, they count as loaded. EC3 has no time limit, and an alert for it is left to the design.
Asked: 12/29/26
Answer: "yes, they count as loaded. EC3 is an exception to NFR2, so those pages aren't missing anything promised. But with no limit at all, a feed that freezes for hours every day passes every row. Add a default to the design's list: at most one hour of EC3 a month (guess), with an alert when it starts." Basis: arithmetic (60 / 4.3 = 14 months is right), judgment. Confidence: medium. (12/29/26)

### 3.4
Question: Two limits of yours went into rows and not to the design's list, because a row without them would promise more than you meant: "for an hour after opening the feed" in EC2, and "within a day" in EC5. Agreed?
Default: yes.
Asked: 12/29/26
Answer: "yes to both." Basis: judgment. Confidence: high. (12/29/26)

### 3.5
Question: EC4 said "never", but FR3 brings a friend's older posts back when two people become friends again. I added "unless they become friends again". And the fifty largest Pages have 4.8 billion followers between them by [8], not 3.9, so EC1 is 80 million copies a second for a design that copies, 8 times its normal peak and on top of it. Do both still say what you meant?
Default: yes.
Asked: 12/29/26
Answer: "yes to both. I said 'at least 3.9 billion', so 4.8 from the table fits, and 4.8B / 60 = 80M copies a second is right. 'Unless they become friends again' is what FR3 already promises." Basis: arithmetic; I took your sum of [8] without redoing it. Confidence: high. (12/29/26)

### 3.6
Question: Walk-back. Read the rows of `requirements.md` as they stand. Does each say what you meant, and could you mark each one pass or fail? These go to the design, each with its default: the longest post, and links in it (a post averages 1 KB for sizing); how many posts a page holds (20); a time limit on publishing and the other calls (99% within 500 ms); how soon delivery catches up after EC3 (one hour); how the most-read post is served, about 62,000 loads a second; what the app says when a feed can't be read and when there is nothing newer (two different messages); two posts with the same time; what happens to a request past the limits of 6,000 friends and 5,000 Pages (refused).
Default: yes to all.
Asked: 12/29/26
Answer: "Yes to the design's list, with the additions below." FR2, FR3, FR4, NFR2, NFR3, EC2, EC4 and EC5 pass their tests as worded, NFR2 with 3.2's change, which NFR5 makes. The changes: FR1, "'goes to the feeds' suggests copying. Say 'appears in'"; NFR1, "'people back after 30 days' lets a slow first page hide among the fast ones after it"; NFR4, "'a follow' leaves out an unfollow, and losing one brings a Page back"; NFR5, "it counts only feed pages, so publishing could be down for hours a month and pass"; EC1, "it protects NFR2 only, so every feed could slow to 5 seconds and pass"; EC3, 3.1, and "someone who deletes a post would still see it in their own feed for as long as the fault lasts". For the design's list: "A page that takes longer than 5 seconds counts as failed (guess). Otherwise 1% of pages could take 30 seconds and still 'load'", and "One fault at a time. EC1's burst during a lost zone isn't promised." Basis: reading the rows against each other, arithmetic. Confidence: high on NFR4, NFR5, EC1 and EC3; medium on the rest. (12/29/26)

### 3.7
Question: Is there anything else: a constraint, a fear, a caller, or a promise already made that no row mentions?
Asked: 12/29/26
Answer: "nothing that needs a row. One warning: NFR and EC are both full, so anything the design loop adds has to replace something. I'd give up EC2 first, because a repeated post while scrolling is annoying and every other edge case is worse. The deadline and the Rust crate from F4 are still open." Basis: judgment. Confidence: medium. (12/29/26)

## Decomposition

### D1
Question: Is this one piece? Publishing, friendships, removals and feeds share the same data, and the hard question, what is done when someone posts and what when someone opens the app, runs through all of them.
Default: one piece, `news-feed`, route `design`, handed to `/new-design news-feed`.
Asked: 12/29/26
Answer: "yes, one piece, route `design`. Splitting it would put the post-time and open-time work in different docs, and that split is the question the review is about." Basis: judgment. Confidence: high. (12/29/26)

## Sweep

A fresh reader read the doc, and every row was then checked against every other, the boundary and the evidence. Wording was fixed. These are the points that needed a decision.

### S1
Question: C15. EC3 lets feeds load with old data for as long as a fault lasts, but it named only NFR2 and NFR3 as the rows it excepts. NFR5 allows 0.01% of a month's pages to miss NFR2, about 4 minutes. So an hour of EC3 follows EC3 and breaks NFR5. You said in 3.3 that those pages count as loaded.
Default: EC3 names NFR5 too, as the doc now says.
Asked: 12/29/26
Answer: "default. Naming NFR5 excuses late pages, not failed ones, because EC3 itself still promises that feeds keep loading. One more row belongs on that list, EC2: see S5." Basis: 3.3, reading the rows. Confidence: high. (12/29/26)

### S2
Question: C16. NFR3 had no exception for a lost zone, while NFR5 said NFR1 to NFR3 "hold again within 1 minute", and the reader couldn't tell whether calls may fail in that minute. You allowed both in 2.8.
Default: NFR5 now says that calls may fail and NFR1 to NFR3 lapse for at most 1 minute. It also says "lost or cut off", so that a fault in one zone alone falls under NFR5 and not under EC3 (2.6).
Asked: 12/29/26
Answer: "default. It allows a little more than I did in 2.8, where errors hit only part of the readers: now every call may fail for that minute. I accept that. A full minute at peak is about 0.005% of a month's calls (1 of 43,200 minutes, at twice the average load), so it fits inside NFR5's 0.01%." Basis: 2.8, arithmetic. Confidence: high. (12/29/26)

### S3
Question: C17. NFR2 spoke of any page loaded more than 1 minute after a post, but someone on page five won't see a post that belongs at the top, and EC2 says they shouldn't.
Options: (a) NFR2 speaks of a feed opened more than 1 minute after the change, as the doc now says: costs nothing you asked for, since new posts show after a refresh (1.7); (b) keep "page loaded" and name EC2 as the exception: costs a longer row.
Recommendation: (a).
Asked: 12/29/26
Answer: "(a). Record that a refresh counts as opening the feed, or a design could leave someone on this morning's feed all day and pass. NFR3 is right to keep saying 'pages loaded', because a removal has to take effect while someone scrolls." Basis: 1.7, EC2. Confidence: high. (12/29/26)

### S4
Question: Two gaps. G1: nothing said what happens when someone closes their account or a Page is taken down for good. G2: EC3 spoke of "posts or removals", which leaves new friendships and follows to meet their minute while everything else is late.
Default: G1, out of scope, inside "accounts and sign-in"; the person's posts would go by the same delete. G2, EC3 now says "changes", which covers them all.
Asked: 12/29/26
Answer: "default for both. On G2, someone who follows a Page during EC3 may not see its posts until the fault ends. That is annoying, not fatal." Basis: judgment. Confidence: high. (12/29/26)

### S5
Question: The final walk. Read `requirements.md` once more: is any row not what you meant, and is there one that a design could pass while a person would call the result broken?
Default: no.
Asked: 12/29/26
Answer: "One row to change, EC3, and one suggestion for the Problem Statement. Every other row says what I meant." NFR5 with EC3, NFR3 with EC4, NFR4 with EC3, and EC1 with NFR5 all hold. EC2 with EC3 doesn't: "During the fault, zones can stop at different times. Say one zone's feeds stop at 12:00 and another's at 12:30. Someone gets page one from the second zone, down to 12:10, then page two from the first, and the posts from 12:00 to 12:10 are missing. EC2 forbids that and EC3 doesn't excuse it. A gap while scrolling is only annoying, so excuse it." For the record: a design could miss EC1 completely for two minutes inside NFR5's 0.01%, so "EC1 is judged on its own pages and can't draw on that allowance". For the Problem Statement: "The choice between copying and gathering can't be sized from the doc alone, because the 144 new posts a day in an average feed appears nowhere in it", and "'out of 3 billion' also needs 'a month'". Basis: reading the rows against each other, arithmetic. Confidence: high on EC3 and the Problem Statement, medium on the EC1 note. (12/29/26)

## Sign-off

On 12/29/26 the user left the design's shaping questions to the persona. So the persona's choices stand as its own call, made at the user's request; they are still not the user's answers. SO1 to SO3 were asked while the user was still to sign.

### SO1
Question: With the shaping questions now yours to call, do 1.1 (newest first) and 1.2 (Pages with no limit on followers) stand? And which choices, at most five, would change the system most, so that the user should know them when signing? State each as a decision, with what the other choice would have meant.
Asked: 12/29/26
Answer: "Both stand. Nothing in the finished doc speaks against either. Newest first fits it well: at 144 new posts a day and 10 opens, about 14 are new at each open, less than one page, and EC2 can promise steady paging without remembering a ranked order. Without large Pages, EC1 goes and the review loses its hardest question." The five decisions to know, in order: newest first; Pages with any number of followers; one region; the load; and old data over no feed when a fault keeps changes from the feeds. They open the scoping record's Open questions table, each with what the other choice would have meant. "Two facts from F4 are not mine to call: whether there is a deadline, and whether a Rust crate follows. The doc assumes neither." Basis: the doc's rows, 1.1, 1.2, arithmetic. Confidence: high on 1.2, medium on 1.1, low on the load numbers. (12/29/26)

### SO2
Question: C19. A second fresh reader read the doc and found no two rows that can't both hold. One place is left where EC2 is too strict. In the minute after a zone is lost, someone's next page may come from another zone, whose feed is a little behind, and miss a post they would have had. NFR5 let NFR1 to NFR3 lapse in that minute, but not EC2. You settled the same case for EC3 in S5.
Default: NFR5 now names EC2 as well. EC4 and EC5 have no such exception and hold through that minute. "At peak" is gone from the row, because NFR1, which has to hold again after the minute, already names the peak.
Asked: 12/29/26
Answer: "Default. EC4 and EC5 can hold through that minute because calls may fail in it: a design that can't check an unfriending or a repeated request can refuse, and lose only a call. Dropping 'at peak' is right, since a lost zone must be survivable at any hour and NFR1 already names the peak." Basis: NFR5 against EC2, EC4 and EC5. Confidence: high. (12/29/26)

### SO3
Question: The rows changed once more, in wording: NFR1 ("both limits"), NFR2 ("or refreshed"), EC2 ("had reached it by then"), EC3 ("two or more zones", "NFR5's count", and publishing works for Pages too), EC4 ("once that is confirmed") and EC5 ("the same request arrives again"). Do they all still say what you meant? The minute after a lost zone counts against NFR5's 0.01%, and pages served during EC3 don't.
Default: yes.
Asked: 12/29/26
Answer: "Yes, except EC2. 'By then' can be read as the end of the hour, which would mean showing posts that arrive during the scroll, the opposite of what we agreed in 1.7. Say 'when it opened'." The counting is right, "with one line to record: EC3 excuses pages that load with old data, but a page that fails to load during EC3 still counts against the 0.01%". And "NFR3 has no 0.01% allowance, and that is deliberate. If a page can't meet NFR3 outside EC3 and the lost-zone minute, it should fail and count against NFR5, because showing a post someone took back is worse than an error." Basis: 1.7, S1, F5. Confidence: high on EC2, medium on the NFR3 note. (12/29/26)

A third fresh reader, the last one the process allows, found no contradiction that blocks a build. What it raised is SO4 and SO5. Later on 12/29/26 the user also left the signing of this doc to the persona, in these words: "let the persona sign the requierments too". So SO6 asks the persona for it. Nothing here means that the user has read or approved the doc.

### SO4
Question: C20. EC2 promises that someone paging back misses no post, while FR2 lets the feed end after the newest 500, and posts that arrive meanwhile push others off that end. You settled this in 1.6, "counted from when they opened the feed", and a later rewording lost it. And "the same request" in EC5 can be read as the same content, so that posting the same text twice on purpose would be swallowed, or as "only the first counts", so that resending a failed request fails too.
Default: FR2 now ends "after the 500 that were newest when it opened", and EC2 speaks of "FR2's posts". EC5 now says that a client resends a request and it takes effect at most once, while the same text in a new request is a new post.
Asked: 12/30/26
Answer: "Yes for FR2 and EC2, no for EC5. FR2's end is now fixed when the feed opens, so posts arriving later can't push anything off it, and EC2 promises only what FR2 covers." On EC5: "'Takes effect at most once' includes never. A design that refuses every resend of a request whose first try failed passes the row, while the person's post never gets published. Say it outright." The row now has the persona's wording. Basis: 1.6, 1.7, reading the rows. Confidence: high. (12/30/26)

### SO5
Question: Four smaller points. (a) FR3 never said that both people must agree, or where; (b) no row gave the size of a page, so 930,000 pages a second couldn't be turned into posts read; (c) which readers EC3 covers, for how long, and whether "storing works" includes reading; (d) whether NFR3's "at once" covers every device of the person who made the change.
Default: (a) and (b) are in the rows now: "who have agreed elsewhere" in FR3, and pages of 20 posts in NFR1. (c) and (d) go to the design's list: EC3 covers every reader whose feed is in a zone the changes don't reach, for an hour a month as you said in 3.3, and storage can be both written and read; "at once" covers any device.
Asked: 12/30/26
Answer: "Yes to all four. On (b), 20 posts a page is now in a row, so take the page size off the design's list, or the record says two things. On (d), any device is right: someone who deletes on the phone and looks on the laptop expects it gone." Basis: judgment. Confidence: high. (12/30/26)

### SO6
Question: Do you sign the doc as it stands, in the user's place and at the user's request? The three highest risks, as the interviewer ranks them: (1) the user means the ranked Home feed by "FB News Feed", and not a newest-first one: then FR2, NFR2 and EC2 are wrong, and the design has no step or time for scoring; (2) the load is a guess: if people follow far more Pages, or Pages post far more, the split between copying and gathering that the RFC defends sits in the wrong place, and if far less, EC1 is all that still forces a split; (3) one region is wrong for 2 billion people spread over the world: then the "at once" and 10-second promises, and what "confirmed" means, have to be worked out again across regions. The five decisions that would change the system most are the ones in SO1.
Options: sign; or name what stops you.
Asked: 12/30/26
Answer: "Not signed." EC5 stopped it (SO4), and two one-word fixes came along: EC1, "'4.8 billion followers' is more people than the doc says exist", since it counts a person once for each Page they follow, so "follows"; and NFR1, "'posts' means two things in one line", so "new posts". Of the risks, it puts one region second and the load third: "If that is wrong, the line between copying and gathering moves and the hardware bill changes, but the rows still stand." It checked every row, and sketched one design that meets them all, with everything up, in the minute after a lost zone, and during EC3. "One sentence from them on the first risk, before the design starts, would be worth more than my signature. That is advice, not a condition." Basis: SO1, reading each row as an opponent, arithmetic. Confidence: medium. (12/30/26)

### SO7
Question: The three rows now carry your exact wording, and nothing else in `requirements.md` has changed since you read it. Do you sign it as it stands, in the user's place and at the user's request?
Options: sign; or name what stops you.
Asked: 12/30/26
Answer: Signed, by the persona, in the user's place and at the user's request. "I did not hear it from the user directly. The user has not read or approved this doc, and this signature must not be cited as if they had." It covers the Problem Statement and the 14 rows as they stood on disk, which the persona compared with the version it had refused: "Any change to the Problem Statement or a row is an amendment and needs a new signature." What it doesn't settle: "The numbers marked 'assumed' are still guesses. Signing makes them the numbers to design for, not facts"; the three risks stand; and whether there is a deadline, and whether a Rust crate follows, are still the user's to answer. (12/30/26)
