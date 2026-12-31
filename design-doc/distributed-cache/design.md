# RFC: Distributed Cache

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Services read data far more often than it changes, straight from the databases that own it, the origins. Nothing sits between them today.

## Problem Statement

The origins can carry 455,000 of the 9.1 million reads a second. The forcing question is how to lose any machine or zone without flooding an origin or reviving a deleted value.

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

- **Machines.** 10 TB × 2 copies × 1.12 overhead = 22.4 TB: 402 machines at 56 GB, plus a spare per zone.
- **Calls.** 10 million ÷ 402 = 24,900 a second each. With a zone lost the busiest gets 71,000 in simulation, under an assumed 100,000: primaries can answer every read.
- **Dark time.** A third of the keys dark for T seconds brings up to 1 + T/3 times normal reads in the first second back. NFR2 needs T under 3 s, not NFR4's 10.

## Proposed Solution

### Overview

This RFC defines a cache of 405 machines in three zones that keeps each value in two, except while repairing a loss. Keys hash into 32,768 partitions. A numbered map, agreed by three small referee machines, one per zone, gives each a primary and a backup in different zones. A library in each caller calls the primary.

*Diagram: callers with library, map, hot values; three zones of machines, referee, spare; one partition's copies. Arrows: calls, changes, renewals, map, reports, origin reads.*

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
        under 1 s old: wait, but answer before 100 ms, marked as a wait
        older: restart its second, answer not_found(same token)
refill: refused unless its token matches (EC4)
a store, a delete or a minute unread ends it; a delete sends one waiting reader
```

Tokens are never reused, so a change defeats older fetches, if callers commit before deleting and fetch from an up-to-date origin copy. A new primary knows none: it may send FR3's second caller.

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

**Callers hold hot values (EC1).** 500,000 reads of 10 KB are 40 Gbit/s, four network cards. Once a key takes a tenth of a primary's calls or bandwidth over 0.1 s, replies say `hot` and how long the copy's lease (below) has left, 0.6 to 0.8 s. The library reuses the value that long, within its lifetime, so deletes needn't reach it (NFR3). It sends one read per key at a time, passes `not_found` to one reader, and renews after a random 0.3 to 0.5 s: 5,000 callers (assumed) send 12,500 reads a second, 1 Gbit/s.

If the primary is silent for 20 ms, the library asks the backup too, which answers only if it has the value.

**Pros:** nothing to invalidate. **Cons:** load grows with callers.

### Copies and Failover

Every value is copied: at 99% hits, losing 1% doubles an origin's reads (NFR2). A copy answers only under a lease, permission that runs out:

```text
renew:  every 0.2 s, tell all referees your map's number. A yes covers your
        copies, except any a later map in its log takes away. Two yeses
        let a copy answer for 0.8 s from asking.
change: confirmed once the map's backup has it. Refills don't wait, but
        backups keep the primary's order.
remove: after 1.5 s of silence at two referees, commit a map without the
        machine. Its backups become primaries and refuse its messages.
move:   the primary fills a copy that starts empty, and changes wait for it
        too. Once it is full, the map names it and drops the one it replaces.
return: removed or restarted machines join as new and empty; slow ones
        wait for an operator.
```

**No old value returns (NFR3, EC3).** A map commits once two of three referees log it (Raft, a majority protocol). A copy it takes away, alone or with its machine, then can't get two yeses, even if the machine never hears of it. That copy and callers' values from it end within 0.8 s.

**Dark time.** A lost zone's keys are dark for 1.5 s, plus at most 1 s (assumed) to elect a leader and spread the map: 1.83 times normal reads. If drills miss that, Open Question 1's cap applies. One machine is at most 0.5% of calls (NFR4).

**A copy goes only when another is full,** unless the referees stop hearing its machine. A repair, a planned step, and replacing a backup late or silent to its primary for 1 s are all moves, done in seconds. So a sick primary that blames healthy backups costs nobody a copy (NFR2). After moves, primaries are dealt evenly over the zones again: losing a zone that leads half the keys would bring 2.25 times normal reads.

**Slow machines.** Libraries report reads to their zone's referee; changes and marked waits don't count. A machine slow (Appendix) to callers in two zones is tested: for 3 s libraries send its reads to both copies and take the first answer. If it alone stays slow, it is the cause, and is removed within 9 s (NFR4). If another machine answering those reads turns slow too, the keys are the cause: nothing moves, and operators are told.

**Referees.** Renewals go before reports and need no leader, so losing one referee silences nothing. A spare takes its seat, also before planned restarts, once majorities of old and new agree.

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

**Planned work (FR4).** `drain` moves a machine's copies within its zone. A primary stops and hands over its fetch records just before the map changes, so calls wait milliseconds.

**Pros:** one rule for every loss. **Cons:** twice the memory; a dark copy stops changes until it is replaced.

## Alternatives Considered

### Missing and Hot Keys

**Chosen:** One fetch record per key, and hot values held by callers.

- **Copies on more cache machines.** Pro: wins past 40,000 callers. Con: they're made while one card is swamped, and still need leases (NFR3).

### Copies and Failover

**Chosen:** Two copies, and leases any two of three referees renew.

- **Leases between primary and backup, as in Microsoft's PacificA.** Pro: losing all referees silences nobody. Con: a lost zone also silences primaries it backed up, two thirds of keys, and NFR2 then allows 1.5 s.

## Failure Modes and Observability

Three modes matter:

- **A zone is lost.** A third of the keys go dark; two thirds have one copy until the zone returns and is filled.
- **An origin is slow.** It gets one fetch per key a second; other readers get `unavailable`.
- **Two referees are lost.** All fall silent: out of scope.

Metrics that track:

- `not_found` per service, alerting at 1.5 times last week's.
- p99, `unavailable` and backup delay per machine, alerting on any that stays late for a minute.

## Open Questions

1. **What protects origins from an empty cache?** Current design: assumed their own limits. If wrong, primaries cap `not_found`.
2. **Are the guessed loads and limits right?** Current design: assumed. More data adds machines.
3. **Do 99% of cross-zone reads take under 2 ms?** Current design: assumed. If not, backups answer nearby callers.
4. **Will the core be built in Rust?** Current design: assumed yes.
5. **What if only two zones lose each other?** Current design: assumed rare; 4% of calls fail (NFR5) and a fifth of reads are slow. If wrong, backups relay.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Copies and Failover | Leases, map, moves, slow machines (NFR2, NFR3, NFR4, EC3). | none |
| 2 | Store | Entries, drops, fetch records (FR1, FR2, FR3, EC2, EC4, LLD1). | none |
| 3 | Library | Hot copies, reports, tests (NFR4, NFR5, EC1). | Tasks 1, 2 |
| 4 | Planned work | Moves, referee seats (FR4). | Task 1 |
| 5 | Load test | Peak, lost zone (NFR1, NFR2, EC1). | Tasks 3, 4 |

## Appendix

**Age of a store.** Clocks needn't agree. Each reply carries the machine's clock; a store carries the last one seen plus the time since, on the caller's clock. The unseen trip only makes stores look older, so mistakes refuse.

**Pace of planned work.** 56 GB at 3 Gbit/s is 150 s out and 150 s back. With 60 s to restart, 405 machines take 40 hours.

**Limits.** Keys 250 bytes, values 1 MB, lifetimes 24 hours.

**Slow** is over 1% of reads past 2 ms in each of 3 seconds, or half unanswered for 1 s, and twice the median machine's share. In a test the machine must be late in each second again, and no other machine half as late. One that passes can be tested again after a minute.

**Callers also** put their service's name before each key, and store a short-lived "nothing there" when the origin has nothing. They delete keys that have several writers: overwrites can arrive out of order.

**Hot key, 500,000 reads a second, 10 Gbit/s cards:**

| Caller processes | Settled after | Load after |
| --- | --- | --- |
| 5,000 | 0.1 s | 1.0 Gbit/s |
| 25,000 | 0.3 s | 4.4 Gbit/s |
| 40,000 | 0.5 s | 6.7 Gbit/s |

**Minor rivals.**

- Two huge machines: no map, but losing one silences half of all calls (NFR4).
- Leases in etcd, a ready-made coordination store: nothing to build, but only its leader renews, and electing another takes about 1 s by default, so leases under 1 s all lapse (NFR4).
- Redis Cluster, the sharded in-memory store: proven, but its backups lag, so a crash can undo a confirmed delete (NFR3), and LLD1 forbids it.
- Callers hashing keys to machines: no map, but they notice losses at different times, so reads can miss deletes (NFR3).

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
| 24,900 calls a second a machine; 37,300 on average with a zone lost | NFR1: 10M ÷ 402; ÷ 268 | assumed |
| The busiest machine gets 48,600 calls a second, 71,300 with a zone lost | `load.py`: reads by Zipf's law, exponent 1.0, over 10 billion keys, the top 2 million placed one by one, each key held to 12,500 a second by callers' copies, partitions dealt evenly. Without that limit the busiest gets 404,000. It places loads only; it doesn't run a server or measure latency | assumed |
| One machine can answer 100,000 calls a second | below the 500,000 of the memcached server in [Scaling Memcache at Facebook](https://pdos.csail.mit.edu/6.824/papers/memcache-fb.pdf), page 389, as read in `scoping.md`; not measured for this store. Task 5 settles it | assumed |
| 40 Gbit/s for the hot key | EC1: 500,000 × 10,000 × 8. The 10 Gbit/s card is assumed | inferred |
| A zone dark for T seconds gives at most 1 + T/3 times normal reads in the first second back, for every origin | The lost third refills nothing while dark, so at most T seconds of its misses are still owed, and FR3 sends one caller per key: 2/3 + (1 + T)/3. `refill.py` checks four mixes of keys and stays at or under it: at 2.5 s, 1.11 for skewed keys at 95% hits and 1.82 for very hot keys at 99.8%, against 1.83; at 3.5 s, 2.14 for the hot ones. It assumes keys leave the cache at a steady rate and every origin's keys are spread evenly | inferred |
| 1.83 times normal at 2.5 s | 1 + 2.5/3. Refills not yet on the backup (10 ms behind, assumed: 1,500) and fetches whose token is refused (9,100 ÷ 3 = 3,000) add 1% once, 1.84 in all | assumed |
| A lost zone's keys are dark for at most 2.5 s | 1.5 s of silence, counted by each referee for itself, so an election meanwhile costs nothing; then at most 1 s. In `copy` (next row) 2,766 losses of a primary gave a median of 1.43 s and a maximum of 2.62 s, 1.87 times normal reads, with a new leader after 1 s in a third of crashes and zone cuts, the news up to 1 s late in a fifth, and 1 message in 100 up to 0.4 s late on top. Those delays are inputs, not measurements; Task 1's drill settles them. If it misses, primaries cap `not_found`: at 3.5 s the reads would be 1 + 3.5/3 = 2.17 times normal | assumed |
| No read starting over 1 s after a confirmed change returned an older value; no cut-off machine or caller's copy answered after 1 s; one caller at a time was sent, two after a loss | `copy`, 2,000 runs of 100 s, one key, four machines, three referees, clocks up to 1% off, 2% of stores up to 4 s late, half of the machines that lose a copy hearing of it up to 6 s late, callers keeping a map for up to 5 s, a tenth of reads sent straight to the backup: 40.1 million values read, 198,000 changes confirmed, 2,332 crashes, 2,242 machine cuts, 2,236 zone cuts, 2,290 pauses, 2,345 cut links between copies, 2,329 slow machines removed, 7,980 planned moves, no violation. It took one loss at a time. It did not run Raft (an atomic log on two of three stood in), referee seat changes, values running out or being dropped, or real networks | observed |
| A returning machine must also forget the requests it had pending | An earlier run of `copy` broke NFR3 once in 2,000: a slow machine, removed and given the partition back within 60 ms, confirmed a delete from before its removal. "Join as new" covers it, and the run above drops such requests | observed |
| A dropped copy on a live machine answers for at most 0.8 s | The exact sequence of correction B1, 500 plays with random timing: the link between the copies breaks, both still reach the referees, news of the new map never arrives, and a caller with the old map keeps asking. With the old rule, a yes for the whole machine, the backup returned the deleted value until the play ended, 8 s later. With a yes that leaves the copy out, the last such read started 0.80 s after the confirmed delete, while the lease for the machine's other partitions went on. In the random runs the old rule returned 2,811 old values in 300 runs, the new one none in 2,000 | observed |
| A new backup must get changes before the map names it | 500 plays of one failure: the map names the new backup, the primary hears of it late, confirms a delete and dies with its unsent messages. Without the rule the deleted value came back in 222 plays, with it in none. A primary that has asked for the new map must wait for the outcome before it gives up on the newcomer | observed |
| Each of these rules is needed: the backup confirms first; the lease is under 1 s; a backup refuses a replaced primary; a returning machine empties itself; tokens are checked; stores over 100 ms old are refused; an old copy stops before it hands over | the same random runs with one rule removed, 300 runs each: each of the first six brought old values back, and the last sent a second caller 6 times | observed |
| A copy that a committed map takes away can't renew | Two referees hold that map, and any two yeses include one of them. A yes that covers the copy was therefore given before the commit, for a request sent earlier still, so it ends within 0.8 s of the commit; the primary confirms alone only after the commit. The machine's own map number is what lets a referee see a copy taken away and given back in between | inferred |
| The old slow rule removes a healthy zone | Changes are 4.5% of calls; two thirds come from another zone and all cross to the backup, so 3% of every machine's answers take two round trips. `slow` models 402 machines, 32,768 partitions and callers in three zones: with the old rule every machine is slow within 3 s, and 50,000 waiting answers a second condemn one machine | observed |
| The new slow rule removes only the cause | `slow`, late shares of 0.3% within a zone and 0.5% across as assumed inputs. Removed nobody: two ordinary hours; two hours at 0.95% everywhere; 5% late, or silence, everywhere; the path between two zones slow or cut; two of three zones slow; a 0.8 s stop every minute. Removed exactly that zone: one zone's machines 5% late, or its links 30% late. Two slow machines that share a partition went one after the other, the second once its copies were back. It places reports, not requests: it takes the marks on waits as given, and did not model load moving or reads of large values | observed |
| A slow machine is gone within 6 s | `slow`, 300 plays each: decided at most 4.2 s after it began at 1.2% late, 3.0 s at 1.5% or more, 0.8 s when it answers nobody; then at most 1 s to spread the map. At 1.1% late the longest took 10.1 s: next to the threshold no test is sure. NFR4 allows 10 s | assumed |
| Reports are cheap | Each 0.2 s a caller sends counts for up to 402 machines, about 2.4 KB at 6 bytes each: 5,000 callers ÷ 3 × 5 × 2.4 KB = 20 MB/s for a referee | assumed |
| Fetch records nobody reads can go after a minute | If every one of 455,000 misses a second left one, a minute's worth is 27M records over 402 machines, 68,000 each, 7 MB at 100 bytes. A store after that is refused (EC4), and the next reader fetches | assumed |
| A cut between only two zones fails 12% of calls | With callers spread evenly (assumed), 2 in 9 calls cross it. Half of those keys had their backup in the caller's own zone, where it is dropped: 11.1%. The other half lose only misses, refills and changes, 13.6% of calls: 1.5%. NFR5's month, 259 s of failure, lasts about 34 minutes. Removing one zone would still leave its callers cut off from the primaries in the other: 1 in 6 of all calls, less the hits its backups answer | assumed |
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
- C1: revised to checkpoint 1. B1: a referee's yes now covers copies, not machines, and leaves out any copy a later map takes away, so a dropped backup is silent within 0.8 s even if it never hears of the map (Copies and Failover: `renew`, `drop`, No old value returns; Missing and Hot Keys: a hot value lasts as long as the lease of the copy that answered). B2: slow means late for callers in two zones and against the median machine, without changes or marked waits (Copies and Failover: Slow machines; Missing and Hot Keys: the wait is marked; Appendix; Metrics). Notes taken: N1 and N9, the fetch record restarts its second and ends after a minute unread. N2 and N3, `change` and `repair`. N4, the two agreements beside the tokens, and the hot key advice replaced in the Appendix. N5, a backup without the value doesn't answer, so the wait goes on; a "waiting" message would have added a step to a confirmed flow. N6, "never two zones" gives way to never removing an only copy, which ends with the repair. N8, Dark time points to Open Question 1. N10, Failure Modes. N7 taken as Open Question 5, not as a lost zone: removing a zone leaves its callers cut off from the other one's primaries. To make room: Problem Statement, Estimates, Overview, Referees and Planned work trimmed, "Two huge machines" moved to the Appendix, "Three copies" cut. Work Breakdown: slow machines in Task 1. No requirement conflicts. The API, the data model and both request flows are unchanged.

## Objection responses
