# PostgreSQL

## What it is
PostgreSQL is an open-source relational database: tables with typed columns, SQL to query them, and transactions that change several rows together or not at all. One server, the primary, takes all writes, and copies of it can answer reads. It also handles JSON documents, text search and, with the PostGIS extension, maps, so a small system can often do with this one store.

## Why it matters
A new shop needs orders, stock, accounts, search and a job list. Chosen one by one, that is a document store, a search engine, a queue and a cache, and an order that touches three of them can end half done. One PostgreSQL server holds all five, and "take the stock, create the order, queue the email" is a single commit. The question for a design is how long that lasts. Teams go wrong both ways: they split a database that would have coped for ten years, or find out at 20,000 writes a second that one primary is one machine.

Used in: [ticketmaster](../design_docs/ticketmaster/) (one database for each large event), [yelp](../design_docs/yelp/) (the primary for changes). Considered and rejected: [uber](../design_docs/uber/) and [whatnot](../design_docs/whatnot/), because a failover of 20 to 30 seconds stops all writes, and [news-feed](../design_docs/news-feed/)

## How it works
**A write** changes pages in memory and adds a record to the write-ahead log. The commit returns once that log is forced to disk. Pages reach the disk later, and after a crash the log is replayed.

**Versions.** An update writes a new version of the row and leaves the old one for transactions that started earlier, so readers and writers don't block each other [1]. [Snapshot isolation](snapshot-isolation.md) explains the reading side. Old versions are dead weight until a background job, vacuum, frees them [2].

**Worked example: stock and a queue in one commit.** Product 7 has 3 left.

```sql
BEGIN;
UPDATE products SET stock = stock - 2 WHERE id = 7 AND stock >= 2;  -- 1 row: go on, 0 rows: sold out
INSERT INTO orders (id, product_id, qty) VALUES (501, 7, 2);
INSERT INTO jobs (kind, order_id) VALUES ('email', 501);
COMMIT;
```

A second buyer who wants 2 at the same moment waits at the `UPDATE`, for the lock on row 7. After the first commit the condition is checked again, on 1 left. Zero rows change, and the buyer hears "sold out".

Workers take jobs without waiting for each other:

```sql
SELECT id FROM jobs WHERE done = false ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED;
```

Rows that another worker has locked are passed over, a use that the manual names itself [3].

**Isolation.** The default level, Read Committed, lets two queries in one transaction see different data. `SERIALIZABLE` gives the result of some one-at-a-time order, and the application has to retry transactions that it aborts [4].

**Copies.** Standbys follow the log, asynchronously by default, so a failover can lose the last commits. A synchronous standby closes that gap for a few milliseconds per commit [5]. PostgreSQL doesn't promote a standby on its own: a tool such as Patroni or a managed service does.

## Trade-offs and variants
**Rough limits of one server.** Hello Interview gives about 5,000 simple writes a second (for each core in one place, for the whole server in another), tens of thousands of indexed reads per core, and tables that become awkward past 100 million rows [6]. They are starting points for an estimate ([capacity numbers](capacity-numbers.md)).

**The order of remedies** when it gets slow:

| Step | Cures | Costs |
|---|---|---|
| [Indexes](database-indexes.md) and better queries | slow reads | each index slows writes |
| A connection pool | too many clients: each connection is a process, and the default limit is 100 [7] | session features stop working |
| A bigger machine | nearly everything, for a time | money, a short stop |
| [Cache](caching.md) or read copies | many reads | slightly old data |
| Partitioning a table by month | huge tables: old months are dropped at once [8] | queries must name the month |
| Moving one busy table to its own database | writes | no joins or transactions with the rest |
| [Sharding](sharding.md) | writes and size, without a limit | all of the above, for good |

Most systems stop before the last two.

**Updates are its weak side.** A counter that changes 1,000 times a second leaves 1,000 dead versions a second, and if an indexed column changes, a new entry in every index too. Batch such counters, or keep them in [Redis](redis.md). A long-running transaction makes it worse, because vacuum can't remove anything that it might still read. Transaction numbers are 32 bits, and every table has to be vacuumed at least once every two billion transactions, or the database stops taking writes to protect itself [2].

**One store or several.** Text search in PostgreSQL is enough for a search box over some million rows. [Elasticsearch](elasticsearch.md) takes over when ranking is the product. The same goes for a job table against a real [queue](message-queues.md): fine for hundreds of jobs a second.

**Against the others.** [DynamoDB](dynamodb.md) and [Cassandra](cassandra.md) grow without limit, for questions known beforehand. CockroachDB and Spanner keep SQL and transactions over many machines, and every commit waits for an agreement between copies. MySQL is an equal choice in an interview. [Database types](database-types.md) compares the kinds, and [choosing a database](choosing-a-database.md) orders the questions.

At ten times the writes, the decision is which table leaves first. At ten times the reads, add copies, and read from the primary where a user must see their own change.

## In real systems
- **Notion** ran one PostgreSQL database until vacuum began to stall, which put the limit on transaction numbers in sight, and then split the data by workspace [9].
- **Figma** moved groups of tables to databases of their own first, and only later sharded, behind a proxy that it wrote [10].
- **Ticketmaster in this repository** gives each large event its own PostgreSQL, so one sale can't slow another, and confirms a seat once a second zone has the change [11].

## Check your understanding
1. In the worked example, the condition `stock >= 2` is moved from the `UPDATE` into a `SELECT` before it. Show the two-buyer schedule that oversells, and give two repairs other than moving it back.
2. An analyst's query runs for six hours on the primary. Explain why the busiest tables are larger and slower in the evening, and where the query should run.
3. A service has 8,000 writes a second, half of them to a `page_views` table. What should be done first, and what does it do to the date by which sharding is needed?

## My notes
<!-- yours -->

## Sources
1. [Multiversion concurrency control](https://www.postgresql.org/docs/current/mvcc-intro.html), PostgreSQL project, undated. Read 12/31/26.
2. [Routine vacuuming](https://www.postgresql.org/docs/current/routine-vacuuming.html), PostgreSQL project, undated. Read 12/31/26.
3. [SELECT](https://www.postgresql.org/docs/current/sql-select.html), PostgreSQL project, undated. Read 12/31/26.
4. [Transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html), PostgreSQL project, undated. Read 12/31/26.
5. [Log-shipping standby servers](https://www.postgresql.org/docs/current/warm-standby.html), PostgreSQL project, undated. Read 12/31/26.
6. [PostgreSQL](https://www.hellointerview.com/learn/system-design/deep-dives/postgres), Hello Interview, undated. Read 12/31/26.
7. [Connections and authentication](https://www.postgresql.org/docs/current/runtime-config-connection.html), PostgreSQL project, undated. Read 12/31/26.
8. [Table partitioning](https://www.postgresql.org/docs/current/ddl-partitioning.html), PostgreSQL project, undated. Read 12/31/26.
9. [Herding elephants: Lessons learned from sharding Postgres at Notion](https://www.notion.com/blog/sharding-postgres-at-notion), Notion, 2021. Read 12/31/26.
10. [How Figma's databases team lived to tell the scale](https://www.figma.com/blog/how-figmas-databases-team-lived-to-tell-the-scale/), Figma, 2024. Read 12/31/26.
11. [Ticketmaster RFC](../design_docs/ticketmaster/rfc.md), this repository. Read 12/31/26.
