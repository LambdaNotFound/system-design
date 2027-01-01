# Inverted index

## What it is
An inverted index maps each word to the list of documents that contain it, called its posting list. It answers "which documents have this word?" by reading one list, where a scan would read every document.

## Why it matters
A collection of 3.6 trillion posts at 1 KB each is 3.6 PB. Finding a word by reading the text means reading all of it, and spreading it over 1,000 machines still leaves each with 3.6 TB per search. An ordinary database index doesn't help, because it finds a value by its beginning. With an inverted index, the cost follows the length of the lists for the words searched.

Used in: [yelp](../design_docs/yelp/) (one small index for each map area)

## How it works
1. **Cut the text into terms.** A tokenizer splits it into words, then lowercases them and may reduce them to a root, so "Foxes" becomes `fox`. Queries go through the same steps, or they would miss [1].
2. **Append to the lists.** Each term in the document gets one entry, a posting, holding the document's ID and often the word's position in the text. Lists stay sorted by ID, which lets an engine store the gaps between IDs in a few bits each.
3. **Combine lists for a query.** Two words that must both appear are an intersection: walk both lists together and keep the IDs they share. Either word is a union. A phrase is an intersection that also checks that the positions are adjacent [2].
4. **Return the best few.** If IDs grow with time, reading the lists from the end gives the newest matches first, and the walk stops when the page is full [2].
5. **Write in segments.** Changing thousands of compact lists in place is slow. Lucene, the library inside Elasticsearch, writes new documents to small files that never change, called segments, and merges them in the background. Deleted documents disappear at a merge [3]. A query reads every segment, and a new document is found once its segment opens, by default within a second in Elasticsearch [4].

**Worked example.** Five posts, with IDs in order of time:

| ID | Text |
|---|---|
| 1 | Taylor Swift tonight |
| 2 | Taylor made a swift exit |
| 3 | swift boats |
| 4 | Taylor Swift tickets |
| 5 | taylor is home |

The index holds `taylor → 1, 2, 4, 5` and `swift → 1, 2, 3, 4`. A search for both words starts at the ends, 5 and 4. The larger ID can't be in the other list, so its side steps back to 4, and post 4 matches. Posts 2 and 1 follow. For the phrase "taylor swift", the words sit at positions 1 and 2 in posts 4 and 1, but at 1 and 4 in post 2, which drops out. A page of one result stops at post 4 and never reads the rest.

## Trade-offs and variants
**Sorting by something that changes.** Newest-first is cheap because the order never changes. Most-liked-first isn't. Three ways to get it:

| Approach | Cost of a like | Cost of a search | Picks it |
|---|---|---|---|
| Count kept beside the index, one number per document | one write | reads the count of every match | a search matches few documents |
| A second set of lists, sorted by likes | one write per word: 100,000 likes/s on 100-word posts is 10 million writes/s | reads only the top | likes are rare |
| The same lists, updated only when the count doubles | 11 updates in a post's first 1,024 likes | reads extra candidates, then sorts them by their true counts | likes are frequent and a slightly wrong order is acceptable [5] |

**Phrases.** Positions make the index larger, and a phrase of two common words still walks two long lists. Indexing each pair of neighboring words as its own term turns "taylor swift" into one lookup [6]. The price is many more terms, so one remedy is to index only the pairs likely to be searched [5].

**Splitting over machines.** The split can follow the documents or the words, also called a local and a global index [11]:

| | By document | By word |
|---|---|---|
| A machine holds | every list, for its share of the documents | the whole list, for its share of the words |
| New 100-word post | one machine | up to 100 machines |
| One-word search | every machine | one machine |
| Two-word search | each machine intersects its own part | one list travels to the other's machine |
| Machine lost | each search misses a fraction of its results | searches for some words find nothing |
| Hot spot | none: every search is work for all | the machine with a popular word |

Search engines usually split by document, because intersections stay local and a lost machine costs only some results [7]. Splitting by word suits single-word searches over short, capped lists.

**Ten times the load.** With ten times the documents, ten times the machines answer every search, and each search waits for the slowest. Splitting by time as well helps newest-first searches: the latest tier usually fills the page, and older ones are read only when it doesn't. Ten times the searches takes more copies of each part, or a cache if results don't depend on who asks.

**Keeping up with the database.** The index is a copy. An application that writes to one and then the other can crash in between, and that post is never found. Following the database's log of changes closes the gap: after a crash the indexer repeats from its last recorded place, which is harmless when entries are keyed by document ID. Until it catches up, a search can return a deleted post, so results are checked against the database before they are shown.

**Deep pages.** To show results 10,001 to 10,010 by offset, each machine must produce its top 10,010. Elasticsearch stops at 10,000 by default and offers a cursor, the last sort value seen [8].

**When a separate engine is too much.** For a small collection, the word index built into a relational database is enough. It changes in the same transaction as the row, so nothing falls out of step.

## In real systems
- **Twitter's Earlybird** appends postings in time order and reads them backward. Each server holds 12 segments of about 8.4 million tweets, and only one accepts writes. In 2012, tweets were usually searchable within 10 seconds and a query took 50 ms on average [2].
- **Facebook's post search** held over a trillion posts and 700 TB in 2013. That was too much for memory, so most of it sat on flash with the busiest parts in memory. It followed changes in the MySQL databases to stay current [9].
- **Unicorn**, the engine under it, splits by document. Its authors preferred returning some of a person's friends to returning none when a machine is down [7].
- **PostgreSQL's GIN index** is an inverted index inside the database. Since one row can touch many lists, it can hold new entries in a pending list, which every search must then scan as well [10].

## Check your understanding
1. Likes arrive at 100,000 a second and a product manager wants results sorted by exact like count. Compare the three approaches, and say what "exact" costs in each.
2. An index split by word serves "world cup" during the final. Describe what happens to the machines holding those two words, and whether splitting by document would be better or worse.
3. A person deletes a post, and a search one second later still shows it. Name two places the delay can come from, and the step that hides the post without waiting for either.

## My notes
<!-- yours -->

## Sources
1. [Text analysis](https://www.elastic.co/docs/manage-data/data-store/text-analysis), Elastic, undated. Read 12/31/26.
2. [Earlybird: Real-Time Search at Twitter](https://cs.uwaterloo.ca/~jimmylin/publications/Busch_etal_ICDE2012.pdf), Busch and others, ICDE 2012. Read 12/31/26.
3. [Merge settings](https://www.elastic.co/docs/reference/elasticsearch/index-settings/merge), Elastic, undated. Read 12/31/26.
4. [Near real-time search](https://www.elastic.co/docs/manage-data/data-store/near-real-time-search), Elastic, undated. Read 12/31/26.
5. [FB Post Search](https://www.hellointerview.com/learn/system-design/problem-breakdowns/fb-post-search), Hello Interview, 2024. Read 12/31/26.
6. [Shingle token filter](https://www.elastic.co/docs/reference/text-analysis/analysis-shingle-tokenfilter), Elastic, undated. Read 12/31/26.
7. [Unicorn: A System for Searching the Social Graph](https://www.vldb.org/pvldb/vol6/p1150-curtiss.pdf), Curtiss and others, VLDB 2013. Read 12/31/26.
8. [Paginate search results](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/paginate-search-results), Elastic, undated. Read 12/31/26.
9. [Under the Hood: Building posts search](https://engineering.fb.com/2013/10/24/core-infra/under-the-hood-building-posts-search/), Facebook, 2013. Read 12/31/26.
10. [GIN Indexes](https://www.postgresql.org/docs/current/gin.html), PostgreSQL documentation, undated. Read 12/31/26.
11. *Designing Data-Intensive Applications*, ch. 6, "Partitioning", on splitting secondary indexes by document or by term. From memory.
