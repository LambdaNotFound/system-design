# Review ledger: Rate Limiter

## Round 1

12/30/26 · design-doc/rate-limiter/design.md

Summary: The counting rule and repeated answers hold. Three promises don't: a flood spread over many endpoints slows other clients, a machine that keeps stalling briefly is never replaced, and good clients are refused when two machines' clocks differ too much.

Derivation, from the brief alone:

- FR1 forces a token bucket of N refilling at N/W, charged only by passes.
- A server may reject only on proof, whatever fails.
- One shard checks all of a client's rules in one step.
- Servers reject floods locally and bound asks per client (EC1).
- Takeover is fenced, inside 10 s (EC2); the last good rules outlive their store (EC3).

Objections:

- R1-1 | blocking | EC1: closing works per rule. Flooding 50 endpoints limited to 10/s each never fills the fixed rule and makes 11,800 asks/s, not 1,800; a third of others' asks there exceed 5 ms (NFR2). | Bound one client's asks across all its rules; simulate a spread flood.
- R1-2 | blocking | EC2, NFR3: a machine silent 2 s in every 20 never moves, though 10% of asks go unanswered; the RFC says 0.5% breaks NFR3. A client at 10,000/s keeps passing 1.4 times FR1's bound. | A takeover line that also catches repeated short stalls.
- R1-3 | blocking | FR1, NFR5: "No good client is refused" needs clocks within 5 ms, which nothing enforces. A new primary 50 ms behind refuses 25 of 1,000 good requests; 1 s behind, 999. | Refusals that stay sound when clocks differ by more than the grace.
- R1-4 | should-fix | Replicas make 15 machines 30, unstated in Estimates. EC2 allows a restart from zero, so an empty standby is simpler, without a kill reason. | State the machine count and why copying wins.
- R1-5 | should-fix | The trial server brings `held`, republished versions and solo retries. Servers already keep the last working set; that simpler rival has no kill reason. | Name the failure only a trial catches, or cut it.
- R1-6 | should-fix | When count memory fills, a new address gets up to 100 times its limit. The body omits it. | Name it in Failure Modes, with an alert.

Spot-checks:

- Estimates and Appendix arithmetic | recomputed | held
- 1,800 asks/s, one rule flooded | own simulation, 1,800 to 2,450 | held
- 1,800 asks/s bounds EC1 | own simulation, 50 endpoints | failed (R1-1)
- Votes, retry, forced takeover, no delay | Valkey specification, command page, source | held
- SET rates; 2 ms target; 1 s resend; blank policy | the four cited pages | held

Verdict: revise
