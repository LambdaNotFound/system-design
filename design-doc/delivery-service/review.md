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

## Round 2

12/16/26 · design-doc/delivery-service/design.md

Summary: All five round 1 objections close. The take is one guarded statement, so a hot cell's lock lasts about 5 ms (200 orders/s against an assumed 35/s), and a miss or deadlock restarts the transaction, releasing its locks. The fleet is sized, the PostgreSQL rival is v3 as fixed, and the API says which repeats replay. What stays open is assumed numbers Task 1 must measure, and one overstated kill line in the Appendix.

Derivation (carried from round 1, unchanged):
- Counts stay at or above 0; an order's decrements and key commit together (FR2, NFR1, EC1).
- 350 orders/s fits one transactional store replicated across zones (NFR4, NFR5).
- About 2,000 counts a query at 35,000/s forces in-memory copies stamped with their age (NFR2, EC3).

Objections:
R2-1 | nit | The per-cell rival's "about 33 orders/s, under the hot cell's 35" sets a worst-case hold (every order 50 cells, hot cell first in key order) against average demand. | Kill it on the hold growing with order size, or use an average order.

Closed: R1-1 resolved, R1-2 resolved, R1-3 resolved, R1-4 resolved, R1-5 resolved.

Spot-checks:
- Waiter on a heartbeating `STAGING` record waits; resolution after two consensus rounds | CockroachDB Transaction Layer, read 12/16/26 | held
- Deadlock aborts one transaction with 40001 under READ COMMITTED | CockroachDB Read Committed, read 12/16/26 | held
- v3's 2.5 ms hold, 25 s refusal, about 9 s more `STALE`, its parts | `delivery-service-v3` design.md, Estimates and Appendix | held
- 5 ms and 200/s; 50 GB and about 8 minutes; 17,500 rows/s; 30 ms and 33/s | arithmetic | held
- Commits over 30 s old visible while age < 29 s and skew < 1 s | inference from the resolved-timestamp promise | held
- FR, NFR and EC rows verbatim; 1,500 of 1,500 words; Appendix 258 of 300 | brief diff, spec's awk | held

Residual risks:
- The 5 ms hold and 35/s demand are assumed | Task 1 measures a hold above about 28 ms, or order logs show a cell past 1 / hold.
- Parallel lock acquisition deadlocks popular multi-item orders, each costing an attempt | Task 1's benchmark shows `REFUSED` on fillable orders rising with contention.
- NFR2 rests on clocks within 1 s | node clock offset past 500 ms, which fails readiness.

Unaddressed:
- R2-1, nit.

Verdict: approve-with-risks

## Editorial check 1

12/16/26 · design-doc/delivery-service/design.md · Focus: Appendix (Minor rivals, first bullet), Evidence (per-cell row)

Summary: R2-1 is resolved. The per-cell rival's con no longer sets a worst-case hold against average demand: it now rests on the first lock's hold growing with order size, 30 ms for a 50-cell order against the chosen statement's 5 ms, which holds because one take statement acquires its locks in parallel whatever the order's size. The Evidence row matches, with its arithmetic unchanged, and no 33/s claim survives anywhere. The edits stay inside the two named sentences; the body is untouched.

Objections: none.

Closed: R2-1 resolved.

Spot-checks:
- 50 × 0.5 ms + 5 ms = 30 ms, against 5 ms | arithmetic | held
- Chosen statement's 5 ms does not grow with cells (parallel acquisition) | Order Transaction and Evidence rows on the hold and parallel locks | held
- Only the Appendix bullet and Evidence row differ from the rewrite | diff of design.rewritten.md and design.md | held
- Body 1,500 of 1,500 words; Appendix 271 of 300; no dashes in the edits | spec's awk | held

Verdict: approve
