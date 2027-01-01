# RFC: Distributed Cache

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Services read data far more often than it changes, and read it straight from its databases, the origins.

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
| NFR4 | **Recovery.** Losing one of three zones or any machine, dead or failing (EC5), leaves calls on its keys slow or "unavailable" for at most 10 seconds, as an exception to NFR1, and one machine's loss makes at most 2% of calls in any second "unavailable" (assumed). |
| NFR5 | **Availability.** In any month, 99.99% of calls get something other than "unavailable", not counting FR3's waiting readers, and every call, theirs included, ends within 100 ms (assumed). |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | One 10 KB value jumps without warning to 500,000 of NFR1's reads a second: it and keys beside it may be slow or "unavailable" for at most 10 seconds, as an exception to NFR1, and later losing a machine serving it stays within NFR4 (assumed). |
| EC2 | Memory is full: no store fails for that reason, and fewer than 1 in 1,000 values dropped for room had been stored or read in the last minute (assumed). |
| EC3 | A machine or zone is cut off from the rest: within 1 second it answers only "unavailable", as an exception to NFR1, NFR4 and NFR5 for callers who reach nothing else, and once back it never returns a value changed or deleted meanwhile. |
| EC4 | A caller stores what it fetched, but the key was deleted, overwritten or refilled since it got "not found": the cache refuses the store. |
| EC5 | One machine or zone answers badly: if a fifth of both other zones' reads or changes fail for 1.5 s, it is failing (NFR4); otherwise 99% of its keys' values arrive within 25 ms, as an exception to NFR1, until an operator acts (assumed). |

### Out of Scope

- A second loss within 10 minutes or during a zone's; an empty cache.
- Data the origins don't have; several regions; several values per key.
- Reading origins for callers; quotas; sign-in and encryption: callers are trusted.

## Estimates

All assumed:

- **Machines.** 10 TB × 2 copies × 1.12 overhead = 22.4 TB: 402 machines at 56 GB, plus a spare per zone.
- **Calls.** 10 million ÷ 402 = 24,900 a second each. The busiest gets 0.5% of all (NFR4), or 71,000 with a zone lost, under an assumed 100,000: primaries can answer all reads.
- **Dark time.** A third of keys dark for T seconds brings up to 1 + T/3 times normal reads: NFR2 needs T under 3 s.

## Proposed Solution

### Overview

This RFC defines a cache of 405 machines in three zones that keeps each value on two, except while repairing a loss. Keys hash into 32,768 partitions. Three referees, one per zone, agree on a numbered map that gives each partition a primary and, in another zone, a backup. A library in each caller calls the primary.

Partition 7 is an example:

```mermaid
flowchart TB
  origins[("Origins")]:::external
  callers("Callers, each with<br/>our library inside")

  subgraph cache [Cache]
    refs("Referees ×3<br/>one in each zone"):::referee
    subgraph za [Zone A]
      ma[("134 machines + spare<br/>partition 7's primary")]:::leader
    end
    subgraph zb [Zone B]
      mb[("134 machines + spare<br/>partition 7's backup")]:::store
    end
    subgraph zc [Zone C]
      mc[("134 machines + spare<br/>other partitions")]:::store
    end
  end

  callers -->|"reads what<br/>is missing"| origins
  callers <-.->|"reports,<br/>map"| refs
  callers ==>|"get, store,<br/>delete"| ma
  callers -->|"get, after<br/>20 ms"| mb
  refs <-.->|"renewals,<br/>reports, map"| zc
  refs <-.->|"renewals,<br/>reports, map"| za
  refs <-.->|"renewals,<br/>reports, map"| zb
  ma ==>|"changes,<br/>refills"| mb

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef referee fill:#ede9fe,stroke:#7c3aed,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style cache fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style za fill:#f8fafc,stroke:#94a3b8,color:#475569
  style zb fill:#f8fafc,stroke:#94a3b8,color:#475569
  style zc fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- **Thick arrows:** normal calls, copying; **thin:** misses or silence; **dashed:** control.

The two deep dives are Missing and Hot Keys, which can sink a machine, and Copies and Failover, where losses threaten freshness.

### API

```text
get(key)                            value | not_found(token) | unavailable
store(key, value, lifetime, token)  stored | refused | unavailable   (refill)
store(key, value, lifetime)         stored | unavailable          (overwrite)
delete(key)                         deleted | unavailable
```

- Oversized keys, values and lifetimes are `invalid` (FR2).
- After `unavailable`, a change may have happened: repeat it as a delete.
- Stores over 100 ms old are refused: they could undo a later delete (NFR3).
- Operators get `add`, `drain`, `remove` (EC5) and `status`, which says when the next step is safe.

### Data model and storage

Access is by exact key, so machines keep hash tables in memory (LLD1). One thread owns each partition. An entry:

```text
key         value, or "gone" if deleted, dropped or expired
            (on a backup, until older refills arrive)
number      orders changes and refills
ends        checked by every read (FR2)
last used
```

Values sit in small chunks, so freed room fits any store. The primary drops the least recently used of five random values: all five are under a minute old 8 times in 10 million (EC2).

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

**Callers hold hot values (EC1).** Once a key takes a tenth of a primary's load, replies say `hot` and the copy's remaining lease. The library reuses the value for that long, within its lifetime.

After 20 ms of silence the library asks the backup, which answers only with a value.

**Pros:** deletes needn't reach callers (NFR3). **Cons:** load grows with callers.

### Copies and Failover

Every value is copied: at 99% hits, losing 1% doubles an origin's reads (NFR2). A copy answers only under a lease:

```text
renew:  every 0.2 s, tell all referees your map's number. A yes covers your
        copies, except any a later map in its log takes away, and names
        the three referees. Two yeses naming the same three let a copy
        answer for 0.8 s from asking.
change: sent ahead of refills, confirmed once the map's backup has it.
        A backup ignores a change or refill older than its entry.
remove: after 1.5 s of silence at two referees, of failing, or on an
        operator's word, commit a map without the machine. Its backups
        become primaries and refuse it.
move:   for repairs, planned work (FR4) and backups silent for 1.5 s. The
        primary fills an empty copy in the old one's zone, and changes wait
        for it too. Once full, it replaces the old one.
return: machines join as new and empty; failing ones wait for an operator.
```

**No old value returns (NFR3, EC3).** A map commits once two of three referees log it (Raft). A copy the map takes away then can't get two yeses, even if its machine isn't told: the copy, and callers' values from it, end within 0.8 s.

**A lost referee is replaced (NFR4, FR4).** When one falls silent to both others, leaves or restarts, a map gives its seat to another machine in its zone, once two of the old three and two of the new log it. The old referee stops on logging it, handing any leadership and its silence and failure counts to its successor, which starts once the map commits. So any two yeses that count include a referee with the newest map.

**Dark time.** A lost zone's keys are dark for 1.5 s (1.8 s if failing), plus at most 1 s (assumed) for the map: just under twice normal reads.

**Failing counts as dead, late doesn't (EC5).** Libraries report reads, other than marked waits, that a primary leaves unanswered for 100 ms, even if the backup answers. Primaries report unconfirmed changes. A machine or zone is failing if a fifth of its reads or changes with each of the two other zones fail for 1.5 s, whichever end is broken. Any other bad one stays, and backups serve its values in about 22 ms. If two zones fail at once, nothing is removed. After any removal for failing, no single machine is removed for 10 minutes.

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

**Pros:** any loss costs seconds. **Cons:** twice the memory; while one copy is dark, its keys can't change.

## Alternatives Considered

### Missing and Hot Keys

**Chosen:** One fetch record per key, and hot values held by callers.

- **Copies on more cache machines.** Pro: wins past 30,000 callers. Con: they're made while one card is swamped, and still need leases (NFR3).

### Copies and Failover

**Chosen:** Two copies, and leases any two of three referees renew.

- **Leases between primary and backup, as in PacificA.** Pro: losing all referees silences no copy. Con: a lost zone also silences primaries it backed up, two thirds of keys, so NFR2 allows 1.5 s.
- **Removing late machines.** Pro: no operator is woken. Con: large values make healthy machines late; emptying those can flood an origin (NFR2).

## Failure Modes and Observability

Four modes matter:

- **A zone is lost.** Two thirds of values keep one copy until it returns and refills, in 150 s.
- **A machine or zone is late.** An alerted operator removes it.
- **A key turns hot.** Its machine is slow until callers hold it, within 1 s.
- **A referee is lost.** Another takes over. An exception to FR4 and NFR4's 2%: losing a machine or zone in a planned seat move's milliseconds can silence every copy for up to 0.6 s; NFR2 and NFR3 hold.

Metrics that track:

- `not_found` per service, alerting at 1.5 times last week's.
- p99, `unavailable` and backup delay per machine, partitions with one copy, and referee yeses each machine gets, alerting within a minute.

## Open Questions

1. **What protects origins from an empty cache, or over 3 s of dark time?** Current design: assumed their own limits. If wrong, primaries cap `not_found`.
2. **Are the loads and limits right?** Current design: assumed; more data adds machines.
3. **Do 99% of cross-zone reads take under 2 ms?** Current design: assumed. If not, each zone's callers read a copy there: 600 machines.
4. **Will the core be Rust?** Current design: assumed yes.
5. **What if only two zones lose each other?** Current design: assumed rare; 4% of calls fail (NFR5). If wrong, backups relay.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Failover | Leases, map, referee seats, moves, loss drills (NFR2, NFR3, NFR4, EC3, EC5). | none |
| 2 | Store | Entries, drops, fetch records (FR1, FR2, FR3, EC2, EC4, LLD1). | none |
| 3 | Library | Hot copies, reports (NFR4, NFR5, EC1, EC5). | Tasks 1, 2 |
| 4 | Planned work | `add`, `drain`, `status` (FR4). | Task 1 |
| 5 | Load test | Peak, lost zone (NFR1, NFR2, EC1). | Tasks 3, 4 |

## Appendix

**Age of a store.** Each reply carries the machine's clock; a store carries the last one seen plus the time since, so clocks needn't agree. The unseen trip only makes stores look older.

**Moves.** An old primary stops, then hands over its fetch records. A silent newcomer is given up. Then primaries are dealt evenly over the zones.

**Backups** copy the primary's drops and use times, and end lifetimes early, on their own clocks (FR2).

**Pace.** 56 GB at 3 Gbit/s takes 150 s each way. With 60 s to restart, 405 machines take 40 hours.

**Limits.** Keys 250 bytes, values 1 MB, lifetimes 24 hours.

**Reports** go every 0.2 s, behind renewals, to any referee that answers.

**Callers also** put their service's name before each key, send one read per key at a time, pass its `not_found` to one reader, retry with growing pauses, and store a short-lived "nothing there" when the origin has nothing. They delete keys that have several writers: overwrites can arrive out of order.

**Hot key,** 500,000 reads a second, renewed early, after a random 0.3 to 0.5 s. Its primary has room for 75,000, and drops calls it can't answer in time:

| Callers (assumed) | Settled after | Calls a second after |
| --- | --- | --- |
| 5,000 | 0.1 s | 12,000 |
| 25,000 | 0.7 s | 56,000 |
| 30,000 | 0.8 s | 65,000 |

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
| 9.1 million reads, 455,000 refills and 455,000 changes a second; 95% hits; 10 billion values of 1 KB | NFR1, NFR2 and `design_docs/distributed-cache/scoping-record.md`, Evidence | assumed |
| 402 machines, 56 GB each, 405 with spares | NFR1: 10 TB × 2 × 1.12 = 22.4 TB; ÷ 402 = 55.7 GB. The 12% for headers and half-empty chunks is assumed; Task 2 measures it. 64 GB machines exist, with cards of up to 15 Gbit/s: [EC2 R7g](https://aws.amazon.com/ec2/instance-types/r7g/) | assumed |
| 24,900 calls a second a machine; 37,300 on average with a zone lost | NFR1: 10M ÷ 402; ÷ 268 | assumed |
| The busiest machine gets 48,600 calls a second, 71,300 with a zone lost | `load.py`: reads by Zipf's law, exponent 1.0, over 10 billion keys, the top 2 million placed one by one, each key held to 12,500 a second by callers' copies, partitions dealt evenly. Without that limit the busiest gets 404,000. It places loads only; it doesn't run a server or measure latency | assumed |
| One machine can answer 100,000 calls a second | below the 500,000 of the memcached server in [Scaling Memcache at Facebook](https://pdos.csail.mit.edu/6.824/papers/memcache-fb.pdf), page 389, as read in `scoping-record.md`; not measured for this store. Task 5 settles it | assumed |
| 40 Gbit/s for the hot key | EC1: 500,000 × 10,000 × 8. The 10 Gbit/s card is assumed | inferred |
| A zone dark for T seconds gives at most 1 + T/3 times normal reads in the first second back, for every origin | The lost third refills nothing while dark, so at most T seconds of its misses are still owed, and FR3 sends one caller per key: 2/3 + (1 + T)/3. `refill.py` checks four mixes of keys and stays at or under it: at 2.5 s, 1.11 for skewed keys at 95% hits and 1.82 for very hot keys at 99.8%, against 1.83; at 3.5 s, 2.14 for the hot ones. It assumes keys leave the cache at a steady rate and every origin's keys are spread evenly | inferred |
| 1.9 times normal at 2.8 s, 1.83 at 2.5 s | 1 + 2.8/3 = 1.93 and 1 + 2.5/3. Refills not yet on the backup (10 ms behind, assumed: 1,500) and fetches whose token is refused (9,100 ÷ 3 = 3,000) add 1% once: 1.94 and 1.84 in all | assumed |
| A lost zone's keys are dark for at most 2.5 s, or 2.8 s when the referees still hear it | 1.5 s of silence, counted by each referee for itself, so an election meanwhile costs nothing; a referee that takes over a seat in planned work goes on from the old one's counts (next row); then at most 1 s. If only reports show the fault, 0.1 s more, since a read counts as unanswered after 100 ms (N25), and up to 0.2 s, the time between reports: 1.5 + 0.1 + 0.2 + 1. In `copy` (below) 2,496 losses of a primary gave a maximum of 2.55 s; an earlier run reached 2.62 s, 1.87 times normal reads. The inputs: a new leader after 1 s in a third of crashes and zone cuts, the news up to 1 s late in a fifth, and 1 message in 100 up to 0.4 s late on top. They are not measurements; Task 1's drills settle them, a leader in the failing zone included. If they miss, primaries cap `not_found`: at 3.5 s the reads would be 1 + 3.5/3 = 2.17 times normal | assumed |
| The same limit holds when planned work moves a referee's seat around the loss (A3.1-1) | The objection is right: a new referee that starts its own count leaves the zone dark for 1 (election) + 1.5 + 1 (map) = 3.5 s, and 1 + 3.5/3 = 2.17 times normal reads. It is also wider than the amendment's milliseconds: a zone lost up to 1.5 s before the seat moves waits for 1.5 + 1.5 + 1 = 4 s, 2.33 times. So the old referee hands over how long ago it last heard each machine, and its failure counts. It can, since in planned work its machine still runs; after a referee's death the next loss is a second one, out of scope. Then both referees reach 1.5 s together, and the election, over within 1 s of the loss, costs nothing: 1.5 + 1 = 2.5 s, 1.83 times; if failing, 1.8 + 1 = 2.8 s, 1.93 times. Two more gaps of the same kind close with it. If the old referee led, its going would cost an election of its own, up to 1 s, which can begin just before the count ends: 1.5 + 1 + 1 = 3.5 s; so it hands the lead over, in about a round trip (Raft has such a transfer; cited from memory). It changes nothing about who may answer: `seat` already allows a new leader at any moment. And reports still sent to the old referee would be lost until the callers hear of the new map, so they go to any referee that answers. `dark.py`, a timing model written for this pass: the zone lost at random moments from 1.5 s before the move to 1.2 s after it, any referee leading, elections and maps of up to 1 s, 0.5 to 5 ms one way, 400,000 plays a case. The longest dark times, silent and failing: 2.52 s and 2.81 s with the whole rule (1.84 and 1.94 times); 4.01 and 5.31 s without the counts; 3.51 and 3.51 s without handing over the lead; 3.71 s, failing, when late reports are lost. The handovers add up to about 20 ms. The model takes the 1 s for an election and the 1 s for the map as given and loses no message; Task 1's drills measure them. An inherited count can't remove a healthy zone alone: a second referee must find it silent too, and machines hear of the new referee within 1 s (assumed) and renew within 0.2 s, before 1.5 s is up | assumed |
| Every way tried in which a machine or a zone fails: it goes (B3, B5, B6, the one-way fault) | `fleet`, a model of 402 machines, 32,768 partitions and the reports, one machine and then one zone: dead; heard by the referees but answering nobody; answering cache machines but no callers; cut off from the other zones' cache machines; taking no calls from them while its own go through; the reverse; losing one packet in five (36% of round trips), to all or to cache machines only; 25% of calls failing. 200 plays of each of the 18: gone after 2.8 s at most, no healthy machine removed, no value lost, and changes accepted again by then. The model counts reports whole, takes 1.6 s to notice, and leaves out the 100 ms before a read counts as unanswered: with them 2.9 s at most, 1 + 2.9/3 = 1.97 times normal reads. By the arithmetic above it is 2.8 s, 1.93 times. Loss rates are assumed inputs, and spreading a map is taken as 1 s. It did not model processors, referee elections or a fault that grows slowly | observed |
| Every way tried in which it is only late, or fails less: it stays, and its values arrive in time (EC5) | `fleet`, a machine and then a zone: 1.5%, 5% and all answers late; links 36% late; 10% and 15% of calls failing. Nobody was removed. At most 0.43% of the values on its keys missed both copies' quick answers; the rest arrive within 20 ms + a round trip of about 2 ms = 22 ms, under 25. A machine or a zone that stops for 1 s, runs for 0.3 s and stops again, the second amendment's example, stays too: its reads fail for at most 1.2 s on end, since those sent in a pause's last 100 ms are still answered. The 0.3 to 0.5% of answers that are late on a healthy machine is an assumed input | observed |
| An answer within 100 ms counts, even after the backup's (N25) | `fleet` always counted it so. With late answers counted as none, a machine or a zone whose every answer is late, or 36% of those over its links, was removed after 2.6 s, against EC5. A silent backup isn't reported: it says nothing when it doesn't have the value | observed |
| The one-way fault is why a change counts against both ends | The same run, with a primary's unconfirmed changes counted against the primary alone, as checkpoint 3's rules reported them: the zone stayed, and changes to a third of the partitions failed until the run ended. Counted against both ends, the zone went after 2.6 s | observed |
| One failing machine or zone can't make a healthy one fail with both other zones | Only calls between zones count, and whatever is broken lies in one zone, so a healthy machine sees it from one zone at most. Two zones cut from each other each fail with one zone only | inferred |
| Shared causes remove nobody; keys that fill a card remove one machine every 10 minutes (D1's B2, B4) | `fleet`. Nobody went in: 30 ordinary minutes; 5% late everywhere; two zones 5% late; the path between two zones slow, losing one packet in five, or cut; all paths between cache machines cut; a quarter of all callers' reads failing everywhere. 10 Gbit/s cards that send values in turn, 30 minutes each, now with the reads that the library sends the backup after 20 ms, which earlier runs left out (N30): a 1 MB value read 250 times a second, bursts at 400, and twenty such values on twenty machines removed nobody. At 1,300 to 4,000 a second, over the card, both copies' cards fill, and one machine went every 10 minutes, three in all; so did twenty such values at once. Eleven values that fill one card cost one machine. No value was lost. Checkpoint 1's rules emptied 162 machines in 10 minutes. It assumes that no read on a full card is answered in time, and leaves out callers' copies | observed |
| Only two failing zones stop a removal, not two failing machines (N27) | `fleet`, with the backup's reads. While a 1 MB value fills cards, both of its machines, in two zones, fail for as long as it is popular. When failing machines in two zones stopped every removal, as at checkpoint 4, a zone that began to answer nobody 700 s later stayed until the run ended, against NFR2. Now it went after 2.6 s, and after 2.8 s at most in 200 plays with random moments. The price: the full card costs a machine every 10 minutes, where the old rule stopped at none or one. A cause shared by all zones still removes nobody (the row above) | observed |
| No value is lost when one 1 MB value fills cards, even with slow filling (N32) | The earlier runs of `fleet` filled new copies at full speed through a full card. Slowed to 25 or 9 Mbit/s a copy while either card is full, 16 plays of 31 minutes at 1,400 and at 4,000 reads a second each lost none, with the same one machine every 10 minutes. At 4.5 Mbit/s and below, a copy of 0.34 GB takes over 10 minutes, the next removal comes first, and 29 of 32,768 partitions were lost over 16 plays. One flow among the 400 reads that wait on such a card (4,000 × 0.1 s) gets about 10 Gbit/s ÷ 400 = 25 Mbit/s. That share is assumed; Task 1's drills measure it | observed |
| A zone's share is taken over all its calls, not over its machines | EC5 says a fifth of the zone's reads or changes. `fleet`, part of a zone answering nobody: with 27 of 134 machines, a fifth, the zone goes after 2.6 s; with 26, one machine goes and the others wait | observed |
| What the rule leaves to the operator; no signed row names these | Seen in `fleet`: a machine or zone that fails with one other zone only; pauses under 1.5 s with clean moments between them; several machines that fail together, short of a fifth of a zone, since only one goes every 10 minutes; two failing zones. All of them alert within a minute. A zone and a machine that go within seconds of each other lose the values they shared, up to 93 of the 32,768 partitions in the 200 plays: a second loss, out of scope. While n such machines answer nobody, their missing keys stay dark, and after T seconds their return can bring up to 1 + nT/402 times normal reads: after 15 s for 26, over twice. It can't pass those keys' own reads, 20 × n/402 of normal at 95% hits, so one machine adds 5% there, and passes twice only for an origin above 99.75% hits, after 402 s. NFR2 speaks of losing one machine or one zone | observed |
| A zone just short of failing fits NFR5's month if an operator acts within hours | A zone is an end of 2/3 of all changes and leads 1/3 of all misses, 4.55% of calls each: at 19% failing, 4.55% × (2/3 + 1/3) × 19% = 0.86% of calls. The month allows 259 s of full failure: 259 ÷ 0.0086 = 30,000 s, 8.3 hours. It assumes a failed read of a value is answered by the other copy | assumed |
| `remove` takes a late machine or zone out in about 1 s and loses no value (N22) | One map, at most 1 s (assumed); every backup has every confirmed change. `fleet`: 1.0 s for a machine and for a zone, no value lost. For one machine, 0.25% of calls × 1 s ÷ 60 s = 0.4 in 10,000 in that minute, 0.8 for the busiest (0.5%), within FR4; for a zone, at most 1 + 1/3 = 1.33 times normal reads. In `copy`, 1,080 such removals: no change waited over 0.3 s and no old value returned. `drain` would take 135 × 6 min = 13.5 hours for a zone, over the bad links | assumed |
| Judging lateness was tried at checkpoints 1 to 3 and dropped (D4) | Those rules compared each machine with the median and tested it for 3 s against its other copies. Each version broke on a new sequence: healthy backups dropped, 160 machines emptied for one 1 MB value, a sick zone cleared by its own callers, the one-way fault. EC5 now leaves lateness to an operator | observed |
| The library waits 20 ms, not 5, before it asks the backup (N23) | 5 ms would make a late machine's values arrive in about 7 ms, not 22. But a wait must not be passed by ordinary queueing: with a zone lost the busiest machine gets 71,300 calls a second, and if every read went to both copies, twice that, over the assumed 100,000. At 100,000 a second, 5 ms is a queue of 500 calls and 20 ms one of 2,000. Readers waiting on a fetch, about 20 ms (assumed), would also ask the backup for nothing. 20 ms meets EC5 | assumed |
| Changes that go ahead of refills can overtake one, so a backup compares numbers (N21) | `copy`, now with changes sent ahead and refills up to 0.46 s behind: 13,173 changes overtook a refill in 2,000 runs, and no old value returned. Without the comparison, 300 runs returned 73 old values from machines and 245 from callers' copies. The next row covers values that are dropped or run out | observed |
| A backup keeps the number of a dropped or expired value too, not only of a deleted one (R2-3, N33) | `copy`, extended: half of the overwrites live under 0.2 s and half are dropped within 60 ms, far more often than in use, and a fetch record no longer tells the backup that a value is gone, which had hidden the fault. 2,000 runs, 38.0 million values read, 194,600 changes confirmed: no violation, and 409 older refills refused only because of such a mark. When the backup forgets the number of a dropped value, 2,000 runs return 52 old values from machines and 155 from callers' copies; of an expired one, 20 and 59. The numbers are kept until the refills sent before them have arrived. Deletes, drops and expiries together are at most the 455,000 refills and 455,000 changes: 910,000 ÷ 402 = 2,260 a second a machine, so about 2,260 numbers for a queue of 1 s | observed |
| Why a fifth, and why changes go ahead of refills | One packet lost in five fails 36% of round trips. One lost backup fails about 1 in 80 of a primary's changes, so a healthy primary stays far below. A full card can't delay changes that go before refills, so a heavy value can't stop them | inferred |
| No read starting over 1 s after a confirmed change returned an older value; no cut-off machine or caller's copy answered after 1 s; one caller at a time was sent, two after a loss | `copy`, run again with the final rules: 2,000 runs of 100 s, one key, four machines, three referees, clocks up to 1% off, 2% of stores up to 4 s late, half of the machines that lose a copy hearing of it up to 6 s late, callers keeping a map for up to 5 s, a tenth of reads sent straight to the backup: 40.3 million values read, 194,000 changes confirmed, about 1,000 to 1,150 each of crashes, machine cuts, zone cuts, pauses, cut links, removals by an operator, machines losing packets, machines and zones cut off from cache machines, machines and zones that take no connections from them, machines and zones that answer nobody, and newcomers that die while filled; 7,355 planned moves; no violation. For the machines and zones that fail, the longest change took 3.2 s from its first try; without their removal, 22 s. It took one loss at a time. It took the moment a failing machine is judged as given (`fleet` tests the judging). It did not run Raft (an atomic log on two of three stood in), referee seat changes (`seat` tests their order), dealing primaries out again as such (it moves primaries the same way), values running out or being dropped (a later run does, in the row on dropped and expired values), or real networks | observed |
| A returning machine must also forget the requests it had pending | An earlier run of `copy` broke NFR3 once in 2,000: a machine, removed while it still ran and given the partition back within 60 ms, confirmed a delete from before its removal. "Join as new" covers it, and the run above drops such requests | observed |
| A copy the map takes away from a live machine answers for at most 0.8 s | The exact sequence of D1's B1, 500 plays with random timing: the link between the copies breaks, both still reach the referees, news of the new map never arrives, and a caller with the old map keeps asking. Under the final rules the backup is replaced once another copy is full, the delete is confirmed after that, and the last read of the old value started 0.80 s after it, while the lease for the machine's other partitions went on. With the first draft's rule, a yes for the whole machine, the old value came back for 8 s, until the play ended | observed |
| A new backup must get changes before the map names it | 500 plays of one failure, run again: the map names the new backup, the primary hears of it late, confirms a delete and dies with its unsent messages. Without the rule the deleted value came back in 249 plays, with it in none. The random runs alone don't show it: 300 without the rule stayed clean. A primary that has asked for the new map must wait for the outcome before it gives up on the newcomer | observed |
| A new copy must start empty (N12) | Machines still holding the partition's old copy were filled again 514 times in the 2,000 runs. When the fill says nothing of deleted keys and the old copy is kept, 300 runs returned 18 old values from machines and 40 from callers' copies | observed |
| Each of these rules is needed: the backup confirms first; the lease is under 1 s; a backup refuses a replaced primary; a returning machine empties itself; tokens are checked; stores over 100 ms old are refused; an old copy stops before it hands over | the same random runs, final rules, with one rule removed, 300 runs each: each of the first six brought old values back, and the last sent a second caller 7 times | observed |
| A copy that a committed map takes away can't renew | Two of the three referees hold that map, and any two yeses that name the same three include one of them; the next row covers a change of referees. A yes that covers the copy was therefore given before the commit, for a request sent earlier still, so it ends within 0.8 s of the commit; the primary confirms alone only after the commit. The machine's own map number is what lets a referee see a copy taken away and given back in between | inferred |
| This holds while a referee's seat moves, and each part of the rule is needed (R1-1) | `seat`, a search through every order of events for one seat move in zone A and one map that takes a copy away: elections, log copies and commits, each at any moment or never, up to three terms, 2.3 million states. With "same three", the old referee stopping when it logs the map, and the new one waiting for the commit: never two yeses that count after the commit. With any two yeses, the search finds R1-1's sequence. Counting one yes a zone isn't enough, nor is "same three" when the new referee starts before the commit: both fail when a leader that never logged the move commits the other map. It tests order, not time, and one move; a log copy arrives at once or not at all, never out of date. Several moves in a row follow by argument (N34), not from this run: each commits only once two of the current three have logged it, and those two no longer name that three, so at most one yes for it can remain. The random search in `design_docs/distributed-cache/review-ledger.md`, Round 2, went through up to three moves and found no case either | observed |
| A dead referee is replaced within seconds, so losses more than 10 minutes apart never add up (R1-2) | Both others must hear nothing from it for 1.5 s; they are two of the old three and two of the new, so they can commit the map alone; at most 1 s more (assumed). One of them alone must not judge (R2-1): in a cut between zones A and B, B hears nothing from A's referee, but C does. A map that moved the seat would reach C and not A, so A and C would name different threes, and zone A's copies would fall silent. With both needed, the seat stays, A and C still name the same three, and the cut costs what Open Question 5 says. The dead one needs no agreement: if it is only cut off and still answers, its yes names the old three, and both of the others have logged the new, since the commit needed them. While a whole zone is out its seat stays empty; a second loss then is out of scope. Replacing a referee was not run in `copy` or timed; Task 1's drills cover it | inferred |
| Marked waits can't count as unanswered | A popular missing key with a slow origin gives 5,000 callers × 10 = 50,000 waiting answers a second, against the 24,900 calls a machine normally gets: they would condemn a healthy machine (D1's B2) | inferred |
| Reports are cheap | Each 0.2 s a caller sends counts for up to 402 machines, about 2.4 KB at 6 bytes each: 5,000 callers ÷ 3 × 5 × 2.4 KB = 20 MB/s for a referee | assumed |
| A zone that stalls for under 1.5 s costs no copy (B3) | Neither a removal nor a move starts before 1.5 s. `fleet`, a zone and a machine silent for 1.4 s: nobody went, and no value was lost. Checkpoint 1's rules dropped two thirds of all healthy backups in such a stall | observed |
| Fetch records nobody reads can go after a minute | If every one of 455,000 misses a second left one, a minute's worth is 27M records over 402 machines, 68,000 each, 7 MB at 100 bytes. A store after that is refused (EC4), and the next reader fetches | assumed |
| A cut between only two zones fails 4% of calls | With callers spread evenly (assumed), 2 in 9 calls cross it. The backup, in a zone the caller reaches, still answers hits, 86.45% of calls, 20 ms late: 2/9 of reads that hit, 21% of all reads. The rest fail: 2/9 × 13.55% = 3.0%. Changes also fail for the third of partitions with a copy on each side, from the callers who do reach the primary: 4.5% × 1/3 × 2/3 = 1.0%. NFR5's month, 259 s of failure, lasts about 108 minutes. No backup is dropped, since a move fills a copy in the same unreachable zone and never ends, so every partition keeps two copies, and a machine that fails with both other zones can still go (N14). Removing one zone would still leave its callers cut off from the primaries in the other | assumed |
| Raft needs a majority to commit, and changes its members through a step that needs majorities of both sets | [In Search of an Understandable Consensus Algorithm](https://www.cs.princeton.edu/courses/archive/spring22/cos418/papers/raft.pdf), section 6: "Agreement (for elections and entry commitment) requires separate majorities from both the old and new configurations" | observed |
| Losing a zone while a seat moves leaves a majority | Each zone holds one of the old three and one of the new, so the other two zones hold two of both. Between the old referee's stop and the commit, about one round trip, only two referees' yeses count, or none if just one of them has logged the map. If a loss falls in those milliseconds and takes one of them or the leader, the healthy copies wait for an election: at most 1 s (assumed) + 0.2 s to the next renewal, less the 0.6 s left on their leases, so silent for up to 0.6 s. For a zone, that gives 2/3 × 1.6 = 1.07 times normal reads while the lost third is still dark, under NFR2. The silence is over 1.2 s after the loss, and the lost third comes back within 2.5 s, as in the row on seat moves around a loss; no single second then gets more than 1.84 times normal reads (`dark.py`). For a machine, nearly every key is silent for those 0.6 s, so by the dark time bound the first second back brings at most 1 + 0.6 = 1.6 times normal reads, under NFR2 too. No old value returns; but for that 0.6 s more calls are "unavailable" than NFR4's 2% for one machine. The brief's third amendment allows exactly this, as an exception to FR4 and to NFR4's 2% (accepted first at checkpoint 7), and the RFC states it under "A referee is lost" (R2-2). At any other moment of planned work three referees answer and name the same three, so one loss leaves two yeses that count, and no exception is needed. The window is rare: a seat moves only when a referee's machine restarts, leaves or dies, and after a death the next loss is a second one, out of scope. If the two referees that stay logged the move before the one that leaves, two yeses would count at nearly every moment (N35), but losing the leader would still do harm, so the exception would remain; left out as one more rule for a window of milliseconds. Five referees with one restarting and a zone of two lost would leave 2 of 5 | assumed |
| Confirming an update only when every copy has it, a versioned map changed by a manager, and refusing an older version are a published design | [PacificA](https://www.microsoft.com/en-us/research/wp-content/uploads/2008/02/tr-2008-25.pdf), sections 2.1 to 2.3 | observed |
| PacificA's primary takes its lease from its secondaries, to avoid one entity whose loss makes "all primaries" resign | the same paper, section 2.3. This design answers that with renewals from any two of three referees, which need no leader | observed |
| Partner leases darken two thirds of the keys when a zone is lost, and leave 1.5 s | A third had their primary there and a third their backup; 1 + 2T/3 < 2 gives T < 1.5 s | inferred |
| etcd renews leases only through its leader, and an election takes about 1 s | [`LeaseRenew`](https://github.com/etcd-io/etcd/blob/507c0de87bd5034e3de4ab76ebf96b54dae0cd52/server/etcdserver/v3_server.go#L298-L343) forwards renewals to the leader; [Failure modes](https://etcd.io/docs/v3.5/op-guide/failures/): "about an election timeout"; [Tuning](https://etcd.io/docs/v3.5/tuning/): 1,000 ms by default. A shorter timeout narrows the gap; it doesn't remove it | observed |
| Redis Cluster can lose confirmed writes | [Redis cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/): "There is always a window of time when it is possible to lose writes during partitions" | observed |
| All five sampled values are recent 8 times in 10 million | At most 546M reads + 27M refills + 27M overwrites a minute touch 600M of 10 billion values, 6%; 0.06^5 = 7.8 × 10^-7. It holds under EC2's 1 in 1,000 until a quarter of a machine's values are used in a minute. The sampling is Redis's: [Key eviction](https://redis.io/docs/latest/develop/reference/eviction/) | inferred |
| Callers' copies end within 0.8 s and need no delete | A copy lasts the lease left when the machine answered, counted by the caller from when it asked | inferred |
| 12,500 reads a second for one hot key | 5,000 callers ÷ 0.4 s on average. The 5,000 is a guess in `scoping-record.md` | assumed |
| The hot key settles in 0.1 s with 5,000 processes, 0.7 s with 25,000 and 0.8 s with 30,000 (R1-6) | `hot`, a queueing model of two machines and a 1 ms round trip, run again with calls counted, not only bandwidth: the primary answers 100,000 a second (assumed), 24,900 of them for other keys. The reads left are callers ÷ (0.4 s + callers ÷ 500,000): 12,200, 55,600 and 65,200, or 5.2 Gbit/s at most, under the assumed 10 Gbit/s card. A key counts as hot at a tenth of the machine's calls or bandwidth over 0.1 s. Calls that would wait past 90 ms are dropped: with a queue of the full 100 ms, every answer came just too late, and 25,000 processes never settled. Renewing at a fixed 0.4 s made callers renew together, hence the random time. When the primary dies, for the 1.6 s until promotion up to 2.6% of the key's reads are late, 11% with 25,000 processes, none refused; that part was run without the limit on calls | assumed |
| Copies on more machines win past about 30,000 callers (R1-6) | Room is 100,000 less the machine's other calls. 24,900 on average leaves 75,100, reached at 35,000 callers; 37,300 with a zone lost leaves 62,700, reached at 28,700. `hot` settles at 30,000 and not at 35,000 in the first case, at 25,000 and not at 30,000 in the second. The first draft's 40,000 counted only bandwidth | assumed |
| One machine is at most 0.5% of calls | 48,600 ÷ 10 million; the average is 0.25% | assumed |
| Repair takes seconds, and so does replacing a backup | 163 copies of 0.34 GB over 134 machines at 3 Gbit/s is about 1.1 s of transfer each; far inside the 10 minutes out of scope. For one silent backup: 1.5 s to notice, 0.9 s to fill, at most 1 s for the map, about 3.4 s in which its partition's changes may fail (N13). A whole zone takes 150 s once it is back | assumed |
| 2.25 times normal reads if a zone leads half the keys | 1 + 2.5/2. After a lost zone returns, its copies are all backups and the other two lead half each (N11). Every partition has copies in two zones, a third in each pair, so passing half of the returned zone's backups the lead makes it a third each. The pass is `drain`'s: stop, hand over, change the map | inferred |
| 40 hours for all machines | 56 GB × 8 ÷ 3 = 149 s; (2 × 149 + 60) × 405 = 40.4 hours, under the 48 in `scoping-record.md` | assumed |
| 99% of cross-zone reads take under 2 ms | none yet; no provider page read gives a round trip between zones. Task 5 measures it. With two copies a third of callers have none in their zone, so backups answering would not be enough (R1-3) | assumed |
| One copy in every zone meets NFR1 instead, on 600 machines (R1-3) | 10 TB × 3 × 1.12 = 33.6 TB; ÷ 56 GB = 600, half as much memory again. Every value is then read inside the caller's zone; the copies hold the same leases, and a change is confirmed once all have it, so NFR3 stands. Only misses still go to the primary: 5% × 2/3 = 3.3% of reads cross zones, so NFR1's 1% holds while under 30% of those take over 2 ms | assumed |
| An origin with 99% hits doubles its reads by losing 1% of them | `scoping-record.md`, Evidence: 1.01% | inferred |

## Revision log

- R0: first draft.
- C1: revised to checkpoint 1. B1: a referee's yes now covers copies, not machines, and leaves out any copy a later map takes away, so a dropped backup is silent within 0.8 s even if it never hears of the map (Copies and Failover: `renew`, `drop`, No old value returns; Missing and Hot Keys: a hot value lasts as long as the lease of the copy that answered). B2: slow means late for callers in two zones and against the median machine, without changes or marked waits (Copies and Failover: Slow machines; Missing and Hot Keys: the wait is marked; Appendix; Metrics). Notes taken: N1 and N9, the fetch record restarts its second and ends after a minute unread. N2 and N3, `change` and `repair`. N4, the two agreements beside the tokens, and the hot key advice replaced in the Appendix. N5, a backup without the value doesn't answer, so the wait goes on; a "waiting" message would have added a step to a confirmed flow. N6, "never two zones" gives way to never removing an only copy, which ends with the repair. N8, Dark time points to Open Question 1. N10, Failure Modes. N7 taken as Open Question 5, not as a lost zone: removing a zone leaves its callers cut off from the other one's primaries. To make room: Problem Statement, Estimates, Overview, Referees and Planned work trimmed, "Two huge machines" moved to the Appendix, "Three copies" cut. Work Breakdown: slow machines in Task 1. No requirement conflicts. The API, the data model and both request flows are unchanged.
- C2: revised to checkpoint 2. One rule now covers repair, planned work, a silent backup and slow machines: a copy goes only when another is full, unless the referees stop hearing its machine (Copies and Failover: `move` replaces `drop` and `repair`). It removes the exception that kept a machine with an only copy. B3: a primary's word can only start a move, so a sick machine or zone costs no healthy copy, and removing it loses no values. B4: a slow machine is tested first, its reads going to both copies for 3 s; if a second machine slows under the same reads, the keys are to blame and nothing moves (Copies and Failover: Slow machines; Appendix: Slow). One limit remains, in Evidence: several heavy values that only together slow one machine get that machine removed once, with no second removal and no value lost. Notes, all taken: N11, primaries are dealt evenly over the zones after moves. N12, a new copy starts empty. N13, a backup that confirms late is moved like a silent one. N14 no longer arises, since nothing is dropped in a cut between two zones; Open Question 5 is now 4% of calls, not 12%, and says that a fifth of reads are slow. N15, the metric alerts on any one machine. N16, renewals go before reports. Also edited: Background, Estimates, Overview, Callers hold hot values, No old value returns, Dark time, Planned work, Pros and cons, the PacificA alternative, Failure Modes, Work Breakdown and the Appendix, to make room; "Old values for waiting readers" cut. Evidence: B1, B2, B3 and B4 rerun against the final rules. No requirement conflicts. The API, the data model and both sequence diagrams are unchanged; one step is new on the read path: during a test, a read goes to both copies.
- C3: revised to checkpoint 3. B5: a machine is now also tested when a fifth of its changes go unconfirmed for 1.5 s, so a primary that can't reach the other copies is removed and its backups, which have every confirmed change, take over within 6.1 s. A primary's report can only cost itself (Copies and Failover: `remove`, Sick machines). B6: a zone whose machines leave both other zones unanswered is removed at once, untested, and its keys are dark for at most 2.7 s, 1.9 times normal reads; hashed keys can't make one zone fail alone. Dark time now asks for the cap if the drills pass 3 s. N17, taken: the map gives each partition a backup in another zone (Overview, `move`). N18, taken: the test compares machines as one zone's callers see them, and the case was run: pooled counts kept the sick zone, separate ones remove it. N19, left: the case was run, the machine goes after the next test, and at least 95% of its reads are on time. N20, settled another way: silence must last 1.5 s before a move starts, as before a removal, so a shorter stall starts none. P10, taken: Task 1's drills cover sick machines and zones. One number, 1.5 s, now stands for every kind of silence. Changes go ahead of values, so a heavy value can't make a healthy primary look cut off. A machine cut off only from one zone's callers is left to the alert (Evidence). To make room: "An origin is slow", "Two huge machines" and "Callers hashing keys" cut; Estimates, two sentences of the API, Callers hold hot values (its renewal times moved to the Appendix table), Planned work with the referees' seats, Pros and cons, Work Breakdown and Slow trimmed. Evidence: B1 to B6 run against the final rules. No requirement conflicts. The API, the data model and both sequence diagrams are unchanged; the test's step on the read path is as confirmed, with one more reason to start it.
- C4: revised to checkpoint 4 and Amendment 12/31/26. The brief: NFR4 and EC5 carried word for word. One rule now covers a machine or zone that isn't silent: what fails a fifth of its reads or changes with each of the two other zones for 1.5 s is removed like a silent one, and what is only late stays until an operator acts (Copies and Failover: Failing counts as dead, A wrong removal stays small, `remove`, `return`, Dark time). A change counts against both of its ends, which settles D4's one-way fault. Gone: the median, the 3 s test, the comparison with other machines, the 1% threshold, the Appendix's "Slow", and nine Evidence rows; removing late machines is now an alternative, with its pro and con. N21, settled: refills and changes are numbered, and a backup ignores any older than the last it applied to that key (`change`); the older model couldn't show the fault, the extended one does. N22, taken: `remove` (API). N23, answered, left at 20 ms: Evidence. N24, done: `fleet` rewritten for this rule and run on D4's sequences, and Evidence lists what it tried. Also edited: Overview; Data model; Callers hold hot values; A copy goes only when another is full, where "late" is dropped since a late backup now fails its changes; Planned work; Cons; the PacificA alternative's wording; the alert's minute; Open Question 5; Work Breakdown, task 1; Out of Scope; the Appendix (Backups, A referee's seat and Reports, moved there; Callers also; Hot key). Limits no signed row names are one Evidence row. No requirement conflicts. The API gains the operators' `remove`, as D4 confirmed; the data model and both sequence diagrams are unchanged; the read path loses the step that sent a tested machine's reads to both copies.
- C5: revised to checkpoint 5 and the second Amendment 12/31/26. EC5 carried word for word; Copies and Failover now says that any other bad machine or zone stays, not only a late one, and the Overview says "late or flaky". N25, done (Failing counts as dead): a read counts as unanswered when its primary is silent for 100 ms, even if the backup answered. Counting it takes that 100 ms, so a failing zone is noticed after 1.8 s, not 1.7 s, and its keys are dark for at most 2.8 s, 1.93 times normal reads (Dark time). N26, done (Appendix, Callers also): one reader gets the `not_found`. N27, taken, because the rule gets shorter and it closes NFR2 for a zone lost while a popular value fills two cards, which can last for hours (A wrong removal stays small): only two failing zones stop a removal, no longer two failing machines, and the 10 minutes follow any removal for failing. It replaces the third point of D4 with the wording D5 offers. N28, left: a single loss is dark for under 3 s, so no signed row needs the cap; a longer dark time takes a second loss, and the cap would be a new mechanism that has to know each origin's normal reads. N29, taken: `remove` (API) points at EC5, which covers late and failing machines alike, and "tests" is gone from Work Breakdown, task 3, which now cites EC5. N30, checked: `fleet` had not sent the second reads. With them both cards fill, and under checkpoint 4's rule none or one machine went, not one every 10 minutes; under N27's rule it is one every 10 minutes again, and now the runs show it. Evidence: the rows on dark time, on what goes, on what stays, on shared causes and on what is left to the operator corrected, among them a figure of 1.87 times that counted from the first report, not from the fault, and one of over twice normal reads for a single machine, which holds only for origins above 99.75% hits; two rows added, for N25 and N27. No requirement conflicts. The API's calls, the data model, both request flows and both sequence diagrams are unchanged.
- R1: responded to round 1, all six objections accepted. R1-1 and R1-2 share one rule (Copies and Failover: `renew`, A lost referee is replaced): two yeses count only if they name the same three referees, and a map gives a silent, leaving or restarting referee's seat to another machine in its zone. It replaces the referee sentence under Planned work and "A referee's seat" in the Appendix. R1-3: Open Question 3. R1-4: an entry sketch (Data model and storage); `change` now compares with the entry. R1-5: Failure Modes and Observability. R1-6: the alternative's crossover and the Appendix's hot key table. Notes from checkpoint 6: N31, taken: Dark time says "just under twice"; reports every 0.1 s stay a way out for the drills. N32, taken as a check: the runs had not slowed the filling, and now do; no value is lost unless a copy gets under about 5 Mbit/s, which is in Evidence. To make room, without changing a rule: "A copy goes only when another is full" and Planned work are now in `move`, with the old primary's handover, the silent newcomer and the even deal in the Appendix's Moves; the pause between retries is in Callers also; the cap on `not_found` past 3 s is only in Open Question 1; two API sentences that repeated FR1 and NFR5, the Overview's sentence on late machines and 0.1 s as the hot key's window are cut. Also edited: Estimates (wording), Missing and Hot Keys (wording), Removing late machines too (wording), Work Breakdown (referee seats in Task 1). Evidence: rows on seats, a dead referee, N32, the crossover and the third copy added; four corrected. No requirement conflicts. The API's calls, both request flows and both sequence diagrams are unchanged; the entry was never shown before, so: changes confirmed: R1-4
- R2: responded to round 2, all three objections accepted. R2-1: a referee's seat moves for silence only when both others find it silent (Copies and Failover: A lost referee is replaced). R2-2: the exception to FR4 and NFR4's 2% is stated (Failure Modes: A referee is lost). R2-3, with N33: the entry's mark also covers values that were dropped or ran out (Data model and storage). N34, taken: one sentence in the Evidence row on seat moves. N35, left: it narrows the window but doesn't close it, so R2-2's exception would stay and the design would gain a rule. To make room, with no rule changed: words trimmed in Background, Estimates, Data model, Callers hold hot values, `move`, the lease's lead-in, Removing late machines, Open Questions 2 and 3, and Failure Modes, where "Losing two silences every copy" is cut, since a second loss is under Out of Scope. Evidence: a row on dropped and expired values from a new run of `copy`; the rows on overtaking changes, seat moves, a dead referee, a loss during a seat move, and `copy`'s limits edited. No requirement conflicts. The API, both request flows and both sequence diagrams are unchanged. The entry keeps its fields, but a backup now also keeps a mark for a dropped or expired value: changes confirmed: R2-3
- editorial: adopted with corrections: R3-1, "live referees" becomes "referee yeses each machine gets" (Failure Modes and Observability, metrics). Nothing else differs from the audited text, whose meaning held. 1,494 words of 1,500; the Appendix 299 of 300
- diagram: embedded (Mermaid, from diagrams/architecture.md). 1,498 words of 1,500
- A3.1: the third amendment, which changes no row's words. Failure Modes and Observability, "A referee is lost": the exception now covers the loss of a zone as well as of a machine, and says that NFR2 and NFR3 hold; two phrases shortened to make room. Evidence, the row on losing a zone while a seat moves: the exception is the amendment's, no other moment of planned work needs one, and the figure for a lost machine is added, at most 1.6 times normal reads; 1.07 is the figure for a lost zone. No rule, Open Question or confirmed choice changed. 1,500 words of 1,500
- A3.2: responded to amendment A3 check 1, A3.1-1 accepted. Copies and Failover, A lost referee is replaced: the old referee hands its successor any leadership and its silence and failure counts, so a zone lost around a planned seat move is dark for at most 2.5 s, or 2.8 s if failing, as at any other time. Appendix, Reports: they go to any referee that answers. To make room, wording only: No old value returns, Failing counts as dead (backups serve the values), and the Appendix's Pace. Evidence: a row added on a loss around a seat move, with its arithmetic and a timing model; the rows on a lost zone's dark time and on losing a zone while a seat moves edited. No requirement row, Open Question, API, data model or request flow changed. 1,499 words of 1,500; the Appendix 300 of 300

## Objection responses

Round 1:

- **R1-1: accepted.** The sequence is real: a search through every order of events in a seat move finds it. A yes now names the three referees, and two yeses count only if they name the same three. The old referee stops when it logs the map that replaces it, and the new one starts once that map commits (Copies and Failover: `renew`, A lost referee is replaced). The search then finds no case of two yeses that count after a map has committed, and it shows that counting one yes a zone would not have been enough.
- **R1-2: accepted.** The map that moves a seat for a restart now also does it for a referee that is silent for 1.5 s or whose machine is removed. The other two can commit it alone, so the seat is filled within seconds, without an operator (A lost referee is replaced).
- **R1-3: accepted.** The fallback is now a copy in every zone, read by that zone's callers: 600 machines, not 402 (Open Question 3). Evidence shows why it meets NFR1 with misses still crossing zones.
- **R1-4: accepted.** The entry is sketched with its number, its end, which every read checks, and "deleted", which a backup keeps until older refills have arrived (Data model and storage).
- **R1-5: accepted.** Failure Modes now covers a zone with its recovery, a late machine or zone, a hot key and one lost referee, and the metrics include partitions with one copy and live referees.
- **R1-6: accepted.** Counting the machine's other calls, the crossover is 35,000 callers on an average machine and 28,700 with a zone lost; the RFC says 30,000. The Appendix's table now gives calls a second, and its 40,000 row is gone. The new run also showed that a machine must drop calls it can't answer in time, or 25,000 callers never settle; the Appendix says so.

Round 2:

- **R2-1: accepted.** The sentence now reads "When one falls silent to both others". In a cut between zones A and B, C still hears A's referee, so no seat moves, and zone A's copies keep the yeses of A and C (A lost referee is replaced).
- **R2-2: accepted.** "A referee is lost" now states the exception: losing a machine in the milliseconds of a planned seat move can silence every copy for up to 0.6 s.
- **R2-3: accepted.** The fault is real: with drops and short lifetimes added, the simulation returned old values when a backup forgot those numbers, and none in 2,000 runs when it kept them. The entry now reads "gone" if deleted, dropped or expired, and a backup keeps that until older refills have arrived (Data model and storage).

Round 3:

- **R3-1: accepted.** The metric counted the wrong thing: a referee that both others still hear, but that no longer answers cache machines, looks live and keeps its seat. It now counts the yeses each machine gets from referees, so a missing third yes alerts within a minute. An operator can then `drain` that referee's machine, which moves the seat, before a zone loss leaves copies with one yes (Failure Modes and Observability, metrics). The rule for moving a seat is unchanged.

Amendment A3 check 1:

- **A3.1-1: accepted.** The sequence is real, and wider than the amendment's milliseconds: a zone lost up to 1.5 s before a planned seat move could be dark for 4 s, since the new referee began its count again. The old referee now hands its successor its silence and failure counts, and the lead if it holds it (Copies and Failover: A lost referee is replaced). Both referees then reach 1.5 s together, and an election after the loss ends before that: 1.5 + 1 = 2.5 s dark, 1.83 times normal reads, or 2.8 s and 1.93 times if the zone is failing. Evidence has the arithmetic and the run of the timing model, with and without each part of the rule.
