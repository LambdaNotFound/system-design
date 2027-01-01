# Phantom reads

## What it is
A phantom is a row that enters or leaves the result of a predicate read, such as `WHERE room = 7 AND slot = '10:00'`, because another transaction inserted, deleted or updated a row across the predicate's boundary. Row locks can't stop it: they attach to rows that exist, and the phantom didn't when the read ran. A predicate lock covers the condition itself, rows not yet written included [1].

## Why it matters
One booking per room and slot, checked and then inserted:

| Step | T1 (Ann) | T2 (Bob) |
| --- | --- | --- |
| 1 | `SELECT * ... WHERE room = 7 AND slot = '10:00'`: no rows | |
| 2 | | same query: no rows |
| 3 | `INSERT (7, '10:00', 'Ann')` | `INSERT (7, '10:00', 'Bob')` |
| 4 | commit | commit |

Room 7 is double-booked. Adding `FOR UPDATE` to the check changes nothing in PostgreSQL or CockroachDB: it matched no row, so it locked none [8].

Used in: [url-shortener v2](https://github.com/LambdaNotFound/system-design/blob/11c71137501525d8cb257c0ed65781e211e60a16/design-doc/url-shortener/rfc.md) (archived at tag `url-shortener-v2`), [delivery-service](../design_docs/delivery-service/)

## How it works
**What counts.** T1 reads the rows matching a predicate `P`, then T2 writes a row in `P` before T1 ends. The strict definition counts it only if T1 rereads `P` and sees the change; the broad one forbids the write, since T1 may already have acted on its read [2]. Snapshot isolation passes the strict test and fails the broad one: two transactions each sum 7 hours of tasks against an 8-hour cap, each adds an hour, and the day holds 9 [2]. So PostgreSQL's Repeatable Read shows no phantoms [3] yet double-books room 7. The phantom that matters is the one a decision missed.

Five fixes:

1. **Predicate locks.** A transaction locks `P` itself. Two locks conflict when at least one is a write and some tuple, existing or not, satisfies both predicates. For arbitrary predicates that's undecidable, so the paper allows only Boolean combinations of `field op constant`, tested through disjunctive normal form, and compares each request with every predicate lock held on the relation [1]. Lock managers for [two-phase locking](two-phase-locking.md) use index-range locks instead [4].
2. **Index-range locks.** The engine locks the index entries a scan visits and the gaps between them, a gap lock existing only to block inserts [5]. With a non-unique index on `(room, slot)` holding `(7, '09:00')` and `(7, '11:00')`, T1's locking check for `(7, '10:00')` finds nothing and locks the gap between the two entries [7]. Bob's insert waits [6]. So does an unrelated insert of `(7, '10:30')`, which lands in the same gap. Without a usable index, the scan locks every row and blocks every insert into the table [7].
3. **Materialize the conflict.** Create a row that stands for the predicate, such as one `slots` row per room and slot, and make every transaction lock or update it [4][12]. The phantom becomes an ordinary row conflict at any isolation level. A transaction-scoped advisory lock on `hash(7, '10:00')` needs no stored rows, but nothing enforces its use [9].
4. **A constraint.** When the rule is uniqueness, `UNIQUE (room, slot)` lets the index enforce it regardless of isolation [4]. Bob's insert waits on Ann's uncommitted key, then fails with a duplicate-key error [7]. A capacity of 3 fits too: number the seats, with `UNIQUE (event_id, seat_no)` and `CHECK (seat_no BETWEEN 1 AND 3)`, each buyer taking the lowest free number and retrying on a duplicate. url-shortener v2 keeps one code per URL with a unique index on the URL's hash [10], and delivery-service, at Read Committed, applies a retried order once by inserting a key row under a primary key [11].
5. **Serializable snapshot isolation (SSI).** Transactions read snapshots and leave SIREAD locks on the tuples they read and, for index scans, on the index pages covering the gaps [4]. These never block [3]. A write that meets one records a read-write dependency, and when a transaction has one in and one out, one of those involved aborts [4]. Ann's insert lands in Bob's read range and Bob's in Ann's, so one gets `could not serialize access` [3].

## Trade-offs and variants

| Fix | Loser sees | Over-covers | Fails when | Pick it when |
| --- | --- | --- | --- | --- |
| Predicate lock | a wait | nothing | predicates outgrow the decidable class | rarely built [4] |
| Gap and next-key locks | a wait or a deadlock | whole gaps; the table without an index | gap locking is off, as at Read Committed [5] | MySQL, Repeatable Read, locking reads |
| Materialized row | a wait on one row | nothing | one code path skips the row | the predicate maps to finite keys |
| Unique constraint | a duplicate-key error | nothing | the rule can't be put as uniqueness | whenever it fits |
| SSI | a serialization abort | index pages; relations after promotion | retries are unsafe or contention high | many rules, races hard to find |

- **Gap locks deadlock the check-then-insert.** Gap locks never conflict with each other [5], so Ann and Bob both lock the empty gap. Each insert then waits on the other's gap lock [5], a cycle that one rollback breaks ([deadlock handling](deadlock-handling.md)). Correct, but every collision costs a deadlock and a retry.
- **InnoDB's plain `SELECT` locks nothing** at Repeatable Read: it reads a snapshot [7]. Without `FOR SHARE` or `FOR UPDATE`, the race above runs as written.
- **SSI aborts some serializable schedules.** Not every dangerous pair closes a cycle, B-tree locks cover pages, and a sequential scan locks the whole relation [3][4]. In return reads never block writers: on RUBiS it served 422 requests a second to snapshot isolation's 435 and strict 2PL's 208 [4]. It's [optimistic concurrency control](optimistic-concurrency-control.md), so every transaction needs a retry loop.
- **A constraint is the cheapest guarantee.** It costs one index key, and the pre-insert check becomes an optimization. PostgreSQL at Serializable can still raise a unique violation after an explicit check [3], so handle the error.
- **At ten times the load,** a materialized row becomes a hot row with a ceiling of one commit per hold, gap deadlocks grow with concurrent bookers, and SSI aborts more once memory pressure coarsens its locks [3]. A unique key scales furthest.

## In real systems
- **PostgreSQL:** Serializable is SSI. Its `SIReadLock`s are taken per tuple, page or relation by plan, and combined into coarser ones when memory runs short [3]. B-tree gap locks were page-grained when SSI shipped in 9.1, with next-key locking planned [4]. The paper measured under 7% overhead against snapshot isolation [4].
- **MySQL InnoDB:** at the default Repeatable Read, searches and index scans take next-key locks, a record lock plus the gap before it [5]. A shared read that finds no duplicate locks "the nonexistence of something" [6]. Read Committed keeps gap locks only for foreign-key and duplicate-key checks [5].
- **CockroachDB:** at Read Committed, locking reads don't prevent phantoms, since only existing rows can be locked, as in PostgreSQL. Constraint violations abort at every level [8].

## Check your understanding
1. InnoDB at Repeatable Read, a non-unique index on `(room, slot)` holding `(7, '09:00')` and `(7, '11:00')`. Ann and Bob both check `(7, '10:00')` with `FOR UPDATE`, then insert. Predict what each sees. What changes if Bob books `(7, '10:30')`, and if the index is dropped?
2. The same booking code, with `FOR UPDATE`, moves to PostgreSQL at Repeatable Read. Does room 7 still get double-booked? Name two changes that each close the race, and the error each one hands the losing client.
3. 200 buyers arrive in one second for an event's last seat. Compare a materialized `events.taken` counter row with numbered seats under `UNIQUE (event_id, seat_no)`: what does each loser wait on and see, and which fix breaks when a new code path sells seats without the protocol?

## My notes
<!-- yours -->

## Sources
1. [The Notions of Consistency and Predicate Locks in a Database System](https://doi.org/10.1145/360363.360369), K. P. Eswaran, J. N. Gray, R. A. Lorie and I. L. Traiger, *Communications of the ACM*, 1976. Read 12/16/26.
2. [A Critique of ANSI SQL Isolation Levels](https://arxiv.org/abs/cs/0701157), Hal Berenson, Phil Bernstein, Jim Gray, Jim Melton, Elizabeth O'Neil and Patrick O'Neil, SIGMOD, 1995. Read 12/16/26.
3. [13.2. Transaction Isolation](https://www.postgresql.org/docs/17/transaction-iso.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
4. [Serializable Snapshot Isolation in PostgreSQL](https://arxiv.org/abs/1208.4179), Dan R. K. Ports and Kevin Grittner, VLDB, 2012. Read 12/16/26.
5. [17.7.1 InnoDB Locking](https://dev.mysql.com/doc/refman/8.4/en/innodb-locking.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
6. [17.7.4 Phantom Rows](https://dev.mysql.com/doc/refman/8.4/en/innodb-next-key-locking.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
7. [17.7.3 Locks Set by Different SQL Statements in InnoDB](https://dev.mysql.com/doc/refman/8.4/en/innodb-locks-set.html), Oracle, MySQL 8.4 Reference Manual, 2024. Read 12/16/26.
8. [Read Committed Transactions](https://docs.cockroachlabs.com/docs/stable/read-committed), Cockroach Labs, 2026. Read 12/16/26.
9. [13.3. Explicit Locking](https://www.postgresql.org/docs/17/explicit-locking.html), PostgreSQL Global Development Group, 2024. Read 12/16/26.
10. [design-doc/url-shortener/rfc.md at tag `url-shortener-v2`](https://github.com/LambdaNotFound/system-design/blob/11c71137501525d8cb257c0ed65781e211e60a16/design-doc/url-shortener/rfc.md), this repository, 2026. Read 12/16/26.
11. [design_docs/delivery-service/rfc.md](../design_docs/delivery-service/rfc.md), this repository, 2026. Read 12/16/26.
12. *Designing Data-Intensive Applications*, ch. 7, "Transactions", section "Write Skew and Phantoms". From memory.
