# Scoping record: Google Docs

Mode: interview
Origin: scope-problem 01/01/27
Frame: 01/01/27
Grounded: 01/01/27
Exit check: 01/01/27, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 01/01/27: "用同样的 setup，用 subagents 设计 Google Docs" (with the same setup, use subagents to design Google Docs). The setup is that of 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: typing together, what "Saved" means, undo, opening, offline, versions, access, the boundary | done |
| 2 | Scale, failure and correctness: the load, speed, losing a machine or a zone, one order for each document, a crowd of readers | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

## Evidence

This environment's network blocks many hosts. The persona read [1] to [4] through a summarizing fetch and saw the other pages as search excerpts; the lead opened none, so every claim that rests on an outside page is assumed.

- [1] "Collaborative Text Editing with Eg-walker: Better, Faster, Smaller", LaTeX source, raw.githubusercontent.com/josephg/egwalker-paper/master/eg-walker.tex. Read through a summarizing fetch, first 100,000 of 145,480 characters. It also says Google Docs uses the Jupiter OT algorithm. `results/timings.json` beside it agrees on the hour (3,664,266, if in ms).
- [2] ot.js client, raw.githubusercontent.com/Operational-Transformation/ot.js/master/lib/client.js. Read, same way.
- [3] ot.js server, same repository, lib/server.js. Read, same way.
- [4] automerge-perf README, raw.githubusercontent.com/automerge/automerge-perf/master/README.md. Read, same way.
- [5] Google Drive Blog, "What's different about the new Google Docs: Making collaboration fast", drive.googleblog.com/2010/09/whats-different-about-new-google-docs.html. Host blocked; excerpt only: editors apply their own changes locally without waiting for the server.
- [6] Google Help, "Files you can store in Google Drive", support.google.com/drive/answer/37603. Excerpt only.
- [7] Google Workspace, real-time editing, workspace.google.com/resources/real-time-editing. Excerpt only.
- [8] Google Drive Blog, "What Happened Wednesday", drive.googleblog.com/2011/09/what-happened-wednesday.html. Excerpt only.

| Claim | Source | Label |
| --- | --- | --- |
| 25 million open sessions at peak, 6.25 million on average | 300 million people a day, 30 minutes each, a guess; 300 million × 30 ÷ 1,440, peak four times the average | assumed |
| 50,000 opens a second at peak, 14,000 on average | 4 opens a person a day, a guess; 1.2 billion ÷ 86,400 | assumed |
| 5 million batches of edits a second at peak, 108 billion a day | 10% of open sessions typing, 2 batches a second each, a guess | assumed |
| 16 TB of edits a day, 5.9 PB a year before copies, against 1 PB of text | 150 bytes a batch; 50 billion documents of 20 KB, guesses | assumed |
| One full document is about 200 batches a second in, 20,000 messages a second out and 8,000 transforms a second | 100 editors × 2; × 99; 200 batches a second, each shifted past the 40 that are 200 ms in flight | assumed |
| One trace of writing a paper has 259,778 edits for 104,852 final characters, 39 MB at 150 bytes an edit | [4], the persona's fetch; arithmetic | assumed |
| OT took about an hour to merge one long offline branch that the paper's method merged in 24 ms | [1], the persona's fetch | assumed |
| Google allows 1.02 million characters a document and 100 live editors | [6], [7], search excerpts | assumed |
| Losing a zone moves 6.7 million open documents; loading only those being typed in is 28,000 a second for 30 seconds | 20 million open documents, a guess; 2.5 million ÷ 3 ÷ 30 | assumed |
| One machine at a time may extend a job's history | `design-doc/job-scheduler/requirement.md`, NFR3 | observed |
| 8.3 million sessions reconnect when a zone is lost, 278,000 a second in 30 seconds or 28,000 a second in 5 minutes | 25 million ÷ 3; ÷ 30; ÷ 300 | assumed |
| Keeping every edit costs 17.7 PB a year in three copies, about $177,000 a month for each year kept | 5.9 PB × 3; $10 a TB each month, a guess | assumed |
| A whole text for each editing session is 2.2 PB a year before copies | 300 million sessions a day × 20 KB × 365, a guess | assumed |
| 20 people typing for two days leave 1.15 million batches, 173 MB, in one document | 20 × 2 days × 4 hours × 2 a second; × 150 bytes | assumed |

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
