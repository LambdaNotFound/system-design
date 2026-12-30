# RFC: Distributed Cache

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Services read data far more often than it changes, straight from the databases that own it, the origins. Nothing sits between them today.

## Problem Statement

The origins can carry 455,000 of the 9.1 million reads a second. One big cache machine could take the rest, until it failed. The forcing question is how to lose any machine or zone without flooding an origin or bringing a deleted value back.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can store, overwrite, read and delete a value by key, and a read gets the value, "unavailable", or "not found", the only answer that sends the caller to the origin. |
| FR2 | A caller gives each value a lifetime of at most 24 hours (assumed), after which no read returns it, and the cache drops it sooner only to make room (EC2) or through a loss or planned work (NFR2). |
| FR3 | For a missing key, one caller (two after a loss) gets "not found" and fetches it, the next is sent after 1 second (assumed) or a delete, and the rest wait for the value or "unavailable", as an exception to FR4, NFR1, NFR4 and NFR5. |
| FR4 | An operator can add, remove or restart one machine at a time at peak load within NFR1, the work itself making at most 1 call in 10,000 in any minute "unavailable" (assumed), and NFR2 to NFR4 hold if a machine or zone is lost meanwhile. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Speed at scale.** At 10 million calls a second over 10 TB of values averaging 1 KB, before copies, 99% of reads in any minute, overall and of any one machine's keys, get a value or "not found" within 2 ms at the caller (assumed). |
| NFR2 | **Origin protection.** Losing a machine or a zone, or planned work (FR4), never gives any origin more than twice its normal reads, which are 455,000 a second over all origins (assumed). |
| NFR3 | **Freshness.** No read that starts more than 1 second (assumed) after a confirmed overwrite or delete returns an older value, whatever is lost, moved or restarted, unless a later fetch from the origin brings it back. |
| NFR4 | **Recovery.** Losing one of three zones or any machine, dead or slow, leaves calls on its keys slow or "unavailable" for at most 10 seconds, as an exception to NFR1, and one machine's loss makes at most 2% of calls in any second "unavailable" (assumed). |
| NFR5 | **Availability.** In any month, 99.99% of calls get something other than "unavailable", not counting FR3's waiting readers, and every call, theirs included, ends within 100 ms (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | One 10 KB value jumps without warning to 500,000 of NFR1's reads a second: it and keys beside it may be slow or "unavailable" for at most 10 seconds, as an exception to NFR1, and later losing a machine serving it stays within NFR4 (assumed). |
| EC2 | Memory is full: no store fails for that reason, and fewer than 1 in 1,000 values dropped for room had been stored or read in the last minute (assumed). |
| EC3 | A machine or zone is cut off from the rest: within 1 second it answers only "unavailable", as an exception to NFR1, NFR4 and NFR5 for callers who reach nothing else, and once back it never returns a value changed or deleted meanwhile. |
| EC4 | A caller stores what it fetched, but the key was deleted, overwritten or refilled since it got "not found": the cache refuses the store. |

### Out of Scope

- A second loss within 10 minutes or during a zone's; an empty cache (Open Question 1).
- Data the origins don't have; several regions; several values per key.
- Reading origins for callers; quotas; sign-in and encryption: callers are trusted.

## Estimates

All assumed.

- **Machines.** 10 TB × 2 copies × 1.12 overhead = 22.4 TB: 402 machines at 56 GB each, plus one spare per zone.
- **Calls.** 10 million ÷ 402 = 24,900 a second each. With a zone lost, 37,300, or 71,000 at the busiest in simulation, under an assumed 100,000: primaries can answer every read.
- **Dark time.** With a third of the keys dark for T seconds, the first second back brings up to 1 + T/3 times normal reads. NFR2 needs T under 3 s, not NFR4's 10.

## Proposed Solution

### Overview

This RFC defines a cache of 405 machines in three zones that keeps each value in two, except while a loss is repaired. Keys hash into 32,768 partitions. A numbered map, agreed by three small referee machines, one per zone, gives each a primary and a backup in different zones. A library in each caller calls the primary.

*Diagram: callers with library, map, hot copies; three zones of cache machines, a referee and a spare; one partition's copies. Arrows: calls, changes, hot reads, renewals, the map, origin reads.*

The deep dives are Missing and Hot Keys, where one key can sink a machine, and Copies and Failover, where losses meet freshness.

### API

```text
get(key)                            value | not_found(token) | unavailable
store(key, value, lifetime, token)  stored | refused | unavailable   (refill)
store(key, value, lifetime)         stored | unavailable          (overwrite)
delete(key)                         deleted | unavailable
```

- Calls end within 100 ms (NFR5). Oversized keys, values and lifetimes are `invalid` (FR2).
- On `unavailable`, readers do without, never reading the origin (FR1). A change may have happened: repeat it as a delete, after growing pauses.
- Stores over 100 ms old on arrival are refused, or they could undo a later delete (NFR3).
- Operators get `add`, `drain` and `status`, which says when the next step is safe.

### Data model and storage

Access is only by exact key, so machines keep hash tables in memory (LLD1). One thread owns each partition and orders its changes.

Values sit in small linked chunks, so freed room fits any store. The primary drops the least recently used of five random values, all recent only 8 times in 10 million (EC2). Backups copy its drops and use times. Each copy times lifetimes on its own clock, backups slightly early (FR2).

### Missing and Hot Keys

**One fetch at a time (FR3).** The primary keeps a record per missing key:

```text
get:    no record: create one, answer not_found(token)
        under 1 s old: wait up to 100 ms for the value
        over 1 s old: send this reader too, same token
refill: refused unless its token matches (EC4)
any store or delete ends the record; a delete sends one waiting reader
```

Tokens are never reused, so a change defeats every older fetch. A new primary knows none, so it may send FR3's second caller.

```mermaid
sequenceDiagram
    participant A as Caller A
    participant B as Caller B
    participant S as Service changing x
    participant P as Primary
    participant K as Backup
    A->>P: get x
    P-->>A: not found, token 7
    B->>P: get x
    Note over P: B waits, up to 100 ms
    Note over A: reads the old x from the origin
    Note over S: commits a new x at the origin
    S->>P: delete x
    P->>K: delete x
    K-->>P: done
    P-->>S: deleted
    P-->>B: not found, token 8
    A->>P: store old x, token 7
    P-->>A: refused
    Note over B: reads the new x from the origin
    B->>P: store new x, token 8
    P-->>B: stored
    P-)K: new x, nobody waits for this
```

**Callers hold hot values (EC1).** 500,000 reads of 10 KB are 40 Gbit/s, four network cards' worth. Once a key takes a tenth of a primary's calls or bandwidth over 0.1 s, replies say `hot` and how long the primary's lease (below) has left, 0.6 to 0.8 s. The library reuses the value until then, or until its lifetime ends, so deletes needn't reach it (NFR3). It sends one read per key at a time and renews after 0.3 to 0.5 s, at random: 5,000 callers (assumed) send 12,500 reads a second, 1 Gbit/s. A `not_found` goes to one reader.

If the primary is silent for 20 ms, the backup answers, but never `not_found`. In simulation the key and its neighbors settle in 0.1 s, and losing the primary refuses none of its reads.

**Pros:** no copies to place or invalidate. **Cons:** load grows with caller processes.

### Copies and Failover

Every value is copied: an origin with 99% hits doubles its reads by losing 1% of them (NFR2). Machines answer only under a lease, permission that runs out:

```text
renew:  every 0.2 s, ask all referees; two yeses allow 0.8 s of answers from
        asking. A referee whose log removes the machine says no.
change: confirmed once the map's backup has it. Refills don't wait.
remove: after 1.5 s of silence at two referees, commit a map without it.
        Its backups become primaries and refuse its messages.
repair: primaries fill new backups across its zone, in seconds.
return: a removed machine empties itself and joins as new; a slow one waits
        for an operator.
```

**No old value returns (NFR3, EC3).** The map's log needs two of three referees (Raft, a majority protocol). Once a removal commits, two say no, so the removed machine never gets two yeses. It and callers' copies from it fall silent within 0.8 s, inside NFR3's 1 s, and its backups refuse the changes it would confirm meanwhile.

**Dark time.** A lost zone's keys are dark for 1.5 s plus at most 1 s (assumed) to elect a leader, commit and spread the map: 1.83 times normal reads. One machine is at most 0.5% of calls (NFR4).

**Slow machines.** Libraries report late answers. A machine or zone slow for 3 s, or half unanswered for 1 s, is removed, but never two zones. A backup silent for 1 s is replaced.

**Referees.** Renewals need no leader, so losing one referee silences nothing. A spare takes its seat, before planned restarts too, once majorities of the old and new three agree.

```mermaid
sequenceDiagram
    participant C as Caller
    participant P as Old primary, zone A
    participant R as Referees B and C
    participant K as Backup, zone B
    P->>R: renew
    R-->>P: yes, for 0.8 s
    Note over P: zone A is cut off
    Note over P: after 0.8 s, only "unavailable"
    Note over R: 1.5 s of silence
    R->>R: commit map 8 without zone A
    R->>K: map 8, you are primary
    C->>K: delete x
    Note over K: map 8 gives it no backup,<br/>so it confirms alone
    K-->>C: deleted
    Note over P: zone A is back
    P->>R: renew
    R-->>P: no, map 8
    Note over P: empties itself, joins as new
```

**Planned work (FR4).** `drain` moves copies within the zone. Changes wait for the filled newcomer too; then the old copy stops, hands over its fetch records, and the map changes. Calls wait milliseconds, and two copies always exist.

**Pros:** one rule for every loss. **Cons:** twice the memory; changes fail while either copy is dark.

## Alternatives Considered

### Missing and Hot Keys

**Chosen:** One fetch record per key, and hot values held by callers.

- **Copies on more cache machines.** Pro: wins past 40,000 caller processes. Con: they must be made while one card is swamped, and still need a lease to forget deletes (NFR3).

### Copies and Failover

**Chosen:** 405 machines, two copies, and leases any two of three referees renew.

- **Leases between primary and backup, as in Microsoft's PacificA.** Pro: losing all referees silences nobody. Con: a lost zone also silences primaries it backed up, two thirds of all keys: NFR2 then allows 1.5 s.
- **Two huge machines.** Pro: no map; one holds all 10 TB. Con: losing one silences about half of all calls (NFR4).

## Failure Modes and Observability

Three modes matter:

- **A zone is lost.** A third of the keys go dark, then have one copy. Primaries, not origins, refill the zone.
- **An origin is slow.** Its missing keys' readers get `unavailable`; it gets one fetch per key a second.
- **Two referees are lost.** Every machine falls silent: out of scope.

Metrics that track:

- `not_found` per service, alerting at 1.5 times last week's.
- p99, `unavailable` and backup delay per machine.

## Open Questions

1. **What protects origins from an empty cache?** Current design: assumed their own limits. If wrong, primaries cap `not_found`.
2. **Are the guessed loads and limits right?** Current design: assumed. More data adds machines.
3. **Do 99% of cross-zone reads take under 2 ms?** Current design: assumed. If not, backups answer nearby callers.
4. **Will the core be built in Rust?** Current design: assumed yes.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Copies and Failover | Leases, map, repair (NFR2, NFR3, NFR4, EC3). | none |
| 2 | Store | Entries, drops, fetch records (FR1, FR2, FR3, EC2, EC4, LLD1). | none |
| 3 | Library | Hot copies, reports (NFR5, EC1). | Tasks 1, 2 |
| 4 | Planned work | Moves, referee seats (FR4). | Task 1 |
| 5 | Load test | Peak, lost zone (NFR1, NFR2, EC1). | Tasks 3, 4 |

## Appendix

**Age of a store.** Clocks needn't agree. Each reply carries the machine's clock; a store carries the last one seen plus the time since, on the caller's clock. The unseen trip only makes a store look older, so mistakes refuse.

**Pace of planned work.** 56 GB at 3 Gbit/s is 150 s out and 150 s back. With 60 s to restart, 405 machines take 40 hours.

**Limits.** Keys 250 bytes, values 1 MB, lifetimes 24 hours. A machine is slow when over 1% of its answers take over 2 ms.

**Callers also** put their service's name before each key, and store a short-lived "nothing there" when the origin has nothing. They overwrite hot keys rather than delete them.

**Hot key, 500,000 reads a second of 10 KB, 10 Gbit/s cards:**

| Caller processes | Settled after | Load after |
| --- | --- | --- |
| 5,000 | 0.1 s | 1.0 Gbit/s |
| 25,000 | 0.3 s | 4.4 Gbit/s |
| 40,000 | 0.5 s | 6.7 Gbit/s |

**Minor rivals.**

- Old values for waiting readers: slow origins delay nobody, but deleted values show (NFR3).
- Leases in etcd, a ready-made coordination store: nothing to build, but only its leader renews, and electing another takes about 1 s by default, so leases under EC3's 1 s all lapse (NFR4).
- Redis Cluster, the sharded in-memory store: ready and proven, but its backups lag, so a crash can undo a confirmed delete (NFR3), and LLD1 forbids it.
- Three copies, reading two: no failover, but half as much memory again and twice the reads.
- Callers hashing keys to machines, no map: simpler, but they notice a loss at different times, so a delete and a read can miss each other (NFR3).

## References

- [PacificA: Replication in Log-Based Distributed Storage Systems](https://www.microsoft.com/en-us/research/wp-content/uploads/2008/02/tr-2008-25.pdf), the primary, backup and versioned map this design adapts, and the partner-lease rival.
- [In Search of an Understandable Consensus Algorithm](https://www.cs.princeton.edu/courses/archive/spring22/cos418/papers/raft.pdf), Raft and its two-majority membership change.
- [Scaling Memcache at Facebook](https://pdos.csail.mit.edu/6.824/papers/memcache-fb.pdf), the token that limits fetches and refuses late stores.
- [Redis: Key eviction](https://redis.io/docs/latest/develop/reference/eviction/), dropping the oldest of a few samples.
- [Redis cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/), hash slots, and the confirmed writes a failover can lose.
- [etcd: Failure modes](https://etcd.io/docs/v3.5/op-guide/failures/) and [Tuning](https://etcd.io/docs/v3.5/tuning/), how long an election takes.
- *Designing Data-Intensive Applications*, the chapters on partitioning, replication and the trouble with distributed systems.

<!-- loop state below: not part of the RFC -->

## Evidence

Pages and papers were read on 12/30/26 unless a row says otherwise. The simulations were written for this draft and are not in the repository.

| Claim | Source | Label |
| --- | --- | --- |
| 9.1 million reads, 455,000 refills and 455,000 changes a second; 95% hits; 10 billion values of 1 KB | NFR1, NFR2 and `design-doc/distributed-cache/scoping.md`, Evidence | assumed |
| 402 machines, 56 GB each, 405 with spares | NFR1: 10 TB × 2 × 1.12 = 22.4 TB; ÷ 402 = 55.7 GB. The 12% for headers and half-empty chunks is assumed; Task 2 measures it. 64 GB machines exist, with cards of up to 15 Gbit/s: [EC2 R7g](https://aws.amazon.com/ec2/instance-types/r7g/) | assumed |
| 24,900 calls a second a machine, 37,300 with a zone lost | NFR1: 10M ÷ 402; ÷ 268 | assumed |
| The busiest machine gets 48,600 calls a second, 71,300 with a zone lost | `load.py`: reads by Zipf's law, exponent 1.0, over 10 billion keys, the top 2 million placed one by one, each key held to 12,500 a second by callers' copies, partitions dealt evenly. Without that limit the busiest gets 404,000. It places loads only; it doesn't run a server or measure latency | assumed |
| One machine can answer 100,000 calls a second | below the 500,000 of the memcached server in [Scaling Memcache at Facebook](https://pdos.csail.mit.edu/6.824/papers/memcache-fb.pdf), page 389, as read in `scoping.md`; not measured for this store. Task 5 settles it | assumed |
| 40 Gbit/s for the hot key | EC1: 500,000 × 10,000 × 8. The 10 Gbit/s card is assumed | inferred |
| A zone dark for T seconds gives at most 1 + T/3 times normal reads in the first second back, for every origin | The lost third refills nothing while dark, so at most T seconds of its misses are still owed, and FR3 sends one caller per key: 2/3 + (1 + T)/3. `refill.py` checks four mixes of keys and stays at or under it: at 2.5 s, 1.11 for skewed keys at 95% hits and 1.82 for very hot keys at 99.8%, against 1.83; at 3.5 s, 2.14 for the hot ones. It assumes keys leave the cache at a steady rate and every origin's keys are spread evenly | inferred |
| 1.83 times normal at 2.5 s | 1 + 2.5/3. Refills not yet on the backup (10 ms behind, assumed: 1,500) and fetches whose token is refused (9,100 ÷ 3 = 3,000) add 1% once, 1.84 in all | assumed |
| A lost zone's keys are dark for at most 2.5 s | 1.5 s of silence, counted by each referee for itself, so an election meanwhile costs nothing; then at most 1 s. In `proto` 2,742 losses of a primary gave a median of 1.43 s and a maximum of 2.49 s, with a new leader after 1 s in a third of crashes and zone cuts, and the news up to 1 s late in a fifth. Those delays are inputs, not measurements; Task 1's drill settles them | assumed |
| No read starting over 1 s after a confirmed change returned an older value; no cut-off machine or caller's copy answered after 1 s; one caller at a time was sent, two after a loss; no value came back with a returning machine | `proto`, 2,000 runs of 100 s, one key, four machines, three referees, clocks up to 1% off, stores up to 4 s late: 40.7 million values read, 197,000 changes confirmed, 2,263 crashes, 2,381 machine cuts, 2,333 zone cuts, 2,217 pauses, 2,355 cut links between copies, 2,207 slow machines removed, 7,991 planned moves, no violation. It took one loss at a time. It did not run Raft (an atomic log on two of three stood in), referee seat changes, values running out or being dropped, or real networks | observed |
| Each of these rules is needed: the backup confirms first; the lease is under 1 s; a backup refuses a replaced primary; a returning machine empties itself; tokens are checked; stores over 100 ms old are refused | the same runs with one rule removed: each brought old values back, 300 runs each. Letting a primary hand over without stopping first sent a second caller once. Letting referees renew a machine they are removing broke nothing in 300 runs, so that rule rests on the argument in the text | observed |
| A removed machine can't renew | Any two of three referees share one with the two whose logs hold the removal, and those two refuse | inferred |
| Raft needs a majority to commit, and changes its members through a step that needs majorities of both sets | [In Search of an Understandable Consensus Algorithm](https://www.cs.princeton.edu/courses/archive/spring22/cos418/papers/raft.pdf), section 6: "Agreement (for elections and entry commitment) requires separate majorities from both the old and new configurations" | observed |
| Losing a zone during a referee's restart leaves a majority | With the spare seated first, each zone still holds one of three seats, and during the step the other two zones are a majority of both sets. Five referees with one restarting and a zone of two lost leave 2 of 5 | inferred |
| Confirming an update only when every copy has it, a versioned map changed by a manager, and refusing an older version are a published design | [PacificA](https://www.microsoft.com/en-us/research/wp-content/uploads/2008/02/tr-2008-25.pdf), sections 2.1 to 2.3 | observed |
| PacificA's primary takes its lease from its secondaries, to avoid one entity whose loss makes "all primaries" resign | the same paper, section 2.3. This design answers that with renewals from any two of three referees, which need no leader | observed |
| Partner leases darken two thirds of the keys when a zone is lost, and leave 1.5 s | A third had their primary there and a third their backup; 1 + 2T/3 < 2 gives T < 1.5 s | inferred |
| etcd renews leases only through its leader, and an election takes about 1 s | [`LeaseRenew`](https://github.com/etcd-io/etcd/blob/507c0de87bd5034e3de4ab76ebf96b54dae0cd52/server/etcdserver/v3_server.go#L298-L343) forwards renewals to the leader; [Failure modes](https://etcd.io/docs/v3.5/op-guide/failures/): "about an election timeout"; [Tuning](https://etcd.io/docs/v3.5/tuning/): 1,000 ms by default. A shorter timeout narrows the gap; it doesn't remove it | observed |
| Redis Cluster can lose confirmed writes | [Redis cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/): "There is always a window of time when it is possible to lose writes during partitions" | observed |
| All five sampled values are recent 8 times in 10 million | At most 546M reads + 27M refills + 27M overwrites a minute touch 600M of 10 billion values, 6%; 0.06^5 = 7.8 × 10^-7. It holds under EC2's 1 in 1,000 until a quarter of a machine's values are used in a minute. The sampling is Redis's: [Key eviction](https://redis.io/docs/latest/develop/reference/eviction/) | inferred |
| Callers' copies end within 0.8 s and need no delete | A copy lasts the lease left when the machine answered, counted by the caller from when it asked | inferred |
| 12,500 reads a second for one hot key | 5,000 callers ÷ 0.4 s on average. The 5,000 is a guess in `scoping.md` | assumed |
| The hot key settles in 0.1 s with 5,000 processes and 0.5 s with 40,000; losing the primary refuses none of its reads | `hot`, a queueing model of two machines with 10 Gbit/s cards and a 1 ms round trip. Renewing at a fixed 0.4 s instead made callers renew together and delayed the neighbors, hence the random time. For the 1.6 s until promotion up to 2.6% of the key's reads are late, 11% with 25,000 processes. It did not model processors | assumed |
| One machine is at most 0.5% of calls | 48,600 ÷ 10 million; the average is 0.25% | assumed |
| Repair takes seconds | 163 copies of 0.34 GB over 134 machines at 3 Gbit/s is about 1.1 s of transfer each; far inside the 10 minutes out of scope | assumed |
| 40 hours for all machines | 56 GB × 8 ÷ 3 = 149 s; (2 × 149 + 60) × 405 = 40.4 hours, under the 48 in `scoping.md` | assumed |
| Two huge machines silence about half of all calls | 10M ÷ 2 if they split the reads; 27 Gbit/s leaves 49 minutes on one copy (`scoping.md`, Evidence) | inferred |
| 99% of cross-zone reads take under 2 ms | none yet; no provider page read gives a round trip between zones. Task 5 measures it | assumed |
| An origin with 99% hits doubles its reads by losing 1% of them | `scoping.md`, Evidence: 1.01% | inferred |

## Revision log

- R0: first draft.

## Objection responses
