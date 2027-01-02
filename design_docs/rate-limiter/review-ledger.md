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

## Review 1

01/01/27 · design_docs/rate-limiter/rfc-draft.md · Focus: a rule that fails after its 10 s trial crashes every gateway server.

Summary: One break sinks the design. A rule that faults after its 10 s trial reaches every gateway process, and each restart reloads it, so the region crash-loops until an operator undoes it. The brief forbids that. The rest of Rule Delivery holds.

Derivation, from the brief alone:

- A fault in the limiter becomes a pass, never an outage (NFR4, NFR5).
- A rule that breaks on a request fails alone, not the process.
- Servers drop a set that hurts them, with no operator (EC3).
- A new process starts on the last rules that worked (EC3).

Objections:

- V1-1 | blocking | Problem Statement, EC3, NFR4, NFR5: a restarted process loads the set in force, the one crashing it, so a late fault crash-loops every server until an operator's undo. | Contain rule faults in the server without an operator, or amend the brief.
- V1-2 | should-fix | The trial sees 3 servers × 10 s, 0.3 s of the region's traffic. A named client at 1 a minute reaches them at 0.5% odds, so named-N paths go untried. | State what the trial can't cover.
- V1-3 | should-fix | Failure Modes omits the mode the Overview says takes the API down; no alert watches crashes; "79 of 100 down" is only in Evidence. | Name it, with size and alert.
- V1-4 | should-fix | An undo in a crash loop needs restarts within 20 s, unmeasured. At 30 s, 41 of 300 undos stopped. | Mark it assumed; measure it in Task 5.
- V1-5 | should-fix | A yes means only "served 10 s". A set that breaks `decide` passes: servers fall back to own counts, up to 100 times a limit. | Say what health a yes needs, or name the gap.

Outside the focus: nothing blocking seen; not rechecked in depth.

Strong: Staged, checked rule sets whose stopped text is outranked. Keep them; add containment under them.

Spot-checks:

- Problem Statement, EC3, NFR4, NFR5 | brief | held
- 79 of 100 down | Evidence row, reasoned | held
- A process starts on the set in force | Rule Delivery, D12 | held
- 35 s, 55 s limit, 20 s to restart | recomputed | held
- Trial covers 0.3 s; 0.5% at 1/min | own arithmetic | held
- Google incident: crash loop, fix "fails open" | cited page | held
- Scripts: 0 errors, 1,495 of 1,500 words | run | held
- Diagrams | no browser, exit 2 | unchecked

Verdict: does-not-hold

## Review 1 check 1

01/01/27 · design_docs/rate-limiter/rfc-draft.md · Focus: V1.1.

Summary: V1-1 is resolved: no crash loop, no operator. But skips never end, so crashes naming the fixed rule end the flood defense for good.

Objections:

- V1.1-1 | blocking | EC1, NFR3: a skip lasts until its version changes; the fixed rule's never does. At the RFC's 33 crashes a day, most servers lose it within days. | End skips, or show EC1 holds without it.
- V1.1-2 | should-fix | "Crash each server once" hides that a timed fault downs all 100 together, 10 to 30 s, against NFR4 and NFR5. | Name the outage and the rows broken.
- V1.1-3 | should-fix | A hung rule keeps its worker; the 1 s mark frees none unless the process ends, and NFR2's 20 ms breaks. | Say a hang ends the process; name the breach.
- V1.1-4 | should-fix | A fault in code spanning a request's rules, its ask or wait, names no rule, so loops as before. | Say what it marks.

Closed: V1-1 resolved.

Spot-checks:

- Skip simulation figures | author's script, rerun | held
- One in 112 days | recomputed | held
- catch_unwind; default unwind | Rust pages | held
- SIGSEGV thread-directed; SIGKILL uncatchable | signal(7) | held
- Only named sections changed | diff | held
- Scripts: 0 errors, 1,500 words | run | held
- Diagrams | exit 2 | unchecked

Verdict: revise

## Review 1 check 2

01/02/27 · design_docs/rate-limiter/rfc-draft.md · Focus: V1.2.

Summary: Check 1's objections are resolved. One named conflict stays: a fault all servers meet at once downs the API 10 to 30 s, against NFR5.

Objections:

- V1.2-1 | should-fix | From V1.1-4's fix: shared-code crashes mark every set rule of a request, so three can stop a rule in force for months, restoring older text, up to once in four days. | Stop only recent versions, or name the revert.
- V1.2-2 | should-fix | A fault too rare to mark three servers a minute keeps crashing them, 12 an hour, once skips end; only Evidence says so. | Name it in the body.

Closed: V1.1-1, V1.1-2, V1.1-3, V1.1-4 resolved.

Spot-checks:

- Skip and rare-fault figures | author's scripts, rerun | held
- Crash and false-stop rates | recomputed | held
- Fixed rule can't be edited | API section | held
- Only named sections changed; scripts 0 errors, 1,500 words | diff, run | held
- Diagrams | exit 2 | unchecked

Escalation: A bad change now stops with no operator, but NFR5 can't hold: the limiter runs in the gateway process, so a crash fails requests in flight, and a fault all servers meet at once downs all 100 for one restart. Either amend NFR5 and the Problem Statement to allow that, or evaluate rules in their own process, at an unmeasured local hop per request.

Verdict: escalate

## Amendment A3 check 1

01/02/27 · design_docs/rate-limiter/rfc-draft.md · Focus: A3.1.

Summary: The amended NFR5 row is in verbatim, only the named sentences changed, and both scripts pass. The one-restart outage and in-flight failures after a trial now read as allowed, and the simulation still shows one crash a server before the stop. One gap: a fault the trial itself catches still fails requests, which the amendment does not excuse, and the RFC no longer names it.

Objections:

- A3.1-1 | should-fix | A fault the trial catches crashes its 3 to 6 first servers and fails their requests in flight; amended NFR5 excuses only faults after the trial, and no conflict is named. | Name trial crashes against NFR5, or report a Brief correction covering them.

Spot-checks:

- NFR5 row matches the amendment | brief, RFC | held
- Only named sections changed | diff against pre-A3 | held
- Scripts: 0 errors, 1,500 of 1,500 words; no dashes, no path:line above the marker | run, grep | held
- One crash a server, all 100 down for a timed fault, stopped in all runs on in-place restarts | author's script, rerun | held
- A hang's held second read as requests in flight | amended row, Rule Delivery | held
- Diagrams | exit 2 | unchecked

Brief: the Problem Statement's "can't take the API down itself" contradicts amended NFR5; the latest amendment wins, but the brief should say so.

Verdict: revise

## Amendment A3 check 2

01/02/27 · design_docs/rate-limiter/rfc-draft.md · Focus: A3.2.

Summary: A3.1-1 is resolved: the RFC names trial crashes, 3 to 6 servers once each, failing requests in flight, against amended NFR5. Only named sections changed; both scripts pass.

Objections:

- A3.2-1 | nit | The new Evidence row leaves the next row's "Same simulation" pointing at a reasoned row. | Name the trial simulation there, or move the row.

Closed: A3.1-1 resolved.

Spot-checks:

- Amended rows verbatim; only named sections changed | brief, diff | held
- Scripts 0 errors, 1,500 words, no dashes or path:line above marker | run, grep | held
- 3, 6 on a dead hand-out machine, 6 in a deploy | Evidence rows | held
- Each crashes once | Rule Delivery | held
- Only faults after the trial excused | brief | held
- Diagrams | exit 2 | unchecked

Residual risks:

- Trial crashes fail requests on 3 to 6 servers, against NFR5 | a faulting set reaches trial.
- Memory kills, build faults, replaced hosts loop until an operator acts, against NFR5 | such a fault in force.

Unaddressed:

- A3.2-1 | nit.

Brief: the Problem Statement still contradicts amended NFR5.

Verdict: approve-with-risks

## Amendment A4 check 1

01/02/27 · design_docs/rate-limiter/rfc-draft.md · Focus: A4.1.

Summary: A4 changes no requirement row, only the brief's Problem Statement sentence. The RFC's Problem Statement now expands it: the limiter must not down the API, except one restart per fault after a trial, citing NFR5, no wider than the brief. Only the named sections changed, both scripts pass, and the brief no longer contradicts amended NFR5. A3.2's residual risks stand as written.

Objections: none.

Closed: the Problem Statement conflict noted under A3.1 and A3.2, resolved by the amendment.

Spot-checks:

- Every FR, NFR, EC row verbatim, amendments applied | brief, RFC | held
- Only Problem Statement, one Evidence row, the log changed | diff against pre-A4 | held
- Expands the brief's sentence, no contradiction, no wider exception | brief, amended NFR5 | held
- 100 servers each passing N is 100 times a limit | recomputed | held
- Scripts: 0 errors, 3 amended-row warnings, 1,500 of 1,500 words | run | held
- No dashes; no path:line above the marker | grep | held
- Diagrams | exit 2 | unchecked

Verdict: approve
