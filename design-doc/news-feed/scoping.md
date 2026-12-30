# Scoping record: News Feed

Mode: interview
Origin: scope-problem 12/29/26
Frame: 12/29/26
Grounded: 12/29/26
Exit check: 12/29/26, not offered
Covered: 12/29/26
Decomposed: 12/29/26
Reader test: 12/29/26
Swept: 12/29/26
Humanized: 12/29/26
Final check: 12/30/26, capped after two runs

The interview's answers come from a persona, at the user's request on 12/29/26, and are not the user's approval. On the same day the user left the design's shaping questions to the persona to call, so its choices, newest first and Pages with no follower limit among them, are the persona's decisions, made at the user's request, not the user's own answers. Later that day the user left the signing to the persona too, in the words "let the persona sign the requierments too", passed on to the interviewer. The persona refused once, over EC5, and signed on 12/30/26 (SO6, SO7). The user has not read or approved the doc.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: the order of the feed, how big an audience can be, what callers do, the boundary | done |
| 2 | Scale, failure and correctness: the done checks with a load, a latency, a delay or an outage in them | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases that make the cut, then the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system (F8) | |
| The null option | settled: without a feed, a person visits each author in turn, 388 on average (F7); neither way of building feeds is said to fail (F6, F7) | Problem Statement |
| Who it serves | settled: readers, people and Pages who post (F2) | Problem Statement; FR1 to FR4 |
| Done means | settled: each frame check has a row (F3) | NFR1, NFR2, NFR4, EC1 |
| Scale | settled (F7, 2.1); the figures are guesses for the user to confirm | NFR1; Problem Statement |
| Correctness bar | settled: how late a post, a friendship or a removal may be, and what a confirmed change survives (1.5, 2.5, 2.9, 2.10) | NFR2, NFR3, NFR4, EC2, EC4, EC5 |
| Failure behavior | settled: feeds go on with old data when delivery stops, and a lost zone is over in 1 minute (2.6, 2.7, 2.8) | NFR5, EC3 |
| The boundary | settled (1.3, 1.9, 2.2) | `Out of scope:` line |
| Imposed constraints | settled: none beyond the five-row caps and interview size (F4) | |
| Operations | collapsed: left to the RFC's Failure Modes (F8); default metrics are p99 latency and failed pages, and the delay from a post or a removal to the feeds, with an alert when it passes its bar | |
| Existing state | collapsed: greenfield, with people, friendships and follows loaded in bulk and no old posts (F8) | |
| Blast radius | collapsed: greenfield; the callers are the app and website, used by people and by those who run Pages (F8) | |

Left to the design, by the answer that says so, each with its default:

- the longest post, and links in it (1.8, 3.6): a post averages 1 KB for sizing
- a time limit on publishing and the other calls (3.6): 99% within 500 ms at the server
- when a slow page counts as failed (3.6): after 5 seconds
- how soon delivery catches up after a stop (2.7): one hour; how much of EC3 is acceptable (3.3): one hour a month, with an alert when it starts
- a split that leaves every zone alone (3.1): publishing is refused, and feeds keep loading
- two faults at once, such as EC1's burst while a zone is lost (3.6): not promised
- what NFR5's 0.01% may be spent on (S5, SO3): the minute after a lost zone counts, and so does a page that fails to load during EC3; a page that loads with old data during EC3 doesn't; EC1 is judged on its own pages
- a page that can't meet NFR3, outside EC3 and the lost-zone minute (SO3): it fails and counts against NFR5, because showing a post someone took back is worse than an error
- how long a feed stays open without a refresh (S3): a refresh counts as opening it, so nobody is left on this morning's feed
- which readers EC3 covers, and what "storing works" means (SO5): every reader whose feed is in a zone the changes don't reach, and storage can be both written and read
- what NFR3's "at once" covers (SO5): every device of the person who made the change
- when the app stops resending a request (SO6): once the person has done something newer to the same friend or Page, or a lost "follow", resent after an unfollow, would bring the Page back
- how the most-read post is served, about 62,000 loads a second (2.12)
- what the app says when a feed can't be read, and when there is nothing newer (2.11, 3.6): two different messages, never a blank page
- two posts with the same time (3.6): any fixed order
- whoever posts or deletes as a Page (C3): no promise that they see it at once in a feed
- what tells a repeated request from a new one (EC5, both readers), and what the app gets back for it
- what a new friendship or follow does to a feed someone is scrolling (reader test): it shows after a refresh
- how many deletes, friendships and follows a second (both readers): not estimated, and assumed small next to posts
- a request past 6,000 friends or 5,000 Pages (3.6): refused
- feeds stored in advance may be lost if they can be rebuilt from posts, friendships and follows (2.9)

Agreed, with no row of its own: this system records friendships and follows itself, and a friendship arrives already accepted by both (1.4); a person's posts reach only their friends, so there is no audience setting, and someone who wants a public following runs a Page (1.3); a moderator's takedown would use the same delete (1.9); posts older than a feed reaches are kept, and found elsewhere in the app (1.9, 2.11); a crowd opening the app at the same moment, beyond NFR1's peak, is not promised (2.1).

## Evidence

Pages were read on 12/29/26. [1] to [16] are the persona's own numbers for its sources.

- [1] [FB News Feed problem breakdown](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-news-feed), Hello Interview
- [2] [How machine learning powers Facebook's News Feed ranking algorithm](https://engineering.fb.com/2021/01/26/ml-applications/news-feed-ranking/), Meta Engineering, 2021
- [3] [Serving Facebook Multifeed](https://engineering.fb.com/2015/03/10/production-engineering/serving-facebook-multifeed-efficiency-performance-gains-through-redesign/), Meta Engineering, 2015
- [4] [The Architecture Twitter Uses to Deal with 150M Active Users](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/), High Scalability, 2013
- [5] [Meta's results for the fourth quarter of 2023](https://investor.atmeta.com/investor-news/press-release-details/2024/Meta-Reports-Fourth-Quarter-and-Full-Year-2023-Results-Initiates-Quarterly-Dividend/default.aspx)
- [6] [Friend request limits](https://www.facebook.com/help/211926158839933), Facebook Help Center
- [7] [What people like and dislike about Facebook](https://www.pewresearch.org/short-reads/2014/02/03/what-people-like-dislike-about-facebook/), Pew Research Center, 2014
- [8] [List of most-followed Facebook pages](https://en.wikipedia.org/wiki/List_of_most-followed_Facebook_pages), Wikipedia, figures as of 08/28/26
- [9] [Facebook's new 'Feeds' tab chronologically displays posts](https://techcrunch.com/2022/07/21/facebooks-feed-tab-chronologically-displays-posts-from-friends/), TechCrunch, 2022
- [10] [TAO: The power of the graph](https://engineering.fb.com/2013/06/25/core-infra/tao-the-power-of-the-graph/), Meta Engineering, 2013
- [11] [2026 social media industry benchmark report](https://www.quid.com/knowledge-hub/resource-library/blog/2026-social-media-industry-benchmark-report), Quid
- [12] [Social media benchmarks](https://buffer.com/resources/social-media-benchmarks), Buffer, 2026
- [13] [Social media benchmarks by industry](https://blog.hootsuite.com/social-media-benchmarks/), Hootsuite, 2026
- [14] [3 Facebook limitations](https://www.searchenginejournal.com/3-facebook-limitations-you-as-a-marketer-should-be-aware-of/23469/), Search Engine Journal, 2010
- [15] [New enemies](https://authzed.com/blog/new-enemies), AuthZed, 2021, which quotes Google's Zanzibar paper. The paper itself was not read
- [16] [AWS compute service level agreement](https://aws.amazon.com/compute/sla/), Amazon Web Services

| Claim | Source | Label |
| --- | --- | --- |
| [1]'s core requirements are creating posts, following people, a feed in newest-first order, and paging through it. It puts likes, comments and restricted visibility out of scope, and doesn't list deleting a post; it calls unfollowing out of scope | [1] | observed |
| [1]'s bars are 2 billion users, posting and viewing under 500 ms (no percentile given), up to 1 minute of staleness, and no limit on follows or followers | [1] | observed |
| [1] keeps about 200 posts per person, and says most systems don't support paging 100 pages back | [1] | observed |
| [1]'s recommended answer builds most feeds when a post is made and merges the most-followed accounts in when a feed is read | [1] | observed |
| Facebook's Home feed is ranked per person when the app is opened: more than 1,000 posts a user a day from friends, Groups and Pages, cut to about 500 that are scored in full | [2] | observed |
| Facebook gathers a feed when it is opened: an aggregator asks 20 in-memory leaf servers, which together hold the index of recent actions for all users | [3] | observed |
| A request from a user with many friends caused CPU spikes that could destabilize a whole replica in Facebook's older feed servers | [3] | observed |
| Twitter copied each tweet into its followers' timelines: 30 billion deliveries a day, 3.5 s at p50 to reach 1 million followers and up to 5 minutes at p99, for 150M active users; replies were seen before the tweets they answered | [4] | observed |
| Twitter stopped copying the tweets of its most-followed users and merged them in when a timeline was read | [4] | observed |
| Twitter kept 800 entries a timeline, and none in memory for people who hadn't logged in for 30 days, whose timelines were rebuilt on their return | [4] | observed |
| Facebook had 2.11B daily and 3.07B monthly users in December 2023 | [5] | observed |
| A person can have up to 6,000 friends, and more with pro mode. [1] says 5,000 | [6], [1] | observed |
| US adult users in 2014 had 338 friends on average, 200 at the median; 10% updated their status daily | [7] | observed |
| Netflix has 205M followers, the most of any Page; the ten largest have about 1.5 billion followers between them, the fifty largest 4.8 billion, and the 50th has 60M | [8]; the sums are arithmetic | observed |
| The "new enemy" problem: old access rules applied to new content, such as a post made after someone's access was taken away | [15] | observed |
| AWS commits to 99.99% a month for servers spread over two or more zones of one region | [16] | observed |
| Facebook has a separate Feeds tab in chronological order; the app opens on the ranked Home tab | [9] | observed |
| Facebook chose eventual consistency for its social graph store, because "losing consistency is a lesser evil than losing availability", and "tries hard" to let people see their own updates | [10] | observed |
| 10 opens a day and 2 pages an open, so 40 billion page loads a day, and a peak of twice the average: 930,000 a second | the persona | assumed |
| 0.2 posts a day from each daily person: 400M a day, 9,300 a second at peak. Posts by Pages are not in it | the persona | assumed |
| Brands post on Facebook 3.0 times a week at the median across industries [11], 35 times a month [12], or 4.8 to 16.1 times a week by industry [13], so 0.4 to 2.3 a day | [11], [12], [13] | observed |
| A person could like at most 5,000 Pages in 2010 | [14] | observed |
| A person follows 50 Pages, each posting twice a day, and at most 5,000 Pages (F7, 1.2) | the persona | assumed |
| 15,000 posts a second at peak, 5,700 of them by Pages, which fits Pages with about 1,200 followers on average (F7) | arithmetic on the row above | inferred |
| 144 new posts a day in an average feed, 100 of them from Pages. Copying every post to every feed is 442 billion copies a day, 10.2 million a second at peak. Twitter's 2013 deliveries come to 200 a user a day, so the size is right | arithmetic; [4] | inferred |
| An average person has 388 authors, 338 friends and 50 Pages, and the most anyone can have is 11,000 | arithmetic on [6], [7] and the guesses above | inferred |
| The fifty largest Pages posting in the same minute is 80 million copies a second for a design that copies, 8 times its normal peak. The ten largest alone are 25 million (2.4) | arithmetic on [8] | inferred |
| If the 1 billion people who come monthly but not daily each return every 15 days, they make 0.3% of opens, so a p99 over all pages can't see them (2.3) | arithmetic on [5]; the 15 days are the interviewer's guess | inferred |
| Removals checked on every page mean 18.5 million posts a second at peak, at 20 posts a page (2.5) | arithmetic | inferred |
| Posts of the last 30 days are about 20 TB; all posts are about 236 TB a year (2.11) | arithmetic, at 1 KB a post | inferred |
| Someone with 10 friends and no Pages gets 1.4 posts a day, so 500 posts are about a year (2.11) | arithmetic: 10 x 0.2 x 69% daily | inferred |
| An hour's backlog at peak is 36.7 billion copies, two hours' work for the spare capacity of an average hour (2.7) | arithmetic | inferred |
| A reader on another continent adds 100 to 300 ms of network time (2.2); one machine can serve about 62,000 small records a second from memory (2.12) | from memory, not read | assumed |
| 135 billion copies a day, 3.1 million a second at peak, if each person's post were copied to 338 friends. That is 44 posts a day for each of the 3.07B monthly users, which is the persona's 45 | arithmetic on the two rows above, [5] and [7] | inferred |
| One post to 205M followers in 1 minute is 3.4 million copies a second, about as much as all friends' posts together at peak, or a third of all copies | arithmetic on [8] | inferred |
| Asking for each friend's posts separately on every page load is 313 million lookups a second. [3] shows it can be done with 20 requests a load instead, so gathering at read time is costly, not impossible | arithmetic on [7]; [3] | inferred |
| At 20 posts a page and 1 KB a post, feeds send about 150 Gbit a second at peak, and people's posts take about 146 TB a year | arithmetic; the 20 and the 1 KB are the interviewer's guesses | inferred |
| A post by a 205M-follower Page is on about 6.7% of feeds, so up to about 62,000 loads a second read the same post | arithmetic on [5] and [8], if its followers load like everyone else | inferred |
| This repo has no concept note or design on feeds or fan-out. Its closest notes are on hot rows, which no way of splitting tables spreads, and on session guarantees when reading from replicas | `concepts/database-types.md:67`, `concepts/follower-reads.md:33` | observed |

## Open questions

The persona called these on 12/29/26, at the user's request, so they are decided. The first five would change the system most, and are the ones for the user to know: each gives the decision, and what the other choice would have meant. The smaller ones after them stay as defaults. Only the last is open.

| Question | Owner | Default |
| --- | --- | --- |
| **The order of posts (1.1).** Ranking by relevance would have been closer to Facebook's Home tab, but adds a scoring step to every open, makes paging remember an order, and changes what "fresh" means | the persona's call; the user should know it | Newest first |
| **Large Pages (1.2).** With friends only, one post would reach at most 6,000 feeds, copying it to each would always work, and the hardest part of the problem would be gone | the persona's call; the user should know it | A Page can have any number of followers, 205 million today |
| **One region (2.2).** Several regions would survive losing one and be faster for distant readers, but add copying between them and rework every "at once" promise | the persona's call; the user should know it | One region, and losing it is out of scope |
| **The load (F5, F7, 2.1).** Most of it is guessed. At five posts a day from each Page, an average feed would get 294 new posts a day, not 144, and copying them all would take about 21 million copies a second at peak, not 10.2 million | the persona's call; the user should know it | 2 billion people a day, 10 opens of 2 pages each, 50 followed Pages posting twice a day |
| **Old data over no feed (2.6).** The other choice was a blank feed for everyone behind the fault | the persona's call; the user should know it | When a fault keeps changes from the feeds, they keep loading, and may show a deleted post or an ex-friend's older ones until it ends |
| May a feed stop at 30 days (2.11)? Otherwise it has to reach posts of any age, and people with few friends get a fuller feed | the persona's call | Yes, or at the newest 500 posts if that is sooner |
| May a removal take 10 seconds to reach other people's feeds (2.5)? Never late means checking 18.5 million posts a second against the newest state | the persona's call | Yes; at once for the person who made it, and posts made after an unfriending never show |
| Do the heaviest readers, and people back after 30 days, get the same 500 ms (2.3)? | the persona's call | Yes: 2 seconds would let a design do less for them, at the cost of a second bar |
| Is EC1's burst the right test, the fifty largest Pages in the same minute (2.4)? With one Page, a design that copies every post passes with a third more machines | the persona's call | Yes; that they ever post in the same minute is a guess |
| Are 1 minute for a new post and 99.99% a month right (F3, 2.8, 3.2)? Seconds would make EC1 many times harder, and 99.9% would allow 43 minutes of outage a month | the persona's call | Yes |
| Is it right that nobody chooses who sees a post (1.3)? Facebook lets people choose; choosing would add a check of each post against each reader | the persona's call | Yes: a person's posts go to all their friends |
| Is there a deadline, and does a Rust crate follow the RFC (F4)? A crate would favor a smaller core | user | No deadline, and no crate assumed |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| news-feed | all | design | none | `/new-design news-feed` |

## Reader test

**12/29/26, phase 5.** A fresh reader with only the doc was asked ten builder's questions: what is in a feed, a new friendship, the load, a post by the largest Page, a delete and an unfriending, an hour without delivery, a lost zone, scrolling, a late retry, and three things that are out of scope.

- **Right:** all ten, each from the row meant to answer it. It would build a feed that copies ordinary posts and merges those of large Pages when a feed is read, and it noticed that the doc sets only the outcomes.
- **Contradictions:** EC3 lets feeds go stale for as long as a fault lasts, while NFR5's 99.99% allows about 4 minutes a month (C15). NFR3 has no exception for the minute after a lost zone (C16). By NFR2, page five would have to show a post that belongs at the top (C17).
- **Fixed as wording:** FR2, the feed may end after the newest 500 posts, but never reaches past 30 days; NFR1, 6,000 friends and 5,000 Pages are limits, and one reader can be at both; NFR2 and NFR3, the clock starts when the change is confirmed; NFR3, it covers pages loaded, not a page already on screen; EC1, every zone is up, since two faults at once were left out (3.6); EC2, "held" for "could show"; the Problem Statement, a source for the largest Page, and 3 billion people in all.
- **Left to the design:** what a new friendship does to a feed someone is scrolling, how a repeat is told from a new request, what the app gets back for it, and the rates of deletes, friendships and follows. They were already there: the page size, the longest post, two posts with the same time, and how soon feeds catch up.
- **For the user:** while EC3 lasts, a deleted post may stay visible with no limit in the doc. It is in the open questions.

**12/29/26, final check 1.** A second fresh reader, given only the doc's path, read the humanized text and described the same system.

- **Contradictions:** no two rows that can't both hold. NFR5's minute after a lost zone didn't name EC2 (C19).
- **Fixed as wording:** NFR1, both limits together; NFR2, a refresh counts as opening the feed; EC2, posts that had reached the feed when it opened; EC3, "two or more zones", what it excepts in NFR5, and publishing for Pages too; EC4, the order runs from the confirmation; EC5, it is the same request that comes again.
- **No change:** EC3 doesn't name FR1 to FR4, since NFR2 and NFR3 set their times. NFR3 has no 0.01% on purpose (SO3).
- **Left to the design:** what NFR5's 0.01% may be spent on, what identifies a repeat, someone who runs a Page, and the rates of the smaller calls. A design has to take a post out of up to 205 million feeds in 10 seconds (NFR3), which is as hard as EC1.

**12/29/26, final check 2, settled on 12/30/26.** A third fresh reader read the doc after C19. It found no contradiction that blocks a build.

- **Contradictions:** EC2 against FR2's end (C20), and two readings of EC5 (C21).
- **Now in the rows:** FR3, both people have agreed elsewhere; NFR1, a page is 20 posts.
- **Left to the design:** which readers EC3 covers and what "storing works" means, and that NFR3's "at once" covers every device.
- The process allows no further reader. The persona read the changed rows in full before it was asked to sign (SO6, SO7).

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | 1.5, NFR2, 1.6 | "What a full search would find at that moment" allows no delay and no limit, while NFR2 allows 1 minute and 1.6 stops at 500 posts | keep the search rule; or say how far behind each kind of change may be | A feed may be 1 minute behind on posts, new friends, follows and unfollows, and never on a person's own posts, deletes and unfriending (1.5); the last part is argued again in round 2 | 12/29/26 |
| C2 | 1.6, 1.7 | "The newest 500" moves while someone scrolls, so posts drop off the end that paging says can't be missed | a fixed end; or an end counted from the opening | At least the newest 500, counted from when the feed was opened (1.6) | 12/29/26 |
| C3 | NFR2, 1.4 | An author sees their post at once, but a Page has no feed to see it in | drop it; or limit it to people | People only | 12/29/26 |
| C4 | NFR4, FR4 | "Never lost" against an author's own delete | name the exception | Named in the row | 12/29/26 |
| C5 | NFR1 | 1% of pages may fail, 400 million a day, and a slow author may be left out, and the row still passes (2.8, clash E) | no row; or an availability bar | NFR5: 99.99% of feed pages load over a month | 12/29/26 |
| C6 | NFR3 at 10 seconds, F5 | Someone unfriends X, then posts about X: X could see it for 10 seconds (2.5, clash F) | no delay at all; or 10 seconds except for posts made after the unfriending | 10 seconds, with EC4 for the exception | 12/29/26 |
| C7 | F5's two fatal outcomes | When news of removals can't reach the feeds, a feed shows a post it shouldn't, or shows nothing | go on with old data; leave out what can't be checked, which is everything; or stop confirming removals (2.6) | Go on, as an exception to NFR3, and only for a fault in more than one zone | 12/29/26 |
| C8 | EC3, EC1 | An exception for delivery that "falls behind" would excuse a design that can't carry EC1's burst (2.7, clash G) | load counts as an excuse; or only a fault does | Only a fault | 12/29/26 |
| C9 | NFR2, F5 | Someone who unfollows a Page, refreshes and still sees it thinks it's broken (clash I) | 1 minute; or at once for the person who did it | At once, in NFR3, for unfollows too | 12/29/26 |
| C10 | EC1 | With the largest Page alone, a design that copies everything passes with a third more machines; with the ten largest, one passes that copies for the eleventh (2.4) | one Page; ten; or fifty | Fifty | 12/29/26 |
| C11 | FR2, the quiet reader | The newest 500 posts reach back a year for someone with 10 friends (2.11) | posts of any age; or the last 30 days | The last 30 days, or at least the newest 500 of them | 12/29/26 |
| C12 | EC3, NFR4 | A split that leaves every zone alone is a fault under EC3, where people can still publish, but NFR4 forbids confirming a post that no second zone holds (3.1) | EC3 covers only a stop of delivery; EC3 covers every fault and publishing may stop; or publishing goes on and NFR4 gives | Only a stop of delivery, while storing works | 12/29/26 |
| C13 | NFR2, NFR5 | An error page is allowed 0.01% of the time, but a page missing 1 of 388 authors never is, so a design would rather show an error (3.2) | no share excused; 99.9% of pages; or one budget for both | One budget: 99.99% of pages load with all that NFR2 promises | 12/29/26 |
| C14 | EC1, NFR1 | EC1 protected only NFR2, so every feed could slow down during the burst and the row still passed (3.6) | none open: NFR1 has no exception | EC1 names NFR1 to NFR3 | 12/29/26 |
| C15 | EC3, NFR5 | Feeds may be stale for as long as a fault lasts, while NFR5 lets 0.01% of a month's pages miss NFR2, about 4 minutes (reader test, S1) | none open: 3.3 had settled it | EC3 names NFR5 | 12/29/26 |
| C16 | NFR3, NFR5 | NFR3 had no exception for the minute after a lost zone, and it wasn't clear whether calls may fail in it (reader test, S2) | none open: 2.8 had settled it | In that minute calls may fail and NFR1 to NFR3 lapse; a zone that is cut off counts as lost | 12/29/26 |
| C17 | NFR2, EC2 | Any page loaded a minute after a post had to show it, also page five, where it doesn't belong (reader test, S3) | speak of a feed opened after the change; or name EC2 as an exception | A feed opened after it, and a refresh counts as opening it | 12/29/26 |
| C18 | EC2, EC3 | When two zones stop at different times, someone whose next page comes from the other zone misses posts, which EC2 forbids (S5) | none open: a gap while scrolling is annoying, a blank feed is fatal | EC3 names EC2 | 12/29/26 |
| G1 | The boundary | Nothing said what closing an account or a Page does (reader test, S4) | out of scope; or a row, which would replace one | Out of scope, inside "accounts and sign-in" | 12/29/26 |
| G2 | EC3 | "Posts or removals" left new friendships and follows to meet their minute while everything else is late (reader test, S4) | leave them; or cover every change | "Changes" | 12/29/26 |
| C19 | EC2, NFR5 | In the minute after a lost zone, someone's next page may come from a zone whose feed is a little behind, and miss a post that EC2 promises (final check, SO2) | none open: C18 had settled the same case for EC3 | NFR5 names EC2; EC4 and EC5 hold through that minute | 12/29/26 |
| C20 | EC2, FR2 | EC2 promises that nobody paging back misses a post, while FR2 ends after the newest 500, and arriving posts push others off that end (final check 2, SO4) | none open: 1.6 had settled it, and a rewording lost it | FR2 ends after the 500 that were newest when the feed opened | 12/30/26 |
| C21 | EC5 | "The same request" could mean the same text, and "at most once" would let a design refuse the resend of a failed request (final check 2, SO4, SO6) | none open: 2.10 meant neither | A resend never takes effect twice, and isn't refused because an earlier try failed; the same text in a new request is a new post | 12/30/26 |

## Humanizer

**12/29/26.** The Problem Statement and every table were read with the `humanizer` skill, keeping the house style. Changed: NFR2, whose clock came before what starts it, and EC2, where "it" could mean the person's feed or the post. Every ID, number, tag and bounding word was compared before and after. No line had to go back to its original wording.

**12/30/26.** The rows changed after the final checks (FR2, FR3, NFR1, NFR2, NFR5, EC1 to EC5) were read the same way. Nothing more to change.
