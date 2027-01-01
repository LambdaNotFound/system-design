# Review ledger: url-shortener

## Round 1

12/29/26 · Design: `design_docs/url-shortener/rfc-draft.md`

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

12/29/26 · Design: `design_docs/url-shortener/rfc-draft.md`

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

## Round 3

12/29/26 · Design: `design_docs/url-shortener/rfc-draft.md`

Summary:
All four round 2 objections are answered. Counting opens a second stops ordinary links from spilling, the proxies are sized, and the 99.99% budget adds up with 37 s to spare.
The one-code-per-URL argument is unchanged and still holds.
Two questions have no answer. A lost zone comes back with eight empty caches at once, which can overload the table.
And nothing says why a CDN, the usual home for permanent redirects, isn't used; rounds 1 and 2 should have asked.

Derivation (carried from round 1):
One code per URL and one URL per code each need a unique key and an atomic write.
A keyed hash of the URL needs one key only, with a probe for about 1.2 million collisions.
"Not found" may come only from an authoritative read, never a lagging replica or negative cache.
Writes commit across zones; rows never change, so found links cache without invalidation.
Minimum parts: Rust service, one replicated table, a cache.

Objections:
R3-1 | should-fix | A zone returning with eight empty caches sends the table about 242,000 reads/s, over the 136,000 it absorbs. Restarting servers one at a time can't help: one server can't carry a zone's 193,000/s (NFR4). | Say how a zone rejoins: warm the table for that load, or return its traffic gradually.
R3-2 | should-fix | No CDN is considered, though permanent `301`s suit one, it might replace the proxies and most cache memory, and scoping left the edge cache to this design. | Reject it on its real cost, or adopt it.
R3-3 | nit | The Overview meets NFR4 "only if" caches answer 90% of opens; Open Question 1 says the budget holds down to 88%. | Use one threshold.

Closed: R2-1, R2-2, R2-3, R2-4, all resolved. Round 1's six stay closed.

Spot-checks:
Rate-based spilling spills nothing, zone lost included | own simulation, 300 placements, fullest server 43,300/s | held
Managed HTTP balancer can't hash a path; its path rules are case-sensitive | AWS pages | held
Managed TCP balancer: flow hash, healthy targets only | AWS page | held
99.99% a month, credits only | DynamoDB SLA | held
Lost Redis primary is replaced by its replica | Redis specification | held
Double the previous peak | AWS on-demand page | held
R3-1's load: 193,333 + 38,667 + 10,000 | computed; a skew model stays over the limit for 1 to 42 minutes | held
222 s, 37 s, 88%, 52 GB, 83%, 36,900/s | recomputed | held
Requirement rows, scripts, both diagrams, 1,497 words, Appendix 299 | run | held

Verdict: revise

## Round 4

12/29/26 · Design: `design_docs/url-shortener/rfc-draft.md`

Summary:
All three round 3 objections are answered, and nothing new breaks a requirement.
The table is now warmed ahead for every open at once, so a returning zone, or a whole fleet with empty caches, stays within what it serves.
A CDN is rejected on its fees and its 99.9% commitment, and the hit rate that 99.99% opens needs is 88% throughout.
One code per URL still holds through races, crashes and a key change.
What remains is unmeasured: the design names its assumptions, and Task 5 tests the hit rate and read times.

Derivation (carried from round 1):
One code per URL and one URL per code each need a unique key and an atomic write.
A keyed hash of the URL needs one key only, with a probe for about 1.2 million collisions.
"Not found" may come only from an authoritative read, never a lagging replica or negative cache.
Writes commit across zones; rows never change, so found links cache without invalidation.
Minimum parts: Rust service, one replicated table, a cache.

Objections: none

Closed: R3-1, R3-2, R3-3, all resolved. Rounds 1 and 2 stay closed.

Spot-checks:
Warming sets what a table serves instantly, up to its quota, and can't be lowered | DynamoDB warm throughput page | held
Warming fee, one-time: 578,000 × $0.00013 = $75 | DynamoDB pricing page, recomputed | held
CDN fee: 300 billion × $0.01 per 10,000 = $300,000 | CloudFront pricing page, recomputed | held
CDN commits to 99.9%, the managed balancer across zones to 99.99% | both SLA pages | held
`no-store` with a zero minimum lifetime stops shared CDN replies | CloudFront custom origin page | held
Cassandra's atomic insert pays for Paxos | Cassandra page; "several rounds" is from memory and labeled so | held
242,000/s, 136,000/s, 88%, 222 s | recomputed | held
Requirement rows, IDs, scripts, both diagrams, 1,499 words, Appendix 300 | run | held

Residual risks:
- NFR4 fails if caches answer under 88% of opens, or over 0.05% of store reads run late | Task 5's load test
- A returning zone overloads the table if AWS grants a read quota under 242,000/s; the default is 40,000/s | the quota request, before Task 3
- Opens miss 99.99% in a month when the store is down over about 15 minutes, all spare budget included | a store outage like October 2025's

Unaddressed: none

Verdict: approve-with-risks
