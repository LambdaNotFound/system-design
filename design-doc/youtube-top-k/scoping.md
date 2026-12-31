# Scoping record: YouTube Top K

Mode: interview
Origin: scope-problem 12/31/26
Frame: 12/31/26
Grounded: 12/31/26
Exit check: 12/31/26, not offered

The interview's answers come from a persona, a FAANG staff software engineer run as a subagent, at the user's request on 12/31/26: "Use another subagent to design YouTube top K". The setup is that of 12/30/26: "The subagent of the staff engineer should make the design decisions". On sign-off the user said, on 12/30/26: "Let the subagents make sign them, so I can run these design hands free". So the persona also signs the requirement doc, on the user's authority; the user has not read it. `(guess)` marks an answer it gave from judgment, with no source behind it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: the four lists, what a view is, late views and views taken back, videos that disappear, the boundary | done |
| 2 | Scale, failure and correctness: the load, freshness, counting once, incomplete lists, losing a machine or a zone | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases, the doc stated back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |

## Evidence

This environment's network blocks many hosts. The persona read [2], [3], [4] and [7] and saw the other pages as search excerpts; the lead opened none, so every claim that rests on an outside page is assumed.

- [1] TechCrunch, "YouTube is getting rid of its Trending page and Trending Now list", https://techcrunch.com/2025/07/10/youtube-is-getting-rid-of-its-trending-page-and-trending-now-list. Search excerpt only.
- [2] Apache DataSketches, Frequent Items overview, https://raw.githubusercontent.com/apache/datasketches-website/master/docs/Frequency/FrequentItemsOverview.md. Read, through the fetch tool's extract. The handling of expiry and retractions is my own judgment, not from this page.
- [3] Apache Flink, time concepts, https://raw.githubusercontent.com/apache/flink/master/docs/content/docs/concepts/time.md. Read, through the extract.
- [4] Apache Kafka, design, https://raw.githubusercontent.com/apache/kafka/trunk/docs/design/design.md. Read, through the extract.
- [5] YouTube Help, "How engagement metrics are counted", https://support.google.com/youtube/answer/2991785. Host blocked. Search excerpt only.
- [6] "Procella: Unifying serving and analytical data at YouTube", VLDB 2019, https://research.google/pubs/pub48388/. Search excerpt only; two other copies were blocked. It lists view counters in pages among its workloads. I rest no number on it.
- [7] This repository: design-doc/youtube/requirement.md, rfc.md and design-doc/job-scheduler/requirement.md, read in full; design-doc/youtube/scoping-interview.md, searched lines only.

| Claim | Source | Label |
| --- | --- | --- |
| 280,000 plays start a second at peak, 12 billion views a day, 139,000 a second on average | `design-doc/youtube/requirement.md` and its log, guesses there; 12 billion ÷ 86,400 | assumed |
| Public view counts are out of the YouTube design's scope, so nothing there counts views | `design-doc/youtube/requirement.md` | observed |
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

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
