# Choosing a database

## What it is
Choosing a database is matching a system's needs to what each kind of store does well. This note gives the order of the questions. It starts from PostgreSQL and looks for a reason to leave, so that every step away from it is paid for by a need that someone can name.

## Why it matters
The common mistake is to pick for fame or for imagined scale. A shop with 3,000 writes a second that chooses Cassandra "because it scales" gives up joins and transactions, and gets capacity that it never uses. The mistake is slow to undo. OpenAI kept one PostgreSQL primary for ChatGPT partly because splitting it would mean changing hundreds of endpoints, over months or years [1].

Used in: [yelp](../design_docs/yelp/) and [ticketmaster](../design_docs/ticketmaster/) (stayed with PostgreSQL), [delivery-service](../design_docs/delivery-service/), [whatnot](../design_docs/whatnot/), [uber](../design_docs/uber/) and [news-feed](../design_docs/news-feed/) (left it for CockroachDB), [url-shortener](../design_docs/url-shortener/) (DynamoDB), [netflix](../design_docs/netflix/) (CockroachDB for rights, Cassandra for playing positions)

## How it works
Five questions, in this order. [Database types](database-types.md) describes the products behind the answers.

1. **How is it read?** By one key, as a sorted range under a key, or by joins and questions nobody planned? This removes the most options, so it comes first.
2. **What must change together, and how old may a read be?** One row, or several at once? [Consistency models](consistency-models.md) names the degrees of freshness.
3. **How much?** Size, writes a second, reads a second, each against what [one machine](capacity-numbers.md) holds.
4. **How long may writes stop** when a machine dies? Half a minute, or a few seconds?
5. **What totals are needed?** None, a few known ones, or any that someone thinks of?

```mermaid
flowchart TB
  start(["PostgreSQL"]) --> q1{"Joins, or questions<br/>nobody planned?"}
  q1 -->|no, by key or range| q2{"Several rows<br/>change together?"}
  q1 -->|yes| q3{"Writes and size<br/>fit one machine?"}
  q2 -->|yes| q3
  q2 -->|no| q4{"Writes and size<br/>fit one machine?"}
  q3 -->|no| dsql["Distributed SQL,<br/>or sharded PostgreSQL"]
  q3 -->|yes| q5{"Writes may stop<br/>for half a minute?"}
  q4 -->|no| kv["DynamoDB<br/>or Cassandra"]
  q4 -->|yes| q5
  q5 -->|yes| pg["Stay, add read copies<br/>and a cache"]
  q5 -->|no| dsql2["Distributed SQL,<br/>or DynamoDB by key"]
```

Totals come last because they seldom move the main store. They add a second one beside it: [rollups](rollups.md) for known totals, a column store for any others, a nightly job when tomorrow is soon enough.

**Worked example.** Three systems, one pass each:

| | Payroll run | Chat history | Short links |
|---|---|---|---|
| Read | by person, and joined for reports | the last 50 messages of a chat | by code |
| Changes together | a payment and its outgoing message | one message | one link |
| How much | 1 million payments in 5 hours, 56 a second | 200,000 messages a second | 57 TB, 68,000 reads a second after the cache |
| Writes may stop for | a minute | a few seconds | 10 minutes a month |
| Totals | by person and year | none | none |
| Result | PostgreSQL, with room to spare | Cassandra, key `chat_id`, sorted by time | DynamoDB |

The short links are this repository's own design. Size pushed it out of one machine, and reads by key alone made the cheaper exit possible.

## Trade-offs and variants
**What each exit costs:**

| Step | Reason to take it | What it costs |
|---|---|---|
| Read copies and a cache | reads, 10 or 100 for each write | old data for a moment |
| Sharded PostgreSQL (Citus) or MySQL (Vitess) | writes or size, and the team knows SQL | joins and cheap transactions only within a shard |
| Distributed SQL | the same, or failover in seconds | each write waits for a majority of copies |
| DynamoDB, Cassandra | writes or size, with few known queries | no joins; a table for each question |
| A column store beside the main one | totals over history | a second copy to keep in step |

**Read copies don't help writes.** Every copy applies every write. With reads at 100 to 1, copies and a cache are the cure. With writes near the limit, only splitting the data is.

**Failover is the question people forget.** Three designs here left PostgreSQL with a failover of 20 to 30 seconds among the reasons. Only in whatnot did a requirement rule that out, since an auction must go on within 10 seconds. Uber allows a minute and delivery-service names no limit, so there the shorter stop was a preference, and an interviewer may ask what it is worth.

**Beliefs that no longer hold, or never did:**

- **"Cassandra can't give a fresh read."** Each request picks how many copies must answer, and majorities on both sides overlap [2]. What it lacks is joins and transactions over several partitions.
- **"Cassandra can't group."** It can, along the primary key, in the order of its columns [3]. It can't group by anything else.
- **"DynamoDB's strong reads stop at the region."** Global tables now offer strong reads across regions, for a longer wait on each request. The default is still the eventual kind [4].
- **"Vitess shards PostgreSQL."** Vitess is for MySQL [5]. Citus is the PostgreSQL extension [6].
- **"This product is CP, that one AP."** The [label](cap-theorem.md) belongs to a setting. The same DynamoDB table answers one read from any copy and the next one strongly.

**Two stores or one?** Each further store needs a feed, an alarm on its delay and someone who knows it. PostgreSQL also does text search, JSON and job tables at modest size, so a second store should wait for a measured limit.

At ten times the load, ask the third and fourth questions again. The first two rarely change, which is why they come first: a store that fits the reads survives growth, and one picked for growth alone may never fit the reads.

**In an interview,** the sentence is: "I start with PostgreSQL and look for the reason to leave." Then name the reason with its number, or say that there is none.

## In real systems
- **OpenAI** serves millions of queries a second from one PostgreSQL primary and nearly 50 read copies. Write-heavy work that splits well moves to Azure Cosmos DB, and new tables go to such systems by default [1].
- **Cloudflare** built customers' traffic totals in PostgreSQL and served them from Citus, and moved to ClickHouse, a column store, as traffic reached 6 million requests a second [7]. Here totals are the main job, so the fifth question picks the main store.
- **CockroachDB** says that noticing a dead node and moving its leases takes a few seconds [8], against the 20 to 30 above.

## Check your understanding
1. A ticket shop has 2 TB, 4,000 writes a second and 60,000 reads a second, and may not stop selling for more than 5 seconds. Walk the five questions. Which one decides?
2. The chat system wants a page with "messages per user per day". Which question does this touch, and why isn't the answer a new main store?
3. Someone proposes Cassandra for payroll, with majority reads and writes. Say what that fixes, and name the step that still breaks.

## My notes
<!-- yours -->

## Sources
1. [Scaling PostgreSQL to power 800 million ChatGPT users](https://openai.com/index/scaling-postgresql/), Bohan Zhang, OpenAI, 2026. Read 12/31/26.
2. [Dynamo](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html), section "Tunable Consistency", Apache Cassandra, undated. Read 12/31/26.
3. [Data Manipulation](https://cassandra.apache.org/doc/latest/cassandra/developing/cql/dml.html), Apache Cassandra, undated. Read 12/31/26.
4. [Global tables: How it works](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/V2globaltables_HowItWorks.html), Amazon Web Services, undated. Read 12/31/26.
5. [What Is Vitess](https://vitess.io/docs/overview/whatisvitess/), Vitess project, undated. Read 12/31/26.
6. [What is Citus?](https://docs.citusdata.com/en/stable/get_started/what_is_citus.html), Citus Data, undated. Read 12/31/26.
7. [HTTP Analytics for 6M requests per second using ClickHouse](https://blog.cloudflare.com/http-analytics-for-6m-requests-per-second-using-clickhouse/), Alex Bocharov, Cloudflare, 2018. Read 12/31/26.
8. [Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), Cockroach Labs, undated. Read 12/31/26.
