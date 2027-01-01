# ZooKeeper

## What it is
Apache ZooKeeper is a small, very reliable store in which the servers of a larger system agree on facts: who is the leader, which servers are alive, which one holds which part of the data. It runs on three or five machines that vote on every change. etcd, used by Kubernetes, and Consul do the same job.

## Why it matters
Three copies of a scheduler run, and one of them should be active. Each pings the others, and takes over when the active one is silent. Then a switch fails. Both halves hear silence, two schedulers run, and every customer is billed twice. No amount of pinging solves it, because "dead" and "unreachable" look the same. A majority does: of three voters, only one side of a split can have two. Writing such a voting protocol is famously hard to get right, so systems rent it from a store that has one.

Used in: no design yet. [distributed-cache](../design_docs/distributed-cache/) considered etcd's leases and rejected them: an election of about a second would let all its shorter leases run out

## How it works
Data is a tree of small nodes (znodes), like files that are also folders. One server is the leader. Every write goes through it and is done when a majority has it on disk. Any server answers reads from its own memory [1].

Three features carry nearly all uses:

- **Ephemeral nodes** exist as long as the session of the client that made them. The client sends heartbeats, and when they stop for the session timeout, the node disappears.
- **Sequential nodes** get a growing number added to their name.
- **Watches** tell a client once that a node has changed. It then reads again and sets a new watch.

**Worked example: electing a leader.** Three schedulers, a session timeout of 10 seconds.

1. Each creates an ephemeral, sequential node: `/sched/n-07` (A), `/sched/n-08` (B), `/sched/n-09` (C). The lowest number leads, so A is active.
2. B watches `n-07` and C watches `n-08`. Each watches only the one before it. If all watched the leader, a hundred waiting clients would all rush in when it goes, which the documentation calls the herd effect [2].
3. A stops for 12 seconds in garbage collection. After 10, its session ends and `n-07` vanishes. B is told, sees that it's the lowest, and leads.
4. A wakes up and, for a moment, believes that it still leads. It sends one more write to the database.

Step 4 can't be prevented by any coordination service, since the pause may fall between A's check and its write. The database has to refuse: A sends its number, 7, with each write, B sends 8, and the database rejects any number lower than the highest it has seen. This is a fencing token [3].

**What is promised.** Writes happen in one order that all clients see alike. A read may be slightly old, because the server that answers may not have the latest write yet. `sync` before the read brings it up to date [4].

## Trade-offs and variants
**What belongs in it:** facts that are few, small and rarely change. Who leads, which shard is where, which servers are in the pool, a few settings. All of it is held in memory on each server, a node is limited to 1 MB and should be far smaller [4], and each write is a vote with a disk write.

**What doesn't:** anything that grows with users or requests. Ten million users' online status means a write for every connect and disconnect, through one leader. [Redis](redis.md) with a time limit on each key fits better, since a lost entry only makes someone look offline for a moment. A lock for each order belongs in the database that holds the order.

| | ZooKeeper | etcd | A table in the service's database |
|---|---|---|---|
| Data | a tree | flat keys, read by range | rows |
| Liveness | sessions and ephemeral nodes | leases attached to keys | a `lease_until` column, renewed |
| Following changes | one-time watches, and newer permanent ones | a stream from any recent revision, without gaps | polling |
| Reads | may be old, unless `sync` | the latest, by default | the latest |
| Chosen today when | the software already needs it | new systems, Kubernetes | there's one database anyway, and failover within 10 to 30 s is fine |

The last column is the modest choice that many designs need: one row, `UPDATE ... SET owner = 'B', epoch = epoch + 1 WHERE lease_until < now()`.

**How many servers.** Three survive the loss of one, five the loss of two. Four survive only one, like three, so odd numbers are used [5]. More servers make reads cheaper and writes slower.

**Session timeout.** Short ones find a dead server quickly and also throw out healthy ones that paused. 10 seconds means up to 10 seconds without a leader, and that belongs in the availability estimate.

**When ZooKeeper itself is down,** no leader can be elected and no session renewed. A careful system goes on with the last known facts for reading and stops taking over roles. It should never be needed for each user request.

**In an interview,** Hello Interview's advice is to reach for it in infrastructure problems, such as designing a message queue or a task scheduler, and rarely elsewhere [6]. "A small consensus store such as etcd holds the shard map" is usually all that's needed.

At ten times the servers, the watches and sessions add up, and a restart of everything at once is the heaviest moment. Large systems put caching servers between the clients and the voters.

## In real systems
- **Kafka** kept its cluster data in ZooKeeper for years and now keeps it in a log of its own, with the voting built in. That removed the second system to run [7].
- **Kubernetes** stores all cluster state in etcd [8].
- **Google's Chubby**, which came before both, was built for locks held for hours and days. Its users turned it into a name service above all. Its locks come with a number for the protected service to check, as in the example [9].

## Check your understanding
1. A network split leaves two ZooKeeper servers of five with the active scheduler, and three with the standby. Describe what each side does in the first 15 seconds.
2. Which two facts about a chat service with 50 million users belong in such a store, and which one that seems to belong doesn't? Give the write rate for the third.
3. A team elects a leader and adds no fencing token, "because the timeout is 30 seconds". Give a schedule that corrupts data anyway.

## My notes
<!-- yours -->

## Sources
1. [ZooKeeper overview](https://zookeeper.apache.org/doc/current/zookeeperOver.html), Apache ZooKeeper, undated. Read 12/31/26.
2. [ZooKeeper recipes](https://zookeeper.apache.org/doc/current/recipes.html), Apache ZooKeeper, undated. Read 12/31/26.
3. [How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html), Martin Kleppmann, 2016. Read 12/31/26.
4. [ZooKeeper programmer's guide](https://zookeeper.apache.org/doc/current/zookeeperProgrammers.html), Apache ZooKeeper, undated. Read 12/31/26.
5. [ZooKeeper administrator's guide](https://zookeeper.apache.org/doc/current/zookeeperAdmin.html), Apache ZooKeeper, undated. Read 12/31/26.
6. [ZooKeeper](https://www.hellointerview.com/learn/system-design/deep-dives/zookeeper), Hello Interview, undated. Read 12/31/26.
7. [KRaft: Apache Kafka Without ZooKeeper](https://developer.confluent.io/learn/kraft/), Confluent, undated. Read 12/31/26.
8. [Kubernetes components](https://kubernetes.io/docs/concepts/overview/components/), Kubernetes, undated. Read 12/31/26.
9. [The Chubby lock service for loosely-coupled distributed systems](https://static.googleusercontent.com/media/research.google.com/en//archive/chubby-osdi06.pdf), Mike Burrows, Google, 2006. Read 12/31/26.
