# Scoping record: YouTube

Mode: interview
Origin: scope-problem 12/30/26
Frame: 12/30/26
Grounded: 12/30/26
Exit check: 12/30/26, not offered
Covered: 12/30/26
Decomposed: 12/30/26
Reader test: 12/30/26
Swept: 12/30/26
Humanized: 12/30/26
Final check: 12/30/26, capped after two runs

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: uploading, first and later versions, going public, watching, deleting, the boundary | done |
| 2 | Scale, failure and correctness: the peak, how soon a video is watchable, the viral case, what may be lost, what survives | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: creators, viewers, the checker, operators | FR1 to FR5 |
| Done means | settled: a check for each function (round 1) | FR1 to FR5 |
| Scale | settled: 460 uploads and 280,000 plays a second, 83 million streams, 57 billion videos (2.1) | NFR1 |
| Failure behavior | settled: a machine, a zone, the decider, a cut-off site, the fleet behind, a bad file (2.5, 2.6, 2.11, 2.12, 3.1, 3.3, 3.7) | NFR4, NFR5, EC3 to EC5 |
| Correctness bar | settled: no version mixes two attempts inside a piece or changes once ready; nothing confirmed is lost (2.9, 2.10) | NFR4 |
| Existing state | collapsed: greenfield | |
| Blast radius | collapsed: greenfield; the callers are the creator's app, the player and the checker | |
| Operations | collapsed: left to the RFC: time to first version, backlog in core-hours, edge share, failed files | |
| Imposed constraints | settled: the edge sites, the fixed fleet, the checker, originals kept (F4, 2.8, 3.10) | LLD1 to LLD4 |
| The boundary | settled (round 1) | `Out of scope:` line |
| The null option | settled: one request, one worker for a video, an edge that fetches on demand | Problem Statement |

Left to the design, by the answer that says so:

- better versions for what is watched: nobody is promised them, and the fixed fleet forces the choice (round 1)
- the core-hours at which it changes: about 5, where priority stops mattering, and 10.4, above which the backlog never clears (3.9)
- how a permission runs out at a site that is cut off, and how EC4's hour reaches it (3.1)
- how a deleted video becomes unrecoverable at such a site; a key for each video would do it, at the cost of managing the keys (3.4)
- the owner's setting and the checker's decision are two facts, and the last one accepted wins for each (3.5)
- the 20 TB count declared sizes when an upload starts (3.6)
- a craze in one city may lower quality there (3.2)
- efficient-codec work pauses while a backlog drains (3.3)

## Evidence

This environment's network blocks most hosts. The persona fetched [4] and [7] and saw the other pages as search excerpts; the lead opened none, so every claim that rests on them is assumed. In this repo, `design_docs/netflix/requirements.md` covers edge servers, steering and resuming, with encoding left out.

- [1] "On YouTube's 20th birthday, it has 20 billion videos", Tubefilter, https://www.tubefilter.com/2025/04/23/youtube-20th-anniversary-stats/. Excerpt only. It relays YouTube's own post, which is blocked here.
- [2] "Google New Custom Silicon Replaces 10 Million Intel CPUs", SemiAnalysis, https://newsletter.semianalysis.com/p/google-new-custom-silicon-replaces. Excerpt only: over 500 hours a minute in May 2019.
- [3] "How big is YouTube?", Ethan Zuckerman, https://ethanzuckerman.com/2023/12/22/how-big-is-youtube/, and his team's paper "Dialing for Videos", https://journalqd.org/article/view/4066. Excerpts only. The search summary didn't tie each figure to one of the two pages.
- [4] tus resumable upload protocol, https://raw.githubusercontent.com/tus/tus-resumable-upload-protocol/main/protocol.md. Fetched, through a tool that returns extracts. The client asks the server for its offset and continues from there; a wrong offset gets 409 and changes nothing.
- [5] "Low video quality after upload", YouTube Help, https://support.google.com/youtube/answer/71674. Excerpt only: low quality first, and a 60-minute 4K video at 30 fps can take up to four hours for high resolution.
- [6] "Warehouse-Scale Video Acceleration: Co-design and Deployment in the Wild", ASPLOS 2021, https://research.google/pubs/pub50300/. Excerpt only.
- [7] Vitess history, https://raw.githubusercontent.com/vitessio/website/prod/content/en/docs/archive/18.0/overview/history.md. Fetched, as extracts: YouTube went from replicas to shards as reads, then writes, outgrew MySQL.
- [8] In this repository, read in full: design_docs/yelp/requirements.md and design_docs/netflix/requirements.md (still a draft, so its numbers may move).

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
| How many core-hours does an hour of video take for the standard set (2.12, 3.9)? | the staff engineer | 8, assumed; the encoding deep dive changes below about 5 and above 10.4 |
| What share of the bytes can the edge serve (2.8)? | the staff engineer | 90%, assumed, on LLD5's 93%; the design says what happens below it |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| youtube | all | design | none | `/new-design youtube` |

## Reader test

12/30/26, a fresh reader with eight questions. It would build the right system. To the staff engineer as C6 to C10: how long the peak lasts against a fleet that can't carry it, which rule wins at a site that can't tell a cut from an outage, what EC4 breaks besides NFR5, whether a file sent twice is one video, and whether a try lost with a machine counts. Wording: what a withdrawal is, a seek or a reconnect, EC4's hour, the first minute after a failure. Left to the design: which resolution is low, the order inside the backlog, a day that rolls or not, how attempts are told apart.

12/30/26, first final check. It would build the right system and found no two rows that can never both hold. To the staff engineer as C11 to C14: an outage of the decider that a lost machine or zone caused, allowed viewers at a cut-off site, how long an evening's peak lasts, and a withdrawal during EC4's hour. Wording: what fails in EC5, whether a channel's own low-quality versions wait, whether a ready version may be dropped later. Left to the design: resolutions, how a file's crash is told from a lost machine, a day that rolls or not, what the edge holds.

12/30/26, second final check, the last the skill allows. It would build the right system and found no head-on contradiction. To the staff engineer as C15 to C19, with no reader after that: when NFR2 applies again after a surge, what a cut-off site breaks besides FR3 and FR4, a video whose low quality can't be made, the size of an average upload, and what the 90% from the edge rests on. Wording: EC4 after its hour, the checker's own time, whether a new codec changes a ready version. Left to the design: who on the control side gives permission in EC4, resolutions, a day that rolls or not, what a try is.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | FR2, NFR2, LLD2 | The standard set within 30 minutes needs 667,000 cores at peak and there are 500,000 | | within 3 hours (2.2) | 12/30/26 |
| C2 | NFR5, EC4 | A cut-off site and a decider that is down look the same from the site | | the site stops when a permission runs out; the hour comes only from the control side (3.1) | 12/30/26 |
| C3 | NFR4, NFR2 | After a zone returns the backlog still has to drain | until it is back; or a day more | a day after it returns (3.3) | 12/30/26 |
| C4 | FR5, NFR5 | Bytes at a cut-off site or on a shelved disk can't be erased in 30 days | | no copy can be recovered (3.4) | 12/30/26 |
| C5 | EC1 | A million viewers squeezed into a few sites need room that isn't promised | | only the spread case is (3.2) | 12/30/26 |
| C6 | NFR1, NFR2, LLD2, EC3 | At a constant 460 uploads a second the standard set passes 3 hours after about 7 to 8 hours | | NFR1 says uploads rise and fall within a day, when the longest wait is 2.1 hours; EC3 covers more, up to twice the peak | 12/30/26 |
| C7 | NFR5, EC4 | Which rule wins at a site that can't tell a cut from an outage | | permission comes only from the control side, in EC4 | 12/30/26 |
| C8 | EC4 | Refusing other plays breaks more than NFR5 | | FR3 to FR5 and NFR2 named too | 12/30/26 |
| C9 | FR1 | The same file uploaded twice | one video; or two | two: one for each upload started | 12/30/26 |
| C10 | EC5, NFR4 | A try lost with its machine or zone could mark a good file as failed | | only tries that failed because of the file count | 12/30/26 |
| C11 | EC4, NFR4 | An outage of the decider that a lost machine or zone caused | | NFR4 covers it | 12/30/26 |
| C12 | NFR5, FR3, FR4 | A cut-off site stops viewers who are allowed | | named as an exception | 12/30/26 |
| C13 | NFR1, NFR2 | A flat 12-hour peak with the same average waits 4.8 hours | the shape; or the longest time at peak | a smooth daily wave, and a flatter peak belongs to EC3 | 12/30/26 |
| C14 | EC4, FR5 | A withdrawal made while the decider is down | pending; or refused | pending until it is back, which starts NFR5's clock | 12/30/26 |
| C15 | EC3, NFR2 | The backlog outlasts the surge | a day after; or until it is gone | a day after, for a surge of up to 3 hours in 2 days; the lead's simulation clears it in 20.8 hours at worst | 12/30/26 |
| C16 | NFR5, NFR2, NFR4 | A cut-off site breaks more than FR3 and FR4 | | named | 12/30/26 |
| C17 | EC5, LLD3 | Without a low quality the checker has nothing to judge | | the whole video fails | 12/30/26 |
| C18 | NFR1 | No average upload size | | 225 MB, a guess | 12/30/26 |
| C19 | NFR3, LLD1 | The 90% from the edge rests on nothing in the doc | a figure; or the design states what it needs | LLD5: 93% of the bytes were played there in the ten days before, a guess that nearly grants the 90% | 12/30/26 |

## Humanizer

12/30/26, by the lead, with no humanizer skill in the session. The rows are the staff engineer's final wording, pasted unchanged; the Problem Statement was read again and not changed.
