# Scoping record: Facebook Live Comments

Mode: interview
Origin: scope-problem 12/31/26
Frame: 12/31/26
Grounded: 12/31/26
Exit check: 12/31/26, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/31/26: "Now use the same setup, let's use subagents to design Facebook live comments". The setup is that of 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: posting, what a viewer sees when it's quiet and when it's busy, joining late, paging back, removing, the boundary | done |
| 2 | Scale, failure and correctness: the big broadcast, the burst, removals, losing a machine or a zone, blocks | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

## Evidence

This environment's network blocks most hosts. The persona read [1], [2] and [7] and saw the other pages as search excerpts; the lead tried [3] and was refused too, so every claim that rests on an outside page is assumed.

- [1] `design-doc/whatnot/requirement.md` and `rfc.md`: read.
- [2] `design-doc/whatsapp/requirement.md`: read. `design-doc/news-feed/requirement.md` and `design-doc/youtube/requirement.md`: read in part; both leave live comments out.
- [3] "Bladerunner: Stream Processing at Scale for a Live View of Backend Data Mutations at the Edge", SOSP 2021, https://www.eecg.utoronto.ca/~stumm/Papers/Barber-sosp-21.pdf: excerpt only, fetch blocked.
- [4] "How we scale Live streaming for millions of viewers simultaneously", Meta, 2020, https://engineering.fb.com/video-engineering/live-streaming/: excerpt only, blocked. The 7.2 million comes from one search summary.
- [5] "Live Commenting: Behind the Scenes", Facebook, 2011, https://engineering.fb.com/2011/02/07/core-data/live-commenting-behind-the-scenes/: excerpt only, blocked.
- [6] The 800,000 viewers and 300,000 comments: a search summary that didn't clearly name the page. Weak.
- [7] Notes on LinkedIn's "Streaming a Million Likes/Second" talk, https://raw.githubusercontent.com/danniel1205/tech-notes/master/system-design/topics/realtime-interactions-on-live-video/readme.md: fetched and read as a tool summary. It is a third party's notes, not the talk. Useful for the video-to-gateway subscription table; no numbers taken.

| Claim | Source | Label |
| --- | --- | --- |
| Whatnot's gateways push one latest price, replaceable by the next, to 500,000 viewers of one show, and send every show to every gateway | `design-doc/whatnot/rfc.md`, Fan-out | observed |
| A 200-byte TLS message costs 7.9 µs of CPU | `design-doc/whatnot/rfc.md`, Appendix, measured there | observed |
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

## Open questions

| Question | Owner | Default |
| --- | --- | --- |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
