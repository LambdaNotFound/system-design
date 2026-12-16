# Review ledger: delivery-service

## Round 1

12/16/26 · design-doc/delivery-service/design.md

Summary: The base holds: one CockroachDB transaction with guarded decrements keeps NFR1 and NFR5, and resolved-timestamp copies prove their age (EC3). The hot-cell bound, the Order Transaction's named risk, doesn't: 333 orders/s assumes a lock hold key-ordered decrements can't have.

Derivation:
- Counts stay at or above 0; an order's decrements and key commit together (FR2, NFR1, EC1).
- 350 orders/s fits one transactional store replicated across zones (NFR4, NFR5).
- About 2,000 counts a query at 35,000/s forces in-memory copies stamped with their age (NFR2, EC3).

Objections:
R1-1 | blocking | The 3 ms hold behind "333 orders/s" counts 2 round trips, but decrements run in key order, so a cell's lock spans every later statement of a 50-item order, mostly cross-zone. | State the statement shape, recompute the hold for a 50-item order, and compare it with a derived per-cell demand.
R1-2 | should-fix | CockroachDB keeps row locks on ROLLBACK TO SAVEPOINT, so a replan holds the first plan's locks and takes new ones out of key order. The resulting deadlock aborts with 40001, which step 4 never maps. | Keep key order across replans or restart the transaction, and name what a 40001 abort returns.
R1-3 | should-fix | The PostgreSQL rival's con cites v3's review blocking on fencing and feed age, but v3 fixed both (Review 1 check 1), and that review called its commit-ordered heartbeat a sound age proof. | Steel-man the fixed v3 and name its real cost, such as its extra parts or failover query outage.
R1-4 | should-fix | Estimates never size the query fleet: its node count, the changefeeds it puts on the store that orders share, and each boot's initial scan of `counts`. The Copy lists these as costs with no numbers. | Add one estimate covering nodes, feed load, boot scan time, and the decision each drives.
R1-5 | nit | "A keyed write's repeat returns the first result" is false for SHORT and REFUSED: their key row rolls back, so a repeat runs again. | Say which outcomes a repeat replays and which it reruns.

Spot-checks:
- Resolved-timestamp promise, duplicates, 30 s checkpoints | CockroachDB Changefeed Messages, read 12/16/26 | held
- Statement retry under READ COMMITTED | CockroachDB Read Committed | held
- Ambiguous result only at COMMIT | CockroachDB Common Errors | held
- 87,500,000 reads/s, 6.6 GB, 333/s | arithmetic | held, but see R1-1
- v3's two blocking findings | `delivery-service-v3` review.md | held, incomplete (R1-3)
- Locks kept on ROLLBACK TO SAVEPOINT; deadlock is 40001 | CockroachDB SAVEPOINT, Read Committed | supports R1-2

Held back: none.

Verdict: revise
