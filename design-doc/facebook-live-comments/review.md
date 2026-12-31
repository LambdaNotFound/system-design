# Review ledger: Facebook Live Comments

## Round 1

12/31/26 · design-doc/facebook-live-comments/design.md

Summary: The design doesn't survive its own flood. By its own figures, rounds can't commit 80,000 comments a second, and the index that stops duplicate posts starts each broadcast in one place, so confirmations pass EC1's 2 seconds. The removal proof (beats, echoes, hiding), the takeover fence and the picking rule hold.

Derivation:

- Confirmed means a two-zone write; a flood must spread over partitions, yet keep FR4's order.
- One picker per broadcast records its picks, so failover changes nothing.
- Fan-out is one stream per gateway; friends route by the author's list (40,000/s, LLD2).
- A phone's freshness must prove the whole chain to the store (EC2).
- A lost zone moves 200,000 people/s, above LLD2, so held block lists must survive it.

Objections:

R1-1 | blocking | Rounds can't keep up in EC1: 20,000 comments per 400 ms is 50,000/s against 80,000/s. During one commit 32,000 more arrive, so rounds grow and confirmations pass 2 s. | Commit above 80,000/s, then rework the 800 ms sum.
R1-2 | blocking | The unique index on `broadcast_id, author, request_id` can start a flood in one range, on three machines: 24,000 rows/s at 250 a vCPU, against 80,000 (EC1). Load splitting follows, unbounded. | Spread it before the flood, keeping resend and per-person lookups, or measure splitting.
R1-3 | should-fix | `join` says which own comments were removed, yet joins "read no store" and gateways keep a minute of removals. A lost zone sends millions of these. | Name who answers, from what data, at what load.
R1-4 | should-fix | The store is sized for writes only. NFR5's 50,000 pages/s read 2.5 million comments/s and appear in no estimate. | Add reads to the sizing.
R1-5 | should-fix | Beats belong to a server, not a broadcast. If one loop hangs while its server beats, nobody takes over, and nobody can post or remove there. | Say how a stuck loop is detected and moved.
R1-6 | should-fix | Kafka's con is a straw man: its advocate marks the page row before confirming a removal, as this RFC does. | Answer that version.

Spot-checks:

- 317,500 rows/s, 60 machines | recomputed | held
- 63, 158 cores | recomputed | held
- Bursts confirm within 800 ms | recomputed | failed, R1-1
- Stalls of 2 to 7 s | `config.go` | held
- A hash spreads keys | CockroachDB docs | held
- Load splitting has no time bound | CockroachDB docs | held
- Two-of-three proof | derived | held
- Simulations, probes | scripts not kept | unchecked
- Rows, length, both scripts | run | held

Verdict: revise

## Round 2

12/31/26 · design-doc/facebook-live-comments/design.md

Summary: All six round 1 objections are closed, and nothing blocking is open. Comments now reach the store in overlapping batches, so a flood confirms in about 1.1 seconds on assumed store speeds, and a new owner keeps what landed. The removal proof survives the new stuck-loop hand-over. Two questions remain: who removes a comment once the broadcast has ended, and what stops a flood's backlog from slowing everyone else.

Derivation (carried forward, unchanged):

- Confirmed means a two-zone write; a flood must spread over partitions, yet keep FR4's order.
- One picker per broadcast records its picks, so failover changes nothing.
- Fan-out is one stream per gateway; friends route by the author's list.
- A phone's freshness must prove the whole chain to the store (EC2).
- A lost zone's viewers must bring their block lists with them.

Closed: R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, all resolved.

Objections:

R2-1 | should-fix | Missed in round 1: nothing says who records a removal after the end (FR5). If ended broadcasts keep an owner, they pile up daily, and takeover's 2 s covers only 6,700 a server. | Say who owns an ended broadcast and who marks its removals.
R2-2 | should-fix | After a 7 s stall, a flood's 560,000 waiting comments go 256 batches at once, up to 1.28 million rows/s against the store's 576,000. Every other broadcast slows for about 6 s (NFR1). | Bound the catch-up, or rank it below other broadcasts' rounds, without a new component.
R2-3 | nit | "EC1 holds while none takes over 1.6 s (Appendix)": the Appendix never mentions 1.6 s. | Put the figure there, or drop the pointer.
R2-4 | nit | LLD1 and LLD3 are honored but cited only under Out of Scope. | Cite both in Proposed Solution.

Spot-checks:

- 72 machines, 26 for small broadcasts | recomputed | held
- 0.46 s at 10,000/s | own simulation: 0.44 to 0.46 | held, on assumed store times
- 1.1 s in a burst | own simulation: 1.11 | held, same assumption
- Busiest machine 3,750 index rows/s | own draws | held
- Separate column families don't conflict | CockroachDB docs | held
- 5,807 hand-overs, none broken; 51 without the notice | author's model rerun | held
- One open transaction a producer | `KafkaProducer.java` | held
- 250 and 625 a vCPU | `news-feed/design.md`; vendor page not opened | held
- Three key reads a page | author's guess, Task 6 | unchecked
- Rows verbatim, 1,500 words, both scripts | run | held

Verdict: revise

## Round 3

12/31/26 · design-doc/facebook-live-comments/design.md

Summary: All round 2 objections are closed, and nothing blocking is open. Clearing an ended broadcast's owner stops the pile-up, and ranking the store's work protects the small broadcasts. It doesn't protect the biggest one, whose comments travel in the same class as a flood's backlog, so the design's "slows nobody else" is too strong. One narrow gap at the end of a broadcast, and one known near-miss missing from the RFC, also remain.

Derivation (carried forward, unchanged):

- Confirmed means a two-zone write; a flood must spread over partitions, yet keep FR4's order.
- One picker per broadcast records its picks, so failover changes nothing.
- Fan-out is one stream per gateway; friends route by the author's list.
- A phone's freshness must prove the whole chain to the store (EC2).
- A lost zone's viewers must bring their block lists with them.

Closed: R2-1, R2-2, R2-3, R2-4, all resolved; R3-1 is what R2-2's fix leaves.

Objections:

R3-1 | should-fix | At 10,000/s the biggest broadcast always uses batches, ranked equal to a flood's. When the flood's own server dies and 560,000 posts return, the biggest's batches take 1.3 s for 4 s (NFR1, NFR2). | Rank only comments above a broadcast's NFR1 rate below others, or narrow the claim.
R3-2 | should-fix | If the owner dies before sending `ended`, gateways still answer joins from memory. A comment already removed through a page server then shows, and `ended` stops the checking, so it stays (FR5, NFR3). | Reload what was joined from memory when `ended` arrives late.
R3-3 | should-fix | A store machine lost in a flood stops its picks for 9.7 + 0.1 + 0.3 = 10.1 s, past NFR4's 10. Only Evidence says so, though `loop.md` D4 asked for it in Failure Modes. | State it in Failure Modes.

Spot-checks:

- Priorities, earliest transaction first within one | CockroachDB docs | held
- First class can take everything | CockroachDB docs | held
- 1.28 million against 576,000 rows/s | recomputed | held
- Equal ranking costs others 1.6 s | own queue model: 1.3 | held
- "Slows nobody else" | own queue model, biggest's batches added | failed, R3-1
- Young comments land 2.5 to 3.0 s after a stall | own model: 1.8, ideal spread | held
- 160 vCPUs of own-comment reads, 1,670 in all | recomputed | held
- No removal lost at the end | walked through | failed, R3-2
- Rows verbatim, 1,497 words, both scripts | run | held

Verdict: revise
