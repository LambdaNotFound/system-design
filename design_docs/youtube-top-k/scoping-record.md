# Scoping record: YouTube Top K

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

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/31/26: "Use another subagent to design YouTube top K". The setup is that of 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: the four lists, what a view is, late views and views taken back, videos that disappear, the boundary | done |
| 2 | Scale, failure and correctness: the load, freshness, counting once, incomplete lists, losing a machine or a zone | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled: viewers of a charts page, teams that place the lists, creators, the judge of fake views, operators (F2) | FR1 to FR5 |
| Done means | settled: a check for each function (1.11) | FR1 to FR5 |
| Scale | settled: 280,000 views a second, 150 million videos an hour, twice that later (2.1) | NFR1, EC1 |
| Failure behavior | settled: a machine, a zone, a slice behind, senders behind, saving down (2.4, 2.5, 2.11) | NFR3, NFR4, EC2 |
| Correctness bar | settled: exact over what was accepted, late rather than incomplete, recounted daily (1.12, 2.5, 2.10) | FR1, FR5, NFR3, NFR4 |
| Existing state | settled: "ever" starts from given totals (1.10) | LLD4 |
| Blast radius | collapsed: greenfield; the callers are the page services, the judge and an operator | |
| Operations | collapsed: left to the RFC: each list's age, how far each part is behind, views dropped, recount differences, repair from stored views (3.10) | |
| Imposed constraints | settled: one region, views and rulings from existing services, no approximate list (F4) | LLD1 to LLD4 |
| The boundary | settled (F1, 1.1) | `Out of scope:` line |
| The null option | settled: a counter for each video, sorted on demand | Problem Statement |

Left to the design, by the answer that says so:

- how counts are rebuilt from stored views and a saved total once the recount finds an error: the windows heal as they slide, "ever" doesn't (3.10)
- the daily recount's method (2.10)
- each stored view and ruling shows which side of a list's cutoff it fell on, so that a list can be worked out again (2.2)
- keeping about 2,000 videos behind each list, so that hidden ones leave no hole (2.9)
- what happens to rulings beyond NFR1's rate (3.7)
- a stuck part of the counting pages someone (2.5)
- stored views, and rulings by the minutes they cover, are kept 36 days (C23)
- ties are ordered by the ID as a number; a video nobody has said is public isn't listed; a list's age counts from its window's end; how long "recent" is; new and retired senders; a correction sets the recounted value (final check)

Known limits, accepted by the staff engineer at the final check:

- a ruling on views that were dropped takes real ones away instead
- a wrong published list stays up until the next one after the correction
- a server that dies takes its unsent views along
- a clock that runs slow isn't caught
- an error already in a given or saved total isn't found

## Evidence

This environment's network blocks many hosts. The persona read [2], [3], [4] and [7] and saw the other pages as search excerpts; the lead opened none, so every claim that rests on an outside page is assumed.

- [1] TechCrunch, "YouTube is getting rid of its Trending page and Trending Now list", https://techcrunch.com/2025/07/10/youtube-is-getting-rid-of-its-trending-page-and-trending-now-list. Search excerpt only.
- [2] Apache DataSketches, Frequent Items overview, https://raw.githubusercontent.com/apache/datasketches-website/master/docs/Frequency/FrequentItemsOverview.md. Read, through the fetch tool's extract. The handling of expiry and retractions is my own judgment, not from this page.
- [3] Apache Flink, time concepts, https://raw.githubusercontent.com/apache/flink/master/docs/content/docs/concepts/time.md. Read, through the extract.
- [4] Apache Kafka, design, https://raw.githubusercontent.com/apache/kafka/trunk/docs/design/design.md. Read, through the extract.
- [5] YouTube Help, "How engagement metrics are counted", https://support.google.com/youtube/answer/2991785. Host blocked. Search excerpt only.
- [6] "Procella: Unifying serving and analytical data at YouTube", VLDB 2019, https://research.google/pubs/pub48388/. Search excerpt only; two other copies were blocked. It lists view counters in pages among its workloads. I rest no number on it.
- [7] This repository: design_docs/youtube/requirements.md, rfc.md and design_docs/job-scheduler/requirements.md, read in full; design_docs/youtube/scoping-interview.md, searched lines only.

| Claim | Source | Label |
| --- | --- | --- |
| 280,000 plays start a second at peak, 12 billion views a day, 139,000 a second on average | `design_docs/youtube/requirements.md` and its log, guesses there; 12 billion ÷ 86,400 | assumed |
| Public view counts are out of the YouTube design's scope, so nothing there counts views | `design_docs/youtube/requirements.md` | observed |
| 28 MB/s of views at peak, 1.2 TB a day, 36 TB for 30 days before copies | 100 bytes a view, a guess | assumed |
| All-time counts of 20 billion videos are 320 GB, 912 GB for 57 billion | 16 bytes each | assumed |
| 150 million distinct videos an hour, 2.4 GB of counts; a day in minute buckets at most 192 GB; 30 days in hour buckets 1.3 TB | the persona's guess of 150 million; 12 billion × 16 bytes; 150 million × 720 × 12 bytes | assumed |
| In the hour's list, rank 1,000 has about 25,800 views and 26 more than rank 1,001 | Zipf with exponent 1 over 150 million videos: 500 million ÷ (19.4 × 1,000) | assumed |
| A sketch that can't mix up those two needs 67 million entries, 1.2 GB against 2.4 GB exact | worst-case error 3.5/M of the stream, 18 bytes an entry [2], the persona's fetch; arithmetic | assumed |
| A third of the traffic on one video is 84,000 views a second on one key | 30% × 280,000 | assumed |
| A day of view IDs is 192 GB, an hour at peak 16 GB | 16 bytes each | assumed |
| YouTube retired its Trending page in July 2025 and counts a view from the start of playback since August 2026 | [1], [5], search excerpts | assumed |
| Remembering 30 days of view IDs to take single views back would be 5.8 TB; a ruling by video and minute has at most 43,200 entries | 12 billion × 16 bytes × 30; 30 × 1,440 (1.6) | assumed |
| Views and rulings kept 35 days are 42 TB before copies | 1.2 TB a day (1.9) | assumed |
| Counting must run at twice the peak to clear an hour's backlog in an hour; the burst alone needs 1.5 times | C − 1 ≥ 1; (3 − C) × 10 ≤ (C − 1) × 30 (2.7) | assumed |
| With a zone lost, twice the peak is 1.33 times, so a 2-minute stall clears in 6 minutes | 2 ÷ 0.33 (2.7) | assumed |
| Accepting views must run at 840,000 a second, 84 MB/s | 3 × 280,000 × 100 bytes (2.7) | assumed |
| 1,000 rulings a minute of 43,200 minutes each would be 720,000 changes a second, more than the views | arithmetic (2.8) | assumed |
| 100,000 reads a second | a guess: 83 million viewers opening a chart every 15 minutes make 92,000 (2.1) | assumed |
| Senders need about 100 GB between them to keep an hour of views at peak | 28 MB/s × 3,600 s (2.11) | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| Do a zone's senders carry at most 40% of views (NFR3, LLD2)? | the staff engineer | yes, assumed; if not, losing that zone stops the lists |
| Can senders say up to what time they have sent everything (2.11, LLD2)? | the staff engineer | yes, assumed; if not, NFR3 covers our own counting, not what feeds it |
| Can the judge send numbers by video and minute (1.6, FR3)? | the staff engineer | yes, assumed; if it can only send view IDs, 5.8 TB of them are kept, or something in between adds them up |
| How many different videos are viewed in an hour (F, NFR1)? | the staff engineer | 150 million, assumed; at 400 million the 30 days take 3.5 TB instead of 1.3, same design |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| youtube-top-k | all | design | none | `/new-design youtube-top-k` |

## Reader test

12/31/26, a fresh reader with eight questions. It would build the right system. To the staff engineer as C8 to C13: silent senders against "never silently incomplete", FR2's unnamed exceptions, a wrong "ever" that nothing repairs, whether a list may come out late with a later cutoff, which misses count, and which list FR1 gives. Wording: how often lists come out, an outage under an hour, how the 1% is counted, what may be below zero, a ruling with some old minutes, a repeat after 24 hours. Left to the design: when a list looks at what is public, how a list is named for a recount, a video nobody has said is public, who may call what, how long rulings' IDs are kept.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | FR2 | "Published after it arrived" doesn't say which side of the cutoff counts |  | cutoff after it was accepted (round 2) | 12/31/26 |
| C2 | FR4, FR2 | Hiding a video changes a published list |  | named as an exception (round 2) | 12/31/26 |
| C3 | FR3, EC2 | A ruling comes before its views, and is refused for going below zero | refused and sent again; kept; a duty on the judge | applied at once, below zero for up to 24 hours, which replaces 1.6's refusal (3.1) | 12/31/26 |
| C4 | NFR3, NFR4 | Senders lost with a zone would hold up every list |  | those silent for 2 minutes don't count (2.11, 3.2) | 12/31/26 |
| C5 | FR4, FR5 | A deleted video's counts go in 30 days, stored views in 35 | an exception; one number | everything within 40 days (3.3) | 12/31/26 |
| C6 | FR1, NFR3, FR2 | "Exact" with 1% of senders behind and views dropped |  | exact over what was accepted by the cutoff (3.4) | 12/31/26 |
| C7 | NFR2, NFR1, NFR4, EC1, EC2 | Growth, failures and bursts make lists late |  | named as exceptions, and a skipped list is a miss (3.5, 3.6) | 12/31/26 |
| C8 | NFR3 | "Never silently incomplete" with late and silent senders | say it on the list; or promise less | one number on every list, and none at all once silent senders carry over 40% | 12/31/26 |
| C9 | FR2, EC3, LLD4 | "Every view" against the ones refused |  | named in FR2 | 12/31/26 |
| C10 | FR5, FR1 | A wrong "ever" is found and never repaired | an operator corrects it; or the design's | an operator can correct it from the next list on, which reverses "changes nothing" | 12/31/26 |
| C11 | NFR3, NFR2 | A list held back over an outage passes later without its last minutes |  | the cutoff is fixed and senders are checked at it: skipped for good if they fail; late only if our counting is; the 30 days take the first minute's cutoff that passes | 12/31/26 |
| C12 | NFR2, NFR4, EC1, EC2 | Does a miss in an outage use up the 1% |  | no | 12/31/26 |
| C13 | FR1, NFR2 | "The last 60 full minutes" at the moment of asking |  | in the latest list, made every minute, or every hour for the 30 days | 12/31/26 |
| C14 | NFR3, NFR2 | "Skipped for good" against the 30 days' list trying again |  | named in NFR3 | 12/31/26 |
| C15 | NFR3, FR1 | One sentence with five conditions |  | split; shares are of all recent views; an idle sender still speaks (LLD2) | 12/31/26 |
| C16 | NFR5, NFR3 | "Last complete list" may miss senders |  | "last published list" | 12/31/26 |
| C17 | NFR4, NFR3 | A lost zone's senders carry over 40% | NFR3 wins; or assume they don't | both | 12/31/26 |
| C18 | EC4, FR1, EC5, LLD4 | Three things make a list short, one was named | for whatever reason; or named | the three named | 12/31/26 |
| C19 | FR5 | A correction: a total, or the minutes that were wrong |  | the minutes or hours, and "ever" with them, or "ever" alone | 12/31/26 |
| C20 | NFR3, LLD2 | "Sent everything" may leave views in flight, or not yet judged, out |  | everything started up to then is saved here; the judge takes 5 seconds or lets it pass | 12/31/26 |
| C21 | NFR3 | A silent sender's share of recent views fades while its old views are missing | for 24 hours; until caught up | it keeps its last share until it has caught up or is retired | 12/31/26 |
| C22 | NFR3, EC3 | Views refused for a fast clock are on no list's figure | on the figure; the alarm is enough | a sender with a fast clock counts as silent | 12/31/26 |
| C23 | FR3, FR1 | A ruling is refused after 30 days, the list covers 720 full hours |  | 31 days; views and rulings kept 36 days, 43 TB | 12/31/26 |

## Humanizer

12/31/26, by the lead, with no humanizer skill in the session. The rows are the staff engineer's final wording, pasted unchanged; the Problem Statement was read again and not changed.
