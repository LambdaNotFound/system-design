# Review ledger: job-scheduler

## Round 1

12/30/26 · design_docs/job-scheduler/rfc-draft.md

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

12/30/26 · design_docs/job-scheduler/rfc-draft.md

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

- NFR5's row | requirements.md amendment | held, verbatim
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

## Round 3

12/30/26 · design_docs/job-scheduler/rfc-draft.md

Summary: Round 2's objections are closed. A million sleeps ending at once no longer refuses starts, and the queue rival is now argued fairly.
The core, one fenced commit per change, holds.
Two rules added since then are loose. One can leave a team marked "over its share" long after it stopped, so the engine neither repays its late work nor protects its starts.
The other asks each machine for a team-wide total it doesn't have.

Derivation, unchanged from round 2:

- One atomic write holds history, state, timers, message names and new work (FR2).
- One owner per partition, epoch checked at commit (NFR3).
- Hundreds of movable partitions, with group commit (NFR1).
- Ready work queues by team (NFR2, NFR5), each queue bounded by one home (amendment).
- Hand-outs are recorded first (FR3).

Objections:

- R3-1 | should-fix | "Over until its lane empties": a busy team's lane always holds the next commit's changes, so the mark sticks. Unrepaid at 95% of its share, it stays late for 16 s (NFR5); overload refuses its starts first (EC4). | When a busy team that is back within its share loses the mark.
- R3-2 | should-fix | Whether ended sleeps "fit the team's share" is a team-wide sum, but each owner sees only its own, and reports omit them. Judged locally, a team within its share gets sleeps up to a minute late (NFR2). | What an owner compares, and how a team within its share stays on time.

Both cite text new since round 2, whose scripts model one machine. R3-1 isn't blocking: read as "nothing there waits over 200 ms", the same runs are late for 2 s.

Closed: R2-1, R2-2, R2-3, all resolved.

Spot-checks:

- A million sleeps keep demand over the rate about 60 s | my model, five splits | held, 59 s at most
- 8,000 starts a second owe 7.1 million changes in 90 s | recomputed | held
- A flooded team is late about 2 s | my model, 51 machines, with the new mark | failed read literally (R3-1)
- A team within its share isn't marked by a flood | same model | failed: repayment itself marks it (R3-1)
- Sleeps that fit end at once | recomputed: 1% team, 500 sleeps, 77% of its share | failed: 19% judged not to fit (R3-2)
- Read refreshing; partitions heal in under 20 s; 256 nodes | CockroachDB docs | held
- One leader per partition | Camunda | held
- Contract | both scripts, counts (1,500 and 300), row diff, drawings | held

Verdict: revise

## Round 4

12/31/26 · design_docs/job-scheduler/rfc-draft.md

Summary: Round 3's objections are closed, and one fenced commit per change still holds.
The reworked overload rule has a flaw: it charges a start for work its run may do months later.
So a team well within its share loses starts while another team floods.
Recovery holds in the author's runs, but Failure Modes makes two accepted misses look rarer and shorter than they are.

Derivation, as before but for NFR4's amendment:

- One atomic write holds history, state, timers, message names and new work (FR2).
- One owner per partition, epoch checked at commit (NFR3).
- Hundreds of movable partitions, group commit (NFR1).
- Ready work queues by team; shares count changes recorded (NFR5).
- Hand-outs are recorded first (FR3).
- Starts refused in an outage return in a rush, so they are paced (amendment).

Objections:

- R4-1 | blocking | Overload charges a start its whole run's changes, months of sleep included. A 1% team launching 120 a second gets 62 in while recording 16% of its share, breaking EC4's order. | Teams within share, by changes recorded, lose starts only after teams over it; shown with runs that sleep for days.
- R4-2 | should-fix | "If every partition stops" reads as rare. Each partition's rows have leaders in all three zones, so an ordinary zone loss does it. | Call it the usual zone loss, or say what keeps other zones' owners committing.
- R4-3 | should-fix | "Up to 20" minutes holds only at 95% of a share; Evidence has 49 at 99%. Starts refused past three minutes also break NFR4, uncited. | The two fixes checkpoint 13 asked for.
- R4-4 | should-fix | The allocator's drawing nearly doubled since round 3, to over 400 words. Its boxes are paragraphs, and the start limits EC4 and NFR4 rest on are spelled out only there. | Short labels; load-bearing rules in the text, within budget.

R4-1 cites checkpoint 12's rule, whose model has no run that sleeps.

Closed: R3-1, R3-2, both resolved.

Spot-checks:

- A flooded team is late about 2 s, never marked | my model, 51 machines | held
- No start within share refused in the first stage | recomputed: 2,650 ÷ 43 = 62; 62 × 7 changes before the sleep = 434 | failed (R4-1)
- Refusals end after 288, 1,139 and 2,933 s | author's outputs | held
- All partitions stopped, no flood | author's outputs | held
- Partitions heal in under 20 s | Replication Layer | held
- NFR4, NFR5 rows | amendments | held, verbatim
- Contract | both scripts, counts, drawings | held

Verdict: revise

## Round 5

12/31/26 · design_docs/job-scheduler/rfc-draft.md

Summary: Round 4's objections are closed, and I approve with risks.
One fenced commit per change still holds, so a crash strands nothing and a paused machine can't fork a history.
The new charge for a start works: a team within its share keeps its starts.
Two accepted misses of NFR4 and NFR5 remain after a zone loss.
Failure Modes doesn't say how bad the second is, or how to end it.

Derivation, as before but for the amended EC5:

- One atomic write holds history, state, timers, message names and new work (FR2).
- One owner per partition, epoch checked at commit (NFR3).
- Hundreds of movable partitions, group commit (NFR1).
- Ready work queues by team; shares count changes recorded (NFR5).
- Hand-outs are recorded first (FR3).
- Starts held after a loss are paced, and a schedule keeps only its latest (amendments).

Objections:

- R5-1 | should-fix | Failure Modes omits checkpoint 14's wording: waves outlast two hours, with work 12 s late. A team at 80% is late too, and cutting the flooder's share, the ruling's way out, isn't enough. | Both misses' lateness, no end seen, and a way out that works.
- R5-2 | nit | The Overview puts sleeps at three minutes; NFR4 and Sleeps say two minutes late. | One figure.

For R5-1 I reran the author's model, one seed, 10-minute sleeps: with the flooder cut to 5%, refusals went on for an hour; giving the late team 10 points ended them in 17 minutes.

Closed: R4-1 to R4-4, all resolved.

Spot-checks:

- A team within its share loses no start | my model, 14 mixes, 0.1 to 20% shares | held, 0.02% at worst
- No work over 130 ms late without a flood | author's outputs, 56 runs | held
- Waves outlast two hours; 11.7 s late | author's outputs | held
- 88,000 starts left at 3 minutes; 1,410 ms late | author's outputs | held
- Every partition stops in a zone loss | Replication Layer | held
- 43 changes, 690,000 rows/s, 78 nodes, 51 machines, 114 TB | recomputed | held
- NFR4, NFR5, EC5 rows | amendments | held, verbatim
- Contract | both scripts, counts (1,500 and 300), drawings | held

Residual risks:

- Known misses of NFR4 and NFR5 | a zone loss beside a million sleeps or an endless flood
- Fairness is modelled on one machine | Task 2's drill
- The store's recovery, commit time and 312 nodes are assumed | Task 2's drill, or growth

Unaddressed: R5-1, R5-2.

Verdict: approve-with-risks

## Editorial check 1

12/31/26 · design_docs/job-scheduler/rfc-draft.md

Summary: The corrections keep the approved meaning, and both open objections are resolved.
Failure Modes now says how late each accepted miss makes work, that no end of the waves was seen, and how an operator ends them.
Every sentence that was cut is still said by a requirement row, the Overview or the allocator's drawing, with one exception.
Why a zone loss stops every partition is now only in Evidence, which the exported RFC leaves out; the claim itself stands.

Objections: none.

Closed: R5-1, R5-2, both resolved.

Spot-checks:

- Refusals end 17 minutes after share is moved, and not for about an hour after a cut alone | my round 5 outputs | held, 1,008 s, one seed
- 1.4 s, 12 s and 2.3 s late, two hours | author's outputs and Evidence | held
- A cut comes first, then the raise | API, `409` past 99% | held
- Overview: sleeps two minutes, starts three | NFR4 | held
- Overload | the approved text | held, word for word
- Retry gaps, order of stuck runs, missed times | EC1, EC3, EC5 | held; only the first gap of 1 s is gone, a setting
- Diagrams | the approved text | held, unchanged
- Contract | both scripts, counts (1,500 and 300) | held, no errors

Round 5's residual risks stand.

Verdict: approve
