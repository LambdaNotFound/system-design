# Review ledger: Facebook Post Search

## Round 1

01/01/27 · design-doc/fb-post-search/design.md

Summary: Saved lists, the lowest-floor rule and the delete check hold, and the paging simulation reruns clean.
One promise breaks: a Cassandra search reads from a list's last recorded floor, not its 10,000th post.
For ordinary words that can be hundreds of thousands, too many for 5 seconds.

Derivation:

- Words and pairs are keys, each with a newest and a liked list, in powers of two (FR5, NFR4).
- Likes dedupe and count atomically; only bucket changes reach the index (FR2, EC3).
- Every answer checks for deletes (EC4).
- Results are kept 10 minutes (EC5).
- Long phrases check up to 10,000 candidates (EC1).
- Confirmed data lives in two zones (NFR5).

Objections:

- R1-1 | blocking | Reading upward starts at the recorded floor. A word in 1% of posts adds 360,000 entries an hour: 3.7 s at 10,000 per 100 ms, 86 s after a day (NFR5). New lists have none. | Bound the entries a read meets, both orders; give cutting's interval and load (one pass reads 6.3T).
- R1-2 | should-fix | Cassandra's search load is missing. A lost zone sends it a third of Redis's searches, up to 380,000 entries/s a machine (NFR5). Redis's hit share and eviction are unstated. | Size those reads, zone loss included; say what evicts a term.
- R1-3 | should-fix | A list under 10,000 posts is complete, so `posts` buckets can order it by likes at search time, dropping about half the index. | Adopt this simpler rival, or give its kill reason.
- R1-4 | should-fix | A page's 20 posts spread over eight CockroachDB clusters: one down touches 93% of pages. Failure Modes covers only all down (NFR5). | Say what a page does then.
- R1-5 | should-fix | Ten transactions a second in sequence leave 100 ms per 1,000-row commit. Slower, and the hot post delays every post sharing its Kafka partition (EC3). | State the commit time, and how other posts pass.
- R1-6 | should-fix | Checkpoint 2's edits are absent: `503` for excess long phrases, likes failing without Kafka, `410` as a known miss, 14 TB, the 251M bound, the write-rate question. | Add them.

Spot-checks:

- Estimates, index size | recomputed | held
- 0 missed, 0 repeated | `sim2.py`, 60 of 150 seeds | held
- At most 42,500 deleted places | own simulation, 1% word, first hour: 185,000 | failed (R1-1)
- Lowest floor | derived | held
- Cassandra, CockroachDB, Redis claims | pinned pages | held
- Redis speeds, 315M pairs | none | unchecked
- Rows, scripts, drawings | run | held

Verdict: revise
