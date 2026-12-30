# Review ledger: Uber

## Round 1

12/30/26 · design-doc/uber/design.md

Summary: The promise holds: two unique indexes and an epoch check keep one driver to one ride through a crash. The matching round doesn't. It is sized for a 60 km/h top speed, which a motorway beats; at 80 km/h it needs 1.8 times the lookups. A round that overruns 1 s pairs by guesswork even with a healthy travel-time service, which FR2 forbids.

Derivation:

- One atomic write promises a driver and a ride, across zones, before sending.
- Failover fences the old writer; no driver is free in two cities.
- City batches: the oldest matchable riders, then least drive; pruned lookups must prove the 5%.

Objections:

- R1-1 | blocking | Lookups are sized on a 60 km/h floor, the simulated roads' own minimum pace. An 80 km/h floor on the same roads needs 123,000 matching lookups/s, not 70,000; 100 km/h, 189,000. | A sourced top speed, with lookups, calls and Open Question 3 resized.
- R1-2 | blocking | At 90 ms a call, 1 s fits 11 calls. Longer rounds pair by estimate, unchecked against 5%, though EC3 excuses only a slow or down service: FR2 breaks in shortages. | Keep 5% within NFR2 while the service is healthy; reconcile the 47-call first round.
- R1-3 | should-fix | Pickups within 100 m share lookups, so a price can exceed the pair's true time and void the 5% proof. The simulator snapped pickups to square centres, hiding this. | Bound the error inside 5%, or argue "as known then".
- R1-4 | should-fix | Owners stop 10 s after a renewal up to 3 s old; the store may take 10 s to recover. So a zone loss also stops healthy zones' cities, which the text omits. | Say what a stopped owner does when the store returns.
- R1-5 | should-fix | PostgreSQL loses because failover "must be built", but off-the-shelf tools exist (from memory), and one 16-core primary handles cross-city transactions too. | Steel-man it; name what decides.
- R1-6 | should-fix | Proposed Solution never cites LLD1 or says how callers are identified, though FR5's `404` and `session` rest on it. | One sentence on sign-in, citing LLD1.

Spot-checks:

- 49 lookups, 4.9%, Appendix table | reran `sim4.cpp` | held at 60 km/h
- 80 and 100 km/h floors: 86 and 133 lookups a pair, shortage rounds up to 21 and 35 calls | same program | 49 failed
- Load, takeover arithmetic | recomputed | held
- 5% proof | derived | held for unshared lookups
- Four CockroachDB claims | pinned pages | held
- Rows, scripts | run | held

Verdict: revise
