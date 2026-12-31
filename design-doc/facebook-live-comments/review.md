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
