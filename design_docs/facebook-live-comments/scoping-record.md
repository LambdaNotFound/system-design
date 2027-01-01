# Scoping record: Facebook Live Comments

Mode: interview
Origin: scope-problem 12/31/26
Frame: 12/31/26
Grounded: 12/31/26
Exit check: 12/31/26, not offered
Covered: 12/31/26
Decomposed: 12/31/26
Reader test: 12/31/26
Swept: 12/31/26
Humanized: 12/31/26
Final check: 12/31/26, capped after two runs

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/31/26: "Now use the same setup, let's use subagents to design Facebook live comments". The setup is that of 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: posting, what a viewer sees when it's quiet and when it's busy, joining late, paging back, removing, the boundary | done |
| 2 | Scale, failure and correctness: the big broadcast, the burst, removals, losing a machine or a zone, blocks | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: viewers, commenters, the broadcaster, moderators, people who blocked each other (F2) | FR1 to FR5 |
| Done means | settled: a check for each function (1.11) | FR1 to FR5 |
| Scale | settled: 20 million viewers, 8 million on one broadcast, 10,000 comments a second there (2.1) | NFR1, EC1 |
| Failure behavior | settled: a machine, a zone, a cut-off phone or server, the graph, the classifier (2.6, 2.7, 2.12, 3.1) | NFR4, EC2, EC3, EC4 |
| Correctness bar | settled: nothing confirmed is lost, nothing removed comes back, no blocked person's comment (1.5, 2.5, 2.10) | FR2, FR5, NFR3, NFR4 |
| Existing state | collapsed: greenfield | |
| Blast radius | collapsed: greenfield; the callers are the apps, moderators and the classifier | |
| Operations | collapsed: left to the RFC: age of comments on screens, removals not yet confirmed, comments chosen and left out by broadcast | |
| Imposed constraints | settled: one region, existing services, text only, a given score (F4) | LLD1 to LLD3 |
| The boundary | settled (F1, 1.1) | `Out of scope:` line |
| The null option | settled: sending everyone everything | Problem Statement |

Left to the design, by the answer that says so:

- the shared selection is made once a second, up to 3 comments, from those that arrived lately (2.4, 3.1)
- sending every removal, bar and block to the live screens it concerns, and how a server knows it is up to date (2.5, 2.6)
- new friendships count from the next join (2.10)
- a phone that comes back asks whether its own unchosen comments were removed (2.10, 3.6)
- joining and returning don't bring friends' comments beyond the shared 100 (3.6)
- a zone's viewers come back without reloading every block list: the system holds copies, and checks them for changes (C14)
- the classifier gets only what it can take: 30 seconds of 110,000 a second leaves one sized for 40,000 52 seconds behind, for every broadcast (C15)
- a bar takes effect before the removal asked for with it (3.5)

## Evidence

This environment's network blocks most hosts. The persona read [1], [2] and [7] and saw the other pages as search excerpts; the lead tried [3] and was refused too, so every claim that rests on an outside page is assumed.

- [1] `design_docs/whatnot/requirements.md` and `rfc.md`: read.
- [2] `design_docs/whatsapp/requirements.md`: read. `design_docs/news-feed/requirements.md` and `design_docs/youtube/requirements.md`: read in part; both leave live comments out.
- [3] "Bladerunner: Stream Processing at Scale for a Live View of Backend Data Mutations at the Edge", SOSP 2021, https://www.eecg.utoronto.ca/~stumm/Papers/Barber-sosp-21.pdf: excerpt only, fetch blocked.
- [4] "How we scale Live streaming for millions of viewers simultaneously", Meta, 2020, https://engineering.fb.com/video-engineering/live-streaming/: excerpt only, blocked. The 7.2 million comes from one search summary.
- [5] "Live Commenting: Behind the Scenes", Facebook, 2011, https://engineering.fb.com/2011/02/07/core-data/live-commenting-behind-the-scenes/: excerpt only, blocked.
- [6] The 800,000 viewers and 300,000 comments: a search summary that didn't clearly name the page. Weak.
- [7] Notes on LinkedIn's "Streaming a Million Likes/Second" talk, https://raw.githubusercontent.com/danniel1205/tech-notes/master/system-design/topics/realtime-interactions-on-live-video/readme.md: fetched and read as a tool summary. It is a third party's notes, not the talk. Useful for the video-to-gateway subscription table; no numbers taken.

| Claim | Source | Label |
| --- | --- | --- |
| Whatnot's gateways push one latest price, replaceable by the next, to 500,000 viewers of one show, and send every show to every gateway | `design_docs/whatnot/rfc.md`, Fan-out | observed |
| A 200-byte TLS message costs 7.9 µs of CPU | `design_docs/whatnot/rfc.md`, Appendix, measured there | observed |
| Facebook's biggest live video had 7.2 million viewers at once | [4], one search summary, not confirmed by a second | assumed |
| 10,000 comments a second on a broadcast of 8 million, 80,000 for 30 seconds after a goal | the persona's guess, between two excerpts that disagree: 1 comment a second for 7,200 viewers [6] makes 1,100, and 1 for 100 [3] makes 80,000 | assumed |
| Everyone sent everything: 80 billion deliveries a second | 10,000 × 8 million | assumed |
| 3 comments a second to 8 million viewers, in one frame a second each: 63 cores and 58 Gbit/s | 8 million × 7.9 µs; 24 million × 300 bytes, the size a guess | assumed |
| Checking every comment against every viewer's friends: 80 billion checks a second; from the author's side, 3 million | 10,000 × 50,000 × 160 gateways; 10,000 × 300 friends, a guess | assumed |
| About 80,000 friend comments a second reach viewers, one for each every 100 seconds | 8 million of 3 billion people is 0.27%, × 300 friends × 10 for friends watching the same things (guesses) = 8 a comment | assumed |
| Sending every broadcast to every gateway: 12 million comments a second, mostly unwanted | 30,000 a second on the other broadcasts × 400 gateways, both guesses | assumed |
| 27,000 joins a second when 8 million arrive in 5 minutes | arithmetic; 100,000 at worst is a guess | assumed |
| Confirming 80,000 a second for 30 seconds with at most 2 seconds' wait needs 75,000 a second, so 110,000 in all against 40,000 | 80,000 × 30 ÷ 32; + 30,000 (2.11) | assumed |
| Paging back at 50,000 pages a second reads 2.5 million comments a second, 750 MB/s | 50 a page × 300 bytes (2.9) | assumed |
| 600 gateways, so that two zones carry everyone | 20 million ÷ 50,000 × 3 ÷ 2 (2.7) | assumed |
| 2,500 comments a second on the second biggest broadcast | 2 million viewers ÷ 800, the biggest one's ratio (C21) | assumed |
| 117,500 comments a second at worst, 2.9 times normal | 80,000 on a smaller broadcast + 10,000 + 27,500 (C26) | assumed |
| After a zone loss, 6.7 million viewers in the 20 seconds left after noticing are 333,000 joins a second; at 100,000 they take 67 seconds | a third of 20 million (3.10) | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| May unscored comments reach 8 million screens when the classifier is down (1.13, EC4)? | the staff engineer | yes, after 3 seconds and behind scored ones; if not, only the broadcaster's show until scores return |
| Will viewers on poor networks accept comments that vanish after 10 seconds without contact (2.6, EC2)? | the staff engineer | yes, assumed; if not, FR5 can only promise connected screens |
| Does the graph report a block within 5 seconds (C14, LLD2)? | the staff engineer | yes, assumed; if not, FR2's 10 seconds after a block grow by the difference |

The three assumptions the staff engineer ranked highest at sign-off, 12/31/26: that phones rarely lose contact for 10 seconds (EC2); one giant broadcast, at 10,000 comments a second (NFR1); the graph's 40,000 friend lists a second and its 5 seconds for a new block (LLD2).

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| facebook-live-comments | all | design | none | `/new-design facebook-live-comments` |

## Reader test

12/31/26, a fresh reader with eight questions. It would build the right system, and found no two numbers that can't both be met. To the staff engineer as C8 to C15: the wait for a score against the broadcaster's and friends' comments, EC2 against FR1 to FR3, what "so far" counts from, blocks and what is already on screen, pages open while live, whose viewers NFR4 means, what the graph must also answer, and scores in a burst. Wording: a sliding 10 seconds, friends' 10 on top of the shared ones, a late score, signed-out viewers. Left to the design: how the shared 30 are paced, which friends' comments are picked, when the label clears, what a hidden list says, how long before another burst, lifting a bar.

12/31/26, first final check. It would build the right system. To the staff engineer as C16 to C22: FR1 against FR5, EC3 against NFR2, what is measured where, the order on a crowded screen, what is refused after a burst, how the other broadcasts' load is spread, what a load is. Wording: EC4's last second, the 10 friends' in 10 seconds, the one comment every 2 seconds. Left to the design: when the label clears, how a resend is remembered, how a removal is confirmed, whether friend lists are read by author or by viewer, bringing viewers back after a zone loss (C14), and scores in a burst (C15).

12/31/26, second final check, the last the skill allows. It would build the right system and found no fatal contradiction. To the staff engineer as C23 to C27, with no reader after that: EC3 against FR1, moderating someone you have blocked, what "any failure" covers, a burst on a smaller broadcast, what "by a given score" compares. Wording: what the brackets in FR2 order, the Problem Statement's "couple of seconds". Left to the design: when the label clears, where earlier comments start on paging, which friends' comments are picked, what a post without an answer shows, how a phone knows it is up to date, keeping the shared selection through a failure, the joins after a zone loss (C14).

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | FR2, NFR2 | A budget spent in order of arrival picks by arrival, not by score |  | once a second, up to 3 of what arrived lately (2.4) | 12/31/26 |
| C2 | FR2, EC4 | A comment passed over after a second competes before its score comes | a promise by the classifier; compete for longer; accept unscored picks | up to 3 seconds, and up to 5 on screen (3.1), which replaces part of 2.4 | 12/31/26 |
| C3 | FR2, EC3 | "Never a blocked person's comment" against a block that takes seconds to arrive |  | 10 seconds in FR2, EC3 named as an exception (3.2) | 12/31/26 |
| C4 | FR5, NFR3 | "Every screen for good" against a replay page nobody pushes to |  | an exception in FR5 for removals after the end (3.3) | 12/31/26 |
| C5 | FR2, EC1, EC3 | Friends' comments left out in a burst or a graph outage |  | named in both (3.4) | 12/31/26 |
| C6 | NFR4, NFR2, NFR5, NFR3 | A failure breaks the speeds and the 2 seconds |  | named in NFR4 (3.8) | 12/31/26 |
| C7 | NFR4, NFR2 | A zone loss needs 333,000 joins a second, NFR2 has 100,000 |  | the graph must answer 350,000 lists a second, LLD2 (3.10) | 12/31/26 |
| C8 | EC4, FR2, NFR2 | Every unscored comment waits 3 seconds, the broadcaster's and friends' too |  | only those competing by score wait | 12/31/26 |
| C9 | EC2, FR1 to FR4 | Hiding everything breaks four rows | name them; keep the viewer's own on screen | named; the viewer's own hides too, since it may have been removed | 12/31/26 |
| C10 | FR5 | "Written so far" has three readings |  | confirmed so far | 12/31/26 |
| C11 | FR2, FR4 | After a block, comments already on screen stay while pages hide them |  | named in FR2 | 12/31/26 |
| C12 | NFR3, FR5 | Does an older page opened while live follow the 10 seconds |  | yes, for removals confirmed during the broadcast | 12/31/26 |
| C13 | NFR4 | "Its viewers": connected through it, or watching a broadcast it handled |  | both | 12/31/26 |
| C14 | LLD2, NFR4 | 350,000 block lists a second asked of another team for one bad half minute, and no friend lists | impose it; or state the normal load and leave a zone loss to the design | 100,000 block lists and 40,000 friend lists; the design brings viewers back without reloading every list; this withdraws 3.10's number | 12/31/26 |
| C15 | LLD2, EC1 | The classifier keeps up with NFR1, not with a burst |  | left as it is; the design sends it only what it can take | 12/31/26 |
| C16 | FR1, FR5 | Your own comment stays as long as you watch, and a removal takes it |  | named in FR1 | 12/31/26 |
| C17 | EC3, NFR2 | No list, no first screen within a second |  | named in EC3 | 12/31/26 |
| C18 | NFR2 | "On connected screens", "measured at the server" |  | confirmations and first screens at the server, screens on a working connection | 12/31/26 |
| C19 | FR2, FR4 | Shared comments come later than friends': in time order, or at the end |  | live at the end as they come, loaded and paged in the one order; the list may be arranged differently after a reconnect | 12/31/26 |
| C20 | EC1, NFR1 | What is refused past the burst | all; or the excess | the excess over 80,000, and over 10,000 after the 30 seconds; one broadcast at a time | 12/31/26 |
| C21 | NFR1 | The others together could be a second giant |  | at most 2 million viewers and 2,500 comments a second on any other; two finals at once isn't promised | 12/31/26 |
| C22 | FR2, FR5 | Is an automatic reconnect a load |  | yes | 12/31/26 |
| C23 | EC3, FR1 | People without a block list see none, their own included |  | their own is shown | 12/31/26 |
| C24 | FR2, FR4, FR5 | A broadcaster can't see, and so can't remove, the comments of someone behind a block | see everyone; leave it to moderation; a block also bars | the broadcaster and moderation see everyone's on that broadcast | 12/31/26 |
| C25 | NFR3, NFR4 | "Any failure" is wider than one machine or zone |  | by EC2's hiding, said in the row | 12/31/26 |
| C26 | EC1, NFR1 | A burst on a smaller broadcast, and its limit afterwards |  | any one broadcast, then NFR1's number for it: 117,500 a second in all at worst; the excess may be refused, not must | 12/31/26 |
| C27 | FR2, NFR2 | The best 30 of ten seconds can't be on screen within 5 |  | best among those of the same few seconds; the timing is the design's | 12/31/26 |

## Humanizer

12/31/26, by the lead, with no humanizer skill in the session. The rows are the staff engineer's final wording, pasted unchanged; the Problem Statement was read again and not changed.
