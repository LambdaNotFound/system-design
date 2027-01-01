# Confirmed copies vs asynchronous replication for Distributed Cache

Design: [distributed-cache](../design_docs/distributed-cache/rfc.md) · Compared with: Hello Interview's [Distributed Cache](https://www.hellointerview.com/learn/system-design/problem-breakdowns/distributed-cache) · Reviewed in: rounds 1 to 3 and three amendment checks ([ledger](../design_docs/distributed-cache/review-ledger.md)) · Decided: 12/30/26, confirmed copies, by a persona in the user's place

## The question

A cache keeps each value on two machines, so that losing one doesn't send its readers to the database. When a value changes, does the writer wait for the second machine?

## The two answers

| | Hello Interview: don't wait | This design: wait |
| --- | --- | --- |
| A change is confirmed when | The primary has it | The backup in another zone has it too |
| Rated | Good. Waiting is rated bad for these requirements, and right for caches that need strong consistency | |
| A slow or dead copy | Changes go on | Changes to its keys wait until it is replaced, 1.5 seconds or more |
| After losing the primary | The newest changes may be missing | Nothing confirmed is missing |
| Scale | 1 TB, 100,000 requests/s, about 50 machines before copies | 10 TB, 10 million calls/s, 405 machines with copies |

Hello Interview's requirements put strong consistency below the line. So both answers fit their own problem, and the note is about which problem one has.

## Where they part

```mermaid
sequenceDiagram
    participant S as Service
    participant P as Primary
    participant B as Backup
    S->>P: delete price:42
    P-->>S: deleted
    Note over P: dies before telling the backup
    Note over B: takes over
    S->>B: get price:42
    B-->>S: the old price
    Note over B: until its lifetime ends,<br/>up to 24 hours
```

The danger is the delete more than the store. Losing a fresh value costs one trip to the database. Losing a delete brings back a value that everyone was told is gone, and it stays for the rest of its lifetime. NFR3 forbids it: a second after a confirmed change, no read returns the older value, "whatever is lost, moved or restarted".

**Waiting alone isn't enough.** A primary that is cut off from everyone else may not know that the backup has taken over, and goes on answering with old values. So each copy may answer only under a [lease](../concepts/zookeeper.md), a permission that runs out after 0.8 seconds unless two of three referees renew it. That is where most of this design's complexity lies, and where its reviews found their blocking flaws.

**The second reason is the database behind.** It can carry a twentieth of the reads. Losing 1% of the values doubles its load, since 99% of reads are answered by the cache. Here the two answers agree: keep a second copy of everything.

## When asynchronous replication is better

- Values live for seconds or minutes, so an old one cures itself soon.
- Old values are harmless: counts of likes, recommendations, rendered pages.
- Changes must never wait for a copy.
- The team would run Redis or Valkey, which work this way. Redis's `WAIT` command makes one writer wait for copies. It narrows the gap, and a cut-off primary can still answer.

A cheap middle way fits most products: short lifetimes, and a delete that is sent again after a few seconds.

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Which machine has a key | [Consistent hashing](../concepts/consistent-hashing.md) | 32,768 fixed partitions and a numbered map, so that everyone can tell an old map from a new one |
| A value read by everyone | Several copies under names such as `key#1` and `key#2`, each on another machine | Callers keep the value themselves for as long as the copy's lease has left (EC1) |
| A value written by everyone | Batches, or a counter split over several names | Not covered |
| Dropping old values | Exact least-recently-used, with a linked list and a hash map | The oldest of five taken at random, no list to maintain |
| Many readers miss the same key | Not covered | One of them fetches, the others wait (FR3) |
| Expired values | Checked on read, plus a cleaner in the background | Checked on read |

Two of these are worth carrying into an interview from each side. Hello Interview's exact list is what interviewers ask candidates to code. Its split counter answers a question this design never takes up. In the other direction, "what if 10,000 readers miss the same key at once?" is a common follow-up, and [cache stampedes](../concepts/cache-stampedes.md) has the answer.

## In an interview

Start with one machine: hash map, linked list, expiry. Then consistent hashing, one asynchronous replica, copies for hot keys. Say what the replica may lose, with the delete as the example, and ask whether that matters. Most interviewers will say no. If one says yes, add waiting first, then the cut-off primary, then leases.

## Check your understanding

1. The service deletes a key, and the reply is lost. What should it do in each design, and why is "delete it again" safe where "store it again" may not be?
2. Give the longest time an old value can be read after a failover, for a lifetime of 60 seconds and asynchronous copying.
3. Leases last 0.8 seconds. What improves and what suffers at 5 seconds?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/distributed-cache/rfc.md), its `decisions.md` and its review ledger, for every figure, and Hello Interview's article. The delete lost in a failover is this note's example; the article names stale replicas and harder failure recovery as the cost of copying later.
