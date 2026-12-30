# Scoping record: YouTube

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: uploading, first and later versions, going public, watching, deleting, the boundary | done |
| 2 | Scale, failure and correctness: the peak, how soon a video is watchable, the viral case, what may be lost, what survives | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

## Evidence

This environment's network blocks most hosts. The persona fetched [4] and [7] and saw the other pages as search excerpts; the lead opened none, so every claim that rests on them is assumed. In this repo, `design-doc/netflix/requirement.md` covers edge servers, steering and resuming, with encoding left out.

- [1] "On YouTube's 20th birthday, it has 20 billion videos", Tubefilter, https://www.tubefilter.com/2025/04/23/youtube-20th-anniversary-stats/. Excerpt only. It relays YouTube's own post, which is blocked here.
- [2] "Google New Custom Silicon Replaces 10 Million Intel CPUs", SemiAnalysis, https://newsletter.semianalysis.com/p/google-new-custom-silicon-replaces. Excerpt only: over 500 hours a minute in May 2019.
- [3] "How big is YouTube?", Ethan Zuckerman, https://ethanzuckerman.com/2023/12/22/how-big-is-youtube/, and his team's paper "Dialing for Videos", https://journalqd.org/article/view/4066. Excerpts only. The search summary didn't tie each figure to one of the two pages.
- [4] tus resumable upload protocol, https://raw.githubusercontent.com/tus/tus-resumable-upload-protocol/main/protocol.md. Fetched, through a tool that returns extracts. The client asks the server for its offset and continues from there; a wrong offset gets 409 and changes nothing.
- [5] "Low video quality after upload", YouTube Help, https://support.google.com/youtube/answer/71674. Excerpt only: low quality first, and a 60-minute 4K video at 30 fps can take up to four hours for high resolution.
- [6] "Warehouse-Scale Video Acceleration: Co-design and Deployment in the Wild", ASPLOS 2021, https://research.google/pubs/pub50300/. Excerpt only.
- [7] Vitess history, https://raw.githubusercontent.com/vitessio/website/prod/content/en/docs/archive/18.0/overview/history.md. Fetched, as extracts: YouTube went from replicas to shards as reads, then writes, outgrew MySQL.
- [8] In this repository, read in full: design-doc/yelp/requirement.md and design-doc/netflix/requirement.md (still a draft, so its numbers may move).

| Claim | Source | Label |
| --- | --- | --- |
| 20 billion videos, and over 20 million uploads a day, so about 230 a second | [1]; arithmetic | assumed |
| Over 500 hours uploaded a minute in May 2019; 20 million uploads of 3 minutes make 694 | [2]; the persona's guess of 3 minutes | assumed |
| Originals at 10 Mbps make 4.5 PB a day and 1.6 EB a year | the persona's guess; arithmetic | assumed |
| A billion hours watched a day is 42 million streams on average and 83 million at peak, 208 Tbps at 2.5 Mbps | from memory and guesses; arithmetic | assumed |
| The median video has 39 views; about 4% pass 10,000 | [3] | assumed |
| Every standard version of 20 billion videos is 3.6 EB, about 6,700 times the netflix catalog | arithmetic on guesses | assumed |
| An hour of video takes 1 core-hour for a low-quality version, 8 for the standard set, 40 more for the efficient codec | the persona's guesses, the weakest in the set | assumed |
| 500,000 cores carry the average work of 400,000 but not the peak; first versions need 83,000 at peak | arithmetic on the row above | assumed |
| Low quality is ready first and higher quality later | [5] | assumed |
| A client asks the server for its offset and continues from there | [4], the persona's fetch | assumed |
| A million viewers at once are 2.5 Tbps at the store if nothing merges their requests, and about 24 Gbps if each of 3,000 sites fetches each piece once | arithmetic | inferred |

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
