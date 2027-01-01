# Pagination

## What it is
Pagination returns a long list in parts, with something in each part that says where the next one starts. Offset pagination says "skip 40, give 20". Cursor pagination, also called keyset pagination, says "give the 20 after this item". The two differ in cost and in what happens when the list changes between pages.

## Why it matters
A feed is ordered newest first. A reader loads the first 20 posts and scrolls, and meanwhile 5 new posts arrive. With "skip 20", everything has moved down by 5, so the reader sees the last 5 posts a second time. Had 5 been deleted, they would have missed 5 without any sign of it. The cost is as bad: page 5,000 of a list makes the database read 100,000 rows and throw away 99,980 of them. A script that walks a whole table this way does quadratic work, and often turns up as the top query on a slow day.

Used in: [news-feed](../design_docs/news-feed/) (a signed cursor that also holds when the feed was opened), [yelp](../design_docs/yelp/), [youtube](../design_docs/youtube/), [chatgpt](../design_docs/chatgpt/) (text read on from an offset in a reply, which only ever grows)

## How it works
A cursor is the sort position of the last item sent. The next page asks for what comes after it, and an [index](database-indexes.md) on the same order jumps there.

**Worked example.** Posts sorted by time, newest first, pages of 3. Two posts share a second.

| id | created_at |
|---|---|
| 91 | 18:20 |
| 90 | 18:15 |
| 88 | 18:12 |
| 87 | 18:12 |
| 85 | 18:03 |

Page 1 returns 91, 90 and 88. Three ways to ask for page 2:

```sql
-- offset: reads and drops 3 rows; a new post shifts everything
SELECT ... ORDER BY created_at DESC LIMIT 3 OFFSET 3;
-- cursor on time alone: a bug, post 87 is never shown
SELECT ... WHERE created_at < '18:12' ORDER BY created_at DESC LIMIT 3;
-- cursor on time and id: right
SELECT ... WHERE (created_at, id) < ('18:12', 88)
ORDER BY created_at DESC, id DESC LIMIT 3;
```

The sort must put every row in a definite place, so a unique column goes last. Without one, ties may even come back in a different order on each call, and PostgreSQL's manual warns that the same query can then return different subsets [1].

To tell whether more follows, ask for 21 rows, send 20, and hand out a cursor only if the 21st exists. That saves counting the rest.

Three habits make a cursor safe to publish:

1. **Make it opaque**: encode the values, and document that clients mustn't look inside. The server can then change the sort or the storage later.
2. **Tie it to its query.** A cursor from a search for "jazz" makes no sense in one for "rock". Google's rules require all other parameters to stay the same [2].
3. **Cap the page size** on the server, for example at 100, whatever the client asks.

## Trade-offs and variants

| | Offset | Cursor | Snapshot |
|---|---|---|---|
| Cost of a deep page | grows with depth | constant | constant |
| New or deleted items | repeats and gaps | none at the seam | none at all |
| Jump to page 50 | yes | no | yes |
| Total count | natural, costly | not offered | known |
| Server keeps state | no | no | yes: the result list, for a while |
| Pick it when | small, calm lists; admin screens | feeds, logs, exports, public APIs | ranked results that must hold still |

**Offset isn't wrong everywhere.** A table of 300 products with numbered pages works well with it, and people like page numbers. Hello Interview's advice for interviews is the same: offset is acceptable for most cases, and a cursor fits lists that change while people read [3].

**What a cursor still doesn't fix.** It marks a place in an order, so the order has to hold. Sorted by `like_count`, a post that gains likes can jump from page 3 to page 1 after the reader has passed it, and is never seen. Sorting by something that doesn't change, or freezing the ranking for the session, avoids that.

**Ranked feeds** have no column to continue from. Common answers are to store the list of IDs for a few minutes and page through it, or to send the IDs already seen. The first costs memory for each reader, and the second makes requests grow.

**Across shards,** each shard returns its own next 20 after the cursor, and the caller merges them and keeps 20. With a cursor, this costs 20 rows for each shard at any depth. With an offset of 10,000, each shard must return 10,020 rows, because none knows how many of its rows the others push out.

**Deep offsets as an attack.** An endpoint that takes any offset lets one caller with a loop cause the most expensive query in the system. A limit on depth, or cursors only, closes it.

At ten times the data, nothing changes for a cursor, since an index lookup gains less than one level. Offset gets ten times worse on its deepest pages, which usually belong to crawlers and exports.

## In real systems
- **Slack** moved from page numbers to cursors because deep pages were slow and busy lists shifted under the reader. Its cursor is an opaque string, which leaves the server free to change what's inside [4].
- **Stripe** uses the ID of an object as the cursor (`starting_after`), with a maximum page of 100. IDs are public anyway, so there is no token to explain [5].
- **SQL databases** do the work of an offset row by row: the standard defines it as producing the rows and then dropping them, which an index can't skip [6].

## Check your understanding
1. An export walks 10 million rows in pages of 1,000. Compare the rows read in total with offsets and with a cursor.
2. A cursor holds only `created_at`, with times to the second, and a busy channel gets 30 messages a second. Describe exactly which messages are lost at a page size of 20.
3. A list sorted by price shows 20 items a page, and prices change during the day. Say what a reader can miss or see twice with a cursor, and what it would cost to rule that out.

## My notes
<!-- yours -->

## Sources
1. [PostgreSQL: LIMIT and OFFSET](https://www.postgresql.org/docs/current/queries-limit.html), PostgreSQL project, undated. Read 12/31/26.
2. [AIP-158: Pagination](https://google.aip.dev/158), Google, undated. Read 12/31/26.
3. [API Design](https://www.hellointerview.com/learn/system-design/core-concepts/api-design), Hello Interview, undated. Read 12/31/26.
4. [Evolving API Pagination at Slack](https://slack.engineering/evolving-api-pagination-at-slack/), Slack, 2017. Read 12/31/26.
5. [Stripe API: Pagination](https://docs.stripe.com/api/pagination), Stripe, undated. Read 12/31/26.
6. [We need tool support for keyset pagination](https://use-the-index-luke.com/no-offset), Markus Winand, undated. Read 12/31/26.
