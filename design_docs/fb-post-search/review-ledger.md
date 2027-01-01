# Review ledger: Facebook Post Search

## Round 1

01/01/27 · design_docs/fb-post-search/rfc-draft.md

Summary: Saved lists, the lowest-floor rule and the delete check hold, and the paging simulation reruns clean.
One promise breaks: a Cassandra search reads from a list's last recorded floor, not its 10,000th post.
For ordinary words that can be hundreds of thousands, too many for 5 seconds.

Derivation:

- Words and pairs are keys, each with a newest and a liked list, in powers of two (FR5, NFR4).
- Likes dedupe and count atomically; only bucket changes reach the index (FR2, EC3).
- Every answer checks for deletes (EC4).
- Results are kept 10 minutes (EC5).
- Long phrases check up to 10,000 candidates (EC1).
- Confirmed data lives in two zones (NFR5).

Objections:

- R1-1 | blocking | Reading upward starts at the recorded floor. A word in 1% of posts adds 360,000 entries an hour: 3.7 s at 10,000 per 100 ms, 86 s after a day (NFR5). New lists have none. | Bound the entries a read meets, both orders; give cutting's interval and load (one pass reads 6.3T).
- R1-2 | should-fix | Cassandra's search load is missing. A lost zone sends it a third of Redis's searches, up to 380,000 entries/s a machine (NFR5). Redis's hit share and eviction are unstated. | Size those reads, zone loss included; say what evicts a term.
- R1-3 | should-fix | A list under 10,000 posts is complete, so `posts` buckets can order it by likes at search time, dropping about half the index. | Adopt this simpler rival, or give its kill reason.
- R1-4 | should-fix | A page's 20 posts spread over eight CockroachDB clusters: one down touches 93% of pages. Failure Modes covers only all down (NFR5). | Say what a page does then.
- R1-5 | should-fix | Ten transactions a second in sequence leave 100 ms per 1,000-row commit. Slower, and the hot post delays every post sharing its Kafka partition (EC3). | State the commit time, and how other posts pass.
- R1-6 | should-fix | Checkpoint 2's edits are absent: `503` for excess long phrases, likes failing without Kafka, `410` as a known miss, 14 TB, the 251M bound, the write-rate question. | Add them.

Spot-checks:

- Estimates, index size | recomputed | held
- 0 missed, 0 repeated | `sim2.py`, 60 of 150 seeds | held
- At most 42,500 deleted places | own simulation, 1% word, first hour: 185,000 | failed (R1-1)
- Lowest floor | derived | held
- Cassandra, CockroachDB, Redis claims | pinned pages | held
- Redis speeds, 315M pairs | none | unchecked
- Rows, scripts, drawings | run | held

Verdict: revise

## Round 2

01/01/27 · design_docs/fb-post-search/rfc-draft.md

Summary: Nothing is blocking. Reading lists from the top fixes round 1's flaw, and the paging simulation reruns clean.
The read limit is higher than stated, one recovery time overruns the minute, and creating a post crosses two clusters.
What happens when Redis slows down, or a word is in most posts, isn't said.

Derivation, standing, unchanged:

- Words and pairs are keys, each with two lists, in powers of two (FR5, NFR4).
- Only bucket changes reach the index (FR2, EC3).
- Answers check for deletes (EC4); results keep 10 minutes (EC5).
- Long phrases check 10,000 candidates (EC1).
- Confirmed data lives in two zones (NFR5).

Objections:

- R2-1 | should-fix | "At most 22,000 entries" is false. With NFR1's 10 likes a post, 10,500 to 100,000 posts in ten days give up to 36,000. Checkpoint 3's "no hard bound" and its failure mode are absent. | Correct the number and sums that use it; add checkpoint 3's edits.
- R2-2 | should-fix | Failure Modes gives writers 30 s to take over; the minute's sum leaves 10 s. With 30 s, a lost zone makes new posts up to 75 s late (NFR3, NFR5). | Use one takeover time that fits the minute.
- R2-3 | should-fix | `requests` splits by author and `posts` by post, over eight clusters, so one transaction can't write both. A crash between them leaves a retry undefined (FR1). | Say the order of the two writes and what a retry does.
- R2-4 | should-fix | "From Redis to Cassandra" when Redis is slow sends up to ten times the reads Cassandra is sized for, and could stop index writes too (NFR5). | Limit that fallback and say what the rest get.
- R2-5 | should-fix | A word in most posts puts up to 40,000 rows/s on the same three machines during a backlog, on top of their 95,000 share; the guessed limit is 100,000 (EC4). | Say how the busiest words' writes fit or spread.

Closed: R1-1 to R1-6, all resolved; R1-1's bound continues as R2-1.

Spot-checks:

- 0 missed, 0 repeated, controls fail | `sim3.py`, 12 of 60 seeds | held
- At most 22,000 entries | `sim4.py` with other rates | failed (R2-1)
- Lowest floor, top-down read | derived | held
- Estimates | recomputed | held
- Cassandra timestamps and markers, Redis expiry, 256 nodes | pinned copies | held
- 30 s to the index | Failure Modes | failed (R2-2)
- Redis speeds, 315M pairs | none | unchecked
- Rows, scripts, drawings | run, looked at | held

Verdict: revise

## Round 3

01/01/27 · design_docs/fb-post-search/rfc-draft.md

Summary: Nothing is blocking, and round 2's five objections are resolved.
Lists by likes are now read one bucket at a time. That bounds every read, and misses nothing in the rerun simulations or mine.
Several machine rates are guesses, and Cassandra's has no margin while a backlog clears.
Three nits are left, about what the text omits.

Derivation, standing, unchanged:

- Words and pairs are keys, each with two lists, in powers of two (FR5, NFR4).
- Only bucket changes reach the index (FR2, EC3).
- Answers check for deletes (EC4); results keep 10 minutes (EC5).
- Long phrases check 10,000 candidates (EC1).
- Confirmed data lives in two zones (NFR5).

Objections:

- R3-1 | nit | Cutting's load, up to five entries read for each one filed on machines with no write margin, is now only in Evidence. | Name it among Index Lists' cons.
- R3-2 | nit | Estimates' machine line omits CockroachDB's 1,674, about a third of all machines. | Add the count.
- R3-3 | nit | Background is one sentence; the spec asks for today's situation and who has the problem. | Say what people do today.

Closed: R2-1 to R2-5, all resolved. Round 1's stay closed.

Spot-checks:

- 0 missed, 0 repeated, by likes, any order and highest first | `sim6f.py`, 60 seeds each, rerun | held
- Four controls, miss counts as stated | same | held
- Bucket reads miss nothing, given NFR3's minute for likes landing mid-read | own simulation; control misses 15,136 | held
- At most 20,000 entries a query | derived; `sim7.py`, two sizes | held
- Query fails past 100,000 markers | Cassandra source, pinned | held
- Defaults miss the 10 s target | Kafka and CockroachDB source | held
- Estimates, 1.04 s, 3.54 s | recomputed | held
- 100 ms per 10,000 entries, 100,000 rows/s, 90% from Redis | guesses, marked so | unchecked
- Rows, both scripts, 1,500 words, four drawings | run, looked at | held

Residual risks:

- A Cassandra machine writes under 100,000 rows/s while also serving searches and cuts: EC4's hour is missed. Trigger: Task 4.
- A bucket's 20,000 entries take far over 200 ms: NFR5's 5 s is at risk. Trigger: Task 4.
- Redis answers under 85% of peak searches: searches get `503`. Trigger: search logs.
- A dead writer isn't replaced in 10 s: NFR3's minute has 5 s to spare. Trigger: Task 4.
- Over 0.9% of searches check 10,000 texts with a zone lost: long phrases get `503`. Trigger: texts read.

Unaddressed: R3-1, R3-2, R3-3.

Verdict: approve-with-risks

## Editorial check 1

01/01/27 · design_docs/fb-post-search/rfc-draft.md

Summary: The corrections keep the approved design's meaning, and round 3's three nits are resolved.
Three of the four cuts lose nothing, because the text or a diagram still says the same.
The fourth leaves a sentence that claims slightly too much. The diagram below it has it right.

Objections:

- E1-1 | nit | "`near` ... settles four words" lost its exception: a four-word phrase with a repeated pair still needs texts, as do longer ones (EC1). Only the first-page diagram says so now. | Put the exception back, in a few words.

Closed: R3-1, R3-2, R3-3, all resolved.

Spot-checks:

- Edits beyond the audited rewrite | diff against both earlier texts | all in the named sections, held
- 75 ms, 1.0 s, 3.5 s | Evidence and Appendix, recomputed | held
- Five entries read for each filed; 1,674 machines | Evidence, Appendix | held
- `post_id` carries the shard | Data model | held
- Each cut said elsewhere | Overview, first-page diagram | held, but for E1-1
- Diagrams unchanged | compared; all four draw, first-page one looked at | held
- EC1 as amended, 1,500 words, Appendix 298, both scripts without errors | run | held

Residual risks: round 3's five stand, with their triggers. This check adds none.

Unaddressed: E1-1.

Verdict: approve-with-risks
