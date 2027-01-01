# A custom index vs Elasticsearch for Yelp

Design: [yelp](../design_docs/yelp/rfc.md) · Compared with: Hello Interview's [Yelp](https://www.hellointerview.com/learn/system-design/problem-breakdowns/yelp) · Raised by: review round 1, R1-1 ([ledger](../design_docs/yelp/review-ledger.md)) · Decided: 12/29/26, the custom index, by the persona standing in for the user

## The question

A search names a place, perhaps a category and some words, and wants the best businesses nearby. There are 10 million businesses and a peak of 17,400 searches a second. What holds the index?

## The three answers

| | Elasticsearch | PostgreSQL with extensions | Custom index in memory |
| --- | --- | --- | --- |
| Whose | Hello Interview, rated great | Hello Interview, rated great | This design |
| Place | Built in | PostGIS | A quadtree, a map split in four until each part holds at most 500 |
| Words | Built in, with ranking | `pg_trgm` | Lists per word in each part of the map |
| Fed by | A change stream from the database | Nothing: it is the database | A query every 5 seconds for changed rows |
| Extra systems | A search cluster and a pipeline | None | Purpose-built search servers |

[Elasticsearch](../concepts/elasticsearch.md) is a search engine that keeps its own copy of the data. [Geospatial indexes](../concepts/geospatial-indexes.md) explains the quadtree and PostGIS.

Hello Interview adds that some interviewers forbid Elasticsearch because it hides the problem. What they then want is a quadtree, an exact distance check as a second pass, and the most selective filter first. This design is that version of the interview, built out.

## Where they part

All three find the businesses in range quickly. The cost is in ranking them. In a dense city, 20,000 match within 2 km, and the best of them depends on distance, rating and number of reviews together (NFR2). So every match has to be scored before the top 20 are known.

| | Work at peak |
| --- | --- |
| PostGIS on the read copies, fetching 20,000 rows a search | 70 cores before any scoring |
| Custom index, scores beside the positions in memory | 10 cores in all |

That rules out PostgreSQL at this load, or at least makes it dear. At a tenth of the searches it would be 7 cores and the simplest answer by far.

**Against Elasticsearch the case is thin.** It can hold 10 GB of businesses in one shard, score with distance and rating, and stay within a minute of the database. The RFC's objection is that the process which builds the index needs its own failover. What remains is taste: a stream and a cluster to run, or a few hundred lines of matching code to own. The RFC names that as its own drawback, "hand-built word matching": no spelling mistakes, no languages, no synonyms beyond what the team writes.

## When each is best

- **PostgreSQL alone:** up to about a thousand searches a second, or sparse areas. One system and no lag.
- **Elasticsearch:** words matter more than places, the company already runs it, or the team would otherwise write a search engine. In practice this is the common choice.
- **Custom index:** the data fits in memory, the ranking is fixed and simple, and searches are many. Or the interviewer has said "no Elasticsearch".

## The second difference: the average rating

Both store the average with the business and update it in the same step as the review. Both skip a queue, since reviews are rare: about 1 a second in Hello Interview's estimate, 35 at peak here.

Hello Interview guards the update with the number of reviews: write the new average only if the count is still what was read. That works while reviews are only added. Here a review can also be replaced (FR3), and a replacement leaves the count alone. Take 100 reviews with an average of 4.0:

| | Ana changes 1 star to 5 | Bo changes 5 stars to 1 |
| --- | --- | --- |
| Reads | 4.00, count 100 | 4.00, count 100 |
| Writes, if the count is 100 | 4.04 | 3.96 |

Both checks pass, and 3.96 stays although the true average is 4.00. The cure is a version number in place of the count, or a lock on the business row, as here. This design also stores the sum of stars and the count, so no rounding piles up.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| "Pizza in The Mission" | A table of places with their outlines. Each business stores the names of the areas it lies in | Out of scope: callers bring coordinates |
| One review for each person | A unique constraint on user and business | The same, as the table's key |
| Few results nearby | Not discussed | The search widens to the nearest 100, up to 40 km (EC3) |
| Hidden reviews | Out of scope | A review-checking service can hide and show them (FR5) |

The first row is Hello Interview's follow-up for senior and staff candidates, and the part of its answer worth learning beyond this design. Precomputing the area names turns a shape question into a word lookup in the same index.

## In an interview

Propose Elasticsearch fed by change capture, and mention PostGIS as enough at this size. Then offer the inside: quadtree, second pass, most selective filter first. Say "20,000 matches have to be scored, whichever index finds them" before the interviewer does.

## Check your understanding

1. Searches gain a filter "open now". In which order should each answer apply place, words and hours, and why?
2. The change stream stops for an hour. What do searches show in each design, and how would anyone notice?
3. Could the lost rating above happen if each review sent "add 4 stars" to the row in place of a new average? What does that leave unsolved?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/yelp/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own arithmetic:** 7 cores at a tenth of the load, and the example of the two changed reviews. That Elasticsearch can meet these rows is a judgment from its documented features; nobody here has measured it.
