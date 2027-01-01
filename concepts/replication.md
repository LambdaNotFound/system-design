# Replication

## What it is
Replication keeps copies of the same data on several machines and passes every change from one copy to the others. It lets a system survive a lost machine and serve more reads. It doesn't add write capacity, because every copy has to apply every write.

## Why it matters
A database on one machine is as available as that machine and its disk. With a copy elsewhere, a failure becomes a switch to the copy. The switch is where the trouble hides. In October 2018 a 43-second network cut between GitHub's east and west coast data centers made its failover tool promote copies on the west coast. The east coast still held a few seconds of writes that had never been copied, and the west went on to take nearly 40 minutes of new ones. Neither side was complete, and repairing that took 24 hours of degraded service [1].

Used in: [google-docs](../design_docs/google-docs/) and [whatsapp](../design_docs/whatsapp/) (a Raft group per partition, one copy in each zone), [distributed-cache](../design_docs/distributed-cache/) (primary and backup), [ticketmaster](../design_docs/ticketmaster/), [delivery-service](../design_docs/delivery-service/), [uber](../design_docs/uber/), [netflix](../design_docs/netflix/) (across regions)

## How it works
Two questions define any scheme: who may accept a write, and how many copies must have it before the client hears "saved" [5].

**With a single leader,** all writes go to one copy, which puts them in a log. Followers replay the log in order, so they pass through the same states as the leader, a little later. The second question then has three answers:

1. **Asynchronous.** The leader answers at once and ships the log afterwards. Writes are fast, and a leader that dies takes its unsent writes with it.
2. **Synchronous to chosen followers.** The leader waits for them. Nothing confirmed is lost, but a slow or dead follower blocks writes, unless it can be swapped for another.
3. **A majority.** With 3 copies the leader waits for any 2, counting itself. One slow copy doesn't matter, and since any two majorities share a member, whoever becomes leader next can be chosen from those that have every confirmed write. Raft is the best-known form: a majority elects the leader, and votes go only to a copy whose log is up to date [2].

**Worked example.** Three copies in three zones, 1.5 ms apart. The leader confirms write 100 and dies 1 ms later.

| Scheme | Client waited | Is write 100 safe? | If one follower is down |
|---|---|---|---|
| Asynchronous | disk only | lost if the log hadn't left | nothing changes |
| Synchronous to one named follower | disk + 1.5 ms | yes, on that follower | writes stop if it's the named one |
| Majority of 3 | disk + 1.5 ms | yes, and the new leader has it | nothing changes; a second loss stops writes |

**Failover** has three steps, each with its own failure: decide that the leader is dead (too eager and a short pause causes a switch), pick the copy with the most complete log, and stop the old leader from accepting writes if it wakes up. Numbering each leadership and refusing messages with an old number, as Raft's terms do, handles the third.

**Losing a zone, [shard](sharding.md) by shard.** Three shards with three copies each, the leaders spread over the zones, and zone A goes dark:

| | Zone A, lost | Zone B | Zone C | What happens |
|---|---|---|---|---|
| Shard 1 | leader | copy | copy | no writes until B or C is elected |
| Shard 2 | copy | leader | copy | writes go on |
| Shard 3 | copy | copy | leader | writes go on |

Every shard still has a majority, so nothing confirmed is lost, and a third of the writes pause. The pause is seconds and not milliseconds: CockroachDB says a few seconds [6], and MongoDB up to 12 as a median [7]. Until the third copies are rebuilt, one more lost machine stops every shard it holds.

## Trade-offs and variants
**Lag.** A follower trails by milliseconds, or by minutes under load. A user who saves and then reads from a follower may not see the change. [Consistency models](consistency-models.md) names the guarantees, and [follower reads](follower-reads.md) shows how a follower can prove how fresh it is.

| Variant | Who accepts writes | Pick it when | The cost |
|---|---|---|---|
| Single leader, asynchronous | one | reads dominate and losing the last second of writes is tolerable | loss at failover |
| Single leader, majority | one per partition | confirmed data must survive, as with orders, messages and documents | a round trip between zones on each write, and no writes without a majority |
| Many leaders | one per region | each region must write locally, even when cut off | two regions change the same row, and something must merge or drop one |
| No leader (quorums) | any copy | writes must always succeed | the reader sorts out conflicting versions |

**Quorums without a leader.** With `N` copies, `W` confirmations per write and `R` answers per read, `R + W > N` makes every read overlap the latest write. With N=3, W=2 and R=2, one dead copy is harmless. Dynamo goes further and lets other machines hold writes for a dead one, which keeps writes succeeding and gives up the overlap guarantee while it lasts [3].

**Conflicts** are the price of more than one writer. Keeping the version with the latest clock is simple and silently discards the other. Data types that merge, or sending all writes for one user to a home region, avoid the loss.

**Replicas don't protect against mistakes.** A bad `DELETE` reaches every copy within milliseconds. Backups answer that.

At ten times the reads, more followers help until shipping the log to all of them strains the leader, and then followers feed other followers. At ten times the writes, more copies make it worse, and the answer is [sharding](sharding.md), with replication inside each shard.

## In real systems
- **PostgreSQL** replicates asynchronously by default. The `synchronous_commit` setting picks what a commit waits for, up to `remote_apply`, where the standby has applied the change and can already show it to readers [4].
- **GitHub** kept the 40 minutes of west coast writes, restored from backups, and accepted a day of stale pages over losing user data. Its tool had been free to promote a copy across the country, which the applications couldn't run with [1].
- **Dynamo**, Amazon's store for shopping carts, has no leader. It keeps conflicting versions and hands them to the application to merge, so an added item is never lost, though a deleted one can come back [3].

## Check your understanding
1. A payments database runs asynchronous replication with 200 ms of lag and takes 500 commits a second. The leader dies. Estimate what is lost, and name two ways to lose nothing, with the cost of each.
2. A 4-copy group commits with a majority. How many lost machines does it survive? Compare it with 3 and 5 copies, and say when an even number is worth having.
3. An old leader pauses for 20 seconds, a new one is elected, and the old one resumes and writes to shared storage. Which step of failover was skipped, and what stops the write?

## My notes
<!-- yours -->

## Sources
1. [October 21 post-incident analysis](https://github.blog/news-insights/company-news/oct21-post-incident-analysis/), GitHub, 2018. Read 12/31/26.
2. [In Search of an Understandable Consensus Algorithm](https://raft.github.io/raft.pdf), Ongaro and Ousterhout, 2014. Read 12/31/26.
3. [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf), DeCandia et al., Amazon, 2007. Read 12/31/26.
4. PostgreSQL: [Log-Shipping Standby Servers](https://www.postgresql.org/docs/current/warm-standby.html) and [Write Ahead Log settings](https://www.postgresql.org/docs/current/runtime-config-wal.html), PostgreSQL Global Development Group, 2026. Read 12/31/26.
5. *Designing Data-Intensive Applications*, ch. 5, "Replication". From memory.
6. [Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), Cockroach Labs, undated. Read 12/31/26.
7. [Replication](https://www.mongodb.com/docs/manual/replication/), MongoDB, undated. Read 12/31/26.
