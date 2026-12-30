# Review ledger: job-scheduler

## Round 1

12/30/26 · design-doc/job-scheduler/design.md

Summary: One fenced transaction records each change with the work it causes, so a crash strands nothing and a paused machine can't fork a history.
That core, the one-turn rule and takeover hold.
Fair Dispatch doesn't: a rush of planned starts can delay a quiet team within its share, and a paused team's results can wait forever.

Derivation:

- One atomic write holds history, state, timers, message names and new work (FR2).
- One owner per partition, epoch checked at commit (NFR3).
- Hundreds of movable partitions, with group commit (NFR1).
- Ready work queues by team (NFR2, NFR5).
- Hand-outs are recorded first (FR3).

Objections:

- R1-1 | blocking | Planned starts are shared from the 2,000 floor. With callers at 3,000/s and one 90%-share team rushing, a 10%-share team planning 400/s (6.5% of changes) gets 200/s: 28 s late (NFR2, NFR5). | One team's rush can't delay planned starts of a team within its share.
- R1-2 | blocking | A zero-share team's results, messages, cancels and ended sleeps use only lane step 2, split "by share". At weight zero they never commit while others borrow idle capacity (FR5). | Guaranteed progress for the changes FR5 still accepts at share zero.
- R1-3 | should-fix | A finishing run may wait for a message, yet new ones are refused. It sleeps forever, satisfies "Nothing stranded", and trips no alert (FR4). | What happens to a wait no message can end.
- R1-4 | should-fix | "60 s more" reads as added to the old limit: a step 5 s from its limit at a zone loss expires 30 s after recovery, not NFR4's minute. | A floor counted from the run's return.
- R1-5 | should-fix | Estimates size only the store. Engine machines have no count or zone spare, and one queue at peak puts 105,000 matches/s on one home (NFR1). | An engine machine count, and a queue's bound or Open Question.
- R1-6 | should-fix | Four Evidence rows labelled observed rest on scripts "not kept"; NFR5's "4 s" is one. LLD2 is never cited. | Relabel with inputs and steps shown; cite LLD2.

Spot-checks:

- 690,000 rows/s, 114 TB | recomputed | held
- 13,300 rows/s a node | page, TPC-C from memory | held
- Lease recovery | Replication Layer | held
- Read refreshing | Transaction Layer | held
- Fenced partitions | Temporal | held
- Flooded team late 4 s | my model | held
- Rush delays no other team | my model | failed with callers at 3,000/s
- Contract | scripts, counts, diff, drawings | held

Verdict: revise

## Round 2

12/30/26 · design-doc/job-scheduler/design.md

Summary: All six round 1 objections are closed, and the fairness fixes hold in my own model.
One new flaw, in the reworked overload rule: when a million sleeps end on the full hour, the engine takes it for overload.
It then refuses new starts, possibly everyone's, though the requirements name that load and the machines are sized for it.
The core, one fenced commit per change, still holds.

Derivation, as in round 1 but for the amended NFR5:

- One atomic write holds history, state, timers, message names and new work (FR2).
- One owner per partition, epoch checked at commit (NFR3).
- Hundreds of movable partitions, with group commit (NFR1).
- Ready work queues by team (NFR2, NFR5), each queue bounded by one home (amendment).
- Hand-outs are recorded first (FR3).

Objections:

- R2-1 | blocking | Ended sleeps enter lanes unpaced. At peak, NFR2's million passes the rate at once; teams at their shares wait over 200 ms, so every start stops, for up to a minute (FR1, NFR2). | Loads that NFR1 and NFR2 name must not trigger EC4; planned starts, paced, already don't.
- R2-2 | should-fix | The durable queue is rejected because it can disagree with the history. An advocate would feed it from an outbox row in the same commit, which ends that crash. | The kill reason for the queue with an outbox.
- R2-3 | nit | Stuck-run gaps double "until a success"; read literally they pass EC3's minute. | The cap.

R2-1 cites this round's rewritten Overload text. By the RFC's own sums, 215,000 + 1,000,000 changes meet a rate of 265,000, which Estimates sized to carry exactly that load. EC4 begins only past what NFR1 and NFR2 name.

Closed: R1-1 to R1-6, all resolved.

Spot-checks:

- NFR5's row | requirement.md amendment | held, verbatim
- Flooded team late about 2 s | my model, at 80%, 95% and 99% of a 1% share | held; 5 s or more without repayment
- Quiet team ranks before a rush | recomputed: 172,000 against 4,780,000 | held
- Teams at zero clear a million sleeps in 426 s | recomputed | held
- 34, 51 and 204 machines | recomputed, 1 ms assumed | held
- 1,684,437 tpmC, 256 nodes | Benchmarking Overview | held
- Dead node's lease, new nodes | Replication Layer | held
- Fixed partitions, fencing number | Temporal | held
- Full-hour herd leaves starts alone | Overload against Estimates | failed (R2-1)
- Contract | both scripts, counts, diff, drawings | held

Verdict: revise
