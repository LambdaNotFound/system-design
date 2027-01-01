# Database indexes

## What it is
An index is a second, sorted copy of some columns of a table, with a pointer from each entry to its row. It lets the database find rows by those columns without reading the whole table. Every index is paid for on each write and in memory, so a schema has the ones its queries need and no more [7].

## Why it matters
A table holds 100 million posts of 500 bytes, 50 GB in all. Without an index, "the newest 20 posts of user 42" reads all 50 GB, which takes about 50 seconds on a disk that reads 1 GB a second. With the right index it reads four or five pages of 8 KB and answers in a few milliseconds. With the wrong one, on `created_at` alone, it may read millions of entries from everybody before it has found 20 by user 42. The query looks the same in all three cases, and only the third gets slower as other users post.

Used in: [delivery-service](../design_docs/delivery-service/), [news-feed](../design_docs/news-feed/), [youtube](../design_docs/youtube/) (`channel_id` with `created_at`, and partial indexes over waiting jobs), [uber](../design_docs/uber/) (unique indexes that stop a driver from getting two rides)

## How it works
Rows sit in pages of a fixed size, 8 KB in PostgreSQL, in no useful order. The usual index is a **B-tree**: a wide, shallow, sorted tree whose own nodes are pages.

1. The top page holds separator keys: "up to K, go here". With entries of about 20 bytes, one page points to some 400 pages below it.
2. So three levels cover 400 × 400 × 400 = 64 million entries, and four cover 25 billion. The upper levels stay in memory, and a lookup costs one or two disk reads.
3. The bottom pages hold the entries in order and are linked sideways. A range query finds its first entry and walks along [1].
4. An insert goes to its place in the order. A full page splits into two.

**Worked example: a composite index.** `CREATE INDEX ON posts (user_id, created_at DESC)` sorts entries by user, then by time:

| Entry | Row |
|---|---|
| 41, 12/30 09:00 | page 7 |
| **42, 12/31 18:20** | page 903 |
| **42, 12/31 08:05** | page 12 |
| **42, 12/29 11:40** | page 455 |
| 43, 12/31 20:10 | page 88 |

The query for user 42 goes down the tree once, lands on the first bold entry and reads the next 20. They're already in the right order, so nothing is sorted. It then visits up to 20 table pages to fetch the rows.

Column order decides what an index can do. This one serves `user_id = 42`, and `user_id = 42 AND created_at > x`. It doesn't serve `created_at > x` alone, because matching entries are scattered over all users. The rule: columns compared with `=` come first, then the one used for a range or a sort. Only equality on the leading columns, plus the first range after them, narrows what is scanned [2].

## Trade-offs and variants

| Index type | Answers | Doesn't answer | Pick it when |
|---|---|---|---|
| B-tree | `=`, ranges, sorting, prefixes | words inside text, distance | the default |
| Hash | `=` only | ranges, sorting | rarely: a B-tree is nearly as fast and does more |
| [Geospatial](geospatial-indexes.md) | near a point, inside an area | | maps |
| [Inverted](inverted-index.md) | rows that contain a word | | search |
| [LSM tree](lsm-trees.md) | `=` and ranges, with cheap writes | | the whole store is write-heavy |

**A covering index** adds the columns a query returns to the index itself (`INCLUDE (title)`), so the table isn't visited. That saves the 20 random page reads above. In PostgreSQL it only works for pages whose rows haven't changed lately, because the index doesn't know which row versions are visible [3].

**A partial index** covers only rows that match a condition, such as `WHERE status = 'waiting'`. In a job table with 1 billion finished rows and 10,000 waiting ones, it stays tiny.

**The cost falls on writes.** An insert into a table with five indexes changes six structures, mostly at random places. Indexes also compete with data for memory: once the lower levels of an index no longer fit, each insert waits for a disk read, and throughput falls off a cliff.

**When an index doesn't help.** If a condition matches a large share of the table, say 30% of rows, reading the table in order beats 30 million jumps, and the planner will ignore the index. The same goes for a column with few distinct values. A function around a column (`lower(email) = 'x'`) hides it from a plain index, and needs an index on that expression.

**Random keys scatter inserts.** With random UUIDs as primary key, each insert lands on a different page, and the whole index has to be in memory. Keys that grow with time (UUIDv7, or a sequence) keep inserts at the right-hand edge. In a store [sharded by key range](sharding.md), that same edge is a hot spot.

At ten times the data a B-tree gains less than one level, so reads by key barely slow down. What grows is its size against memory, the time to build a new one, and, once the table is sharded, the cost of indexes on anything but the shard key. Such an index is either split with the data, so that a query asks every shard, or global, so that a write touches two shards.

## In real systems
- **PostgreSQL** keeps rows in a separate heap, so every index is a secondary one that points into it. Besides B-tree it ships hash, GiST, SP-GiST, GIN and BRIN types for other kinds of question [3][4].
- **MyRocks** is MySQL on an LSM tree, built at Facebook because B-tree pages wasted space and rewrote whole pages for small changes. It needed half the storage of compressed InnoDB, the usual B-tree engine [5].
- **Uber's design in this repository** uses a unique partial index as a correctness tool: two promises for the same driver can't both commit, whatever the servers believe [6].

## Check your understanding
1. Queries: orders of one customer by date; all orders with status `late`; one order by ID. Propose the fewest indexes, and say what each costs per insert.
2. An index on `(country, created_at)` serves "newest sign-ups in Norway". Someone asks for "newest sign-ups anywhere". Explain what the database does, and how the answer changes if there were only three countries.
3. Inserts slow down tenfold one week, with the same traffic and no code change. The table has an index on a random UUID. What happened, and what would confirm it?

## My notes
<!-- yours -->

## Sources
1. [PostgreSQL: B-Tree Indexes](https://www.postgresql.org/docs/current/btree.html), PostgreSQL project, undated. Read 12/31/26.
2. [PostgreSQL: Multicolumn Indexes](https://www.postgresql.org/docs/current/indexes-multicolumn.html), PostgreSQL project, undated. Read 12/31/26.
3. [PostgreSQL: Index-Only Scans and Covering Indexes](https://www.postgresql.org/docs/current/indexes-index-only-scans.html), PostgreSQL project, undated. Read 12/31/26.
4. [PostgreSQL: Index Types](https://www.postgresql.org/docs/current/indexes-types.html), PostgreSQL project, undated. Read 12/31/26.
5. [MyRocks: A space- and write-optimized MySQL database](https://engineering.fb.com/2016/08/31/core-infra/myrocks-a-space-and-write-optimized-mysql-database/), Facebook, 2016. Read 12/31/26.
6. [Uber RFC](../design_docs/uber/rfc.md), this repository. Read 12/31/26.
7. [Database Indexing](https://www.hellointerview.com/learn/system-design/core-concepts/db-indexing), Hello Interview, undated. Read 12/31/26.
