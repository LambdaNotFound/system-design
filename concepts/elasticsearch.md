# Elasticsearch

## What it is
Elasticsearch is a search engine that runs on a cluster of machines and is used over HTTP. It takes JSON documents and answers questions such as "red shoes under $50, best match first, with a count per brand". It's built on Lucene, a library that stores an [inverted index](inverted-index.md), and adds splitting, copies and a query language. OpenSearch is a fork of it with much the same design [11].

## Why it matters
A shop searches with `WHERE title LIKE '%running shoe%'` over 20 million products. No ordinary [index](database-indexes.md) helps with a pattern that starts with a wildcard, so each search reads the whole table. It also misses "running shoes for men" typed as "runing shoes", and returns matches in no useful order. A search engine solves all three. It brings a second copy of the data that must be kept in step, and the usual complaint afterwards is a product that was changed a minute ago and still shows the old price.

Used in: no design yet as the chosen store. [yelp](../design_docs/yelp/) considered its library, Lucene, and built a small index of its own.

## How it works
1. **Mapping.** Each field gets a type. `text` is cut into words, lowercased and reduced to roots, so it can be searched. `keyword` is kept whole, for filters, sorting and counts [1].
2. **Shards.** An index is split into primary shards, and each document belongs to one, chosen by a hash of its ID. The number of primaries is fixed when the index is created, and the number of copies can change at any time [2].
3. **Writing.** The primary indexes the document, sends it to every copy in the in-sync set, and confirms when all have it [3]. By default each has also forced it to a log on disk [4].
4. **Becoming visible.** New documents collect in memory and become searchable when a new segment opens, by default every second [5].
5. **Searching** runs in two steps. The coordinating machine asks one copy of every shard for its best IDs and scores, merges them, and fetches only the winners.

**Worked example.** 20 million products at 2 KB give 40 GB, and perhaps 60 GB as an index. Elastic advises shards of 10 to 50 GB [6], so 2 primaries would do and 3 leave room to grow. With one copy each, that makes 6 shards on 3 machines.

A query for page 1 of 10 results asks 3 shards for 10 IDs each, merges 30 and fetches 10 documents. Page 1,000 asks each shard for its best 10,000, merges 30,000 and throws away 29,990. That is why results past 10,000 are refused by default, and deeper reading uses `search_after`, a [cursor](pagination.md) [7].

Scoring (BM25) favors documents where the searched words are frequent, and words that are rare across the whole collection. A match in a short title counts more than one in a long description.

## Trade-offs and variants
**It shouldn't be the source of truth.** It has no transactions across documents, and a change of mapping means rebuilding the index from somewhere else. The normal shape is a database that owns the data and a copy in the search engine. Three ways to keep the copy:

| Way | Delay | Failure |
|---|---|---|
| The application writes to both | none | a crash in between leaves them different for good |
| A job re-reads what changed every few minutes | minutes | misses deletes unless they're marked |
| Following the database's change log, through a queue | about a second | none lost; the follower must be run and watched |

The third is the usual choice. Updates may arrive out of order, so each carries the row's version, and Elasticsearch keeps the higher one.

**When not to use it.** PostgreSQL's own text search handles some millions of documents, in the same transaction as the data, with one less system. Elasticsearch earns its place with relevance tuning, typing mistakes, many languages, counts by category on every search, or sizes past one machine.

**Updates are expensive.** A segment never changes, so an update writes the whole document again and marks the old one deleted, and a later merge cleans up. A like count that changes 1,000 times a second doesn't belong in the document. Store it elsewhere, or update it in steps.

**Sorting and counting** read a column per field (doc values), kept beside the inverted index [8]. That is why it serves dashboards over logs well, and why `text` fields can't be sorted directly.

**Too many shards** is the classic misconfiguration. Every search asks every shard, and each shard costs memory. A thousand shards of 50 MB search far slower than one of 50 GB [6].

| | Elasticsearch | PostgreSQL text search | A search library in the service |
|---|---|---|---|
| Fresh after | about 1 s | the commit | what the design decides |
| Relevance, typing mistakes | strong | basic | as built |
| Extra system | yes | no | no, but extra code |

At ten times the documents, add primaries by re-indexing into a new index and switching an alias. At ten times the searches, add copies, since any copy can answer. Logs are split by day, so that old days are dropped whole.

## In real systems
- **GitHub** tried general engines for code search and then built its own on the same structure. It indexes short runs of characters, since people search code for fragments and punctuation [9].
- **Elasticsearch's replication** keeps a list of copies known to be complete, on its master node, and only those may become primary [3].
- **Yelp's design in this repository** rejects it on one point: a single index writer would need its own failover [10].

## Check your understanding
1. A price changes in the database and the search shows the old one for 40 seconds. List the stages where the time can go, and which to measure first.
2. An index has 3 primaries and 3 TB, and searches take seconds. Explain what the size does to each search and to recovery from a lost machine, and plan the change without stopping searches.
3. A team wants to keep orders only in Elasticsearch, "since it has replicas and a disk log". Give the strongest two arguments against it.

## My notes
<!-- yours -->

## Sources
1. [Mapping](https://www.elastic.co/docs/manage-data/data-store/mapping), Elastic, undated. Read 12/31/26.
2. [Clusters, nodes, and shards](https://www.elastic.co/docs/deploy-manage/distributed-architecture/clusters-nodes-shards), Elastic, undated. Read 12/31/26.
3. [Reading and writing documents](https://www.elastic.co/docs/deploy-manage/distributed-architecture/reading-and-writing-documents), Elastic, undated. Read 12/31/26.
4. [Translog settings](https://www.elastic.co/docs/reference/elasticsearch/index-settings/translog), Elastic, undated. Read 12/31/26.
5. [Near real-time search](https://www.elastic.co/docs/manage-data/data-store/near-real-time-search), Elastic, undated. Read 12/31/26.
6. [Size your shards](https://www.elastic.co/docs/deploy-manage/production-guidance/optimize-performance/size-shards), Elastic, undated. Read 12/31/26.
7. [Paginate search results](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/paginate-search-results), Elastic, undated. Read 12/31/26.
8. [doc_values](https://www.elastic.co/docs/reference/elasticsearch/mapping-reference/doc-values), Elastic, undated. Read 12/31/26.
9. [The technology behind GitHub's new code search](https://github.blog/engineering/architecture-optimization/the-technology-behind-githubs-new-code-search/), GitHub, 2023. Read 12/31/26.
10. [Yelp RFC](../design_docs/yelp/rfc.md), this repository. Read 12/31/26.
11. [Elasticsearch](https://www.hellointerview.com/learn/system-design/deep-dives/elasticsearch), Hello Interview, undated. Read 12/31/26.
