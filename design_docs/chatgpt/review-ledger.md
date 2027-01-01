# Review ledger: ChatGPT

## Round 1

12/30/26 · design_docs/chatgpt/rfc-draft.md

Summary: The Reply Owner holds: text is journaled before it is shown, and a deposed owner's next write fails. The Dispatcher has a gap: nothing takes a dead model server out of its pool, so a lost zone keeps receiving people. The arithmetic and the overload table hold.

Derivation:

- A reply outlives connections and model servers; devices read from an offset.
- Text is in two zones before anyone sees it (NFR4).
- One authority per conversation orders changes, fencing stale writers (EC5, FR3).
- Admission reserves token work, paid first, on working servers only (NFR3).
- Written, checked, shown are separate offsets (EC2, EC3).
- Caches are per person; first word holds without them (NFR2, NFR5).

Objections:

- R1-1 | blocking | No rule removes a dead or slow model server: `load` still counts its speed, and "last server" returns a quarter of sends to a lost zone, first word past 3 s (NFR2, NFR3, EC1). | How a server leaves and rejoins the pool, and the refusal when none remain.
- R1-2 | should-fix | The Dispatcher never says how a standby learns the leader is dead, or how the old one is deposed; two would each grant the whole fleet. | The takeover rule, its time, and how owners ignore a deposed dispatcher.
- R1-3 | should-fix | The simplest rival is missing: no shard owners, each reply's writer appending to its own row conditionally. | Its kill reason; 2.1 million writes a second against 2,560 looks like it.
- R1-4 | should-fix | Five DynamoDB links are dead: `db4b6c8` holds only an archive notice. LLD2 and LLD3 aren't cited in Proposed Solution. | A commit that has the pages (`bfe8e5e` does), and both citations.
- R1-5 | should-fix | No Open Question names the borrowed 56.3% cache hit rate, and "limits change" doesn't answer uncached deploys refusing 5% at the peak (NFR3). | A question on the hit rate, and a deploy fallback.
- R1-6 | should-fix | Connected devices are never counted, though each open app holds `/events` (FR3, FR4). | An estimate of open connections and what it sizes.

Spot-checks:

- Estimates | recomputed | held
- Overload table, four rows | my simulation | held
- Zone-loss recovery | my simulation | held, with dead servers removed by hand
- DeepSeek figures | pinned page | held
- DynamoDB claims | pinned pages | failed (404); text held at `bfe8e5e`
- Redis, Cassandra, vLLM | same | held
- Requirement rows, both scripts | run | held
- Backup window, commit quorum | blocked | unchecked

Verdict: revise

## Round 2

12/30/26 · design_docs/chatgpt/rfc-draft.md

Summary: Round 1's six objections are closed. A dead model server now leaves the pool in 3 s, and the Dispatcher's takeover is fenced and doesn't wait for silent shards. Nothing blocking remains. Two gaps do: the Reply Owner reads a quiet journal as a dead owner, and `/events` can't tell a reconnecting device what it missed.

Derivation, standing from round 1:

- Text is in two zones before it is shown; one fenced owner orders each conversation.
- Endings, checks and shown text are separate offsets.
- Admission reserves token work on working servers only, paid first.
- Added by R1-2 and D3: admission's leader is fenced, and grants on partial state.

Closed: R1-1 to R1-6, all resolved. Regressions: none.

Objections:

- R2-1 | should-fix | Missed in round 1: silence counts as death. A shard with nothing to commit (EC1), or a DynamoDB pause past 4 s, stops answers and gets live owners deposed, restarting every reply at once. | That idle owners still commit, and a claimer backs off when the old owner's entries resume.
- R2-2 | should-fix | Missed in round 1: `/events` has no position, so a device that reconnects, or whose owner died before pushing, keeps showing a cut text or a deleted conversation (EC2, FR4). | How a reconnecting device catches up on cuts and deletions.
- R2-3 | nit | "Takeover takes 7 s, none in a deploy" gives no mechanism for the planned change of leader. | One clause, or drop the claim.

R2-1 isn't blocking: NFR4's minute survives. With a zone lost, commits paused 20 s and all 256 shards deposed, my run of the author's simulation, changed for this, restarts 99% in about 42 s; it leaves out replies that end during the pause.

Spot-checks:

- Fleet, uncached fleet, saving, connections, history | recomputed | held
- 38 times the write units | recomputed, 37.9 | held
- Dead server out in 3 s, leader back in 7 s | recomputed | held
- Zone and leader lost, late shards | author's simulation, rerun | held, 24.1 s and 25.4 s
- Deploy, one shard a second, uncached | same, rerun | held, 0.009% refused
- DynamoDB conditions, consistency, key limit, local index | pages at `bfe8e5e` | held
- Backup window 1 to 35 days | botocore at `f753cbc` | held
- Lock client, no shared clock | pinned README | held
- Requirement rows, both scripts, three drawings | run and looked at | held
- Commit quorum across zones | page not read | unchecked, labeled assumed

Verdict: revise

## Round 3

12/30/26 · design_docs/chatgpt/rfc-draft.md

Summary: The design holds, and round 2's three objections are closed. A live Reply Owner now commits even when idle, and a claimer counts only good reads and looks twice, so a DynamoDB pause no longer deposes everyone at once. Reconnecting devices learn of cuts and deletions by connecting first, then reloading. One overclaim in Failure Modes remains, and three measurements the design already asks for.

Derivation, standing from round 2, unchanged:

- Text is in two zones before it is shown; one fenced owner orders each conversation.
- Endings, checks and shown text are separate offsets.
- Admission is fenced, reserves token work on working servers, paid first.

Closed: R2-1, R2-2, R2-3, all resolved. Regressions in round 1's fixes: none.

Objections:

- R3-1 | nit | Failure Modes says "live owners keep their shards" when DynamoDB slows or stops. Evidence says up to 64 of 256 lose theirs if only journal writes fail. Checkpoint 5 asked for the exception too. | Name the exception, or drop the clause; the body is at 1,500 words exactly.

Spot-checks:

- Pauses of 2 to 20 s depose no live owner; 64 of 256 when only journal writes fail | author's claim model, rerun | held
- Write-once keeps shown text exact through late writes and dropped claims | my own model, 20,000 runs | held, 0 bad
- Zone and leader lost: 109,000 replies, 99% within 29 s | author's simulation, rerun | held
- The same with a 20 s pause at its worst moment, 51.4 s | same, rerun | held
- Late reports added to that pause, which nobody had run | same, extended | 54.8 s if 10 s late, 66.2 s if 20 s late
- Reload after losing a zone's API servers, 940 reads a second a shard | recomputed | held
- Requirement rows, both scripts, the two changed drawings | run and looked at | held
- Commit quorum across zones | page not read | unchecked, labeled assumed

Residual risks:

- Model servers slower than DeepSeek's, or fewer cache hits | Open Question 1's load test; the fleet can't carry the peak (NFR1).
- Commits over 50 ms at p99, or a pause over 20 s after a zone loss | Open Question 2's measurement; gaps pass 200 ms, or recovery passes NFR4's minute.
- A 20 s pause, then dead owners' shards reporting 20 s late | both in one zone loss; 99% takes about 66 s (NFR4).
- The checker can't take 213,000 partial replies a second | its owners' answer to Open Question 3; all sends stop (EC3).

Unaddressed:

- R3-1

Verdict: approve-with-risks

## Editorial check 1

12/30/26 · design_docs/chatgpt/rfc-draft.md

Summary: The author's corrections to the editorial pass keep the design's meaning. Failure Modes now names the one case where a live Reply Owner can lose its shard, which closes R3-1. The Dispatcher's overload figure now says it is a share of capacity, not of sends, which is what the simulation shows. The seven words cut to pay for this change no rule, status code or number.

Closed: R3-1, resolved. The exception matches Evidence and checkpoint 5, and stays inside the sentence the objection named.

Objections: none

Spot-checks:

- Over 90% of capacity accepted at twice the load | Appendix table, recomputed: 96.0%, 93.6%, 98.8% | held
- "Over 90% accepted" misread as sends | recomputed: 47 to 53% of sends | held
- Only journal writes failing costs live owners their shards | Evidence, claim model's exception | held
- Edits beyond the audited rewrite | word diff against `rfc-draft.rewritten.md` | held, only those the entry lists
- Requirement rows verbatim | diff against `requirements.md` | held
- Word budgets, both scripts | run: 1,500 and 300 words, 0 errors, 3 diagrams drawn | held

The one warning, the architecture still being a brief, is for the loop's Close. Round 3's four residual risks stand as written.

Verdict: approve

## Review 1

01/01/27 | design_docs/chatgpt/rfc-draft.md | Focus: the 722-server fleet and its 56.3% hit rate, against per-server, per-person caches (LLD1, NFR5)

Summary: The 722 servers are sized on DeepSeek's 56.3% hit rate, from a disk cache that lasts hours to days and any node reads. Here the cache sits in one server's memory, per person, and the RFC never sizes how long a prefix stays there. Below 56.3% NFR1 fails; below 46.6% the peak exceeds the fleet; with no hits it carries 8,100 sends a second. Admission holds at any rate: refusals stay early, paid first.

Derivation:

- Peak work: 24M prompt and 4.8M written tokens a second (NFR1).
- NFR2 holds "cached or not", so a hit rate must come from this design's own cache, or the fleet is sized without one.
- A hit needs the next send on the server still holding that person's prefix (LLD1, NFR5).
- So the rate follows turn gap, memory per server and affinity breaks, not a shared disk cache.

Objections:

- V1-1 | blocking | Reopens R1-5. The fleet is sized on a hit rate no mechanism here derives: memory per server, how long a prefix survives 21,000 new tokens a second a server, and the turn gap are absent. | Derive the hit rate from per-server residency and affinity breaks, or size the fleet on a derived floor.
- V1-2 | should-fix | The simulation takes "75% return to a server holding 75%" (56.25%) as input and models no eviction, so the peak row's 12,000 accepted restates the assumption. | Model cache capacity and eviction, or label the cached rows as resting on it.
- V1-3 | should-fix | Open Question 1's "the fleet grows" can't act within a day (LLD2), and nothing says what a 40% day does: about 6% of peak sends refused, free first. | State refusals at lower hit rates and the operators' response that day.

Nothing blocking outside the focus.

Strong: Admission by token work, paid first, keeps NFR2 and NFR3 at any hit rate; uncached reads stay under 0.4 s at p99. Only the sizing moves, not the Dispatcher.

Spot-checks:

- 56.3% on-disk hits, 73.7k and 14.8k a node, web, app and API | DeepSeek page at 56d8685 | held
- Those speeds average nodes inside 4- and 18-node units | same | held
- DeepSeek keeps each user's cache apart, on disk, hours to days | DeepSeek API news, 08/02/24 | held
- 722, 1,188 uncached, 8,100/s; break-evens 56.3%, 46.6% | recomputed | held
- Simulation input equals the hit rate | arithmetic; code absent | held
- Both scripts | run: 0 errors, not drawn | held, drawings unchecked

Verdict: does-not-hold

## Review 1 check 1

01/01/27 | design_docs/chatgpt/rfc-draft.md | Focus: V1.1, the answer to V1-1

Summary: V1-1 is closed. The fleet is sized with no cache hits, the only rate the design derives: 1,190 servers, costing 468 more. The 722-server results carry over as bounds. Missed: an Appendix rival is still killed by lost caches, which no longer cost required capacity.

Closed: V1-1, resolved. V1-2 and V1-3, not chosen, are now moot.

Objections:

- V1.1-1 | should-fix | Minor rival "limiting each server's wait" is killed by losing caches and 8,000/s at twice the peak: that is 722's uncached ceiling. On 1,190 it scales near 13,200, over NFR3's 90%. | A kill reason that holds on 1,190 uncached servers, or its real cost.
- V1.1-2 | nit | Evidence calls 213,333 ÷ 1,190 = 180 replies "at 90% of capacity"; 213,333 is full capacity, peak is 161. | Correct the label.

Spot-checks:

- 1,190, 89.9%, 722, 46.6%, 8,100, 21,200, 24,200, 39% | recomputed | held
- "No cache, 90%" row is 1,190's peak per server | recomputed | held
- Zone loss: 8,900 against 8,880/s; 9.4 against 10.8 s | recomputed | held
- 56.3% hit an on-disk cache | DeepSeek raw file at 56d8685 | held
- Diff since pre-V1 | only the sections V1.1 names | held
- Rows verbatim; 1,500 and 300 words; scripts 0 errors | run | held; drawings unchecked, no Chrome

For the lead: `diagrams/architecture.md` still reads ×722; the embedded copy is right.

Verdict: revise

## Review 1 check 2

01/01/27 | design_docs/chatgpt/rfc-draft.md | Focus: V1.2, the answers to V1.1-1 and V1.1-2

Summary: V1.1-1 and V1.1-2 are closed. The per-server-wait rival is now charged its real cost on 1,190 servers: it keeps 1.6% of hits, so it carries only what the fleet carries uncached, level with the chosen rule at no hits. The 180-replies row now says full capacity, 161 at the peak. Both rest on scaling not run, recorded below as risks.

Closed: V1.1-1, resolved. V1.1-2, resolved.

Objections: none.

Spot-checks:

- Rival scaled: 13,270/s, 99% of 8,100, over 12,020 | recomputed | held
- 12,800 against 8,050 is 1.59 times | recomputed | held
- 179 replies at full capacity, 161 at the peak | recomputed | held
- Rival's 1.6% hits and 33% paid refused on 722 | simulation code absent | unchecked
- Diff since pre-V1 | V1.2 touches only the Appendix rival line and two Evidence rows | held
- Scripts; word count | run: 0 errors, 1,500 of 1,500 | held; drawings unchecked, no Chrome

Residual risks:

- 722-server results taken as bounds for 1,190, not rerun | a rerun on 1,190 shows worse read p99 or paid refusals
- Rival's paid refusals on 1,190 unmeasured | measured hits near zero make the two rules level, so paid refusals decide

Unaddressed: none.

For the lead: `diagrams/architecture.md` still reads ×722.

Verdict: approve-with-risks
