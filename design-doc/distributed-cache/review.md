# Review ledger: Distributed Cache

## Round 1

12/31/26 · design.md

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
