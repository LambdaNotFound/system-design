# Review ledger: url-shortener

## Round 1

12/29/26 · Design: `design-doc/url-shortener/design.md`

Summary:
The core holds: a keyed hash and one atomic insert give each URL one code through races, crashes and collisions, and strong reads keep "not found" honest.
No requirement breaks outright. The weak part is 99.99% opens, which assumes a 90% cache hit rate that per-server caches may not reach.
A leaked hash key has no answer, and one rival is rejected unfairly.

Derivation:
One code per URL and one URL per code each need a unique key and an atomic write.
A keyed hash of the URL needs one key only, with a probe for about 1.2 million collisions.
"Not found" may come only from an authoritative read, never a lagging replica or negative cache.
Writes commit across zones; rows never change, so found links cache without invalidation.
Minimum parts: Rust service, one replicated table, a cache.

Objections:
R1-1 | should-fix | Each of 21 private caches must miss a link once. If 20% of links draw 80% of opens, even unlimited memory gives 84% hits, not 90%; no cache size is stated. | State the skew and memory that give 90%, or share misses between servers.
R1-2 | should-fix | NFR4's budget is spent twice: 43 minutes of store outage and 0.1% slow store reads each use all 259 s. | Split one budget across the causes.
R1-3 | should-fix | The 400-read cap isn't "twice the worst case": a cold server's 27,600 opens/s × 40 ms is up to 1,104 reads, so it can shed real opens. | Size the cap for a cold server, or warm it first.
R1-4 | should-fix | A leaked key can't be replaced without second codes (FR3), and leaves the plain hash rejected under NFR5. Only key loss is covered. | Answer a leak, or make it an Open Question.
R1-5 | should-fix | Random codes need no transaction: insert hash to code, then the code row, and retries finish a half-done pair. That costs 2 write units, not 4. | Reject that version instead.
R1-6 | should-fix | Open Question 2 lets the fleet grow, but read spacing holds to 30 servers. At 45, one misprinted code draws 4,500 reads/s, over 3,000 (EC3). | Tie spacing to fleet size.

Spot-checks:
Strong reads; refused insert returns the row | AWS pages | held
Claims on one code are ordered | AWS "Conditional writes"; cited table covers only transactions | held
Two-zone quorum | USENIX paper | held
Per-key limits | AWS partition keys | held
Doubling, October 2025 outage | AWS pages | held
Arithmetic | recomputed | held
Requirement rows, scripts, 1,479 words | run | held

Verdict: revise

## Round 2

12/29/26 · Design: `design-doc/url-shortener/design.md`

Summary:
All six round 1 objections are answered, and the one-code-per-URL argument still holds, now through a key change too.
The weak spot is the hit-rate fix. The 25% overflow rule counts requests in flight, which are few per server, so ordinary links overflow too and gain extra copies.
That costs hits, and the 99.99% budget has 2 s to spare.
The load balancers are neither sized nor given a failure answer.

Derivation (carried from round 1):
One code per URL and one URL per code each need a unique key and an atomic write.
A keyed hash of the URL needs one key only, with a probe for about 1.2 million collisions.
"Not found" may come only from an authoritative read, never a lagging replica or negative cache.
Writes commit across zones; rows never change, so found links cache without invalidation.
Minimum parts: Rust service, one replicated table, a cache.

Objections:
R2-1 | should-fix | With 4 to 8 balancers a zone, the 25% rule spills 12 to 21% of opens. First-open misses reach 6 to 7%, not 3%; at 14% total misses, the 259 s budget needs 348 s. | Spill only near a server's capacity, or restate the hit rate and budget with spills.
R2-2 | should-fix | Every open now needs a balancer that routes by code. AWS's managed one can't, so the team runs that tier, yet nothing sizes it or covers its failure (NFR4). | Size it, and say what losing a balancer does.
R2-3 | should-fix | Redis is rejected as if all of it fails at once. A sharded, replicated Redis loses one shard's share, and the chosen caches can go cold too. | Reject the sharded form, on its real cost.
R2-4 | nit | The store's 99.95% within 40 ms is unmeasured and takes 149 s of the budget, but Open Question 1 asks only about caches. | Name it as assumed in Open Question 1.

Closed: R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, all resolved. R2-1 is a new flaw in R1-1's fix.

Spot-checks:
Spills copy only the hottest links | simulation, 1 ms hits and 5 ms misses assumed | failed
Overflow bound counts concurrent requests | HAProxy manual | held
Removing a server moves 1/N | Envoy page | held
Doubling, 100 B overhead, latest-version check, October 2025 outage | AWS pages | held
76%, 83%, 3 in 100, failure budget, cache, storage, spacing | recomputed | held
No second code across a key change | own simulation, 3,000 runs | held
Requirement rows, scripts, both diagrams, 1,497 words | run | held

Verdict: revise
