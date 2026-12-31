# RFC: Distributed Cache

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Services read data far more often than it changes, straight from the databases that own it, the origins.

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

All assumed:

- **Machines.** 10 TB × 2 copies × 1.12 overhead = 22.4 TB: 402 machines at 56 GB, plus a spare per zone.
- **Calls.** 10 million ÷ 402 = 24,900 a second each. The busiest gets 0.5% of all (NFR4) and, with a zone lost, 71,000 in simulation, under an assumed 100,000: primaries can answer every read.
- **Dark time.** A third of the keys dark for T seconds brings up to 1 + T/3 times normal reads: NFR2 needs T under 3 s.

## Proposed Solution

### Overview

This RFC defines a cache of 405 machines in three zones that keeps each value on two, except while repairing a loss. Keys hash into 32,768 partitions. A numbered map, agreed by three referees, one per zone, gives each a primary and, in another zone, a backup. A library in each caller calls the primary.

*Diagram: callers with library; three zones of machines, referee, spare; a partition's copies; calls, changes, renewals, map, reports, origin reads.*

The deep dives: Missing and Hot Keys, which can sink a machine, and Copies and Failover, where losses meet freshness.

### API

```text
get(key)                            value | not_found(token) | unavailable
store(key, value, lifetime, token)  stored | refused | unavailable   (refill)
store(key, value, lifetime)         stored | unavailable          (overwrite)
delete(key)                         deleted | unavailable
```

- Calls end within 100 ms (NFR5). Oversized keys, values and lifetimes are `invalid` (FR2).
- On `unavailable`, readers never turn to the origin (FR1). A change may have happened: repeat it as a delete, with growing pauses.
- Stores arriving over 100 ms old are refused: they could undo a later delete (NFR3).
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

**Callers hold hot values (EC1).** Once a key takes a tenth of a primary's calls or bandwidth over 0.1 s, replies say `hot` and how long the copy's lease (below) has left. The library reuses the value that long, within its lifetime, so deletes needn't reach it (NFR3). It reads each key once at a time, passes `not_found` to one reader, and renews early, at random times.

After 20 ms of silence the library asks the backup too, which answers only if it has the value.

**Pros:** nothing to invalidate. **Cons:** load grows with callers.

### Copies and Failover

Every value is copied: at 99% hits, losing 1% doubles an origin's reads (NFR2). A copy answers only under a lease that runs out:

```text
renew:  every 0.2 s, tell all referees your map's number. A yes covers your
        copies, except any a later map in its log takes away. Two yeses
        let a copy answer for 0.8 s from asking.
change: sent ahead of values, confirmed once the map's backup has it.
        Refills don't wait, but backups keep the primary's order.
remove: after 1.5 s of silence at two referees, or if sick, commit a map
        without the machine. Its backups become primaries and refuse it.
move:   the primary fills an empty copy in the old one's zone, and changes
        wait for it too. Once full, it takes the old one's place. A silent
        newcomer is given up.
return: machines join as new and empty; sick ones wait for an operator.
```

**No old value returns (NFR3, EC3).** A map commits once two of three referees log it (Raft). A copy it takes away then can't get two yeses, even if its machine never hears of it: it and callers' values from it end within 0.8 s.

**Dark time.** A lost zone's keys are dark for 1.5 s, or 1.7 s if only reports show it, plus at most 1 s (assumed) for the new map: 1.9 times normal reads. If drills pass 3 s, primaries must cap `not_found`.

**A copy goes only when another is full,** unless its machine is removed. Repairs, planned work and replacing a backup late or silent for 1.5 s are moves, so a sick primary costs no healthy copy (NFR2). Primaries are then dealt evenly over the zones, as Dark time assumes.

**Sick machines** renew, but fail others. Libraries report their reads, marked waits aside, and primaries their own unconfirmed changes. Referees put renewals first.

- **A machine** is tested if it is slow (Appendix) to two zones' callers, or a fifth of its changes go unconfirmed for 1.5 s. For 3 s both copies get its reads. It is removed, within 9 s (NFR4), unless another machine is half as bad in the same way, to the same zone's callers: then the keys or the network are to blame.
- **A zone** goes instead, untested, if most of its machines leave a fifth of reads or changes unanswered, for both other zones, for 1.5 s, and no other zone's do. Hashed keys can't cause that, and a test takes too long (NFR2).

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

**Planned work (FR4).** `drain` uses moves. An old primary stops, then hands over its fetch records, within milliseconds. A spare takes a referee's seat first, once majorities of old and new agree.

**Pros:** any loss costs seconds. **Cons:** twice the memory; one dark copy stops changes.

## Alternatives Considered

### Missing and Hot Keys

**Chosen:** One fetch record per key, and hot values held by callers.

- **Copies on more cache machines.** Pro: wins past 40,000 callers. Con: they're made while one card is swamped, and still need leases (NFR3).

### Copies and Failover

**Chosen:** Two copies, and leases any two of three referees renew.

- **Leases between primary and backup, as in PacificA.** Pro: losing all referees silences nobody. Con: a lost zone also silences primaries it backed up, two thirds of keys, and NFR2 then allows 1.5 s.

## Failure Modes and Observability

Two modes matter:

- **A zone is lost.** A third of the keys go dark; two thirds keep one copy until it returns.
- **Two referees are lost.** All fall silent: out of scope.

Metrics that track:

- `not_found` per service, alerting at 1.5 times last week's.
- p99, `unavailable` and backup delay per machine, alerting on any late for a minute.

## Open Questions

1. **What protects origins from an empty cache?** Current design: assumed their own limits. If wrong, primaries cap `not_found`.
2. **Are the guessed loads and limits right?** Current design: assumed. More data adds machines.
3. **Do 99% of cross-zone reads take under 2 ms?** Current design: assumed. If not, backups answer nearby callers.
4. **Will the core be built in Rust?** Current design: assumed yes.
5. **What if only two zones lose each other?** Current design: assumed rare; 4% of calls fail (NFR5), a fifth of reads are slow (NFR1). If wrong, backups relay.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Failover | Leases, map, moves, drills with sick machines and zones (NFR2, NFR3, NFR4, EC3). | none |
| 2 | Store | Entries, drops, fetch records (FR1, FR2, FR3, EC2, EC4, LLD1). | none |
| 3 | Library | Hot copies, reports, tests (NFR4, NFR5, EC1). | Tasks 1, 2 |
| 4 | Planned work | Moves, referee seats (FR4). | Task 1 |
| 5 | Load test | Peak, lost zone (NFR1, NFR2, EC1). | Tasks 3, 4 |

## Appendix

**Age of a store.** Clocks needn't agree. Each reply carries the machine's clock; a store carries the last one seen plus the time since. The unseen trip only makes stores look older, so mistakes refuse.

**Pace of planned work.** 56 GB at 3 Gbit/s is 150 s out and 150 s back. With 60 s to restart, 405 machines take 40 hours.

**Limits.** Keys 250 bytes, values 1 MB, lifetimes 24 hours.

**Slow** is over 1% of reads past 2 ms in each of 3 seconds, or a fifth unanswered for 1.5 s, and twice the median machine's share. A tested machine must fail in each second. Tests are a minute apart; operators hear of each.

**Callers also** put their service's name before each key, and store a short-lived "nothing there" when the origin has nothing. They delete keys that have several writers: overwrites can arrive out of order.

**Hot key,** 500,000 reads a second, 10 Gbit/s cards, renewed after a random 0.3 to 0.5 s:

| Callers (assumed) | Settled after | Load after |
| --- | --- | --- |
| 5,000 | 0.1 s | 1.0 Gbit/s |
| 25,000 | 0.3 s | 4.4 Gbit/s |
| 40,000 | 0.5 s | 6.7 Gbit/s |

**Minor rivals.**

- Leases in etcd, a ready-made coordination store: nothing to build, but only its leader renews, and an election takes about 1 s by default, so leases under 1 s all lapse (NFR4).
- Redis Cluster, the sharded in-memory store: proven, but backups lag, so a crash can undo a confirmed delete (NFR3), and LLD1 forbids it.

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
| 1.9 times normal at 2.7 s, 1.83 at 2.5 s | 1 + 2.7/3 and 1 + 2.5/3. Refills not yet on the backup (10 ms behind, assumed: 1,500) and fetches whose token is refused (9,100 ÷ 3 = 3,000) add 1% once: 1.91 and 1.84 in all | assumed |
| A lost zone's keys are dark for at most 2.5 s, or 2.7 s when the referees still hear it | 1.5 s of silence, counted by each referee for itself, so an election meanwhile costs nothing; then at most 1 s. If only reports show the fault, up to 0.2 s more, the time between reports: 1.5 + 0.2 + 1. In `copy` (next row) 3,035 losses of a primary gave a maximum of 2.52 s; an earlier run reached 2.62 s, 1.87 times normal reads. The inputs: a new leader after 1 s in a third of crashes and zone cuts, the news up to 1 s late in a fifth, and 1 message in 100 up to 0.4 s late on top. They are not measurements; Task 1's drills settle them, a leader in the sick zone included. If they miss, primaries cap `not_found`: at 3.5 s the reads would be 1 + 3.5/3 = 2.17 times normal | assumed |
| A zone that is heard but answers nobody stays under twice normal reads (B6) | `fleet`, B6's sequence. The rules of checkpoint 2, testing first: gone after 5.8 s, a bound of 2.93 times normal. The final rules: gone after 2.6 s, 1.87 times; by the arithmetic above, 2.7 s and 1.9 at worst | observed |
| A primary that can't reach the other copies loses the lead within 10 s, and no confirmed change (B5) | `fleet`, B5's sequence. The rules of checkpoint 2: changes to its keys still fail when the run ends, 50 s on. The final rules: 200 plays, gone after 6.0 s at most, and with it the failing changes; a whole zone in the same state after 2.6 s. In `copy`, 1,282 such machines and 1,202 such zones: the longest change took 5.5 s and 3.2 s from its first try, with no old value read; without the removal, 45 s. Each backup has every confirmed change, or it wouldn't be confirmed | observed |
| Every way a machine or a zone can fail, against the final rules | `fleet`, one machine and then one zone: dead; cut off from everything; cut off from cache machines only; losing one packet in five, to all or to cache machines only, or one in twenty; answering nobody, or no callers; 1.5% or 5% late; late only over its links; stopped 0.3 s in every second; stopped once for 1.4 s. The 1.4 s stop removed nobody. Every other machine went within 7 s and every other zone within 7 s, those that answer nobody or confirm no changes within 2.6 s. No value was lost. Loss and lateness are assumed inputs, and spreading a map is taken as 1 s | observed |
| What the rules leave to the alert | A machine that callers of one zone can't reach, while others do: its hits come from the backup, and its misses and changes, 0.25% ÷ 3 × 9.1% = 0.008% of all calls, fail. Pauses with clean seconds between them. Under a fifth of changes unconfirmed: at most 0.25% × 4.55% × 20% = 0.002% of calls for one machine. No signed row names these; each would need a rule of its own | inferred |
| Why a fifth of changes, and why they go ahead of values | One packet lost in five fails 36% of round trips. One lost backup fails about 1 in 80 of a primary's changes, so a healthy primary stays far below. A full card can't delay changes that go before values, so a heavy value can't make a healthy primary look cut off | inferred |
| No read starting over 1 s after a confirmed change returned an older value; no cut-off machine or caller's copy answered after 1 s; one caller at a time was sent, two after a loss | `copy`, run again with the final rules: 2,000 runs of 100 s, one key, four machines, three referees, clocks up to 1% off, 2% of stores up to 4 s late, half of the machines that lose a copy hearing of it up to 6 s late, callers keeping a map for up to 5 s, a tenth of reads sent straight to the backup: 39.5 million values read, 185,000 changes confirmed, about 1,200 each of crashes, machine cuts, zone cuts, pauses, cut links, slow machines removed, machines losing packets, machines and zones cut off from cache machines only, machines and zones that answer nobody, and newcomers that die while filled; 7,252 planned moves; no violation. It took one loss at a time. It took the moment a sick machine is judged as given (`fleet` tests the judging). It did not run Raft (an atomic log on two of three stood in), referee seat changes, dealing primaries out again as such (it moves primaries the same way), values running out or being dropped, or real networks | observed |
| A returning machine must also forget the requests it had pending | An earlier run of `copy` broke NFR3 once in 2,000: a slow machine, removed and given the partition back within 60 ms, confirmed a delete from before its removal. "Join as new" covers it, and the run above drops such requests | observed |
| A copy the map takes away from a live machine answers for at most 0.8 s | The exact sequence of D1's B1, 500 plays with random timing: the link between the copies breaks, both still reach the referees, news of the new map never arrives, and a caller with the old map keeps asking. Under the final rules the backup is replaced once another copy is full, the delete is confirmed after that, and the last read of the old value started 0.79 s after it, while the lease for the machine's other partitions went on. With the first draft's rule, a yes for the whole machine, the old value came back for 8 s, until the play ended | observed |
| A new backup must get changes before the map names it | 500 plays of one failure, run again: the map names the new backup, the primary hears of it late, confirms a delete and dies with its unsent messages. Without the rule the deleted value came back in 222 plays, with it in none. The random runs alone don't show it: 300 without the rule stayed clean. A primary that has asked for the new map must wait for the outcome before it gives up on the newcomer | observed |
| A new copy must start empty (N12) | Machines still holding the partition's old copy were filled again 505 times in the 2,000 runs. When the fill says nothing of deleted keys and the old copy is kept, 300 runs returned 10,569 old values from machines and more from callers' copies | observed |
| Each of these rules is needed: the backup confirms first; the lease is under 1 s; a backup refuses a replaced primary; a returning machine empties itself; tokens are checked; stores over 100 ms old are refused; an old copy stops before it hands over | the same random runs, final rules, with one rule removed, 300 runs each: each of the first six brought old values back, and the last sent a second caller 3 times | observed |
| A copy that a committed map takes away can't renew | Two referees hold that map, and any two yeses include one of them. A yes that covers the copy was therefore given before the commit, for a request sent earlier still, so it ends within 0.8 s of the commit; the primary confirms alone only after the commit. The machine's own map number is what lets a referee see a copy taken away and given back in between | inferred |
| Changes and marked waits can't count as slowness | Changes are 4.5% of calls; two thirds come from another zone and all cross to the backup, so 3% of every machine's answers take two round trips. With both counted (D1's B2), `slow`, a model of reports, finds every machine slow within 3 s, and 50,000 waiting answers a second condemn one machine. `fleet` (below) therefore judges slowness on reads alone, without marked waits, and counts only changes that go unconfirmed, not their time | observed |
| A sick primary can't cost a healthy copy, and goes (B3) | `fleet`: 402 machines, 32,768 partitions with two copies, load and lateness that follow partitions as they move, filling at 3 Gbit/s. One machine loses one packet in five, so 36% of its round trips fail. In checkpoint 1's rules it still held copies after 10 s in all 300 plays, and the only copy of 31 partitions on average. In the final rules: 200 plays, gone after 6.0 s at most, no other machine removed, and no value lost. The loss rate and resend times are the persona's assumptions | observed |
| Nor can a zone that stalls (B3) | `fleet`: a zone's links stall for 1.4 s. No copy is dropped and no move starts, since both wait for 1.5 s, so if the zone dies later every value has its other copy. Checkpoint 1's rules dropped two thirds of all healthy backups and lost 33.3% of all values | observed |
| Lateness that comes from the keys doesn't empty machines (B4) | `fleet`, 10 minutes each, 10 Gbit/s cards that send values in turn, so a 1 MB value (0.8 ms) also delays the reads behind it. Final rules, against checkpoint 1's. One 1 MB value read 250 times a second: none removed, against 160. At 1,400 a second, over the card, so that reads go unanswered: none, against 162. In bursts of 5 s every 30 s: none, against 34. Twenty such values on twenty machines: none, against 282. **The limit:** ten values on one machine, each too light to slow another alone, get one healthy machine removed; the load is then spread and no other goes (against 270). None of its values are lost. Processors were not modelled | observed |
| What the test must compare | Tried in `fleet` and dropped. Against the average of the other copies, a full card cost 139 machines, since the reads delayed behind the heavy value are quick elsewhere. Without lateness in each second, bursts that end during the test cost 3 machines. Requiring the other machine to be half as late in each second, and letting any one zone's callers condemn, removed healthy machines again, 2 for one heavy value and 20 for bursts: such a value is quick to callers in the zone it is served from. So any one zone's callers can clear a machine. Reads and changes are compared apart: judged on reads after failing on changes, two whole zones went when only the path between them was cut | observed |
| Shared slowness and a cut path remove nobody (D1's B2, rerun) | `fleet`, late shares of 0.3% within a zone and 0.5% across as assumed inputs. Removed nobody: 30 ordinary minutes; 30 minutes at 0.95% everywhere; 5% late everywhere; two zones 5% late; the path between two zones slow, losing one packet in five, or cut; all three paths between cache machines cut. The median test keeps shared slowness from doubling every read | observed |
| A zone with bad links is slow, not cleared by its own callers (N18) | `fleet`: everything that crosses one zone's border is 36% late. Checkpoint 2's test with all callers' counts pooled cleared all 134 machines, and the zone stayed. With each zone's callers apart, all 134 went after 6.4 s, no other. One such machine alone went after 6.4 s | observed |
| A sick machine can be excused for a minute (N19) | If a machine answering the same reads pauses during the test, or carries a heavy value for good, one less than twice as late passes. `fleet`, 5% late and another stopped for 0.2 s: cleared by the first test, removed by the second, 70 s after it began. At least 95% of its reads are on time, and the metric alerts, so no rule was added | observed |
| A test loads other machines for 3 s | A machine's 22,600 reads a second go to the machines with its other copies as well. A whole zone tested is a lost zone's load, 1.5 times normal. Backups answer only if they have the value, so a test sends nobody to the origin | inferred |
| A slow machine is gone within 9 s | Decided at most 4.2 s after it began (`slow`, 1.2% late in all), 0.2 s to tell the libraries, 3 s of testing, at most 1 s to spread the map: 8.4 s. `fleet`, 200 plays each: at most 7.0 s with 1.5% more late than usual, 6.6 s with 5%, 6.0 s when it answers nobody. Its reads are quick from the start of the test, when the other copy answers too. At 1.1% late the decision alone took up to 10.1 s: next to the threshold no test is sure, and the metric per machine alerts. NFR4 allows 10 s. A machine whose changes fail: 1.5 + 0.2 + 0.2 + 3 + 0.2 + 1 = 6.1 s | assumed |
| Reports are cheap | Each 0.2 s a caller sends counts for up to 402 machines, about 2.4 KB at 6 bytes each: 5,000 callers ÷ 3 × 5 × 2.4 KB = 20 MB/s for a referee | assumed |
| Fetch records nobody reads can go after a minute | If every one of 455,000 misses a second left one, a minute's worth is 27M records over 402 machines, 68,000 each, 7 MB at 100 bytes. A store after that is refused (EC4), and the next reader fetches | assumed |
| A cut between only two zones fails 4% of calls | With callers spread evenly (assumed), 2 in 9 calls cross it. The backup, in a zone the caller reaches, still answers hits, 86.45% of calls, 20 ms late: 2/9 of reads that hit, 21% of all reads. The rest fail: 2/9 × 13.55% = 3.0%. Changes also fail for the third of partitions with a copy on each side, from the callers who do reach the primary: 4.5% × 1/3 × 2/3 = 1.0%. NFR5's month, 259 s of failure, lasts about 108 minutes. No backup is dropped, since a move fills a copy in the same unreachable zone and never ends, so every partition keeps two copies and a slow machine can still go (N14). Removing one zone would still leave its callers cut off from the primaries in the other | assumed |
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
| Repair takes seconds, and so does replacing a backup | 163 copies of 0.34 GB over 134 machines at 3 Gbit/s is about 1.1 s of transfer each; far inside the 10 minutes out of scope. For one backup late or silent: 1.5 s to notice, 0.9 s to fill, at most 1 s for the map, about 3.4 s in which its partition's changes may fail (N13). A whole zone takes 150 s once it is back | assumed |
| 2.25 times normal reads if a zone leads half the keys | 1 + 2.5/2. After a lost zone returns, its copies are all backups and the other two lead half each (N11). Every partition has copies in two zones, a third in each pair, so passing half of the returned zone's backups the lead makes it a third each. The pass is `drain`'s: stop, hand over, change the map | inferred |
| 40 hours for all machines | 56 GB × 8 ÷ 3 = 149 s; (2 × 149 + 60) × 405 = 40.4 hours, under the 48 in `scoping.md` | assumed |
| 99% of cross-zone reads take under 2 ms | none yet; no provider page read gives a round trip between zones. Task 5 measures it | assumed |
| An origin with 99% hits doubles its reads by losing 1% of them | `scoping.md`, Evidence: 1.01% | inferred |

## Revision log

- R0: first draft.
- C1: revised to checkpoint 1. B1: a referee's yes now covers copies, not machines, and leaves out any copy a later map takes away, so a dropped backup is silent within 0.8 s even if it never hears of the map (Copies and Failover: `renew`, `drop`, No old value returns; Missing and Hot Keys: a hot value lasts as long as the lease of the copy that answered). B2: slow means late for callers in two zones and against the median machine, without changes or marked waits (Copies and Failover: Slow machines; Missing and Hot Keys: the wait is marked; Appendix; Metrics). Notes taken: N1 and N9, the fetch record restarts its second and ends after a minute unread. N2 and N3, `change` and `repair`. N4, the two agreements beside the tokens, and the hot key advice replaced in the Appendix. N5, a backup without the value doesn't answer, so the wait goes on; a "waiting" message would have added a step to a confirmed flow. N6, "never two zones" gives way to never removing an only copy, which ends with the repair. N8, Dark time points to Open Question 1. N10, Failure Modes. N7 taken as Open Question 5, not as a lost zone: removing a zone leaves its callers cut off from the other one's primaries. To make room: Problem Statement, Estimates, Overview, Referees and Planned work trimmed, "Two huge machines" moved to the Appendix, "Three copies" cut. Work Breakdown: slow machines in Task 1. No requirement conflicts. The API, the data model and both request flows are unchanged.
- C2: revised to checkpoint 2. One rule now covers repair, planned work, a silent backup and slow machines: a copy goes only when another is full, unless the referees stop hearing its machine (Copies and Failover: `move` replaces `drop` and `repair`). It removes the exception that kept a machine with an only copy. B3: a primary's word can only start a move, so a sick machine or zone costs no healthy copy, and removing it loses no values. B4: a slow machine is tested first, its reads going to both copies for 3 s; if a second machine slows under the same reads, the keys are to blame and nothing moves (Copies and Failover: Slow machines; Appendix: Slow). One limit remains, in Evidence: several heavy values that only together slow one machine get that machine removed once, with no second removal and no value lost. Notes, all taken: N11, primaries are dealt evenly over the zones after moves. N12, a new copy starts empty. N13, a backup that confirms late is moved like a silent one. N14 no longer arises, since nothing is dropped in a cut between two zones; Open Question 5 is now 4% of calls, not 12%, and says that a fifth of reads are slow. N15, the metric alerts on any one machine. N16, renewals go before reports. Also edited: Background, Estimates, Overview, Callers hold hot values, No old value returns, Dark time, Planned work, Pros and cons, the PacificA alternative, Failure Modes, Work Breakdown and the Appendix, to make room; "Old values for waiting readers" cut. Evidence: B1, B2, B3 and B4 rerun against the final rules. No requirement conflicts. The API, the data model and both sequence diagrams are unchanged; one step is new on the read path: during a test, a read goes to both copies.
- C3: revised to checkpoint 3. B5: a machine is now also tested when a fifth of its changes go unconfirmed for 1.5 s, so a primary that can't reach the other copies is removed and its backups, which have every confirmed change, take over within 6.1 s. A primary's report can only cost itself (Copies and Failover: `remove`, Sick machines). B6: a zone whose machines leave both other zones unanswered is removed at once, untested, and its keys are dark for at most 2.7 s, 1.9 times normal reads; hashed keys can't make one zone fail alone. Dark time now asks for the cap if the drills pass 3 s. N17, taken: the map gives each partition a backup in another zone (Overview, `move`). N18, taken: the test compares machines as one zone's callers see them, and the case was run: pooled counts kept the sick zone, separate ones remove it. N19, left: the case was run, the machine goes after the next test, and at least 95% of its reads are on time. N20, settled another way: silence must last 1.5 s before a move starts, as before a removal, so a shorter stall starts none. P10, taken: Task 1's drills cover sick machines and zones. One number, 1.5 s, now stands for every kind of silence. Changes go ahead of values, so a heavy value can't make a healthy primary look cut off. A machine cut off only from one zone's callers is left to the alert (Evidence). To make room: "An origin is slow", "Two huge machines" and "Callers hashing keys" cut; Estimates, two sentences of the API, Callers hold hot values (its renewal times moved to the Appendix table), Planned work with the referees' seats, Pros and cons, Work Breakdown and Slow trimmed. Evidence: B1 to B6 run against the final rules. No requirement conflicts. The API, the data model and both sequence diagrams are unchanged; the test's step on the read path is as confirmed, with one more reason to start it.

## Objection responses
