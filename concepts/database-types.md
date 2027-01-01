# Database types

## What it is
A database type is a family of databases that share a data model: the shape they store data in, and the questions they answer cheaply. Each type makes some reads and writes fast by giving up others. Picking one means matching that trade to the queries, transactions and growth a system needs.

## Why it matters
Whatever the database can't do becomes application code. When Figma split its PostgreSQL tables across servers, it lost transactions between them, so one write could succeed while its partner failed, and the product code had to cope [1]. The choice is also slow to reverse: the first table took about nine months to split [1].

Used in: [delivery-service](../design_docs/delivery-service/), [url-shortener v2](https://github.com/LambdaNotFound/system-design/blob/11c71137501525d8cb257c0ed65781e211e60a16/design-doc/url-shortener/rfc.md) (archived at tag `url-shortener-v2`)

## How it works
Three design choices separate the types.

1. **Shape of the data.** Data can be rows in related tables, a value under a key, a nested document, or nodes joined by relationships. Related tables can answer questions nobody planned for. Key-value, document and wide-column stores are laid out around known queries, and other queries can be slow and expensive [2][3][4].
2. **Layout on disk.** A row store keeps each record together, which suits reading or changing one order. A columnar store keeps each column together, so a total over one column reads only that column, but work on whole rows costs more [5].
3. **Who accepts a write.** This decides how the database grows and what happens when a server dies:

```mermaid
flowchart TB
    subgraph any["Cassandra"]
        a3([App]) -->|write| c1[("Copy 1")]
        a3 -->|or| c2[("Copy 2")]
        a3 -->|or| c3[("Copy 3")]
    end
    subgraph many["CockroachDB"]
        a2([App]) -->|"write to A"| la[("Server 1<br/>leads range A<br/>copies B, C")]
        a2 -->|"write to B"| lb[("Server 2<br/>leads range B<br/>copies A, C")]
        a2 -->|"write to C"| lc[("Server 3<br/>leads range C<br/>copies A, B")]
    end
    subgraph one["PostgreSQL"]
        a1([App]) -->|"every write"| p[("Primary")]
        p -->|copies| s[("Standby")]
    end
```

With one primary, as in PostgreSQL, a standby has to be promoted when the primary fails, and detecting that failure is left to other software [6]. CockroachDB splits its data into ranges, each with its own leader. A write commits once a majority of the range's copies agree, usually two of three [7], and a new leader is elected when one fails [8]. Cassandra has no leader: its copies may differ for a while, and reach the same state eventually [9][10].

**Worked example.** An order in delivery-service takes up to 50 items from one or more distribution centers (DCs), all or nothing. The peak is 350 orders a second, and an accepted order must survive the loss of a zone [11].

- **Cassandra** is atomic only within one partition [9]. An order across DCs changes several, so half an order could stick.
- **DynamoDB** allows 100 items in a transaction [12]. An order for 50 items, each taken from three DCs, changes 150 counts.
- **PostgreSQL** works. An earlier version of the design met the same requirements with one primary [13]. Its locks are shorter, 2.5 ms against 5 ms, but failover needs extra software and refuses orders for 25 s or more [11].
- **CockroachDB** also works, and fails over within seconds with nothing added [11].

The RFC weighs only the last two and picks CockroachDB, mainly to run fewer parts, since either could take the load. In url-shortener v2, size decides: 209 TB rules out a single primary [14].

## Trade-offs and variants
The number after a name is its place among all 442 systems in DB-Engines' December 2026 ranking [15]. The ranking counts web mentions, searches, job offers and similar signals [16], so it measures attention, not fit. DB-Engines files distributed SQL and most analytics databases under relational, so the choice of names in those two rows is this note's. [Choosing a database](choosing-a-database.md) has the questions that lead to a row.

| Category | Most popular | Advantages | Disadvantages | Pick it when |
|---|---|---|---|---|
| Relational | Oracle (1), MySQL (2), SQL Server (3), PostgreSQL (4) | Joins answer unplanned questions [2]. Transactions keep related changes all or nothing. | Usually one primary takes every write [17]. Splitting tables by hand loses transactions and foreign keys across servers [1]. | Data is related and one large server can take the writes: the usual default |
| Distributed SQL | CockroachDB (68), TiDB (82), Spanner (99), YugabyteDB (105) | SQL and transactions across many servers. CockroachDB splits, moves and repairs data by itself [8]. | A write waits for a majority of copies [7]. Keys that only increase overload one range [18]. CockroachDB's free self-hosted license stops at $10M in yearly revenue [19]. | Transactions span more data or writes than one server can hold, or failover must need no added parts |
| Key-value | Redis (8), DynamoDB (18), Memcached (40) | Fast lookup by key. DynamoDB adds partitions as traffic grows [2]. | Queries must be known first [2]. One DynamoDB partition takes at most 1,000 writes a second, of up to 1 KB each [20]. Redis can lose a second of writes even with its append-only log on, at the default setting [21]. | Every read knows its key: sessions, carts, caches |
| Document | MongoDB (5), Firebase Realtime Database (37), Couchbase (44), Firestore (47) | Nested data is read in one query, and new fields need no migration [3]. A change to one document is atomic [22]. | Transactions over several documents cost more [22]. The layout favors the queries it was planned for [3]. | Records are self-contained and vary in shape: catalogs, profiles |
| Wide-column | Cassandra (10), HBase (34), ScyllaDB (71) | Designed for throughput that grows with each server [9]. In Cassandra, writes are cheap appends [23]. | No joins in Cassandra, so data is repeated in a table per query [4]. Copies can disagree for a while [10]. | Very high write rates and a few known queries: messages, events |
| Search engine | Elasticsearch (12), Splunk (14), Solr (22), OpenSearch (28) | Full-text search, ranked by relevance. | In Elasticsearch, new documents appear after about a second [24], and no transaction covers several [25]. | People type words into a search box, or engineers search logs |
| Analytics (columnar) | Snowflake (6), Databricks (7), BigQuery (19), ClickHouse (25) | A query reads only the columns it uses, so totals over large tables are fast [5]. | ClickHouse lacks full transactions and is poor at frequent updates and single-row reads [26]. | Reports and dashboards over history |
| Time series | InfluxDB (31), Prometheus (42), TimescaleDB (60) | Fast appends in time order, and built-in totals over time [27]. | InfluxDB restricts updates and deletes, and can miss the newest points under heavy writes [27]. Prometheus isn't exact enough for billing [28]. | Metrics and sensor readings |
| Graph | Neo4j (20), Neptune (93), Memgraph (124) | Follows stored relationships instead of computing joins [29]. | In a Neo4j cluster, one elected server takes a database's writes [30]. | Questions are about paths: friends of friends, fraud rings |
| Vector | Pinecone (46), Milvus (50), Qdrant (55) | Finds the items most similar to a given one, by comparing embeddings. | Fast indexes are approximate and can miss true matches [31]. | Semantic search, or finding context for an AI model |

The first five can hold an application's main copy of its data, though Redis and Memcached are most often caches. The rest often sit beside one of them, fed from it, for one kind of question [32].

- **PostgreSQL covers several rows.** It indexes JSON documents [33] and has full-text search [34]. Extensions add vectors (pgvector) [31] and time-partitioned tables (TimescaleDB) [35]. Until one of those jobs outgrows it, that saves a second system.
- **A second store has to be kept in step.** No transaction covers both, so the copy lags. In delivery-service, query nodes refuse to answer once their copy is 29 s old [11].
- **At ten times the load,** read replicas add reads but not writes. The next steps are splitting tables by hand, distributed SQL, or moving the write-heavy tables to a store that partitions them. None of these spreads a single hot row, which still lives in one range or partition [18][20].
- **Categories blur.** MongoDB has multi-document transactions [22], and Cassandra has compare-and-set within a partition [9]. The product's own documentation settles what it can do.

## In real systems
- **OpenAI:** runs ChatGPT on one PostgreSQL primary with nearly 50 read replicas, serving millions of queries a second, mostly reads. Write-heavy work that can be partitioned moves to Azure Cosmos DB, and new tables go there too [17].
- **Figma:** looked at CockroachDB, TiDB, Spanner and Vitess, and still chose to split PostgreSQL itself. The team knew PostgreSQL well and had only months of headroom left, so moving to a new database was the bigger risk [1].
- **Discord:** moved its messages from MongoDB to Cassandra, then to the Cassandra-compatible ScyllaDB. The cluster shrank from 177 servers to 72. Busy channels can still overload one partition, so a service in front merges identical reads [23].

## Check your understanding
1. A shop keeps carts by customer ID at 20,000 writes a second. Pick a category. Marketing then asks which customers have item 42 in their cart, every hour. Predict what that query does to the chosen store, and name a second category that would answer it and what keeping it costs.
2. One product's counter gets 2,500 writes a second in a DynamoDB table with plenty of total capacity. Predict what happens. Would CockroachDB, or a PostgreSQL primary with 50 replicas, remove the cause?
3. Suppose every delivery-service order had to come from a single DC. Would Cassandra or DynamoDB become possible? Give the reason for each, and the partition key Cassandra would need.

## My notes
<!-- yours -->

## Sources
1. [How Figma's Databases Team Lived to Tell the Scale](https://www.figma.com/blog/how-figmas-databases-team-lived-to-tell-the-scale/), Sammy Steele, Figma, 2024. Read 12/28/26.
2. [NoSQL design for DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-general-nosql-design.html), Amazon Web Services, 2026. Read 12/28/26.
3. [Data Modeling in MongoDB](https://www.mongodb.com/docs/manual/data-modeling/), MongoDB, 2026. Read 12/28/26.
4. [Data modeling: Introduction](https://cassandra.apache.org/doc/latest/cassandra/developing/data-modeling/intro.html), Apache Software Foundation, 2026. Read 12/28/26.
5. [What is a columnar database?](https://clickhouse.com/docs/faq/general/columnar-database), ClickHouse, 2021. Read 12/28/26.
6. [26.3. Failover](https://www.postgresql.org/docs/17/warm-standby-failover.html), PostgreSQL Global Development Group, 2024. Read 12/28/26.
7. [Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), Cockroach Labs, 2026. Read 12/28/26.
8. [CockroachDB FAQs](https://docs.cockroachlabs.com/docs/stable/frequently-asked-questions), Cockroach Labs, 2026. Read 12/28/26.
9. [Overview](https://cassandra.apache.org/doc/latest/cassandra/architecture/overview.html), Apache Software Foundation, 2026. Read 12/28/26.
10. [Guarantees](https://cassandra.apache.org/doc/latest/cassandra/architecture/guarantees.html), Apache Software Foundation, 2026. Read 12/28/26.
11. [design_docs/delivery-service/rfc.md](../design_docs/delivery-service/rfc.md), this repository, 2026. Read 12/28/26.
12. [Amazon DynamoDB Transactions: How it works](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html), Amazon Web Services, 2026. Read 12/28/26.
13. `design_docs/delivery-service/rfc-draft.md` at the tag `delivery-service-v3`, this repository, 2026. Read 12/28/26.
14. [design-doc/url-shortener/rfc.md at tag `url-shortener-v2`](https://github.com/LambdaNotFound/system-design/blob/11c71137501525d8cb257c0ed65781e211e60a16/design-doc/url-shortener/rfc.md), this repository, 2026. Read 12/28/26.
15. [DB-Engines Ranking](https://db-engines.com/en/ranking), Redgate Software, December 2026. Read 12/28/26.
16. [Method of calculating the scores of the DB-Engines Ranking](https://db-engines.com/en/ranking_definition), Redgate Software, 2026. Read 12/28/26.
17. [Scaling PostgreSQL to power 800 million ChatGPT users](https://openai.com/index/scaling-postgresql/), Bohan Zhang, OpenAI, 2026. Read 12/28/26.
18. [SQL Performance Best Practices](https://docs.cockroachlabs.com/docs/stable/performance-best-practices-overview), Cockroach Labs, 2026. Read 12/28/26.
19. [Licensing FAQs](https://docs.cockroachlabs.com/docs/stable/licensing-faqs), Cockroach Labs, 2026. Read 12/28/26.
20. [Best practices for designing and using partition keys effectively in DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html), Amazon Web Services, 2026. Read 12/28/26.
21. [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/), Redis, 2026. Read 12/28/26.
22. [Transactions](https://www.mongodb.com/docs/manual/core/transactions/), MongoDB, 2026. Read 12/28/26.
23. [How Discord Stores Trillions of Messages](https://discord.com/blog/how-discord-stores-trillions-of-messages), Bo Ingram, Discord, 2023. Read 12/28/26.
24. [Near real-time search](https://www.elastic.co/docs/manage-data/data-store/near-real-time-search), Elastic, 2026. Read 12/28/26.
25. [Elasticsearch as a NoSQL Database](https://www.elastic.co/blog/found-elasticsearch-as-nosql), Alex Brasetvik, Elastic, 2013. Read 12/28/26.
26. [Distinctive Features of ClickHouse](https://clickhouse.com/docs/about-us/distinctive-features), ClickHouse, 2026. Read 12/28/26.
27. [InfluxDB design principles](https://docs.influxdata.com/influxdb/v2/reference/key-concepts/design-principles/), InfluxData, 2026. Read 12/28/26.
28. [Overview](https://prometheus.io/docs/introduction/overview/), Prometheus Authors, 2026. Read 12/28/26.
29. [What is a graph database](https://neo4j.com/docs/getting-started/graph-database/), Neo4j, 2026. Read 12/28/26.
30. [Introduction: Neo4j clustering architecture](https://neo4j.com/docs/operations-manual/current/clustering/introduction/), Neo4j, 2026. Read 12/28/26.
31. [pgvector README](https://github.com/pgvector/pgvector), pgvector contributors, 2026. Read 12/28/26.
32. *Designing Data-Intensive Applications*, ch. 2, "Data Models and Query Languages", ch. 3, "Storage and Retrieval", and ch. 11, "Stream Processing". From memory.
33. [8.14. JSON Types](https://www.postgresql.org/docs/17/datatype-json.html), PostgreSQL Global Development Group, 2024. Read 12/28/26.
34. [12.1. Introduction](https://www.postgresql.org/docs/17/textsearch-intro.html), PostgreSQL Global Development Group, 2024. Read 12/28/26.
35. [Understand hypertables](https://www.tigerdata.com/docs/learn/hypertables/understand-hypertables), Tiger Data, 2026. Read 12/28/26.
