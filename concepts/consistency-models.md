# Consistency models

## What it is
A consistency model is a store's promise about which values a read may return when data has several copies or several writers. Strong models promise the latest value and cost coordination. Weaker ones allow old or reordered values in exchange for local, fast answers that keep working when copies are cut off.

## Why it matters
A user changes their profile photo, the page reloads, and the old photo is back. Nothing is broken: the write went to the leader and the reload read a replica 300 ms behind. To the user the save failed, so they try again, or they file a bug that nobody can reproduce. Making every read strong would fix it and send all traffic to the leaders. The cheaper fix is a model that promises only what this user can notice: their own writes [7].

Used in: [yelp](../design_docs/yelp/) (authors see their own review at once, everyone else within a minute), [news-feed](../design_docs/news-feed/) (the same for a person's own post), [url-shortener](../design_docs/url-shortener/), [distributed-cache](../design_docs/distributed-cache/), [delivery-service](../design_docs/delivery-service/)

## How it works
From strongest to weakest, for one object [1][2][3]:

1. **Linearizable (strong).** Every operation seems to happen at one instant between its start and its end. Once any client has read the new value, nobody reads the old one again.
2. **Causal.** An effect is never visible without its cause. A reply never shows up before the message it answers, while unrelated messages may arrive in different orders for different people.
3. **Session guarantees,** which hold for one client: *read your own writes*, and *monotonic reads*, where time never runs backwards between two of that client's reads.
4. **Eventual.** If writes stop, all copies end up equal. It says nothing about when, or about what a reader sees until then.

Beside these sits **bounded staleness**: a read may be old, but by no more than a set time. It's the easiest to explain to a product owner, because it's a number.

**Worked example.** One game's score is written to a leader and copied to two replicas. The writes are 0-1, 1-1, 2-1, 2-2. Replica R1 has all four, and R2 has the first two.

| The reader asks for | May be answered with |
|---|---|
| strong | 2-2 only |
| bounded, at most 1 write behind | 2-1, 2-2 |
| monotonic reads, having seen 2-1 | 2-1, 2-2, never 1-1 again |
| read your own writes, as the scorekeeper | 2-2 |
| eventual | any of the four |

A reader without monotonic reads may hit R1 and then R2, and see the score drop from 2-2 to 1-1. If home runs and visitor runs were two separate objects, an eventual read could even return 2-0, a score the game never had. Terry's baseball paper, the source of this example, shows that the scorekeeper, the umpire, the radio reporter and the statistician each need a different guarantee from the same number [3].

## Trade-offs and variants
Strong reads pay with latency (a trip to the leader or a majority), load on the leader, and refusals during a [network split](cap-theorem.md). Causal is the strongest model that can stay available through a split, as long as each client keeps to one server [2].

The weaker promises are cheap to build on top of ordinary replicas:

| Guarantee | How it's usually built | Its limit |
|---|---|---|
| Read your own writes | send a user's reads to the leader for a few seconds after a write | a second device doesn't know about the write |
| | or return the write's log position, and have the replica wait for it or pass the read on | the client has to carry the position |
| Monotonic reads | pin a user to one replica, by hash of their ID | the replica dies and the user moves to one that is further behind |
| Causal | writes carry what they depend on | metadata grows with the number of writers |
| Bounded staleness | refuse or redirect when the replica's lag passes the bound | a lagging replica becomes an outage or a rush on the leader |

**Pick by what goes wrong.** Two people getting one seat calls for a strong check, made at the write and not at the page that shows the map. A user confused about their own change calls for read your own writes. A reply without its question calls for causal order, which in a chat is usually one ordered log per conversation. For a like count, eventual is enough.

**A strong read isn't a safe write.** Two clients can each read the latest balance, $100, and each write $100 minus their own amount. Linearizable reads don't prevent this lost update. A conditional write or a transaction does ([optimistic concurrency control](optimistic-concurrency-control.md)). Isolation levels such as [snapshot isolation](snapshot-isolation.md) describe transactions over many rows, a separate question from how fresh a single value is.

At ten times the load the leader can't take every read, so the share of strong reads becomes a budget: list the reads that truly need it, often under 5%, and give the rest a stated bound.

## In real systems
- **DynamoDB** reads are eventually consistent by default, and a strongly consistent read costs twice as much. Secondary indexes that span partitions offer only eventual reads, so a strong design can't lean on them [4].
- **Amazon S3**, object storage, was eventually consistent for years and now gives strong read-after-write for every request at no extra price [5].
- **MongoDB** offers causally consistent sessions, in which related reads and writes keep their order even when different replicas serve them [6].

## Check your understanding
1. A user posts a comment on a phone, opens the site on a laptop, and the comment is missing. The service pins each user to the leader for 5 seconds using a cookie. Which guarantee holds, why did it fail here, and what would fix it?
2. An online store shows stock from a replica up to 2 seconds behind and sells the last item twice. Someone proposes strong reads on the product page. Say why that doesn't fix it, and what does.
3. Replicas normally lag by 50 ms, and a read has a bound of 1 second. A bulk import pushes the lag to 3 seconds. Trace what happens to the leader, and suggest a rule for the import.

## My notes
<!-- yours -->

## Sources
1. [Eventually Consistent: Revisited](https://www.allthingsdistributed.com/2008/12/eventually_consistent.html), Werner Vogels, Amazon, 2008. Read 12/31/26.
2. Jepsen: [Linearizability](https://jepsen.io/consistency/models/linearizable) and [Causal Consistency](https://jepsen.io/consistency/models/causal), undated. Read 12/31/26.
3. [Replicated Data Consistency Explained Through Baseball](https://www.microsoft.com/en-us/research/wp-content/uploads/2011/10/ConsistencyAndBaseballReport.pdf), Doug Terry, Microsoft Research, 2011. Read 12/31/26.
4. [DynamoDB read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html), Amazon Web Services, undated. Read 12/31/26.
5. [Amazon S3 Strong Consistency](https://aws.amazon.com/s3/consistency/), Amazon Web Services, undated. Read 12/31/26.
6. [Read Isolation, Consistency, and Recency](https://www.mongodb.com/docs/manual/core/read-isolation-consistency-recency/), MongoDB, undated. Read 12/31/26.
7. *Designing Data-Intensive Applications*, ch. 5, "Problems with Replication Lag", and ch. 9, "Consistency and Consensus". From memory.
