# Review ledger: Distributed Cache

## Round 1

12/31/26 · rfc-draft.md

Summary: The copies, leases, late-store refusal and dark-time bound hold. The referees' own upkeep breaks:

- While a referee's seat moves, a cut-off zone can keep serving deleted values.
- A crashed referee is never replaced, so a later zone loss silences the whole cache.

Derivation, from the brief alone:

- A change is confirmed once every copy that may answer has it or has lost that right (NFR3).
- The right is a lease under 1 s from a majority no zone holds alone (EC3).
- Values live in two zones (NFR2).
- One owner per key orders changes and issues fetch permits that any change voids (FR3, EC4).
- Hot values spread under the same lease (EC1).

Objections:

- R1-1 | blocking | While a seat moves within zone A, it holds two referees. Cut off then, its copies get two yeses while B and C commit map 8 and confirm deletes (FR4, NFR3, EC3). | Yeses that overlap every map commit, during a seat move too.
- R1-2 | blocking | Only a restarting referee hands over its seat. If one dies and a zone is lost over 10 minutes later, one referee remains and every copy falls silent (NFR4). | A dead referee's seat refilled within 10 minutes, without an operator.
- R1-3 | should-fix | Open Question 3's fallback can't rescue NFR1: with copies in two of three zones, a third of callers still cross zones, and 1% may be late. | A fallback that meets NFR1, with its memory cost.
- R1-4 | should-fix | The data model shows no entry. The body omits that reads check lifetimes (FR2) and that backups keep a deleted key's number, without which an overtaken refill revives it (NFR3). | An entry sketch with both.
- R1-5 | should-fix | Failure Modes omits the hot key, a late machine and one lost referee, gives no zone recovery, and measures neither single-copy partitions nor live referees. | Those modes, recovery and metrics.
- R1-6 | nit | At 40,000 callers the hot key's 83,000 calls a second plus the average load pass the assumed 100,000; holding copies stops winning nearer 30,000. | A corrected crossover.

Spot-checks:

- Two yeses overlap every commit | enumerated | failed in a seat move (R1-1)
- 1.9 times normal reads | 1 + 2.8/3 | held
- 4% of calls, 108 minutes | recomputed | held
- Joint majorities | Raft, section 6 | held
- Renewals need etcd's leader | pinned source | held
- `copy`, `fleet` | not in the repository | unchecked

Verdict: revise

## Round 2

12/31/26 · rfc-draft.md

Summary: All six round 1 objections are closed, and nothing blocking is open.

- The new seat rule holds: in my own search, a removed copy never kept two matching yeses through three seat moves.
- Two sentences about referees need a fix. One doesn't say who must find a referee silent; read one way, a cut between two zones takes a whole zone down. The other omits a known FR4 exception.

Derivation, carried from round 1; the brief is unchanged since:

- A change is confirmed once every copy that may answer has it or has lost that right (NFR3).
- The right is a lease under 1 s from a majority no zone holds alone, during any repair of that majority too (EC3).
- Values live in two zones (NFR2).
- One owner per key orders changes and issues fetch permits that any change voids (FR3, EC4).
- Hot values spread under the same lease (EC1).

Closed: R1-1 to R1-6, all resolved.

Objections:

- R2-1 | should-fix | "When one falls silent" doesn't say to whom. If leader B alone judges, an A-B cut moves A's seat: A and C name different threes, silencing zone A's copies, against Open Question 5. | Both other referees must find it silent, as Evidence assumes.
- R2-2 | should-fix | Losing a machine in the milliseconds of a planned seat move can silence every copy for up to 0.6 s, breaking FR4 and NFR4's 2%. Checkpoint 7 accepted this; the body omits it. | State the exception under "A referee is lost".
- R2-3 | nit | An overwrite passes an older refill, then is dropped or expires before that refill arrives: the backup has no number to compare and stores the old value (NFR3). | Keep the number for dropped and expired entries too.

Spot-checks:

- No two matching yeses after a commit | own random search, 300,000 runs, up to three moves | held; both weaker rules failed, as Evidence says
- Hot key table and crossover; 600 machines; 1.93 times normal reads; 4% of calls | recomputed | held
- etcd's 1,000 ms election; Redis Cluster's lost writes; 64 GB machines, 15 Gbit/s | pages read | held
- NFR4 and EC5 match the amendments | compared by script | held
- `copy`, `fleet`, `hot` | not in the repository | unchecked

Risks that will remain:

- Committing and spreading a map takes over 1.2 s: a lost zone then passes twice normal reads (NFR2).
- Over 1% of cross-zone reads take 2 ms or more: 600 machines, so measure before buying any. Over 30%, misses alone break NFR1.

Verdict: revise

## Round 3

12/31/26 · rfc-draft.md

Summary: The design passes. All three round 2 objections are closed, round 1's stay closed, and nothing blocking is open.

- A cut between two zones no longer moves a referee's seat, so both zones' copies keep their leases.
- A backup now remembers dropped and expired values too, so a late refill can't bring an old one back.
- Still unmeasured: the time to spread a map, and the delay between zones.

Derivation, carried from round 2; the brief is unchanged since:

- A change is confirmed once every copy that may answer has it or has lost that right (NFR3).
- The right is a lease under 1 s from a majority no zone holds alone, during any repair of that majority too (EC3).
- Values live in two zones (NFR2).
- One owner per key orders changes and issues fetch permits that any change voids (FR3, EC4).
- Hot values spread under the same lease (EC1).

Closed: R2-1 to R2-3, resolved.

Objections:

- R3-1 | nit | A referee that still talks to the other two but no longer answers cache machines keeps its seat under the new wording. A zone lost later leaves copies one yes, silencing the cache (NFR4). | "Live referees" counts the yeses copies receive.

Spot-checks:

- Both others must find a referee silent | own enumeration of an A-B cut, either leader | held; if leader B judges alone, zone A falls silent
- Backups keep numbers of dropped and expired values | own model, 200,000 runs | held; with deletes alone marked, old values returned
- 0.6 s of silence; 2,260 numbers a machine; 1.93 times normal reads; 4% of calls | recomputed | held
- PacificA's leases, versioned map and resigning primaries | paper, sections 2.1 to 2.3 | held
- Memcache tokens; Redis's sampled eviction | paper, section 3.2.1; page read | held
- FR, NFR and EC rows match the brief and its amendments | compared by script | held
- `copy`, `fleet`, `seat`, `hot` | not in the repository | unchecked

Residual risks:

- Committing and spreading a map takes over 1.2 s: a lost zone then passes twice normal reads (NFR2).
- Over 1% of cross-zone reads take 2 ms or more: 600 machines, not 402. Measure first.
- A machine is lost in the milliseconds of a planned seat move: every copy can be silent for 0.6 s, against FR4 and NFR4. The user hasn't approved this exception.
- A value near 1 MB is read over about 1,300 times a second: a healthy machine goes every 10 minutes until an operator acts.

Unaddressed:

- R3-1

Verdict: approve-with-risks

## Editorial check 1

12/31/26 · rfc-draft.md · Failure Modes and Observability, second `Metrics that track:` bullet

Summary: The correction holds, and R3-1 is closed.

- The metric now counts the yeses each machine gets from referees. A referee that its peers still hear, but that no longer answers cache machines, shows up as a missing third yes within a minute.
- An operator can then drain that referee's machine, which moves its seat before a zone loss could leave copies with one yes.
- The rule for moving a seat is unchanged, and so is the rest of the audited text.

Closed: R3-1, resolved.

Objections: none

Spot-checks:

- Only this bullet differs from the audited text above the loop-state marker | diff of the two files | held
- Two yeses keep a copy answering, so a missing third is the warning | Copies and Failover, `renew` | held
- Draining a referee's machine moves its seat | Copies and Failover, "A lost referee is replaced" | held
- 1,494 of 1,500 words; the Appendix 299 of 300 | recounted | held
- Neither script reports an error; the warnings are the two amended rows and the diagram brief | both scripts run | held

Round 3's residual risks stand as written. Nothing is left unaddressed.

Verdict: approve

## Amendment A3 check 1

12/31/26 · rfc-draft.md

Summary: The amendment is carried over, but its promise that origins stay protected fails when a zone is lost.

- If that zone held the leading referee, the new referee starts only after an election, up to 1 s later.
- It then counts its own 1.5 s of silence before the zone can go. The zone's keys stay dark for up to 3.5 s; the design's limit is 3 s.
- Losing a machine then is fine, and no old value returns either way.

Objections:

- A3.1-1 | blocking | "NFR2 holds" fails for a zone lost in a planned seat move: election 1 s, the new referee's own 1.5 s count, map 1 s. Dark for 3.5 s, origins get 2.17 times normal reads. | A rule that keeps this dark time under 3 s, with its arithmetic in Evidence.

Spot-checks:

- Lost zone's dark time | Evidence: each referee counts for itself; 1 + 3.5/3 | failed (A3.1-1)
- 0.6 s of silence; 1.07 times for a zone while it is dark; 1.6 for a machine | recomputed | held
- NFR3 in the window | Evidence, `seat`; round 2's own search | held
- Rows match the brief and its amendments | compared by script | held
- Nothing else changed | diff with the snapshot | held
- 1,500 of 1,500 words; no dashes; no script errors | run | held

Verdict: revise

## Amendment A3 check 2

12/31/26 · rfc-draft.md

Summary: The fix holds: origins stay protected when a zone is lost around a planned seat move.

- The old referee now hands its successor its counts and any leadership, so the zone is dark for at most 2.5 s, or 2.8 s if failing.
- Who may answer is unchanged, so no old value returns. One sentence could mislead.

Closed: A3.1-1, resolved.

Objections:

- A3.2-1 | nit | The old referee "stops" on logging the map and its successor "starts" once it commits. Read literally, when the old one leads, nobody is left to commit it. | Say that both words mean answering renewals.

Spot-checks:

- Dark for 2.5 s, 2.8 s if failing | own timing model | held; over 3.4 s without the counts or the leadership
- At most 1.84 times normal reads, 0.6 s of silence included | own sweep | held, 1.85
- Raft has a leadership transfer | etcd's Raft README | held
- Rows match; edits stay in the named sections | script, diff | held
- 1,499 words, Appendix 300; no dashes; no script errors | run | held

Residual risks:

- Spreading a map takes over 1.2 s: a lost zone then passes twice normal reads (NFR2).
- Round 3's risks on cross-zone delay and 1 MB values stand; the amendment settles its seat-move risk.

Unaddressed:

- A3.2-1

Verdict: approve-with-risks
