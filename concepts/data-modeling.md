# Data modeling

## What it is
Data modeling decides what records exist, what identifies each one, how they refer to each other, and which facts are stored more than once. It starts from the questions the system must answer. The result is a set of tables (or documents, or key patterns) plus the rules the database enforces on them.

## Why it matters
A shop stores the customer's address on every order and nowhere else. When a customer moves, a script must find and change all their open orders, and one that it misses sends a parcel to the old home. The opposite mistake is as common: the order holds only a customer ID, so after the move, last year's invoice shows an address it was never sent to. The two facts, "where this customer lives" and "where this parcel went", look alike and belong in different places. A schema that confuses them can't be repaired by adding servers.

Used in: [yelp](../design_docs/yelp/) (star totals kept on each business row), [uber](../design_docs/uber/) (a promise as its own row, so that no driver gets two), [whatsapp](../design_docs/whatsapp/), [ticketmaster](../design_docs/ticketmaster/) (every key starts with the event)

## How it works
1. **List the entities**: user, order, product. Each gets a table and an ID that the system makes up. Emails and phone numbers change, so they're poor keys.
2. **List the questions**, with how often each is asked and how fast it must be. "An order by ID" and "a customer's last 20 orders" decide more than any diagram.
3. **Normalize first.** Store each fact once. A one-to-many link is an ID on the "many" side. A many-to-many link is a table of its own, such as `order_items(order_id, product_id, quantity)`.
4. **Let the database hold the rules**: foreign keys, `NOT NULL`, `UNIQUE`, `CHECK (price > 0)` [1]. A rule kept only in application code is broken by the first script that goes around it.
5. **Add an [index](database-indexes.md)** for each question from step 2.
6. **Denormalize the few questions that are still too slow**, and write down how each copy stays right.

**Worked example.** A feed page shows 20 posts with author names, like counts, and whether the reader liked each one. 50,000 pages a second.

| Version | Work per page | Problem |
|---|---|---|
| Fully normalized | 20 posts + 20 authors + 20 counts over `likes` | a post with 1 million likes counts 1 million rows |
| `like_count` on the post | 20 posts + 20 authors + 20 key lookups in `likes` | each like also updates the post's row |
| Author's name copied too | 20 posts + 20 key lookups | a new name must reach all of that author's posts |

The second step pays: a count is read thousands of times for each change, and being off by one for a second harms nobody. The third rarely does. Names change, 20 lookups by key cost about a millisecond, and a [cache](caching.md) holds them.

The count must not drift, so the like and the count change in one transaction: insert into `likes` with a unique key on `(post_id, user_id)`, and add 1 only if the insert made a new row. The row in `likes` stays the truth, from which the count can be rebuilt.

## Trade-offs and variants

| Model | One record is | Strong at | Pays with |
|---|---|---|---|
| Relational | a row in a table, joined to others | questions nobody planned, rules across records | joins across shards |
| Document | a tree: an order with its lines inside | reading one thing whole, fields that vary | the same fact in many documents |
| Key-value | a value under a key | speed and simplicity at any size | one way to ask |
| Wide-column | many sorted rows under one partition key | huge, append-heavy lists | one table per question |
| Graph | nodes and edges | paths of unknown length | scale, operations, people who know it |

Relational is the default, and the one to argue away from. Hello Interview gives the same advice, and adds that graph databases are almost never the answer, even for a social network [2]: Facebook keeps its social graph as objects and links in MySQL, behind a cache built for them [3]. [Database types](database-types.md) compares the products.

**Embed or refer.** In a document store, put data inside its parent when it's read with the parent, belongs to it alone, and has a limit: the lines of an order. Refer by ID when it grows without bound or has a life of its own, as comments on a post do. MongoDB caps a document at 16 MB, and long before that, each small change rewrites a large record [4][7].

**Query-first modeling.** Cassandra and DynamoDB turn the order around: the questions come first, and each table is shaped to answer one from a single partition [5][6]. The same message may be written to two tables. This buys steady speed at any size and costs flexibility, since a new question needs a new table and a backfill.

**The key also decides placement.** In a sharded store, its first part says which machine holds the row. Records that must change together should share it, which is why every Ticketmaster key in this repository starts with the event. [Sharding](sharding.md) covers the choice.

**History or state.** A balance can be a number that changes, or a list of payments whose sum is the balance. The list costs more to read and answers "why", so money systems keep the list and cache the sum.

At ten times the load, the schema that was normalized with care can be denormalized one question at a time. Going the other way means finding which of five disagreeing copies was right.

## In real systems
- **DynamoDB's guide** tells designers not to start a schema before knowing the questions, and to keep related items together in as few tables as possible [6].
- **Cassandra** has no joins, so its guide models one table for each query and accepts duplicated data [5].
- **Facebook's TAO** offers only objects, links between them, and a few queries on each list of links. That small model lets the cache understand what it holds [3].

## Check your understanding
1. A chat shows each conversation's last message and unread count in a list of 50. Model it normalized, then decide which of the two to store as copies, and name the transaction that keeps them right.
2. A product's price is on the product row, and order lines refer to the product. What is wrong a year later, and is the fix denormalization?
3. A team picks a graph database for "friends of friends who like jazz". Estimate the rows a relational database reads for someone with 200 friends, and say when the graph database would start to win.

## My notes
<!-- yours -->

## Sources
1. [PostgreSQL: Constraints](https://www.postgresql.org/docs/current/ddl-constraints.html), PostgreSQL project, undated. Read 12/31/26.
2. [Data Modeling](https://www.hellointerview.com/learn/system-design/core-concepts/data-modeling), Hello Interview, undated. Read 12/31/26.
3. [TAO: The power of the graph](https://engineering.fb.com/2013/06/25/core-infra/tao-the-power-of-the-graph/), Facebook, 2013. Read 12/31/26.
4. [Embedding versus References](https://www.mongodb.com/docs/manual/data-modeling/concepts/embedding-vs-references/), MongoDB, undated. Read 12/31/26.
5. [Data modeling: Introduction](https://cassandra.apache.org/doc/latest/cassandra/developing/data-modeling/intro.html), Apache Cassandra, undated. Read 12/31/26.
6. [NoSQL design for DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-general-nosql-design.html), Amazon Web Services, undated. Read 12/31/26.
7. [MongoDB Limits and Thresholds](https://www.mongodb.com/docs/manual/reference/limits/), MongoDB, undated. Read 12/31/26.
