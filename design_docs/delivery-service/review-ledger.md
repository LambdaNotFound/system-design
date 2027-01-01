# Review ledger: delivery-service

## Round 1

12/16/26 · design_docs/delivery-service/rfc-draft.md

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

12/16/26 · design_docs/delivery-service/rfc-draft.md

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

12/16/26 · design_docs/delivery-service/rfc-draft.md · Focus: Appendix (Minor rivals, first bullet), Evidence (per-cell row)

Summary: R2-1 is resolved. The per-cell rival's con no longer sets a worst-case hold against average demand: it now rests on the first lock's hold growing with order size, 30 ms for a 50-cell order against the chosen statement's 5 ms, which holds because one take statement acquires its locks in parallel whatever the order's size. The Evidence row matches, with its arithmetic unchanged, and no 33/s claim survives anywhere. The edits stay inside the two named sentences; the body is untouched.

Objections: none.

Closed: R2-1 resolved.

Spot-checks:
- 50 × 0.5 ms + 5 ms = 30 ms, against 5 ms | arithmetic | held
- Chosen statement's 5 ms does not grow with cells (parallel acquisition) | Order Transaction and Evidence rows on the hold and parallel locks | held
- Only the Appendix bullet and Evidence row differ from the rewrite | diff of rfc-draft.rewritten.md and rfc-draft.md | held
- Body 1,500 of 1,500 words; Appendix 271 of 300; no dashes in the edits | spec's awk | held

Verdict: approve

## Review 1

12/16/26 | design_docs/delivery-service/rfc-draft.md | Focus: deadlock cost on hot cells

Summary: The hot-cell bound ignores the deadlocks the design expects. Detection starts only after 100 ms, so each deadlock stalls both orders' cells and their queues 20 times the 5 ms hold. At one deadlock per four orders, 200 orders/s falls under 35/s and fillable orders are refused. Nothing outside the focus blocks.

Derivation:
- An order takes several (DC, item) cells in one atomic step (FR2, NFR1, LLD1).
- Orders locking shared cells in different orders can deadlock; a canonical order removes cycles, retry only bounds them.
- A hot cell's ceiling is one over its hold, and every wait inside the transaction lengthens the hold.

Objections:
V1-1 | blocking | The 5 ms hold behind 200 orders/s omits the deadlocks the take expects: a waiter pushes only after 100 ms, so each deadlock holds both orders' cells and queues 20 times longer. | Size the deadlock term in the hot-cell estimate, or remove cycles with a canonical lock order.
V1-2 | should-fix | Ordered locking is killed only as one statement per cell. Its advocate would take one guarded statement per DC in dc_id order: one round trip per extra DC, not per cell, and no cycle. | Answer that rival: how many DCs an order touches, and whether one DC's cells lock atomically.
V1-3 | should-fix | Each restart is a fresh transaction with no priority carried, so a 50-cell order, in the most cycles, can lose all three attempts; the cited concept note warns large orders starve this way. | Say whether retries keep priority, or name large-order refusals as a cost.
V1-4 | should-fix | Open Question 1 and Task 1 measure only the hold, and the metrics don't separate deadlock restarts from stock misses, so deadlock thrash shows only as rising refusals. | Count 40001 restarts per cell; give Open Question 1 a deadlock-rate trigger.

Strong: One guarded statement with whole-transaction restart keeps NFR1 without fencing code and frees every lock on failure.

Spot-checks:
- 100 ms wait before a deadlock push | CockroachDB `lock_table_waiter.go`, read 12/16/26 | supports V1-1
- Deadlock randomly aborts one, 40001 | Transaction Layer, Read Committed | held
- One statement locks ranges in parallel | Transaction Layer, silent | unchecked, labeled assumed
- 1/35 s = 28.6 ms = 5 + 0.24 x 100 ms | arithmetic | held
- Large transactions starve; global order avoids deadlocks | concept note, Trade-offs | held, against the take
- Rows verbatim; body 1,500; Appendix 271 | brief diff, spec's awk | held

Verdict: does-not-hold

## Review 1 check 1

12/16/26 · design_docs/delivery-service/rfc-draft.md · Focus: V1-1, V1-2 (V1.1)

Summary: V1-1 and V1-2 close: DCs locked in `dc_id` order form no cycle, and the split-DC residual is stated. The new hold omits ordered locking's own cost, waiting at later DCs while holding earlier ones.

Objections:
V1.1-1 | should-fix | Ordered locking keeps earlier DCs' cells locked while the order queues at later ones. The 17 ms hold omits that wait, about 12 ms at a 60% busy hot cell: 29 ms, under 35/s. | Add the queueing at later DCs to the hold and the Cons, or say when it matters.
V1.1-2 | nit | Open Question 1 stripes once the hold passes 17 ms, but at 17 ms a cell still takes 59/s. Demand only breaks it near 1/35 s, about 28 ms. | Set the trigger at the hold where a cell falls under demand.

Closed: V1-1 resolved, V1-2 resolved.

Spot-checks:
- Latches dropped while waiting; locks at evaluation | `concurrency_control.go`, read 12/16/26 | held
- Per-key load picks split keys | Load-Based Splitting | held
- 17 ms; 372.5; 33/s; 12.5 ms M/D/1 | arithmetic | held
- No cycle across ordered DCs | own wait-edge walk | held
- Diff inside named sections | rfc-draft.pre-V1.md | held
- Rows; 1,500 words; Appendix 288 | spec's awk | held
- Per-DC loop diagram | rendered, viewed | held

Verdict: revise

## Review 1 check 2

12/16/26 · design_docs/delivery-service/rfc-draft.md · Focus: V1.1-1, V1.1-2 (V1.2)

Summary: Both close. The hold adds the later-DC queue (29.5 ms worst case), the Cons name it, and striping fires at 23 ms, below the 28 ms saturation. Open: the body never calls 29.5 ms a worst case, so it reads as past saturation.

Objections:
V1.2-1 | should-fix | Estimates call 29.5 ms "a hold" beside 28 ms saturation and the 23 ms trigger, so the design's own number says stripe now; only Evidence says it is one worst-case order. | Label 29.5 ms a worst-case order in the body; say the trigger tests a cell's mean hold.
V1.2-2 | nit | The rival's kill, 33/s, prices no queue; the chosen 29.5 ms does (33.9/s). | Compare both with the queue term, or both without.

Closed: V1.1-1 resolved, V1.1-2 resolved.

Spot-checks:
- 12.5, 29.5, 28.6, 686, 22.9, 46 ms | arithmetic, M/D/1 | held
- Diff inside named sections | rfc-draft.pre-V1.md (passes 1 and 2) | held
- Rows; 1,500 words; Appendix 288; no dashes | spec's awk | held

Residual risks:
- Hot-cell mean hold past 23 ms | Task 1 or order logs measure it.
- Split hot DC deadlocks, 100 ms each | 40001 restarts on one DC rising.

Unaddressed:
- V1.2-1, should-fix; V1.2-2, nit; V1-3, V1-4, left open by the user.

Verdict: approve-with-risks

## Review 1 check 3

12/16/26 · design_docs/delivery-service/rfc-draft.md · Focus: V1.2-1, V1.2-2, V1-3, V1-4, Store rival bullet (V1.3)

Summary: All four close and the Store rival parses. 17 and 29.5 ms are worst-case orders, 28 ms a mean hold; the rival is priced before queues on both sides; large-order refusals are a named cost; 40001 restarts per DC feed a 6% trigger. Nothing new opens.

Objections: none.

Closed: V1.2-1 resolved, V1.2-2 resolved, V1-3 resolved, V1-4 resolved.

Spot-checks:
- Default priority `NORMAL` | CockroachDB Transactions, read 12/16/26 | held
- 23 - 17 = 6 ms, 6 / 100 = 6%; 5 + 24 x 0.5 = 17; 5 + 0.25 x 100 = 30 | arithmetic | held
- Pass 3 edits only in its named sections | diff of rfc.md (pass 2 export) and rfc-draft.md | held
- Per-cell fallback in a split DC is acyclic | `counts` key order, own wait-edge walk | held
- Rows verbatim; 1,500 of 1,500; Appendix 288; no dashes; check_rfc.py 0 errors, 0 warnings | spec's awk, script | held

Residual risks:
- Hot-cell mean hold past 23 ms | Task 1 or order logs measure it.
- Split hot DC deadlocks, 100 ms each | 40001 restarts on one DC past 6%.
- The 6% fallback adds 0.5 ms per later cell at that DC, unpriced against 23 ms | that DC's hot-cell mean hold rising after the switch.

Unaddressed:
- none.

Verdict: approve-with-risks

## Review 2

12/25/26 · design_docs/delivery-service/rfc-draft.md · Focus: none

Summary: Nothing blocks. Guarded decrements in one transaction hold NFR1, FR2 and EC1, and the watermark holds EC3. The gaps sit beside them: a query node's boot, dense areas, the store's own load, one stuck range, and a stale DC directory.

Derivation:
- Counts stay at or above 0; an order's draws, record and retry key commit in one transaction, or nothing does.
- Tens of millions of count reads a second force in-memory copies.
- A copy must prove its age and fail closed; orders read the store.

Objections:
V2-1 | should-fix | No resolved timestamp arrives until the initial scan ends, so the buffer rule holds up to 10^9 rows (50 GB, by the design's estimate) before applying any, beside a 6.6 GB copy. | Give the boot its own apply rule, or size node memory for the buffer.
V2-2 | should-fix | The worst-case hold uses 25 covering DCs, but scoping 2.4 says about 25, at most 100. At 100 it is 54.5 ms, not 17, and queries need 35 cores, not 9. | Separate average from maximum; say what dense areas do to the hold and fleet.
V2-3 | should-fix | The store is never sized. Planning alone reads up to 350 × 50 × 25 = 437,500 cells/s before retries, and 10 million orders a day accumulate with no retention rule. | Estimate store reads, writes and order storage, and the node count they drive.
V2-4 | should-fix | The watermark is the slowest range's, so one stuck range turns all three nodes `STALE` for every location. Failure Modes covers only one node's feed. | Name this blast radius as a cost, and say why it is acceptable.
V2-5 | should-fix | The order steps check no directory age and name no outcome past 29 s, so a stalled `dcs` feed breaks EC2 or stops orders on a healthy store. | State the order path's age check and its outcome.

Strong: One guarded transaction per order, with the retry key inside it, gives NFR1 and EC1 without a saga. Applying only at resolved timestamps proves the copy's age.

Spot-checks:
- No resolved while the frontier is empty; frontier is the slowest span | CockroachDB `changefeed_processors.go` | held, supports V2-1, V2-4
- 100 ms push delay; latches dropped while waiting | `lock_table_waiter.go`, `concurrency_control.go` | held
- "At most 25 DCs" | scoping-interview.md 2.4 | failed (V2-2)
- 87,500,000; 6.6 GB; 8 minutes; 17, 29.5, 28.6 ms | arithmetic | held
- Read Committed retries, 40001 | CockroachDB docs, unreachable | unchecked
- Rows verbatim; both scripts, 0 errors; diagrams viewed | diff | held

Verdict: holds-with-risks

## Review 2 check 1

12/28/26 · design_docs/delivery-service/rfc-draft.md · Focus: V2-1, V2-2, V2-3, V2-4, V2-5 (V2.1)

Summary: All five close. A boot buffers 0.4 GB, not 50 GB; density, store size, the stuck range and a stale directory are answered. Two new gaps: the Store estimate leaves out the boot read, which rivals peak orders, and the hold lost its "at worst".

Objections:
V2.1-1 | should-fix | The Store estimate omits query-node boots. At its own 10 µs a cell, 10^9 rows in 500 s cost 20 cores: 43 with peak orders, past the 32 left after a zone's loss. | Price the boot read in Store, or bound its rate or timing.
V2.1-2 | should-fix | Reopens V1.2-1: "at worst" is gone, so 29.5 ms at 25 DCs, now the average density, reads as a typical hold past the 23 ms trigger. The 37 DCs also exclude queues, unsaid. | Label the per-DC holds as one order's, and 37 DCs as before queues.

Closed: V2-1, V2-2, V2-3, V2-4, V2-5, all resolved.

Spot-checks:
- `cursor` skips the initial scan | CREATE CHANGEFEED | held
- Frontier is the minimum | `frontier.go` | held
- Row expiry | Row-Level TTL | held
- Density; retention | scoping 2.4, 2.5 | held
- 54.5 ms; 37; 35 and 22.9 cores; 210 and 0.4 GB | arithmetic | held, but see V2.1-1
- Diff in named sections; rows; 1,500 words, Appendix 294; 0 script errors | rfc-draft.pre-V2.md, scripts | held

Verdict: revise

## Review 2 check 2

12/28/26 · design_docs/delivery-service/rfc-draft.md · Focus: V2.1-1, V2.1-2 (V2.2)

Summary: Both close. A boot now reads at 25 MB/s, costing the store 5 cores, so peak orders and one boot take 28 of the 32 left after a zone's loss. The price, a 33-minute boot, is stated. The per-DC holds are labeled one worst-case order's, and the 37 DCs before queues.

Objections: none.

Closed: V2.1-1 resolved, V2.1-2 resolved.

Spot-checks:
- 2,000 s; 500,000 rows/s; 5, 27.9 and 37.9 cores; 1.75 GB | arithmetic | held
- 37 DCs before queues, 12 with a 12.5 ms wait | arithmetic | held
- Old versions kept 14,400 s by default, past the boot | CockroachDB zone variables, read 12/28/26 | held
- `cursor` skips the initial scan | CREATE CHANGEFEED, read 12/28/26 | held
- Edits only in named sections | diff against pass 1 | held
- Rows verbatim; 1,500 words, Appendix 300; no dashes; both scripts, 0 errors | diff, awk, scripts | held

Residual risks:
- Queries fail `STALE` for 33 minutes | all three copies lost at once.
- Store cores rest on assumed per-row costs, 87% busy at worst | Task 1 or 2 measures above 10 µs a cell, or two nodes boot after a zone's loss.
- Hot-cell mean hold past 23 ms | Task 1 or order logs measure it.
- Split hot DC deadlocks | 40001 restarts on one DC past 6%.

Unaddressed:
- none.

Verdict: approve-with-risks

## Review 3

12/28/26 · design_docs/delivery-service/rfc-draft.md · Focus: the very-hot-item remedy, "stripes"; all three query nodes restarting together

Summary: Nothing blocks. At the assumed 35 orders/s, a hot item needs no remedy. Well above that, the only one named, "stripes", is undefined, doesn't fit the schema or the copy, and has a trigger that can miss. If all three query nodes restart together, queries fail for about 33 minutes while orders continue. The requirements allow that, but the RFC never says it.

Derivation:
- Units, order and retry key commit in one zone-replicated transaction (NFR1, NFR5, EC1).
- Orders for one item at one DC serialize; a split count must still find the last unit (FR2).
- Query rate forces in-memory copies that prove their age (NFR2, NFR4, EC3).
- Copies die with their process, so reload time is the outage when all restart.

Objections:
V3-1 | should-fix | "Stripes" is never defined: what splits, how an order draws, where restocks land. If an order draws from one part, a DC holding 5 and 5 fails a 10-unit order (FR2). | Define it through sell-out, or choose a remedy without a split, such as drawing from other covering DCs.
V3-2 | should-fix | Stripes can't be switched on when the trigger fires. `counts` is keyed by DC and item, and the copy keeps one number for each, so one part's change overwrites another's (FR1). | Reserve room in both now, or state the migration and its cost.
V3-3 | should-fix | The trigger watches only the hold, but saturation is order rate times hold. At a 17 ms hold a cell saturates at 59 orders/s, and the 23 ms trigger never fires. | Trigger on the cell's busy share, and measure its order rate.
V3-4 | should-fix | Failure Modes omits query nodes crashing. Losing all three copies, as a bad release could, fails every query for 33 minutes; only the evidence notes below the RFC say so. | Add the mode, its duration, and why it is accepted.
V3-5 | should-fix | Every restart rereads 50 GB from the store. The simpler recovery, a saved local copy plus the feed from its watermark, is never considered. | Adopt it, or give the reason against it.

Strong: Orders never read the copies, so losing all three costs no orders; pacing the reload protects them.

Spot-checks:
- 17 ms, 59/s; 80% busy; 2,000 s; 37.9 of 48 cores | arithmetic | held
- `cursor` skips the scan | CREATE CHANGEFEED, read 12/28/26 | held
- No query availability target | requirements.md, scoping-interview.md | held
- Rows; 1,500 words; 0 script errors | diff, scripts | held

Verdict: holds-with-risks

## Review 3 check 1

12/28/26 · design_docs/delivery-service/rfc-draft.md · Focus: V3-1, V3-2, V3-3, V3-4, V3-5 (V3.1)

Summary: All five close. Drawing a hot item from other covering DCs keeps counts whole, so nothing migrates. A saved copy cuts restarts from 33 minutes to about one. Two gaps are new: the busy share fires early, and the trims removed an answer interviewers would want.

Objections:
V3.1-1 | should-fix | Evidence times a hold from the take statement's start, including the wait for that cell. At 35 orders/s and 17 ms it reads 103% busy (35/s × 29.5 ms), not 60%, so the trigger fires on a healthy cell. | Time the hold from the statement's reply.
V3.1-2 | should-fix | The trims dropped the only reasons against `SERIALIZABLE`, the store's stricter isolation level, and against locking candidate cells first. | Restore one line for each.
V3.1-3 | nit | The legend's "One range for all" reads as one range holding all data; Ordered DCs says about one per DC. | Say the drawn range stands for every range.

Closed: V3-1, V3-2, V3-3, V3-4, V3-5, all resolved.

Spot-checks:
- Resumed feed skips versions at or before its start | `catchup_scan.go`, read 12/28/26 | held
- 34 and 76 s; 47 and 59/s; 74% at 8 DCs | arithmetic | held
- Save during apply converges | own replay walk | held
- Diff in named sections; rows; 1,500 words, Appendix 299; 0 script errors | rfc-draft.pre-V3.md, scripts | held

Verdict: revise

## Review 3 check 2

12/28/26 · design_docs/delivery-service/rfc-draft.md · Focus: V3.1-1, V3.1-2, V3.1-3 (V3.2)

Summary: All three close. A cell's hold is now timed after its own wait ends, so a healthy hot cell reads 60% busy, not 103%, and the 80% trigger stays quiet. Both dropped rivals are back with real costs, and the legend reads correctly. The trims cut no mechanism.

Objections: none.

Closed: V3.1-1 resolved, V3.1-2 resolved, V3.1-3 resolved.

Spot-checks:
- 60% against 103%; 47 and 59/s; 34 and 76 s; 17, 29.5 and 54.5 ms | arithmetic | held
- Timing shift cancels; a split DC reads low, and says so | own walk of the take | held
- `SERIALIZABLE` aborts on a newer committed write | Transaction Retry Error Reference, read 12/28/26 | held
- Locking reads wait for the holder to finish | SELECT FOR UPDATE, read 12/28/26 | held
- Edits only in sections V3.1 and V3.2 name | rfc-draft.pre-V3.md | held
- Rows verbatim; 1,500 words, Appendix 296; no dashes; 0 script errors; architecture drawing viewed | scripts, diff | held

Residual risks:
- Orders `REFUSED` on a hot item | demand spikes before an operator flags it, or one DC holds it all.
- Queries down 33 minutes | all copies crash and the saved ones are over 30 minutes old or corrupt.
- Restart slower than a minute | Task 2 measures disk or catch-up below the assumed rates.

Unaddressed:
- none.

Verdict: approve-with-risks
