# Scoping record: Facebook Post Search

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

The user asked on 12/31/26 to "just align with hellointerview's requirements", so rows come from that article [1] where it has an answer, and the interview asks only what it leaves open. The user answered the interview and the sweep.

On 12/31/26 the user then handed the review to a persona, a FAANG staff software engineer run as a subagent: "let the staff engineer persona to review it with a subagent, to see if he signs it". The rows it changed (C4 to C11) are its decisions, and it signed the doc on 12/31/26 on that authority. The user answered the interview and saw the rows in summary, and has not signed the doc or said they have read it in full.

On 01/01/27 the user asked for the design itself: "Let's try one more design with the staff engineer and system design coach, using the subagents. Pickup a topic from the list". Claude picked this one. A new staff engineer, not the one that signed on 12/31/26, read this doc, accepted its exact text with no amendment, and decides in the design loop for the user, who still has not said they have read it.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | What the article leaves open: which 10,000 posts, and deleted posts | done |
| 2 | Scale, failure and correctness | cut |
| 3 | Trade-offs and walk-back | cut |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system | |
| Who it serves | settled by the article: people who create, like and search posts | FR1 to FR5 |
| Done means | settled by the article's requirements | FR and NFR wording |
| Scale | settled by the article's estimates | NFR1 |
| Failure behavior | settled: a lost machine or zone hides nothing (C3), deletes don't wait for the index (G1); assumed: 99.99%, and an hour's outage of the feed | NFR5, EC4 |
| Correctness bar | settled: at most 10,000 posts (F5, 1.1), deleted posts gone in 1 minute (1.2); likes right to within a factor of two (C2); assumed: a like counts once, and a deleted post's place may stay empty | FR2, FR5, NFR3, NFR4 |
| Existing state | assumed: posts already made are searchable too | NFR4 |
| Blast radius | collapsed: greenfield, no outside callers | |
| The tail | assumed by the staff engineer: 5 seconds for 99.99% of searches, and pages that hold for 10 minutes | NFR5, EC5 |
| Operations | collapsed: left to the RFC: index lag, cache hit rate, failed searches | |
| Imposed constraints | settled: no ready-made search engine, the article's solution as the start (F4) | LLD1, LLD2 |
| The boundary | settled by the article; assumed: no editing, no taking back a like, no region loss | `Out of scope:` line |
| The null option | settled: scanning 3.6 PB for each search | Problem Statement |

## Evidence

- [1] [FB Post Search](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-post-search), Hello Interview, 2024, read 12/31/26, signed in
- [2] [Inverted index](../../concepts/inverted-index.md), this repository's note and its sources
- [3] [All Our N-gram are Belong to You](https://www.research.google/blog/all-our-n-gram-are-belong-to-you/), Google Research
- [4] [Under the Hood: Building posts search](https://engineering.fb.com/2013/10/24/core-infra/under-the-hood-building-posts-search/), Facebook Engineering, 2013

| Claim | Source | Label |
| --- | --- | --- |
| [1]'s functional requirements are creating and liking posts, searching by keyword, and sorting by recency or like count | [1] | observed |
| [1] leaves out fuzzy matching, personal results, privacy rules, relevance ranking, pictures and media, and results that update live | [1] | observed |
| [1]'s bars are a median under 500 ms, a high volume of requests, a new post searchable in under 1 minute, every post discoverable, old ones more slowly, and high availability with no number | [1] | observed |
| [1] assumes the interviewer forbids Elasticsearch and a database's full-text index | [1] | observed |
| [1] takes 1 billion people, one post, ten likes and one search each a day, in days of 100,000 seconds: 10,000 posts, 100,000 likes and 10,000 searches a second, with searches bursting to ten times that or more; 3.6 trillion posts of 1 KB over ten years | [1] | observed |
| [1] treats a search for several words as a phrase: it drops a post where the words are apart | [1] | observed |
| [1]'s answer: two inverted indexes in Redis, a list by creation time and a sorted set by likes, split by keyword; Kafka before the ingestion servers; pairs of words as their own terms; like counts written only at milestones such as powers of two, then twice as many candidates fetched and sorted by true counts; results cached for under a minute, also at a CDN; lists capped at 1,000 to 10,000 posts; rarely searched words moved to cheap storage | [1] | observed |
| [1]'s cap on a word's list contradicts its own bar that every post is discoverable | [1] | inferred |
| [1] says nothing about deleting or editing a post, or about a post liked twice by one person, except that a reader asks in the comments | [1] | observed |
| With 1 billion posts a day, a word in 1% of posts fills a list of 10,000 in 86 seconds, and a word in 0.01% of them in 2.4 hours | arithmetic on [1] | inferred |
| Writing each new post's 100 words to two indexes is 2 million writes a second, and updating every word of a post on every like is 10 million | arithmetic on [1], which takes 100 words as its example | inferred |
| Google's published word sequences kept 315 million pairs from 1.02 trillion words, those seen at least 40 times | [3], read by the staff engineer as an extract | inferred |
| Facebook's post search kept an index of over 700 TB, in 2013 | [4], read by the staff engineer as an extract | inferred |
| Every pair of 3.6 trillion posts, in two orders and two zones at 8 bytes, is 11.4 PB, and 1.2 to 3.5 PB once each list is cut to 10,000, if 10 to 30% of entries are of rare pairs | arithmetic on [1] and [3]; the share is the staff engineer's guess | assumed |
| A like count kept only at powers of two can put a post behind one with fewer likes, as long as it has less than twice as many | arithmetic | inferred |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| `fb-post-search` | all | design | none | `/new-design fb-post-search` |

## Reader test

### 12/31/26: the phase 5 read

A fresh reader got the system right from the doc alone: hand-built indexes, which posts each sort order reaches, phrases only, the factor of two in likes, the load, and what is banned or preferred.

Fixed in the wording: who may delete a post, letter case for phrases (FR4), what "newest" means (FR5), that NFR3's likes count toward FR5's order, averages against peaks (NFR1), EC1 naming the row it relaxes, the hot post's own likes (EC3), one region, and a link to the article.

Put to the user: whether the 10,000 most liked may be approximate (C2), results missing after a machine is lost (C3), and deletes while the index isn't fed (G1).

Left to the design: what counts as a word (punctuation, hashtags, accents, languages without spaces), page size and what a result shows, ties in likes, paging while results change, loading existing posts, how deleted text is erased, catch-up capacity, memory for rare pairs, where the 500 ms is measured.

### 12/31/26: the final check

A second reader would build the same system. It reported that it had been given this repository's instructions and the three sweep answers along with the doc, so it wasn't a fully clean read of FR5, NFR5 and EC4.

Its contradictions were exceptions that didn't name every row they relax, so the decisions stand and only the wording changed: NFR4 now names NFR3 (a new post with no likes can't be among the 10,000 most liked), EC4 names FR5, NFR4 and NFR5, and FR5 allows for NFR3's minute. EC1 said that some posts may be missing, with no limit, and now says which are found. EC2 says half of the searches, as NFR2 does.

Left to the design: stable pages while new posts arrive, a limit on slow searches, whether new writes wait behind a backlog, storing who liked what (about 36 trillion records), write availability, and whether rare pairs fit in memory or go to disk.

### 12/31/26: the second final check, after the staff engineer's review

A third fresh reader would build the same system and found no conflict in it. Two exceptions left out a row (C9), and two rows could be read two ways (C10, C11). The staff engineer decided all of them, then read the doc again and signed.

Left to the design: what counts as a word, where the 500 ms is measured, what happens after EC5's 10 minutes, whether posts made after a repair wait behind the backlog, loading the existing posts, write peaks, write availability, and what a result shows. The staff engineer asks that the RFC state its write peak and where it measures the 500 ms.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | the article's "every post is discoverable" and its cap on each word's list | A capped list loses posts, so they can't be found by that word | every post findable, with old ones in slower storage; at most 10,000 | At most 10,000: "just limit to 10k posts findable" | 12/31/26 |
| C2 | NFR4, FR5, LLD2 | NFR4 promises the 10,000 most liked, but counts written only when they double can't tell 1,100 likes from 1,900, so a post can be left out for one with fewer | approximate; exact, at a write per like to every word and pair of the post | Approximate: a post may lose its place only to one with more than half its likes | 12/31/26 |
| C3 | NFR5, NFR4 | NFR5 lets results go missing until a lost part of the index is rebuilt, while NFR4 promises them | a second copy of the index; missing results for a limited time | A second copy in another zone; searches keep working in full | 12/31/26 |
| G1 | EC4, NFR3 | EC4 delays posts and likes while the index isn't fed, and doesn't say whether deletes wait too | deletes keep to the minute; deletes wait too | Deletes keep to the minute | 12/31/26 |
| C4 | FR3, NFR4 | A word in 1% of posts replaces its whole 10,000 in 86 seconds, so a later page can come back empty | keep each search's results for 10 minutes; leave paging to the design | The staff engineer: 10 minutes, as EC5, a condition of signing | 12/31/26 |
| C5 | NFR2, NFR5 | NFR2 bounds only the faster half of searches, so one that hangs passes every row | a limit for 99.99% of searches; none | The staff engineer: 5 seconds, in NFR5, a condition of signing | 12/31/26 |
| C6 | LLD2, NFR4 | Every pair of neighboring words comes to 1.2 to 3.5 PB (the share of rare pairs is a guess), and LLD2's wording held all of it in Redis | cheaper storage for what is rarely searched; memory for all | The staff engineer: cheaper storage, which is the article's own step [1], a condition of signing | 12/31/26 |
| C7 | NFR4 | The user's limit was for a word; applying it to two words was this doc's | mark it assumed; drop it | The staff engineer: marked assumed | 12/31/26 |
| C8 | EC1 | "Only" kept the design from finding more, and the rarest pair is unclear when both lists are full | at least these matches; only these | The staff engineer: at least, for the pair that fewest posts contain | 12/31/26 |
| C9 | EC1, NFR3; EC4, EC3 | Both exceptions left out a row they relax: a new post with no likes can be outside a pair's most liked, and a stopped feed delays the hot post's likes too | name the rows | The staff engineer: EC1 names NFR3, EC4 names EC3 | 12/31/26 |
| C10 | EC4, NFR5 | EC4 named no cause, so losing a zone could count as its outage and hide new posts for an hour, against C3 | leave out the loss of a machine or a zone; allow it | The staff engineer: left out, which keeps the user's C3 | 12/31/26 |
| C11 | EC5, FR5 | Later pages that keep the first page's order break FR5's minute-old counts | the order of that moment; live counts; either | The staff engineer: either, and later pages count as searches, so NFR2 and NFR5 cover them | 12/31/26 |

## Humanizer

12/31/26: every section read against the humanizer's list. No pattern needed a rewrite beyond the sweep's edits to NFR4, NFR5 and EC4; no line was kept against its advice.

12/31/26, after the staff engineer's review: EC5, NFR5, NFR4, EC1 and LLD2 are its wording, kept word for word because its signature depends on that.
