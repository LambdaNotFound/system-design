# Review ledger: Rate Limiter

## Round 1

12/30/26 · design_docs/rate-limiter/rfc-draft.md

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

## Round 2

12/31/26 · design_docs/rate-limiter/rfc-draft.md

Summary: Round 1's three breaks are fixed: spread floods, repeated stalls and clock differences. One promise still fails: when a zone's five machines all turn somewhat slow, none moves and the API stays too slow.

Derivation, carried; the amendment adds the last line:

- A bucket charged only by passes; refusals only on proof (FR1).
- One shard checks all rules; asks are bounded per client (EC1).
- Takeover inside 10 s (EC2); good rules outlive their store (EC3).
- A wait covers every rule the request matches (FR5).

Objections:

- R2-1 | blocking | EC2, NFR2, missed in round 1 and critical: the 10% line is sized for one machine. A slow zone's five, each 8% late, make 2.7% of requests late against 1%, and nothing moves. | A takeover line that also holds for a slow zone.
- R2-2 | should-fix | Over 23 µs an ask, a flooded machine passes 100% (EC1). The cited 13 µs is one bare SET; an ask updates four counts and an answer. "Whatever the machines" is also wrong. | Size with margin, state the 23 µs, correct the fallback.
- R2-3 | should-fix | FR4: "35 s, or up to 55" omits what Evidence shows: an overlapping deploy stops 2% to 42% of good changes, and an undo refused during another trial takes 85 s. | Name both, and what the operator does.
- R2-4 | should-fix | Reopens R1-5: the trial is back, but the RFC names no failure only it catches, nor why checking, then sending to all in 10 s, loses. | A kill reason for that rival.
- R2-5 | should-fix | NFR3: planned restarts, a new function or added machines also zero counts, with no failure to excuse it: 100 an hour becomes 200. | Say how planned work keeps counts, or an Open Question.
- R2-6 | nit | "Still gets N per V" ignores pauses: beside a 400,000/s flood, a 1/s rule asked 1.05 times a second passes 0.24 N, within EC4 only by its exception. | Qualify it.

Spot-checks:

- Scripts, length, requirement rows, diagrams | run and viewed | held
- 10,100 asks/s at most | own simulation, 10,014 | held
- Flood starts hold at 5 µs | own simulation | held
- More machines don't help at 10 µs | same, others' load halved: 0 of 80 broke | failed (R2-2)
- A slow zone moves | own simulation, 4% to 9% late: never | failed (R2-1)
- Votes, retry, no delay | Valkey specification, source | held
- SET rates, estimates | benchmark page, recomputed | held

Verdict: revise

## Round 3

12/31/26 · design_docs/rate-limiter/rfc-draft.md

Summary: Round 2's six objections are answered: a slow zone now moves, and planned work is bounded. One thing blocks: the 20 µs an ask that sizes the 24 machines cites a benchmark that never runs a script. Two failure answers are missing: what stops counts bouncing between partners, and what a second lost zone costs.

Derivation, carried; the 12/31/26 amendment adds the last line:

- A bucket charged only by passes; refusals only on proof (FR1).
- One shard checks all rules; asks are bounded per client (EC1).
- Takeover inside 10 s (EC2); good rules outlive their store (EC3).
- A wait covers every rule the request matches (FR5).
- Planned work empties counts one machine at a time, at most hourly for any client (EC2).

Objections:

- R3-1 | blocking | EC1, NFR1, from R2-2's fix: Evidence builds 20 µs on "a script that does one SET, 14.3 µs". That benchmark runs `SCRIPT LOAD`, which stores a script without executing it, so no source supports the machine count. | A figure for an executed script, or say none exists and justify the margin.
- R3-2 | should-fix | EC2: nothing limits a second takeover. If the cause follows the clients, such as costly load, the partner turns bad too and counts bounce back, each time with a fresh allowance; EC2 allows one. | Say what stops or limits a repeat within the hour.
- R3-3 | should-fix | NFR5, EC2: "another failure needs an operator" hides the size. After a zone returns, losing another leaves 12 of 13 votes and stops all shared counts; the tool's one-hour rule can prolong that exposure. | State the effect and duration in Failure Modes.
- R3-4 | nit | "A zone moves when 2% late" assumes its gateways are healthy. At 1.8% late in both directions, 1.2% of requests are late and nothing moves. | Qualify it.

Closed: R2-1, R2-3, R2-4, R2-5, R2-6 resolved; R2-2 resolved but for its source (R3-1).

Spot-checks:

- Scripts, length, requirement rows, diagrams | run and viewed | held
- 20 µs an ask | Valkey benchmark and `SCRIPT LOAD` pages | failed (R3-1)
- Zone moves at 2%, one machine at 12% | own simulation | held
- Flood starts hold at 25 µs | own simulation, 0 of 160 broke | held
- Votes, forced takeover, no delay | specification, command page, source | held
- Several instances a machine; atomic functions | FAQ, functions page | held
- 2 ms between zones; blank policy fields | Azure and Google pages | held
- Estimates and Appendix arithmetic | recomputed | held

Verdict: revise

## Round 4

12/31/26 · design_docs/rate-limiter/rfc-draft.md

Summary: Nothing blocks. Round 3's four objections are answered: the machine count now rests on an estimate that says it is unmeasured, counts no longer bounce between slow partners, and the cost of losing a second zone is stated. One gap comes from the new limit on moves: the RFC doesn't say what clients get while a slow partner is held in place.

Derivation, carried unchanged; no amendment since round 3:

- A bucket charged only by passes; refusals only on proof (FR1).
- One shard checks all rules; asks are bounded per client (EC1).
- Takeover inside 10 s (EC2); good rules outlive their store (EC3).
- A wait covers every rule the request matches (FR5).
- Planned work empties counts one machine at a time, at most hourly for any client (EC2).

Objections:

- R4-1 | should-fix | EC2, NFR2, from R3-2's fix: a partner that also turns slow keeps its clients for the rest of the hour, late or counted by each server alone. Only Evidence, which isn't published, says so. | State the effect, the way out, and that the alert reports a held move.
- R4-2 | nit | "About 10 minutes after the first zone returns" rests on two moves of five minutes each, started at once. Evidence calls that assumed; the RFC states it as fact. | Mark it assumed.

Closed: R3-1, R3-2, R3-3, R3-4 resolved.

Spot-checks:

- Scripts, length, requirement rows, diagrams | run and viewed | held
- 5.7 µs for an executed five-command script | Redis issue 10981 | held
- 11 µs a message; `SCRIPT LOAD` runs nothing | Valkey benchmark and command pages | held
- Machines at 20, 25, 30 and 40 µs | recomputed: 24, 34, 48, 93 | held
- Slowness moves counts once an hour | own simulation: 1,420 moves in two hours without the limit, 2 with it | held
- A single slow, stalling or dead machine moves as before | same, also after planned work | held
- Zone moves at 2%, one machine at 12%; NFR2 breaks from 1.4% both ways | own simulation | held
- One move home from each zone restores 13 votes | every order counted: 2, 11, 11 | held
- Majority votes; forced takeover | Valkey specification and command page | held

Verdict: revise

## Round 5

12/31/26 · design_docs/rate-limiter/rfc-draft.md

Summary: Nothing blocks and nothing stays open. Round 4's two objections are answered: the RFC now says what clients get while a slow partner is held in place, how an operator ends it, and that the alert reports it. The counting rule, the flood defense, the takeover and the rule trial read as they did when earlier rounds tested them. The machine count and the 5 ms still rest on times nobody has measured; the RFC says so and measures them in its second task.

Derivation, carried unchanged; no amendment since round 3:

- A bucket charged only by passes; refusals only on proof (FR1).
- One shard checks all rules; asks are bounded per client (EC1).
- Takeover inside 10 s (EC2); good rules outlive their store (EC3).
- A wait covers every rule the request matches (FR5).
- Planned work empties counts one machine at a time, at most hourly for any client (EC2).

Objections: none.

Closed: R4-1, R4-2 resolved. No earlier blocking objection has reopened: the text that closed each is unchanged, but for wording.

Spot-checks:

- Scripts, length (1,481 words, Appendix 288), all 14 requirement rows | run, compared | held
- The one diagram that changed since round 4 | viewed | held
- A held move ends when the operator acts; moving a load that slows both partners only repeats | own simulation: 306 bad seconds against 2,406; 30 moves in 2.5 hours | held
- A fully slow partner makes 4.2% of requests late | recomputed; 4.7% with a normal day's 0.5% elsewhere | held
- Votes after a lost zone: 12, then 13 once two have moved home | recounted | held
- Majority votes, 4 s for a lost round, old primary returns as a replica | Valkey specification | held
- A forced takeover needs votes, not the primary | Valkey command page | held
- 5.7 µs for an executed five-command script | Redis issue 10981, 176,460 a second | held
- 2 ms between zones; blank policy fields | Azure and Google pages | held
- 24 machines at 20 µs, 34 at 25, 48 at 30; second asks at 24 µs; 150 s to fill 1 GB | recomputed | held

Reconciled: each line of the derivation has its mechanism in the RFC, and no component lacks a requirement that forces it.

Verdict: approve
