# Review ledger: Yelp

## Round 1

12/29/26 · design-doc/yelp/design.md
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
- Rows verbatim | requirement.md | held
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
