# Scoping record: Yelp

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
Final check: 12/29/26

The interview's answers come from a persona, at the user's request on 12/29/26. The user answered two items directly, what "recommendation" means (SO1) and the load (SO2), and signed the doc on 12/29/26 (SO3), which accepted the defaults in the Open questions table.

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior: what "recommendation" means, the five things callers do, the boundary | done |
| 2 | Scale, failure and correctness: the done checks with a load, a latency, a delay or an outage in them | done |
| 3 | Trade-offs and walk-back: the answers that pull against each other, the edge cases that make the cut, then the doc stated back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | collapsed: a design exercise with no live system (F9) | |
| The null option | settled: one machine can't score a dense city's matches at peak, and one database fails as a whole (F6) | Problem Statement |
| Who it serves | settled: people searching, reviewers, owners, moderators, and the outside review-checking service (F2, F9) | Problem Statement; FR1 to FR5 |
| Done means | settled: each frame check has a row (F3) | FR3, NFR1 to NFR5 |
| Scale | settled (F8, 2.1, 2.2, 2.12); the load and the single country by the user (SO2) | NFR1; Problem Statement |
| Correctness bar | settled: a rating is exact as of at most 1 minute ago, a confirmed change is never lost, and a late retry undoes nothing (2.3, 2.5, 2.6, 1.11) | NFR3, NFR4, EC1, EC4 |
| Failure behavior | settled: search goes on with old data, and calls work again within 1 minute of losing a zone (2.4, 2.15, 3.4) | NFR5, EC2 |
| The boundary | settled (F7, 1.8); no personal recommendations, by the user (SO1) | `Out of scope:` line |
| Imposed constraints | settled: none beyond the five-row caps and interview size (F4) | |
| Operations | collapsed: left to the RFC's Failure Modes; default metrics are p99 latency and error rate per call, and the delay from an accepted review to the rating others see, with an alert when it passes its bar (F9) | |
| Existing state | collapsed: greenfield, nothing to migrate; businesses arrive in one bulk load and then through owners, who can add them (F9, 1.6) | |
| Blast radius | collapsed: greenfield; the callers are the app and website, owners' tools, moderators and the review-checking service (F9) | |

Left to the design, by the answer that says so:

- the formula, and how distance weighs against rating (1.3); where a business with no reviews ranks, which the RFC should state (2.10)
- the bars for opening a business and saving a review (2.1); proposed and not binding: 200 ms and 1 second at p99
- the alert when search data grows old, and what the person searching is told (2.4); what a reviewer sees when a save can't be confirmed (2.5)
- a review that lands just after its business closes, and the owner's own view of a change (2.6)
- how to tell the decision made last from the one that arrives last (2.7), and which text a decision applies to when the author has edited the review since (reader test)
- results per page and the cap on them: 20 and about 200 look sensible (2.8)
- the list of filler words, plurals, accents, capitals and spelling (2.9)
- what the review-checking service must answer about a replaced review, so that a clean one doesn't stay hidden (EC4, final check)
- which categories make up a group, and who keeps that list (2.12)
- how soon search data is fresh again once updates resume (2.4, NFR5)
- how the service recognizes a repeated "add their business" (3.2)
- what EC4 keeps after a delete: only that this person's review of this business is hidden, never the deleted text (3.3)

Agreed, with no row of its own: with all else equal, the nearer business and the higher rating rank first (1.3, 3.4); a search that finds nothing returns an empty list that says how far it looked (1.10, 3.4); each result shows its distance (1.10); "open now" goes by the posted hours in the business's time zone, and a business with none is left out (1.4); an author sees their hidden review marked as hidden (1.5); on a closed business, authors can still edit or delete their reviews and moderators can still hide them (1.6).

## Evidence

Pages were read on 12/29/26. [1] to [6] are the persona's own numbers for its sources.

- [1] [Yelp problem breakdown](https://www.hellointerview.com/learn/system-design/problem-breakdowns/yelp), Hello Interview. The requirements are free to read; the entities, the API and the solution are behind a paywall and were not read.
- [2] [Moving Yelp's Core Business Search to Elasticsearch](https://engineeringblog.yelp.com/2017/06/moving-yelps-core-business-search-to-elasticsearch.html), Yelp Engineering, 2017
- [3] [Nrtsearch](https://engineeringblog.yelp.com/2021/09/nrtsearch-yelps-fast-scalable-and-cost-effective-search-engine.html), Yelp Engineering, 2021
- [4] [Fast Facts](https://www.yelp-press.com/company/fast-facts/default.aspx), Yelp
- [5] [Yelp releases 2025 Trust & Safety report](https://www.stocktitan.net/news/YELP/yelp-releases-2025-trust-safety-w5g77awiel7e.html), Stock Titan
- [6] [Yelp's annual report for 2025](https://www.sec.gov/Archives/edgar/data/1345016/000134501626000019/yelp-20251231.htm). Not read: the site refused the request, and the persona saw only a search excerpt.

| Claim | Source | Label |
| --- | --- | --- |
| [1]'s core requirements are searching by name, location and category, viewing a business with its reviews, and leaving a review with a mandatory 1 to 5 star rating and optional text | [1] | observed |
| [1] puts personal recommendations, map view, and adding, updating or removing businesses out of scope | [1] | observed |
| [1]'s bars are search under 500 ms (no percentile given), high availability with eventual consistency, 100M daily users and 10M businesses | [1] | observed |
| [1] raises one review per user per business, and searching by place name, as follow-up questions | [1] | observed |
| Yelp's older search served an index "a few minutes" old, and some features needed fresh data "within a few seconds" | [2] | observed |
| Yelp split its older search index by region first, then by `business_id % n` within a region | [2] | observed |
| Scoring was the bottleneck in Yelp's search, "since we rely on many features to rank the results" | [2] | observed |
| Yelp's uneven load came from where Elasticsearch placed shards: some nodes "receive the majority of traffic" while others sat underused. The page does not blame busy cities | [3] | observed |
| Yelp had 330M cumulative reviews on 12/31/25, counting the not recommended and the removed ones, and 28M app devices a month in 2025 | [4] | observed |
| Of about 22M reviews in 2025, 70% were recommended, 17% were not, 11% were removed by staff and 2% by their authors | [5] | observed |
| In the US in 2025, Yelp placed more than 1,190 unusual activity alerts and 266 public attention alerts; 75% came from viral posts, with more than 63,100 reviews removed; Yelp may turn off posting on such a page for a while | [5] | observed |
| A viral alert therefore saw about 58 reviews removed: 63,100 / (0.75 × 1,456) | arithmetic on [5] | inferred |
| 5,000 reviews in an hour on one business is 1.4 writes a second | arithmetic | inferred |
| Two failures of the one-table version have cheap fixes: a stored star total and count replaces averaging on each search, and a nearest-first query replaces the fixed box. Scoring thousands of matches per search in a dense city does not | the persona's dump, and [2] on scoring | inferred |
| 5 searches and 3 business pages a person a day, 1M reviews a day, a mealtime peak of 3 times the average | the persona; the user confirmed the load as the size to design for (SO2) | assumed |
| 10M businesses of 1 KB each. The persona's first figure of 20M was a guess, withdrawn for [1]'s | [1] for the count; the persona for the size | assumed |
| The p99 on the 500 ms search bar | the persona (F8) | assumed |
| Searches bunch up in a few busy cities | the persona (F8); [3] does not say so | assumed |
| 5,000 matches in a dense search and 1 µs to score one, so up to 87M scorings a second and about 90 cores | the persona (F6) | assumed |
| About 280,000 hide decisions a day, 3.2 a second and about 10 at peak: 28% of 1M reviews. In [5], 17% came from software and 11% from staff | arithmetic on [5] and the persona's load | inferred |
| At real rates, 100M daily people would write about 430,000 reviews a day, so 1M is roughly double: 22M a year from 28M monthly app devices, at a guessed two monthly users per daily one | arithmetic on [4] and [5]; the ratio is the persona's (2.2) | inferred |
| About 2 billion reviews and 2 TB after five years: 5 × 365M is 1.8 billion, at 1 KB each, starting from none | arithmetic on the persona's load (2.2) | inferred |
| 20,000 matches in the densest search, so up to 348M scorings a second, about 350 cores, and about 520 with a third of the capacity lost. One such search is about 20 ms of scoring | arithmetic on 2.12's 20,000 and on F6's 1 µs (2.12, 2.15) | inferred |
| With 5,000 matches within 2 km, the nearest 100 sit within about 300 m | arithmetic (2.11) | inferred |
| At a tenth of the load, the worst case is about 35 cores of scoring, which one large machine can do: 1,740 searches a second × 20 ms | arithmetic (3.5) | inferred |
| About 4 owners' changes a second, at one a month per business | the persona (2.6) | assumed |
| Manhattan has about 100,000 businesses on 59 km², so about 21,000 within 2 km of a spot | from memory, not read | assumed |
| The proximity service chapter of Alex Xu's *System Design Interview*, vol. 2, lets a changed business show up the next day | from memory, not read | assumed |
| This repo has no concept note or design on location search or ranking; its one location-based design scans service areas, and leaves turning an address into coordinates out | `design_docs/delivery-service/requirements.md:10` | observed |

## Open questions

The most consequential first. The user accepted every default at sign-off (SO3).

| Question | Owner | Default |
| --- | --- | --- |
| Are owners' changes, adding a business included, and hide decisions in scope (1.1 d and e, 1.6)? [1] leaves the first out | user | Yes, both, kept thin |
| Is the country served from one region, and does the service start with no reviews (2.2)? | user | Yes: about 2 billion reviews after five years |
| Does one bar of 1 minute cover every change, owners' changes included (2.6)? | user | Yes |
| What does the app's opening screen show (2.12)? | user | A broad group such as food and drink; a search with no category returns every kind of business |
| Do a search's words leave out the text of reviews (1.9)? If not, search covers about 2 TB of reviews instead of about 10 GB of businesses, and every review save or hide changes what it looks through | user | Yes: only the name, category and description are searched |
| Are legal requests to erase a person's data out of scope, while a hide is remembered after its author deletes the review (3.3)? | user | Yes: only the fact of the hide is kept, never the text |
| Do NFR2's example businesses say what "worth going to" means (3.4)? Their distances and ratings are guesses | user | Yes |
| Does every match within 2 km compete, or the nearest 100 within 40 km where there are fewer (2.11, 3.4)? All three numbers are guesses | user | Yes |
| When updates stop, may search and business pages go on with old data for as long as it takes, so that a review just hidden stays public (2.4)? | user | Yes: search being down is worse |
| Must every call, saving included, work again within 1 minute of losing a zone at peak (2.15, 3.4)? The 1 minute is a guess | user | Yes, with half as much capacity again to pay for it |
| Does a new review count before anyone has checked it, and does a hide outlast its author replacing or reposting it (1.12, 1.11)? | user | Yes, both |
| Is the 500 ms search bar a p99 measured at the server (F8, 2.1)? [1] gives neither | user | Yes |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| yelp | all | design | none | `/new-design yelp` |

## Reader test

**12/29/26, phase 5.** A fresh reader with only the doc was asked ten builder's questions: the dense search, the sparse one, where words are looked up, a second post, an edit to a hidden review, how soon and how right a rating is, 20 minutes without updates, a lost zone, a retried "add their business", and sizing.

- **Right:** nine of the ten, each from the row meant to answer it. Sizing was partly answered, since the doc has no bar for business pages or saves, which 2.1 left to the design.
- **Contradictions:** EC2 fixed 1 minute with no exception, against NFR5 (C14). FR4 stopped reviews that FR3 allows without saying so (C15). It also set the Problem Statement's "search has to stay up" against NFR5's minute of failed calls; NFR5 is the binding row, so nothing changed.
- **Fixed as wording:** FR1, words may match across fields (1.9), and "the same order whoever asks" is back to an order that doesn't depend on who asks (F7); FR5, the last decision made, not the last to arrive (2.7); NFR1, the load has its own `(assumed)` tag; NFR2, "between equals" is now "with all else equal"; NFR3, the recount belongs to the same moment as what is shown; the Problem Statement no longer implies that no single database can have copies.
- **Left to the design:** the formula between NFR2's examples, paging, a business with no reviews, catch-up time and plurals were left there already. New: which text a decision applies to when the author edits while it is on its way. The edited review is sent for checking too, so the next decision settles it.
- **For the user:** while updates are stopped, a review that was just hidden stays public (2.4, NFR5). Added to the open questions.

**12/29/26, final check.** A second fresh reader, given only the doc's path, read the humanized text. It reported that its session had also loaded the repository's CLAUDE.md and a memory index, and that it used neither.

- **Contradictions:** none between two rows. Three places pulled against each other, and all three were wording: the Problem Statement now says search stays up when review writing alone goes down, so it no longer argues with NFR5's minute after a lost zone; NFR3 now marks the author's own review as an exception to its own rule (1.5); FR2 and NFR3 no longer say "visible", since a hidden review is still visible to its author.
- **Also fixed as wording:** FR1, all three filters are optional.
- **Left to the design:** how a retry is told from a second request, whether one search response comes from one moment, how "newest first" treats a replaced review, and what the checking service must answer so that a clean replacement of a hidden review doesn't stay hidden (EC4). Both readers asked which text a decision covers, already on the list.
- **No change:** both readers asked what `(assumed)` covers. It is this repository's tag for a claim nobody has verified.
- These last edits changed wording, not a requirement, so no further reader was sent.

## Conflicts

The decisions here are the persona's. The user accepted them by signing the doc (SO3).

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | 1.10 (b) as first worded, 1.3 | Stopping at 20 matches returns the nearest 20, so a great place 500 m away loses to 20 mediocre ones within 100 m | stop at 20; or let every match within 2 km compete and widen only when they are few | Every match within 2 km competes, and the search widens below 20 | 12/29/26 |
| C2 | FR3 (1.12), EC4 (1.11) | A new review counts at once, but one saved over a hidden one must not | the hide outlasts the save; or saving again lifts it | The hide outlasts it, as an exception to FR3 | 12/29/26 |
| C3 | EC2 as first drafted, arithmetic on [5] | Thousands of reviews in an hour is about 1.4 writes a second, so the case tested almost nothing | drop it; or replace it with the load that hurts | Replaced: 1,000 page views a second on one business, then thousands of its reviews hidden | 12/29/26 |
| C4 | EC3 (1.10), 1.3 | Past 2 km the search still stops at the nearest 20, so the ranking chooses nothing | 20 or 100 matches before the search stops widening (2.11) | 100, with every match within 2 km still competing, as one rule in FR1 | 12/29/26 |
| C5 | F7, F6 | A search with only a location matches every business, about four times the 5,000 matches F6 is sized on | every business; only places people go out to; or a category or words required (2.12) | Every business, with 20,000 matches as the dense case, and category groups for the opening screen | 12/29/26 |
| C6 | 1.3's full-name check, FR4 | Owners can rename their business to a common search word and come first | keep the check; except for category names; or make the name one factor (2.13) | One factor: with all else equal, the exact name ranks first | 12/29/26 |
| C7 | NFR3, NFR5 | When updates to search stop, search can't both stay up and stay fresh | go on with old data; or fail (2.4) | Go on with old data, as an exception to NFR3 | 12/29/26 |
| C8 | 1.3, the cap of five | The ranking checks have no row, and both tables are full | merge latency and scale; merge durability and availability; or leave the checks to the design (2.16) | Latency and scale merged into NFR1; the checks are NFR2 | 12/29/26 |
| C9 | FR1, F6 (2.12 and 2.15 together) | The matches that compete and the spare zone multiply the scoring from 90 cores to about 520 at the ceiling | all matches within 2 km compete; or at most the nearest 5,000 (3.1) | All within 2 km compete: the ceiling is a mix of searches that won't happen | 12/29/26 |
| C10 | FR4, the out of scope line | A retried "add a business" lists it twice, and merging duplicates is out | widen EC1; or accept the duplicate (3.2) | EC1 widened to every request | 12/29/26 |
| C11 | NFR2 as first drafted, 1.3 | A nearest-first list, or a best-rated-first one, passed every check, so the row tested nothing | keep the four checks; or set one reference business against three rivals (3.4) | The reference business, with guessed numbers | 12/29/26 |
| C12 | NFR2, FR1, EC3 | A rival at 20 km never competes under FR1's 2 km, only where EC3 widens | name EC3 in NFR2 (3.4 says the rival "only competes where matches are sparse") | Named in the row; one score can pass all four examples, for instance a rating weighted by its count, minus 0.1 for each km | 12/29/26 |
| C13 | NFR3, NFR5 | Up to 1 minute of failed calls when a zone is lost, on top of data already up to 1 minute old, leaves pages up to 2 minutes old just after, and the persona's wording tied old data only to saves or updates stopping | old data until updates catch up, as 2.4 decided for any stop; or freshness back within the same minute | As 2.4 decided: NFR5's exception now covers the time after a lost zone too | 12/29/26 |
| C14 | EC2, NFR5 | EC2 promised a right rating within 1 minute with no exception, while NFR5 lets data grow old after a lost zone or a stop (reader test) | none open: 2.4 had settled it | EC2 now points at NFR3, which NFR5 relaxes | 12/29/26 |
| C15 | FR4, FR3 | A closed business refuses reviews that FR3 allows, without naming FR3 (reader test) | none open: 1.6 had settled it | FR4 names the exception | 12/29/26 |
| G1 | F3, NFR1 | F3 checks search speed "in Manhattan and in a rural county", and the reworded NFR1 dropped the rural half; by 3.4's own reasoning a p99 over all searches can hide slow rural ones | none open: F3 had settled it | The searches EC3 widens get the same 99% | 12/29/26 |
| G2 | 1.9, 2.9, FR1, EC3 | 3.4 moved "every word must match" out of the rows, but EC3's "fewer than 100 matches" has no fixed meaning without it, which was 1.9's own reason for the rule | none open: 1.9 and 2.9 had settled it | Kept, as a short clause in FR1 | 12/29/26 |

## Humanizer

**12/29/26.** The Problem Statement and every table were read with the `humanizer` skill, keeping the house style. Changed: FR1, FR2, NFR3, NFR5 and EC4, for nested clauses. Every ID, number, tag and bounding word was compared before and after; the one tag that went is `(assumed)` on personal recommendations, because the user settled that exclusion (SO1). No line had to go back to its original wording.
