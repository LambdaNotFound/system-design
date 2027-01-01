# Consistent hashing

## What it is
Consistent hashing is a rule for spreading keys over servers so that adding or removing one server moves only that server's share of the keys. It exists because the obvious rule, `hash(key) % N`, moves almost every key whenever `N` changes.

## Why it matters
A cache has 10 servers and places a key with `hash(key) % 10`. An eleventh server arrives and the rule becomes `% 11`. In a run over 200,000 keys, 91% of them landed on a different server [1]. Every one of those is a miss, so the database behind the cache suddenly takes almost the whole read load. In a sharded database the same change means copying almost all the data. With consistent hashing, about 9% of the keys move, which is the new server's fair share.

Used in: [url-shortener](../design_docs/url-shortener/) (proxies pick a cache server), [netflix](../design_docs/netflix/) (titles onto edge servers), [facebook-live-comments](../design_docs/facebook-live-comments/) (finding a broadcast's owner). [distributed-cache](../design_docs/distributed-cache/) and [whatsapp](../design_docs/whatsapp/) use the fixed-partition variant.

## How it works
1. **Hash both sides into one space.** Servers and keys go through the same hash function onto a circle of, say, 2^64 positions.
2. **A key belongs to the next server clockwise.** The lookup is a binary search in the sorted list of server positions.
3. **A new server takes one arc.** It lands between two servers and takes only the keys between itself and the one before it. Everything else stays.
4. **Each server gets many positions.** With one position a server, arcs have very uneven lengths, and a dead server hands all its keys to one neighbor. Real systems place each server at many points, called virtual nodes, so arcs average out and a dead server's keys scatter over all the others [2][3][8].

**Worked example.** 10 servers, 200,000 keys, then an eleventh server joins, or one of the 10 dies [1]:

| Positions per server | Busiest server, against the average | Keys moved by the eleventh | Most of a dead server's keys taken by one survivor |
|---|---|---|---|
| 1 | 3.2 times | 17% | 100% |
| 10 | 1.4 times | 13% | 33% |
| 100 | 1.3 times | 10% | 16% |
| 1,000 | 1.04 times | 9% | 14% |

A perfect split would move 1/11, or 9.1%. One position a server meets the promise on average and misses it badly in any single cluster.

Replication builds on the same circle: the key's copies go to the next distinct machines clockwise, skipping further positions of a machine already chosen [3]. When one dies, the next one already has the data, so no copying has to finish before reads work.

## Trade-offs and variants
The method balances keys, and load is a different thing. If one key gets a fifth of all traffic, its server melts whatever the number of positions. Hot keys need their own answer: more copies, or a small cache in front ([cache stampedes](cache-stampedes.md)).

Every client must also agree on the list of servers. Two clients with different lists send the same key to two places. A cache turns that into a few extra misses. A database turns it into two versions of a row, so databases put the map behind agreement and number its versions.

| Variant | How it places a key | Pick it when |
|---|---|---|
| Ring with virtual nodes | next position clockwise | servers come and go and have different sizes: a bigger one gets more positions |
| Rendezvous hashing | score every server for the key, take the highest | tens of servers: no ring to keep, and the next-highest score is the natural backup |
| Jump hash | a few lines of arithmetic on the key and `N` | shards numbered 0 to N-1 that are only added or removed at the end: no memory and a near-perfect split [4] |
| Maglev table | a precomputed table of 65,537 slots | a load balancer that needs constant-time lookups and even load, and accepts about twice the ring's movement when hosts are removed [5] |
| Fixed partitions | `hash(key) % 16384`, then a stored map from partition to server | the system needs to choose what moves, and when |
| Bounded loads | the ring, but a server over, say, 1.25 times the average passes the key on | caches and workers, where a key may be served by more than one place [6] |

**Fixed partitions deserve a second look.** The number of partitions never changes, so the modulo is safe, and only the map changes. An operator can move a single hot partition, limit how fast data is copied, and replicate each partition as a unit. The price is that the partition count is chosen once: too few and a partition outgrows its machine, too many and the map and the per-partition overhead grow. The distributed-cache design picks this with 32,768 partitions, because its failover works partition by partition.

At ten times the servers, the ring's memory and the time to rebuild it grow with servers times positions, which is where table and arithmetic variants win. Movement also changes character: with 100 servers a new one moves 1% of the keys, but it receives that 1% from all the others at once, so copies need a rate limit.

## In real systems
- **Amazon Dynamo** started with random positions per server and ended with equal-sized fixed partitions spread over the servers. The paper found that this balanced load best, and made partitions easy to copy as whole files [3].
- **Redis Cluster** doesn't use a ring. A key's slot is `CRC16(key) mod 16384`, each primary owns a set of slots, and moving capacity means moving slots [7].
- **Envoy**, a proxy, offers both a ring and a Maglev table for sending related requests to the same host [5].
- **Vimeo** added bounded loads to the HAProxy load balancer and cut the bandwidth of its shared cache by a factor of almost 8 [6].

## Check your understanding
1. A 4-server cache uses one ring position per server and one server dies. Describe the load on each survivor in the worst case, and how the picture changes with 1,000 positions each.
2. A team shards a database with `hash(user_id) % 64`, with 64 shards on 8 machines, and wants a ninth machine. Does this need a hash ring? Say what moves, and what the limit of the scheme is.
3. A video goes viral and its key gets 30% of a cache cluster's traffic. Someone proposes raising the virtual nodes from 100 to 1,000. Predict the result, and name a variant that would help.

## My notes
<!-- yours -->

## Sources
1. A simulation run for this note: SHA-256 positions, 200,000 keys, 10 servers, then 11 or 9. Read 12/31/26.
2. *System Design Interview* vol. 1, ch. 5, "Design Consistent Hashing". From memory.
3. [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf), DeCandia et al., Amazon, 2007. Read 12/31/26.
4. [A Fast, Minimal Memory, Consistent Hash Algorithm](https://arxiv.org/pdf/1406.2294), Lamping and Veach, Google, 2014. Read 12/31/26.
5. [Envoy: Load balancers](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers), Envoy project, undated. Read 12/31/26.
6. [Consistent Hashing with Bounded Loads](https://research.google/blog/consistent-hashing-with-bounded-loads/), Google Research, 2017. Read 12/31/26.
7. [Redis cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/), Redis, undated. Read 12/31/26.
8. [Consistent Hashing](https://www.hellointerview.com/learn/system-design/core-concepts/consistent-hashing), Hello Interview, undated. Read 12/31/26.
