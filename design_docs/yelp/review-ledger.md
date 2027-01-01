# Review ledger: Yelp

## Round 1

12/29/26 · design_docs/yelp/rfc-draft.md
Summary: Nothing blocks. Ranking, exact totals, late retries and hide ordering all hold.
Six gaps remain. The main one: the RFC never says why it builds a search index instead of querying the database copies it already runs.
It also omits how a closed business leaves search, and what a page does when a copy hangs.

Derivation:
- One record, replicated across zones, fails over (NFR4, NFR5).
- Search and pages read copies fed in commit order (NFR3, NFR5).
- Hidden state outlives deletes, ordered by version, then decision time (FR5, EC4).
- Every write checks a caller-held version (EC1).
- Exact totals; mass hides grouped (EC2).
- Damped rating minus distance, widening (NFR1, NFR2, EC3).

Objections:
- R1-1 | should-fix | Search Index rejects neither simpler rival: a spatial index on the read copies already running, or Lucene replicas that copy finished segments, which avoids the Elasticsearch con. | Reject both with a mechanism or number, or adopt one.
- R1-2 | should-fix | No step or feed rule removes a closed business from the index or returns a reopened one, so search as written still lists it (FR4). | State what the feed does on close and reopen.
- R1-3 | should-fix | Only the primary has a wait limit. A hung or just-lost copy that last looked fresh stalls the pages sent to it (NFR5). | Bound the wait, then try another copy.
- R1-4 | should-fix | Failover rests on a 30-second lease, but nothing says who grants it. Held in one zone, it is a single point of failure (NFR5). | Name the lease holder and how it survives a zone.
- R1-5 | should-fix | The event-log rival is a straw man: a consumer writing reviews and totals in one transaction keeps them equal, and seconds of lag meets NFR3. | Give the con that kills that version.
- R1-6 | should-fix | The hourly saved index appears only in a diagram note and Task 4, without reason or location. | Say what forces it and where it lives, or drop it.

Spot-checks:
- Rows verbatim | requirements.md | held
- NFR2 scores, estimates | recomputed | held
- Dense ranking speed | own simplified probe | held
- Old hides rechecked | own state walk | held
- Commit visibility, ID reuse | PostgreSQL source | held
- Promotion rule | Patroni docs | held
- Slow copy delays writes | Elasticsearch docs | held
- SSD rate | AWS docs | held
- Failover in 45 s | none yet | unchecked
- Scripts: 0 errors; 1,499 words | run | held

Verdict: revise

## Round 2

12/29/26 · design_docs/yelp/rfc-draft.md
Summary: The design is ready. All six round 1 gaps are closed, and nothing new breaks a requirement.
Closed businesses now leave search in the same swap that applies other changes, a hung copy costs a page 100 ms before another is asked, and three lock servers survive a zone.
The new path, starting search from a database copy while the primary is down, is sound because the server loads everything again once the primary returns.
What remains is measurement: real ranking speed and failover time are assumed, and Open Questions 1 and 2 say so.

Derivation, standing from round 1 and unchanged:
- One record, replicated across zones, fails over (NFR4, NFR5).
- Search and pages read copies fed in commit order (NFR3, NFR5).
- Hidden state outlives deletes, ordered by version, then decision time (FR5, EC4).
- Every write checks a caller-held version (EC1).
- Exact totals; mass hides grouped (EC2).
- Damped rating minus distance, widening (NFR1, NFR2, EC3).

Objections: none.

Closed from round 1:
- R1-1 | resolved | both rivals are answered, with a cost and an extra failover.
- R1-2 | resolved | the feed drops closed businesses and adds back reopened ones.
- R1-3 | resolved | a second copy is asked after 100 ms, for up to 1 s, which fits EC2's page.
- R1-4 | resolved | a majority of three lock servers grants the lease.
- R1-5 | resolved | the stronger rival loses on confirming saves it later drops.
- R1-6 | resolved | the saved index is gone.

Spot-checks:
- Rows verbatim, both amendments included | requirements.md | held
- NFR2 scores, all four estimates, second-read load | recomputed | held
- Reloading after a copy start misses nothing; following on does | own model, 20,000 runs: 0 and 5,752 mismatches | held
- A copy's snapshot omits running transactions | PostgreSQL source | held
- Copies can be ahead of the promoted standby | PostgreSQL source | held
- A new lock leader restarts the lease | etcd source | held
- Losing the lock majority stops the primary | Patroni FAQ | held
- 0.2 µs a row | PostgreSQL manual | held
- Lucene replicas, crashed writer left out | Yelp's Nrtsearch post | held
- CockroachDB stale reads cover one row | concepts/follower-reads.md | held
- Failover in 50 s; processor cost of own-review reads | none yet | unchecked, Task 2 measures both
- Scripts: 0 errors; 1,497 words, Appendix 300; both diagrams viewed | run | held

Verdict: approve
