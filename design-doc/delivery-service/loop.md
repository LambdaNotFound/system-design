# Loop log: Delivery Service

D1 | 11/29/26 | checkpoint 1 | correct | "first, summarize these into the design doc [the discussion under 'D1: the discussion' below] to track the discussion. for the open questions: 1. The benchmark should include orders with two hot items. agreed 2. scope out the large traffic volume load testing 3. "What if a server's clock is wrong" this is an corner case, move it out of scope 4. allow both exceptions. Because they change the signed order of responses, add them as a short amendment. 5. add an increasing revision number to each update and reject older ones. 6.  Option A: say "not found" until updates resume. Once the data is 5 minutes old, queries fail anyway. 7. use the design's round-Earth formula (haversine)" Dialog answers, same day: word limit: "Keep 4,000 words"; a DC update whose revision matches the current one: "Accept only if identical"; load tests (35,000 queries/s, query speed at 100 DCs, 17,500 count updates/s): "Drop both", keeping the hot-item benchmark; failover: "Use managed PostgreSQL".

## D1: the discussion

The text the user pasted and asked to have summarized into the design, verbatim. Where it differs from the D1 line above, such as on keeping Patroni, the D1 line wins.

`````text
I haven't recorded your feedback as a confirm or a correction, and checkpoint 1 is still open. Your questions found two gaps in the design's alternatives, plus a misleading summary of mine. The requested concept note is written but not committed.

1. Optimistic locking

The design already uses a form of it, but never compares it with version checks. Its alternatives cover only locking every candidate first and client-side Serializable, which is one kind of optimistic control. [KNOWN, HIGH]

How an order works now:
1. Read the counts without locks and choose DCs.
2. Lock only the chosen counts.
3. Check that each still has enough units, not that nothing changed.
4. If one is short, choose again, at most twice. The third pass locks every candidate, so a large order isn't retried forever.

Why not check versions? Say a DC has 1,000 units and two customers each want one. The first order changes the version, so the second fails its check and retries despite 999 units being left. units >= 1 avoids that.

At 100 orders/s on one count, assuming random arrivals and the same time window for both approaches: [COMPUTED]

┌───────────────┬─────────────────────────────────┬───────────────────┐
│    Window     │ Version-check attempts per sale │ Average lock wait │
├───────────────┼─────────────────────────────────┼───────────────────┤
│ 5 ms          │ 2                               │ 2.5 ms            │
├───────────────┼─────────────────────────────────┼───────────────────┤
│ 8 ms          │ 5                               │ 16 ms             │
├───────────────┼─────────────────────────────────┼───────────────────┤
│ 10 ms or more │ can't keep up                   │ can't keep up     │
└───────────────┴─────────────────────────────────┴───────────────────┘

A simulation of the 5 ms version-check case also gave 2.0 attempts. Both approaches top out at one sale per window, but version checks also waste work. I'd keep this approach and add version checks to the alternatives.

The note: concepts/optimistic-concurrency-control.md covers hot counts, retries, sharding, striping, batching and escrow.
- Read through the page-fetch agent, not by me directly: PostgreSQL, Aurora DSQL, DynamoDB and FoundationDB docs. FoundationDB's page was cut off, so I used only its verbatim part.
- From memory: the Kung–Robinson paper is an unreadable scan. The fetch missed the AWS backoff article's text, and my direct download was denied. The escrow paper and both books are also from memory.
- Length and links: it's 1,376 words, above the usual 1,200. The delivery-service design doesn't link to it yet. Idempotency keys, striping and atomic commit across shards don't have notes yet.

2. Why not a sharded key-value cache?

It could work. The design rejects only a weak version of it. [INFERRED, HIGH]

- "Every query hits every shard" depends on the layout. With scattered keys, one query might touch 50 shards. If each independently has a 1% chance of being slow, 39% of queries hit a slow one. [COMPUTED] Sharding by area would put nearby DCs together, so most queries need only one or a few shards.
- "It can't tell how old its data is" is fixable. The feed could write a "complete up to time T" marker to each shard, after that shard's updates. Queries would use the oldest marker among the shards they read.

I'd still use local memory, for these reasons:
- The data fits: the raw counts take at most 4 GB, even if every DC stocks every item. Sharding mainly solves a size problem this system doesn't have.
- The cache still needs a feed: something must still copy changes from PostgreSQL without missing any, and that's the hard part.
- It adds network traffic: an average query with 100 items reads 100 × 25 = 2,500 counts. At an assumed 10 bytes each, 35,000 queries/s is about 7 Gbit/s, unless the shards do the sums. [COMPUTED]
- It's another system to run: it needs its own failover and monitoring.

Local memory has costs too: each node holds a full copy, reloads it at startup and polls PostgreSQL itself. A cache wins if the data outgrows a node, or if there are too many nodes to poll or reload. The design should compare against the area-sharded version.

3. Copy feed, snapshots and synchronous replication

The copy feed keeps each query node's memory up to date. Every 2 seconds, the node asks a standby for rows that may have changed, then updates its memory.

A snapshot is PostgreSQL's fixed view of which transactions count as committed. It isn't a copy of the data. The feed uses it because transactions can finish in a different order from their IDs:

┌──────┬─────────────────────────────────────────────────────────┐
│ Time │                      What happens                       │
├──────┼─────────────────────────────────────────────────────────┤
│ 0 s  │ Order 100 changes milk from 5 to 3 but hasn't committed │
├──────┼─────────────────────────────────────────────────────────┤
│ 1 s  │ Order 101 changes eggs and commits                      │
├──────┼─────────────────────────────────────────────────────────┤
│ 2 s  │ Poll 1 sees eggs from 101, but still sees 5 milk        │
├──────┼─────────────────────────────────────────────────────────┤
│ 3 s  │ Order 100 commits                                       │
├──────┼─────────────────────────────────────────────────────────┤
│ 4 s  │ Poll 2 must find the milk change                        │
└──────┴─────────────────────────────────────────────────────────┘

│ 2 s  │ Poll 1 sees eggs from 101, but still sees 5 milk        │
├──────┼─────────────────────────────────────────────────────────┤
│ 3 s  │ Order 100 commits                                       │
├──────┼─────────────────────────────────────────────────────────┤
│ 4 s  │ Poll 2 must find the milk change                        │
└──────┴─────────────────────────────────────────────────────────┘

If poll 1 remembers "the highest ID I saw was 101" and poll 2 asks for anything above that, it misses order 100. Milk stays at 5 until that row changes again.

Instead, poll 1 saves its snapshot's xmin. Every transaction below xmin has finished; here, xmin is 100. Poll 2 asks for rows with ID ≥ 100, so it gets the milk change. It also rereads eggs, which is harmless because it stores the current count rather than subtracting again.

Why synchronous replication if 30 seconds is fine?

My earlier summary mixed up two separate issues. The 30-second allowance is for what shoppers see. Synchronous replication protects confirmed orders. With asynchronous replication:
1. Alice buys the last milk and gets a confirmation.
2. The primary dies before a standby receives her order.
3. The standby takes over and still shows 1 milk.
4. Bob buys it, so the same milk has been sold twice.

No query freshness setting prevents this. Before Alice gets her confirmation, the order must be somewhere that survives the failure.

┌─────────────────────────┬────────────────────────────────────────────────────────────────────────────────────────────────┐
│          Part           │                                         Why it's there                                         │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Synchronous replication │ Keeps confirmed orders through a failover, so their units aren't sold again                    │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Two standbys            │ If one fails, orders can still commit using the other                                          │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Automatic failover      │ 99.99% uptime allows about 53 minutes of downtime a year; waiting for a person could use it up │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Patroni specifically    │ A choice: managed PostgreSQL could do this job, but its guarantees need checking               │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────────────────────────────┤
│ Polling every 2 seconds │ Made possible by the 30-second allowance                                                       │
├─────────────────────────┼────────────────────────────────────────────────────────────────────────────────────────────────┤
│ xmin specifically       │ A choice: see below                                                                            │
└─────────────────────────┴────────────────────────────────────────────────────────────────────────────────────────────────┘

The second gap is a simpler feed. The design rejects polling by timestamp because late commits get missed, but it doesn't consider an overlap. Each poll could reread changes from 15 seconds before the previous poll's data time:
- Benefit: it's easier to explain, and the 30-second allowance doesn't rule it out because rereading adds work, not necessarily delay.
- Work: the worst case rises from about 52,500 to 297,500 rows per poll. With average-size orders at peak, it's about 29,750. [COMPUTED]
- Risk: it's only correct if every change becomes visible within the overlap. The design's 5-second transaction limit doesn't prove that: commit waits, clock changes at failover and polling the primary as a fallback all need checking. Too short an overlap silently loses updates.

It also wouldn't remove the reread after failover. I lean toward xmin because it doesn't depend on that timing assumption. It still needs its planned test on a standby, but the design should compare both options.
`````

D2 | 11/29/26 | checkpoint 2 | confirm | "Confirm. Q1: yes, add the amendment. Q2: Google Cloud is OK." Q1 is the design's Open Question 2 (losing the healthy disk for good while the other is out of sync counts as a disaster); Q2 is its Open Question 3 (the service may run on Google Cloud).

D3 | 12/06/26 | checkpoint 3 | confirm | "confirmed"

D4 | 12/06/26 | checkpoint 4 | confirm | "confirmed"
