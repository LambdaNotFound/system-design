# Scoping record: Google Docs

Mode: interview
Origin: scope-problem 01/01/27
Frame: 01/01/27
Grounded: 01/01/27
Exit check: 01/01/27, not offered
Covered: 01/01/27
Decomposed: 01/01/27
Reader test: 01/01/27
Swept: 01/01/27
Humanized: 01/01/27
Final check: 01/01/27, capped after two runs

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 01/01/27: "用同样的 setup，用 subagents 设计 Google Docs" (with the same setup, use subagents to design Google Docs). The setup is that of 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: typing together, what "Saved" means, undo, opening, offline, versions, access, the boundary | done |
| 2 | Scale, failure and correctness: the load, speed, losing a machine or a zone, one order for each document, a crowd of readers | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: people writing together, readers, someone back from being offline, the owner, whoever is on call (F2) | FR1 to FR5 |
| Done means | settled: a check for each function (1.11) | FR1 to FR5 |
| Scale | settled: 25 million open sessions, 5 million batches of edits a second, four times that later (2.1) | NFR1 |
| Failure behavior | settled: a machine, a zone, a paused machine, a slow store, a silent access service, a mass return (2.3, 2.6, 2.11, 2.13) | FR2, NFR3, NFR5, EC4 |
| Correctness bar | settled: nothing saved is lost or applied twice, one order, copies that differ are found (1.2, 2.3, 2.5) | FR1, NFR3, EC1, EC2 |
| Existing state | collapsed: greenfield | |
| Blast radius | collapsed: greenfield; the callers are the apps and the access service | |
| Operations | collapsed: left to the RFC: edits waiting to be saved, copies found different, documents without a home, what stops a bad release (1.1, 3.11) | |
| Imposed constraints | settled: one region, existing sign-in and access, the server in the path, what a document holds, old formats (F4, 2.14) | LLD1 to LLD5 |
| The boundary | settled (F1, 1.1, 3.9) | `Out of scope:` line |
| The null option | settled: saving the whole document, or locking it | Problem Statement |

Left to the design, by the answer that says so:

- how one machine at a time orders a document, and the choice between OT and CRDT (2.4, F4)
- an edit leaves one store only after its copy in the next was checked; packing old edits smaller (2.9, 2.10, 3.9)
- how EC2's alert stops a rollout, and how a damaged document is rebuilt from its kept edits (3.11)
- an undo brings back only what that edit really deleted, and after an offline stretch steps back edit by edit (1.4, 2.18)
- a device that can't keep edits: typing goes on online under a warning, and stops offline or when saving falls 10 seconds behind (2.15)
- an old app carries styles it can't show (2.14)
- a refused edit takes that person's later unsaved ones with it; the "Not saved" panel lasts 30 days (1.3)
- signing out removes the device's copies, after a warning (1.6)

Known limits, accepted by the staff engineer at the final check:

- a device that never connects again keeps its copy
- an editor added today can read everything ever deleted from the document
- edits saved from a differing copy in its last minute may sit in the wrong place, and only history shows it
- a moved paragraph is a delete and an insert, so words typed in it meanwhile stay at the old spot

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
| One machine at a time may extend a job's history | `design_docs/job-scheduler/requirements.md`, NFR3 | observed |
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
| google-docs | all | design | none | `/new-design google-docs` |

## Reader test

01/01/27, the draft after round 3. A fresh reader, given only the doc, would build the right system: edits put in one order by the server, saved before anyone else sees them, a separate path for readers, every edit kept with snapshots. All nine questions got the intended answer, except a full document meeting an offline stretch, where LLD4 and FR4 clash.

- Contradictions, to the sweep: the size cap against undo, restore and offline merges; a silent access service against FR4, NFR3, EC4 and EC5; losing a zone against EC4; a deletion against FR4; an old app against FR1.
- Ambiguities, to the sweep: whose last answer counts in NFR5, edits held or refused meanwhile, how fresh a reader's open is, what a place is, whether waiting for a place counts as offline, what EC3 calls unsaved.
- Left to the design: how a run typed "in one go" is recognised, how the access service is asked, who is next for a place, what the app shows while it can't save, an edit's identity across resends, the device's clock.

01/01/27, final check 1. A second fresh reader would build the right system. To the staff engineer, C17 to C24: how deleting relates to the access service, the minute still running in history, edits after day 30 and after a refused one, undo of what others also changed, what a restore removes, what a viewer's device may hold, places during a mass return, and exceptions missing from NFR3 and LLD5.

01/01/27, final check 2. The last reader would build the right system too. Six points that could lose words, split copies or show text to the wrong person went to the staff engineer as C25 to C30, and six rows changed after it; no third reader ran. Settled without a row: each piece keeps its first author and a restore is listed as its own change; the text just before a merge is a version of its own; a lost connection of up to 5 minutes is not an offline stretch; the size cap lifts below 1 million characters.

The staff engineer signed on 01/01/27, on the user's delegation, with three assumptions that matter most if wrong:

1. 10% of open sessions type, 2 batches a second each: at three times that, 15 million batches a second and 53 PB of history a year in three copies.
2. Documents edited in the last minute hold about 30% of sessions: if nearly all, a lost zone means 278,000 reconnects a second and NFR3's 30 seconds fails.
3. People accept text up to 10 seconds old for a lone viewer: if not, the separate path for readers has to be designed again.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | FR1, FR2, FR4, FR5 | "every character typed" against edits that are refused, too late or restored away | "saved", or an exception in each row | FR1 says "every character saved" (2.16) | 01/01/27 |
| C2 | FR4 | opened in the last 30 days against last synced within 30 days | one limit or two | one: synced in the last 30 days (2.17) | 01/01/27 |
| C3 | FR5, NFR4 | thinned history against a job that deletes edits for good; saves 3.7 of 5.9 PB a year | thin, or keep everything | keep every edit (2.9) | 01/01/27 |
| C4 | NFR2, FR2 | live edits against a store that is down | show unsaved edits, hold them, or mark them | nothing reaches others before it's saved (2.13) | 01/01/27 |
| C5 | NFR5, FR4 | no text after losing access against a copy on an offline device | cover the device, or only what we send | NFR5 covers what we send, EC3 the device (3.2) | 01/01/27 |
| C6 | NFR5, FR1, FR3, FR5, NFR2 | a silent access service stops opens, edits and history | go on, or stop after 5 minutes | stop, named as an exception (3.3) | 01/01/27 |
| C7 | FR2, FR4, LLD4 | an offline stretch that passes the size cap | refuse it, take it whole, or cut it | taken whole if the document isn't full when it arrives (3.4) | 01/01/27 |
| C8 | NFR4, FR3 | a deleted document closed at once against text up to 10 seconds old | at once, or within 10 seconds | within 10 seconds (3.9) | 01/01/27 |
| C9 | LLD4, FR1, FR4, FR5 | a full document takes no undo, no longer version and no offline stretch | name them, or always take undo and restore | undo and restore always taken, up to 2 million characters; FR4 named | 01/01/27 |
| C10 | NFR5, FR2 | edits during a silent access service: refused or held | refuse, or hold on the device | held, as if offline; FR4, NFR3, EC4 and EC5 named | 01/01/27 |
| C11 | NFR5, LLD2 | whose last answer counts | per person and document, 83,000 checks a second; or one sign of life | the service as a whole, which confirms that its reports are complete | 01/01/27 |
| C12 | NFR3, EC4 | losing a zone is also a mass return | one yields, or EC4 is a network outage | EC4 is a network outage with our machines up | 01/01/27 |
| C13 | NFR4, FR4, EC3 | offline edits to a deleted document | EC3 covers it, or a row | EC3 covers it; erasure covers what we store | 01/01/27 |
| C14 | FR3 | a reader's first screen: latest text, or up to 10 seconds old | latest, or from a cache | up to 10 seconds old from the first screen on | 01/01/27 |
| C15 | FR1, FR3, EC5 | what one of the 100 places is | person, device or tab | an open tab or app, kept a minute after a lost connection; typing offline to get round it is accepted | 01/01/27 |
| C16 | EC3, FR2 | unsaved at the server, or not known to be saved | either | the server's view; the app learns it on its next connection | 01/01/27 |
| C17 | NFR4, NFR5, LLD2 | who owns a document, and deleting while the access service is silent | the access service names the owner; the delete comes to us | both; after 5 minutes of silence no delete is accepted, one accepted earlier still closes the document | 01/01/27 |
| C18 | FR5, NFR4 | the running minute changes after it was shown | finished minutes only, or the moment viewed | the end of any past minute | 01/01/27 |
| C19 | FR2, FR4 | edits back after day 30, and edits made after a refused one | merge, or refuse and keep for copying | refused and kept; a refused edit takes the later unsaved ones of the same open copy with it | 01/01/27 |
| C20 | FR1 | undo of what others changed or deleted too | restore it, or leave it | undo reverses only what that edit itself changed and nobody else has changed since | 01/01/27 |
| C21 | EC1 | a restore removes words saved a moment before that the restorer never saw | keep, or limit to what the copy showed | limited, like every deletion; changes 1.8 | 01/01/27 |
| C22 | FR5, EC3 | what a viewer's app may be sent | the edit stream, or only the current text | only FR3's text | 01/01/27 |
| C23 | FR3, EC4 | a place is kept a minute, a mass return takes five | longer in an outage, accept it, or 5 minutes always | 5 minutes after any lost connection, freed at once when closed | 01/01/27 |
| C24 | NFR3, LLD5 | exceptions missing: EC2 and EC4, FR5 | name them | named; an old app types on for 30 days | 01/01/27 |
| C25 | FR2 | later edits that rest on a refused one from another open copy | the same open copy, or the device | every later unsaved one on that device to the same document; refused edits don't count towards "Saved" | 01/01/27 |
| C26 | NFR4, NFR3 | closing a deleted document while machines or a zone are down | an exception, or hold through failures | 10 seconds from our confirming it, through any failure; a delete needs no machine that holds the document | 01/01/27 |
| C27 | EC3, FR5 | an editor turned viewer keeps history on the device | keep the device's copy, or only the current text | only the current text | 01/01/27 |
| C28 | FR5, FR3 | a viewer's text, up to 10 seconds old, can hold words just deleted | say so, or drop "deleted text" | FR5 says never history | 01/01/27 |
| C29 | NFR5, EC2 | no text goes out in a silence, a wrong copy must be replaced | name it | named | 01/01/27 |
| C30 | FR4, NFR4, EC3 | a document deleted and brought back meanwhile; text typed on day 29 and back on day 31 | judge on arrival, or by when it was typed | on arrival: the first merges, the second is refused; the app warns and stops typing at day 30 | 01/01/27 |

## Humanizer

01/01/27. The session has no humanizer skill, so the pass was made by hand. The Problem Statement and the tables need no change beyond the sweep's rows, which went in as the staff engineer worded them.
