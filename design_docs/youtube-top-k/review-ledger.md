# Review ledger: youtube-top-k

## Round 1

12/31/26 · design_docs/youtube-top-k/rfc-draft.md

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

- Requirement rows verbatim | `requirements.md` | held
- 0 errors, six diagrams | both scripts | held
- 0.23 s a slice | own C program, 0.15 s | held
- 86,617 writes/s | RocksDB wiki, test 5 | held
- Commit rule | Kafka: Design | held
- One restart region | Flink: Task Failure Recovery | held
- Rebuild, 36 minutes | recomputed | held
- 300 model runs | no script kept | unchecked

Verdict: revise

## Round 2

12/31/26 · design_docs/youtube-top-k/rfc-draft.md

Summary: All six objections were answered, five in full.
A restarted reader now knows every hide: each list carries a status feed position read before its cut.
Machines are sized by writes, and a stall no longer forgets view IDs.
Nothing blocking is open. What remains is untested speed, one weak argument against Flink, and an optimistic rebuild time.

Derivation, carried from round 1; R1-1 adds only the feed position:

Views are durable in two zones before the answer.
One video's load forces dedup by view ID, then one owner per video.
A cutoff is one cut across all partitions.
Exact windows need signed minute and hour counts, plus "ever".
Readers filter spares by a hidden set complete from each list's feed position on.

Closed: R1-1, R1-2, R1-3, R1-4 and R1-5, resolved. R1-6 has its restore time, a guess, so it stays open.

Objections:

- R1-6 | should-fix | Still open: the con needs restores under 250 MB/s, and 100 is a guess. That is 2 Gb/s, a fifth of a 10 Gb/s network, so Flink may meet NFR4. | Rest it on lists waiting for a restore, which a second copy avoids; keep the flip point.
- R2-1 | nit | "Under 40 minutes" to rebuild a slice holds only on an idle machine; Evidence says 51 beside a full share. | Say under an hour, and state the Appendix's assumption.

Spot-checks:

- Rows verbatim, 1,500 and 300 words | diff, counts | held
- 0 errors, six diagrams looked at | both scripts | held
- Restarted reader misses no hide | own model, 0 shown in 300 runs | held
- IDs expire by a step's first cut | own model: 0 counted twice | held
- 52 machines, 62,000 writes/s, 1,840 reads/s | recomputed | held
- 86,617 writes/s, scans at 281 to 316 MB/s | RocksDB wiki, tests 5 and 4 | held
- Open transaction holds readers back | `KafkaConsumer.java`, `ProducerConfig.java` | held
- Flink 6 minutes, rebuilds 36 and 9 | recomputed | held
- ClickHouse transactions | page not opened | unchecked

Residual risks:

- Counting speed is unmeasured, ID lookups and compaction included | trigger: Task 1 measures under 62,000 writes/s a machine beside them.
- The 30 days' scan rate is unmeasured | trigger: Task 2 measures under about 150 MB/s a machine, past NFR2's 5 minutes.
- Senders can't vouch within 10 seconds, or a zone carries over 40% | trigger: the play servers' owner says so (Open Questions 1 and 2).

Unaddressed:

- R1-6
- R2-1

Verdict: approve-with-risks

## Editorial check 1

12/31/26 · design_docs/youtube-top-k/rfc-draft.md

Summary: Both open objections are resolved, and the technical meaning holds.
Flink now loses because its lists wait for a lost machine's restore, while here a second copy is already counting.
The untested 6 minutes only size that risk, and the rate that would make Flink fair stays stated.
Rebuilding a lost slice is now "under an hour", which covers an idle machine and a busy one.
Not an objection, since no requirement rests on it: the ID checker's 9 minutes also assume an idle machine; beside a full share it is about 15.

Closed: R1-6 and R2-1, resolved.

Objections: none

Spot-checks:

- Only the named sentences differ from the audited rewrite | diff | held
- Flink: 36 GB, 6 minutes at 100 MB/s, 5 at 250 | recomputed | held
- A second copy needs no restore after a zone loss | the zone-loss evidence row | held
- Slice rebuild: 36 minutes idle, 51 busy, 54 with later steps | recomputed | held
- Appendix rebuild rows add up to 36 minutes | recomputed | held
- 1,500 words, Appendix 299 | both counts | held
- 0 errors; the six diagrams draw and are unchanged | both scripts, diff | held

Verdict: approve
