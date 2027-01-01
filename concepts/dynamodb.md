# DynamoDB

## What it is
Amazon DynamoDB is a key-value database that AWS runs entirely. A team creates a table, and AWS splits it over machines, copies it to three zones and replaces what breaks. Reads and writes by key take a few milliseconds at any size. In return, almost every query must start from a key that was chosen when the table was designed.

## Why it matters
A launch brings 50 times the normal traffic for one evening. With a self-run database, somebody had to guess that number months before and build for it, and would be paying for it afterwards. A DynamoDB table in its on-demand mode takes most such jumps and bills for the requests. The traps are of another kind. A table keyed by `country` sends half of all traffic to one partition, which has a fixed limit, and the table is throttled while it's 95% idle.

Used in: [url-shortener](../design_docs/url-shortener/) (one table keyed by code, with an insert that succeeds only if the code is new), [chatgpt](../design_docs/chatgpt/) (the journal of replies, and conversations)

## How it works
**Keys.** An item has a partition key and, optionally, a sort key. Items with the same partition key sit together in order of the sort key. `GetItem` reads one by its full key. `Query` reads a range within one partition key. `Scan` reads the whole table and is paid for in full.

**Partitions.** The hash of the partition key picks a partition, which has a leader and two followers in three zones. The leader takes a write, and confirms when two of the three have it in their logs [1]. One partition serves up to 1,000 write units and 3,000 read units a second. DynamoDB splits a partition that gets too big or too busy, and can't split a single hot key [2].

**What a request costs.** One write unit is 1 KB written. One read unit is a strongly consistent read of 4 KB, or two eventually consistent ones.

**Worked example: a chat.** Questions: the last 50 messages of a conversation, and a user's conversations by latest activity.

| Partition key | Sort key | Holds |
|---|---|---|
| `CONV#9` | `MSG#2026-12-31T18:20:05#a1` | a message |
| `USER#42` | `CONV#9` | membership, `last_active` |

- "Last 50 messages of 9": one `Query`, newest first, limit 50. At 300 bytes each that is 15 KB: 2 units if slightly old data is fine.
- "42's conversations by activity": a **global secondary index** with key `USER#42` and sort key `last_active`.
- A message in a group of 200 moves `last_active` on 200 items. Each also costs two index writes, to remove the old entry and add the new one [8]: 600 writes for one message. That is the cost to notice here. Better: keep `last_active` on the conversation alone, and sort on the client.

**Conditions.** A write can carry a test that is checked at the same moment: `attribute_not_exists(pk)` for "only if new", or `version = :7` for an edit ([optimistic concurrency control](optimistic-concurrency-control.md)). Most uses of a lock turn into this.

**Transactions** cover up to 100 items, all or nothing, and cost about twice the units, since each item is prepared and then written [3].

## Trade-offs and variants

| | Local secondary index | Global secondary index |
|---|---|---|
| Partition key | the table's | any attribute |
| Reads | strong, if asked | always slightly behind |
| Created | with the table only | at any time |
| Limit | 10 GB for each partition key [4] | its own capacity: when it's too slow, writes to the table are throttled as well |

**On demand or provisioned.** On-demand bills each request, and suits spiky or unknown traffic. Provisioned reserves a rate, and is several times cheaper for steady load that is used well. A table can switch.

**One table or several.** The well-known advice is to put many kinds of item into one table, so that a single `Query` returns an order with its lines. It saves requests and is hard to read and change. AWS still recommends few tables, and a small design with two or three plain ones is fine.

**Limits that shape designs:** 400 KB for an item, so files go to S3 with a link in the item. Expired items (TTL) are deleted within a few days and not on the second, so reads must filter them [5]. Streams keep changes for 24 hours, so a reader that's down longer loses some.

**Against [Cassandra](cassandra.md):** much the same data model. DynamoDB has leaders, and therefore strong reads and cheap conditions, and nobody has to run it. Cassandra runs anywhere and takes writes at any copy. **Against [PostgreSQL](postgresql.md):** DynamoDB wins on growth without work, and loses on joins, new questions and ad hoc reports. Hello Interview treats either as acceptable in most interviews, if the choice fits the questions asked [6].

**The cost is in the requests.** 50,000 writes a second all month is 130 billion, about $80,000 on demand [9], where servers of one's own cost a few thousand. A [cache](caching.md) in front cuts reads, and batching doesn't cut units.

At ten times the traffic, nothing changes for a well-spread key. A hot one gets a suffix, `AD#7#3`, which spreads writes over ten partitions and makes reads gather ten parts.

## In real systems
- **Amazon's shops** peaked at 89.2 million requests a second on DynamoDB during Prime Day 2021, with single-digit millisecond times [1].
- **AWS's own paper** says that early tables gave each partition a fixed share of the table's rate, so one busy partition was refused while others idled. Capacity now follows the load across the table [1].
- **The URL shortener in this repository** makes the code the key and a conditional insert the whole creation step, with no lock or sequence [7].

## Check your understanding
1. A ticket shop keys its table by `event_id` and sells the biggest concert of the year. Compute when it's throttled, and give two key designs that avoid it, with what each breaks.
2. A product page needs a strong read by `sku`, which is a global index here. Why does it not work, and what are two ways out?
3. A counter of views is incremented 20,000 times a second. Design it in DynamoDB, and give the cost of reading the total.

## My notes
<!-- yours -->

## Sources
1. [Amazon DynamoDB: A Scalable, Predictably Performant, and Fully Managed NoSQL Database Service](https://www.usenix.org/system/files/atc22-elhemali.pdf), Elhemali et al., Amazon, 2022. Read 12/31/26.
2. [Best practices for designing partition keys](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html), Amazon Web Services, undated. Read 12/31/26.
3. [DynamoDB transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html), Amazon Web Services, undated. Read 12/31/26.
4. [Local secondary indexes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/LSI.html), Amazon Web Services, undated. Read 12/31/26.
5. [Time to Live](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html), Amazon Web Services, undated. Read 12/31/26.
6. [DynamoDB](https://www.hellointerview.com/learn/system-design/deep-dives/dynamodb), Hello Interview, undated. Read 12/31/26.
7. [URL shortener RFC](../design_docs/url-shortener/rfc.md), this repository. Read 12/31/26.
8. [Global secondary indexes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/GSI.html), Amazon Web Services, undated. Read 12/31/26.
9. On-demand price of $0.625 for a million write units in Northern Virginia, before discounts. From memory.
