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
