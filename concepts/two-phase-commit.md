# Two-phase commit

## What it is
Two-phase commit (2PC) makes a transaction whose writes sit on several participants commit on all of them or on none. A coordinator first asks each participant to prepare: make its part durable and promise to commit if told to. Only when every participant votes yes does the coordinator log the commit and tell them. It isn't [two-phase locking](two-phase-locking.md), which isolates concurrent transactions. Spanner and CockroachDB run both.

## Why it matters
An order takes stock on shard North and inserts its row on shard South. Committed one shard at a time, a crash between the two commits leaves the stock gone and no order. 2PC closes that gap and opens another: a participant that has voted yes can't decide alone, so if the coordinator dies it holds its locks until the coordinator returns. In PostgreSQL a prepared transaction left open also stalls `VACUUM` and, in the extreme, forces a shutdown to avoid transaction ID wraparound [1].

Used in: [delivery-service](../design_docs/delivery-service/), [url-shortener v2](https://github.com/LambdaNotFound/system-design/blob/11c71137501525d8cb257c0ed65781e211e60a16/design-doc/url-shortener/rfc.md) (archived at tag `url-shortener-v2`)

## How it works
In the R* description [5]:

1. **Work.** Each participant runs its share of the statements, taking locks and writing provisionally.
2. **Prepare.** The coordinator sends `PREPARE`. A participant that can commit force-writes a prepare record, with its writes and the names of its locks, then votes yes. Until it votes, a participant may abort on its own, on a timeout for instance. From the vote on it's in doubt: it may neither commit nor abort alone. A participant that votes no aborts at once.
3. **Decide.** With every vote yes, the coordinator force-writes a commit record. That write is the commit point, and the client can be told. A no vote, or a vote that doesn't arrive in time, makes it abort.
4. **Finish.** Each participant force-writes the outcome, acknowledges and releases its locks. After every acknowledgment the coordinator forgets the transaction.

```mermaid
sequenceDiagram
    participant C as Coordinator
    participant A as Participant North
    participant B as Participant South
    Note over C,B: work phase, rows locked and written provisionally
    C->>A: PREPARE
    C->>B: PREPARE
    A->>A: force prepare record
    B->>B: force prepare record
    A-->>C: vote YES
    B-->>C: vote YES
    C->>C: force commit record, the commit point
    Note over A,B: in doubt from the vote<br/>until COMMIT arrives, locks held
    C->>A: COMMIT
    C->>B: COMMIT
    A->>A: force commit record, release locks
    B->>B: force commit record, release locks
    A-->>C: ACK
    B-->>C: ACK
```

**Why the coordinator's failure blocks.** A prepared participant that hears nothing can't tell "the coordinator crashed before deciding" from "it logged commit and the other participant has committed". Aborting could break atomicity in the second case, committing in the first. Asking the other participants helps only if one of them heard the outcome or voted no, so the protocol blocks until the coordinator is repaired [6].

**Worked example** (illustrative values). A one-way message takes 0.5 ms and a forced log write 2 ms. The work phase ends at `t = 0`.

| `t` (ms) | Event |
| --- | --- |
| 0.5 | `PREPARE` reaches North and South |
| 2.5 | both prepare records on disk, votes sent |
| 3.0 | votes reach the coordinator |
| 5.0 | commit record on disk: committed, client answered |
| 7.5 | `COMMIT` arrived, both participants' commit records on disk: locks released |

A single-node commit would hold them 2 ms past the work, not 7.5, so a hot row whose work phase holds it 2.5 ms drops from a ceiling of about 220 commits a second to 100. Now let the coordinator crash at `t = 4` and restart 10 minutes later. North and South sit prepared, holding those rows for 10 minutes. On restart the coordinator finds no commit record, so it aborts, and the participants learn that when they ask. Had the record been on disk, it would resend `COMMIT`.

## Trade-offs and variants
- **The cost.** In Gray and Lamport's count, classic 2PC takes four message delays and `3N - 1` messages for `N` participants, with two or three forced-write delays before the outcome is known [6]. Locks are held across all of it, and the slowest participant sets everyone's hold. With 30 ms round trips, the example's 7.5 ms becomes 51 ms.
- **At ten times the participants,** a transaction more often meets one that's down or slow to vote, which aborts it. Spanner measured mean commit latency of 17.0 ms with one participant, 42.7 ms with 50 and 71.4 ms with 100 [4].
- **Deciding by hand breaks atomicity.** An operator can commit or roll back a blocked participant [1], and a wrong guess half applies the transaction.
- **The client is in doubt too.** A commit whose reply is lost leaves the caller unsure even when the store isn't blocked. The delivery-service order answers `IN_DOUBT` and relies on its idempotency key [11].

| Variant | What it changes | Blocks if the coordinator dies | Pick it when |
| --- | --- | --- | --- |
| Presumed abort | No record means abort, so aborts aren't forced or acknowledged, and a read-only participant votes `READ`, releases its locks and skips phase two [5] | yes | aborts or read-only participants are common |
| Presumed commit | No record means commit, so participants don't force or acknowledge commits, but the coordinator first forces a record naming every participant [5] | yes | most transactions update and commit |
| One phase | A single participant is told to prepare and commit at once [3] | no coordinator to lose | the transaction touched one resource |
| Commit over consensus groups | The coordinator's decision and each participant's prepared state are replicated, so a new leader takes over [4][6] | only during a leader failover | the store already replicates with Paxos or Raft |
| Saga | Each step commits locally, and a failed saga runs compensating transactions in reverse [7] | nothing is held between steps | steps are long, cross organizations, or a participant can't prepare |

Paxos Commit runs consensus on each participant's vote, with 2PC's forced-write delay, and reduces to 2PC at zero tolerated faults. Tolerating one costs messages: 17 against 12 for 5 participants, with the coordinator and acceptors on participants' nodes, where 2PC needs `3N - 3` [6].

A saga gives up isolation too. Other transactions see the steps that committed before a compensation runs, and a compensation undoes meaning, not bytes: cancelling a seat subtracts one booking, because other bookings may have changed the count since [7]. The saga runs every step, or some first `j` steps and then their compensations in reverse, so each compensation must be retried until it succeeds.

## In real systems
- **PostgreSQL:** `PREPARE TRANSACTION` detaches the transaction from its session, stores it on disk and keeps its locks. `max_prepared_transactions` defaults to 0, which the docs advise keeping without an external transaction manager [1][2].
- **MySQL XA:** the client is the transaction manager and the server a resource manager [3]. A prepared XA transaction persists until an explicit `XA COMMIT` or `XA ROLLBACK` [8].
- **Spanner:** every participant is a Paxos group. Each participant leader other than the coordinator takes write locks and logs a prepare record through Paxos. The coordinator leader skips prepare, logs the commit through Paxos and waits out commit wait. In the basic design one prepared transaction stops reads at later timestamps on its group, even reads that don't conflict [4].
- **CockroachDB:** the coordinator's state is a transaction record, replicated in the range of the transaction's first key. Every write intent points to it, and a record whose heartbeats stop becomes `ABORTED`. Parallel commits write the record as `STAGING`, listing the in-flight writes, alongside them, so a commit takes one consensus round instead of two. After a coordinator crash, a conflicting transaction checks those writes: it commits the transaction if all succeeded, and otherwise blocks the missing one for good and aborts [9][10]. Both designs here commit across ranges this way [11][12].

## Check your understanding
1. In the worked example the coordinator crashes just before sending `PREPARE`, and restarts 10 minutes later. What does each participant do, and how long are North's locks held? Answer again for a crash just after the commit record reaches disk, before `COMMIT` is sent.
2. Move the example's two shards to regions 30 ms apart and cut the forced write to 0.5 ms. Recompute the time from the end of the work phase to lock release, and the hot row's ceiling. Then say which raises the ceiling more, faster disks or keeping an order's rows on one shard, and why.
3. Checkout reserves stock in the company's database and charges a card through a payment provider's API. Choose between XA two-phase commit and a saga. Say what a customer could observe under the saga that 2PC would hide, and what the compensation for the charge has to tolerate.

## My notes
<!-- yours -->

## Sources
1. [PREPARE TRANSACTION](https://www.postgresql.org/docs/17/sql-prepare-transaction.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
2. [19.4. Resource Consumption](https://www.postgresql.org/docs/17/runtime-config-resource.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
3. [15.3.8 XA Transactions](https://dev.mysql.com/doc/refman/8.4/en/xa.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
4. [Spanner: Google's Globally-Distributed Database](https://static.googleusercontent.com/media/research.google.com/en//archive/spanner-osdi2012.pdf), James C. Corbett et al., OSDI, 2012. Read 12/16/26.
5. [Transaction Management in the R* Distributed Database Management System](https://courses.cs.washington.edu/courses/cse444/21wi/papers/mohan86.pdf), C. Mohan, B. Lindsay and R. Obermarck, *ACM Transactions on Database Systems*, 1986. Read 12/16/26.
6. [Consensus on Transaction Commit](https://arxiv.org/abs/cs/0408036), Jim Gray and Leslie Lamport, Microsoft Research MSR-TR-2003-96, 2004, published in *ACM Transactions on Database Systems*, 2006. Read 12/16/26.
7. [Sagas](https://www.cs.princeton.edu/research/techreps/598), Hector Garcia-Molina and Kenneth Salem, Princeton University TR-070-87, 1987. Read 12/16/26.
8. [15.3.8.3 Restrictions on XA Transactions](https://dev.mysql.com/doc/refman/8.4/en/xa-restrictions.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
9. [Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), Cockroach Labs, v26.4, 2026. Read 12/16/26.
10. [Parallel Commits: An atomic commit protocol for globally distributed transactions](https://www.cockroachlabs.com/blog/parallel-commits/), Nathan VanBenschoten, Cockroach Labs, 2019. Read 12/16/26.
11. [design_docs/delivery-service/rfc.md](../design_docs/delivery-service/rfc.md), this repository, 2026. Read 12/16/26.
12. [design-doc/url-shortener/rfc.md at tag `url-shortener-v2`](https://github.com/LambdaNotFound/system-design/blob/11c71137501525d8cb257c0ed65781e211e60a16/design-doc/url-shortener/rfc.md), this repository, 2026. Read 12/16/26.
13. *Designing Data-Intensive Applications*, ch. 9, "Consistency and Consensus". From memory.
14. *System Design Interview*, vol. 2, ch. 12, "Digital Wallet". From memory.
