# Review ledger: youtube

## Round 1

12/30/26 · design-doc/youtube/design.md

Summary: The encoding order holds, and low quality fits even in a surge with a zone lost. Two things break. A withdrawn video can play past 5 minutes from what the player already fetched. A withdrawal made while the catalog is down is called pending, though nothing saved it.

Derivation:
- Two zones hold every confirmed part.
- The peak needs 662,000 cores of 500,000, so the standard set waits and channels share.
- Permission is short and signed by the control side; an outage honours every withdrawal confirmed before it.
- Sites keep ten days of played pieces, with one fetch per missing piece.

Objections:
- R1-1 | blocking | Grants end up to 4.5 minutes after a withdrawal, but nothing limits what a player has fetched: over 30 s of buffer plays past NFR5's 5 minutes. | Bound how far ahead a site serves, or stop the player at grant end.
- R1-2 | blocking | With the catalog down, a withdrawal isn't saved, yet gets the same `503` pending as a saved one. If the owner leaves, the video stays public after recovery (EC4, FR5). | Say what keeps and applies it; tell saved from unsaved.
- R1-3 | should-fix | Two obvious rivals are missing: workers leasing from a partitioned queue, and MySQL split by channel, where a video and its channel's total share a shard. | Answer both; state the leader's unmeasured 28,000 tasks a second.
- R1-4 | should-fix | No step keeps versions at or below the source (FR2); low quality is always 360p, above a 240p source. | Say who picks the versions, and low quality for small sources.
- R1-5 | should-fix | "Past 1% failing, tries stop counting" can't tell a bad build from one channel's 50,000 broken files, which then never fail (EC5). | A trigger one channel can't cause.
- R1-6 | should-fix | The checker hand-off is undescribed (LLD3): who sends and resends the copy, and how a bool tells unchecked from blocked (FR3, FR5). | One paragraph, three states.

Spot-checks:
- Core counts | NFR1, LLD2 | held
- Waits of 1.9, 7.8, 5.1 hours; 8.8 limit; EC3 within a day | own simulation | held
- Site traffic, 19 days, lookups | NFR1, LLD1, LLD5 | held
- Resolved timestamp, per feed, not per slice | CockroachDB page | held
- 137,000 reads a second; one fetch per entry | RocksDB, nginx pages | held
- YouTube split MySQL, key not named | Vitess page | held
- 38 s for 99%; 28,000 tasks, 10,000 listings a second | not rerun; no source | unchecked

Verdict: revise

## Round 2

12/30/26 · design-doc/youtube/design.md

Summary: Round 1's objections are resolved: the player stops when permission ends, and a withdrawal made in an outage is saved. One flaw breaks a promise. Every encoding task gets a second attempt after 20 s, but a 1080p piece normally takes 36 s, so all run twice and the standard set misses its 3 hours. Three smaller gaps need a sentence.

Derivation, from round 1; its fixes add the last line:
- Two zones hold every confirmed part.
- The peak needs 662,000 cores of 500,000, so the standard set waits and channels share.
- Permission is short and signed by the control side; an outage honours every withdrawal confirmed before it.
- Sites keep ten days of played pieces, with one fetch per missing piece.
- A withdrawal is saved or plainly refused, and the player itself stops when permission ends.

Objections:
- R2-1 | blocking | The new state diagram gives every task a second attempt after 20 s. A 1080p piece needs 36 on one core, so each repeats: 9.6 core-hours a video-hour, past the 8.8 limit, a 4.1-hour wait (NFR2). | Tie the second attempt to the task's expected time, or limit it to low quality.
- R2-2 | should-fix | One decision-copy server lost: its zone's Play servers fall to the "up to 1 hour" branch, public videos only, though another copy is current. Owners' private plays stop until it's rebuilt (NFR4). | Let any copy 30 s old or less decide as the zone's own would.
- R2-3 | should-fix | Rollback fires after 10 channels need the previous build, and Evidence counts broken files that fail on both. Ten unreadable uploads soon come under any build, so every release rolls back. | Count only files the previous build saves, within a time window.
- R2-4 | should-fix | With the catalog silent, new uploads, finishes and publishing stop too, since all commit there. The RFC says only "EC4's rule applies", and EC4 doesn't except FR1. | Say what creators get, and what resumes.

Closed: R1-1 to R1-6.

Spot-checks:
- 38 s for 99%, about 65 without second attempts | own simulation | held
- 1.9, 2.97 at 8.8, 7.8 hours | own fluid simulation | held
- 40,400 tasks a second | recomputed | held
- 374 TB, 26 TB, 3.6 PB, 972,000, 650,000, 40 EB | recomputed | held
- Resolved timestamp; one fetch per entry | CockroachDB, nginx pages | held
- 100,000 tasks on loopback, 10,000 listings a second | probe not kept; a guess | unchecked
- Rows verbatim; scripts, 0 errors; diagrams viewed | requirement.md, scripts | held

Verdict: revise
