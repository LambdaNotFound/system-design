# Review ledger: youtube-top-k

## Round 1

12/31/26 · design-doc/youtube-top-k/design.md

Summary: Counting holds: repeats are caught, and a cut fixes what each list contains.
Hiding breaks: a reader restarted at the wrong moment can show a private video for up to an hour.
Capacity, lost state, one report and Flink need answers.

Derivation, from the brief alone:

Views are durable in two zones before the answer.
One video's load forces dedup by view ID, then one owner per video.
A cutoff is one cut across all partitions.
Exact windows need signed minute and hour counts, plus "ever".
Raw views last 36 to 40 days.
Readers filter spares by a separately pushed hidden set.

Objections:

- R1-1 | blocking | If the feed sends a hide before a list's cut but intake logs it after, a restarted reader replaying "from the list's cut" misses it: the 30 days' list shows it for an hour (NFR5). | Tie each list to a feed position its slices had applied; replay from there, in Open Question 5's fallback too.
- R1-2 | should-fix | Memory alone sizes 48 machines. At the Appendix's three writes a view, plus IDs, 560,000/s needs 93,000 writes/s each, above its own 87,000 (NFR4). | Size machines by writes too, or show why fewer are needed.
- R1-3 | should-fix | Slices read 13,100 file parts a second, double when catching up. Neither that load nor the obvious rival, a second log topic, appears. | Estimate it; give the log topic's kill reason.
- R1-4 | should-fix | Losing both copies of an ID checker has no recovery. If 25-hour expiry follows the wall clock, a stall over an hour counts repeats twice (FR2). | State the rebuild, and that expiry follows the cut.
- R1-5 | should-fix | EC5 checks minutes 24 hours after a ruling, but minute cells last 25 hours: a ruling over an hour after its minute goes unchecked. | Keep what the check needs, or name another check.
- R1-6 | should-fix | Flink loses for rolling every task back, but NFR4 allows 5 minutes. No broken requirement is shown. | Give the restore time, or a cost that breaks a named requirement.

Spot-checks:

- Requirement rows verbatim | `requirement.md` | held
- 0 errors, six diagrams | both scripts | held
- 0.23 s a slice | own C program, 0.15 s | held
- 86,617 writes/s | RocksDB wiki, test 5 | held
- Commit rule | Kafka: Design | held
- One restart region | Flink: Task Failure Recovery | held
- Rebuild, 36 minutes | recomputed | held
- 300 model runs | no script kept | unchecked

Verdict: revise
