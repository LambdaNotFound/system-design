# In-memory counts vs an expiring cache for Delivery Service

Design: [delivery-service](../design_docs/delivery-service/rfc.md) · Compared with: Hello Interview's [Local Delivery Service](https://www.hellointerview.com/learn/system-design/problem-breakdowns/gopuff) · Reviewed in: rounds 1 and 2, reviews 1 to 3 ([ledger](../design_docs/delivery-service/review-ledger.md)) · Decided: 12/16/26, in-memory counts, confirmed by the user at the first checkpoint

## The question

A customer asks which of up to 100 items can be delivered to an address. The answer adds up the stock of every warehouse in reach. Orders change that stock all the time. Where does a query read it, and how old may it be?

## The two answers

| | Hello Interview | This design |
| --- | --- | --- |
| Queries read | Redis with entries that expire after a minute, or PostgreSQL read replicas split by region | A full copy of all counts in each query server's memory |
| Kept fresh by | Expiry, and orders that delete the entries they change | A feed of changes from the database |
| Too old | A minute, or the replica's lag | Refused at 29 seconds (EC3) |
| Load assumed | 20,000 queries/s | 35,000 queries/s of 100 items each |

Redis is an in-memory store shared by all servers ([redis](../concepts/redis.md)). Both answers keep orders on the database and let queries see slightly old numbers.

## Where they part

One query of 100 items, over 25 warehouses on average, reads 2,500 counts. At 35,000 queries a second that is 87.5 million counts a second. The size of the query does this, more than the number of queries.

**An expiring cache reloads what is read. A feed sends what has changed.**

| | Work each second |
| --- | --- |
| Counts read by queries | 87.5 million |
| Reloads, if a tenth of the billion counts is popular and entries live 30 seconds | 3.3 million |
| Changes at peak, if every order has the full 50 items | 17,500 |

Stock for one item in one warehouse changes rarely and is read constantly, which is the worst case for expiry: nearly every reload brings back the same number. Redis itself would also serve 875,000 lookups a second, one for each warehouse of each query, each returning 100 counts.

A full copy is possible only because counts are small. 100,000 items times 16,384 warehouse slots times 4 bytes is 6.6 GB, which fits in one server.

**What the copy costs** is proof of its age. An entry that expires after 30 seconds can't be older than that. A feed that has silently stopped looks exactly like a quiet night. So the design relies on a mark the database sends, "no change before this time is missing", and refuses to answer when the mark is 29 seconds old. It also needs 33 minutes to fill a new server from the database, or about 34 seconds from a saved copy.

## When the cache or the replicas are better

- Queries are small. A page of 20 items over 3 warehouses is 60 counts, 1.2 million a second at Hello Interview's load. A few replicas split by region carry that.
- "About a minute old, usually" is good enough, with no rule to refuse old answers.
- The catalog is much larger than memory.
- The team already runs Redis and has no change feed.

## The second difference: how an order takes stock

Hello Interview runs the order as one PostgreSQL transaction at the strictest isolation level, `SERIALIZABLE`, so one of two clashing orders fails and has to be tried again. It also keeps one row for each physical unit.

This design keeps a count for each item and warehouse, and takes stock with a condition: subtract 3 where at least 3 are left ([optimistic concurrency control](../concepts/optimistic-concurrency-control.md)). Under `SERIALIZABLE`, two orders for the same popular item clash even with 500 left. With the condition, the second waits a few milliseconds and succeeds. [Ordered vs optimistic locking](ordered-vs-optimistic-locking.md) goes deeper into the same step.

Both avoid Hello Interview's weaker option, two stores and a distributed lock, for the same reason: a crash between the two stores.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Warehouses in reach | Within 60 miles first, then real drive times from a travel-time service. Plain distance is rated a bad answer | Straight-line distance, up to a radius each warehouse sets (FR1) |
| Database | PostgreSQL, split by the first digits of the postal code | CockroachDB across three zones, which survives a lost zone without a takeover of its own |
| Stock from several warehouses | Not discussed | One order may draw from several (FR2) |
| Retried order | Not discussed | A key makes it count once (EC1) |

**The first row is a real gap.** The product promises delivery within an hour, and a river makes two near places far apart. The design was scoped with a radius on purpose. In an interview, use drive times: keep the radius as the cheap first filter, then ask the travel-time service about the few warehouses left.

## In an interview

Give Hello Interview's answer: nearby service with drive times, one transaction for orders, replicas or a cache for queries. Then multiply out the query: "20,000 queries a second is fine. How many items does one ask for?" If the answer is 100, the product of the three numbers on the board argues for memory.

## Check your understanding

1. Orders delete the cache entries they change, and entries live for a minute. An order commits, and its delete is lost. How wrong can a query be, and for how long? What is the same failure in the feed design?
2. The entry was loaded from a replica that is 20 seconds behind. How old can the answer be?
3. At which query size does the read replica stop being enough, if one replica reads 2 million rows a second?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/delivery-service/rfc.md), its `decisions.md` and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own arithmetic:** 3.3 million reloads/s (100 million counts ÷ 30 s, where a tenth is an assumption), 875,000 lookups/s (35,000 × 25), 1.2 million counts/s (20,000 × 20 × 3, where the page size and the 3 warehouses are assumptions).
