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

