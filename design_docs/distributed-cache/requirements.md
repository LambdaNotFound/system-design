# Requirement doc: Distributed Cache

Status: signed-off 12/30/26
Signed by: a persona, at the user's request; the user has not reviewed this doc
Slug: distributed-cache
Route: design
Scoping record: design_docs/distributed-cache/scoping-record.md

## Problem Statement

Many services in one company read the same data far more often than it changes, and the databases behind them, the origins, can't carry those reads. At a peak of 9.1 million reads a second, a shared cache that answers 95% of them leaves the origins 455,000 (assumed). On one machine, a failure would empty the cache: the origins would get up to 20 times their usual reads, and refilling 10 TB at the rate they can spare takes about 6 hours (inferred). Out of scope: a second loss within 10 minutes of the first (assumed) or while a zone is out; an empty cache; data the origins don't have; several regions; anything but one value per key; reading an origin for a caller; quotas between teams; sign-in and encryption.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller can store, overwrite, read and delete a value by key, and a read gets the value, "unavailable", or "not found", the only answer that sends the caller to the origin. |
| FR2 | A caller gives each value a lifetime of at most 24 hours (assumed), after which no read returns it, and the cache drops it sooner only to make room (EC2) or through a loss or planned work (NFR2). |
| FR3 | For a missing key, one caller (two after a loss) gets "not found" and fetches it, the next is sent after 1 second (assumed) or a delete, and the rest wait for the value or "unavailable", as an exception to FR4, NFR1, NFR4 and NFR5. |
| FR4 | An operator can add, remove or restart one machine at a time at peak load within NFR1, the work itself making at most 1 call in 10,000 in any minute "unavailable" (assumed), and NFR2 to NFR4 hold if a machine or zone is lost meanwhile. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Speed at scale.** At 10 million calls a second over 10 TB of values averaging 1 KB, before copies, 99% of reads in any minute, overall and of any one machine's keys, get a value or "not found" within 2 ms at the caller (assumed). |
| NFR2 | **Origin protection.** Losing a machine or a zone, or planned work (FR4), never gives any origin more than twice its normal reads, which are 455,000 a second over all origins (assumed). |
| NFR3 | **Freshness.** No read that starts more than 1 second (assumed) after a confirmed overwrite or delete returns an older value, whatever is lost, moved or restarted, unless a later fetch from the origin brings it back. |
| NFR4 | **Recovery.** Losing one of three zones or any machine, dead or slow, leaves calls on its keys slow or "unavailable" for at most 10 seconds, as an exception to NFR1, and one machine's loss makes at most 2% of calls in any second "unavailable" (assumed). |
| NFR5 | **Availability.** In any month, 99.99% of calls get something other than "unavailable", not counting FR3's waiting readers, and every call, theirs included, ends within 100 ms (assumed). |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | One 10 KB value jumps without warning to 500,000 of NFR1's reads a second: it and keys beside it may be slow or "unavailable" for at most 10 seconds, as an exception to NFR1, and later losing a machine serving it stays within NFR4 (assumed). |
| EC2 | Memory is full: no store fails for that reason, and fewer than 1 in 1,000 values dropped for room had been stored or read in the last minute (assumed). |
| EC3 | A machine or zone is cut off from the rest: within 1 second it answers only "unavailable", as an exception to NFR1, NFR4 and NFR5 for callers who reach nothing else, and once back it never returns a value changed or deleted meanwhile. |
| EC4 | A caller stores what it fetched, but the key was deleted, overwritten or refilled since it got "not found": the cache refuses the store. |

## Low-level Design Preferences

| ID | Preference |
| --- | --- |
| LLD1 | The cache is designed from scratch: no Redis, Memcached or other cache product runs inside it. |

## Amendment 12/31/26

Made by a persona, at the user's request, during the design loop and before any approval. The user has not reviewed it.

NFR4 now reads:

| ID | Requirement |
| --- | --- |
| NFR4 | **Recovery.** Losing one of three zones or any machine, dead or failing (EC5), leaves calls on its keys slow or "unavailable" for at most 10 seconds, as an exception to NFR1, and one machine's loss makes at most 2% of calls in any second "unavailable" (assumed). |

EC5 is new:

| ID | Edge case |
| --- | --- |
| EC5 | One machine or zone answers badly: if a fifth of both other zones' reads or changes fail, it is failing (NFR4); if fewer, or only late, 99% of its keys' values arrive within 25 ms, as an exception to NFR1, until an operator acts (assumed). |

Why: with "slow" in NFR4, the cache itself had to find and remove, within 10 seconds, a machine that is only just late. The rules for that broke at three design checkpoints in a row, and could empty healthy machines. Now a machine or zone that fails its calls is treated as dead, and one that is only late stays until an operator acts. Example: a machine turns 5% late at 03:00. Before, its callers' reads were quick again within 10 seconds. Now those 5% take about 22 ms until an operator takes the machine out, perhaps half an hour later (assumed); no old value is returned, and no origin gets extra reads.

## Amendment 12/31/26, second

Made by a persona, at the user's request, during the design loop and before any approval. The user has not reviewed it.

EC5 now reads:

| ID | Edge case |
| --- | --- |
| EC5 | One machine or zone answers badly: if a fifth of both other zones' reads or changes fail for 1.5 s, it is failing (NFR4); otherwise 99% of its keys' values arrive within 25 ms, as an exception to NFR1, until an operator acts (assumed). |

Why: the first amendment left out how long the calls have to fail. Example: a machine stops for 1 second, runs for 0.3, and stops again, so about 70% of its calls fail. By the old row it had to go within 10 seconds; the design leaves it, because it is never bad for 1.5 seconds on end. Now its values arrive in about 22 ms during a pause, and a change to its keys fails about 2 times in 3 and gets through when repeated, until an operator takes it out.

## Amendment 12/31/26, third (after approval)

Made at the user's instruction, after the design was approved. The persona had accepted this exception at design checkpoint 7 and left the rows as they were, so that no wording would excuse an outage at every loss during planned work. The user chose to record it, and the last sentence below keeps that limit.

No row's words change. This is how FR4 and NFR4 read:

If a machine or zone is lost in the few milliseconds, about one round trip between zones (assumed), in which planned work on another machine moves a control role off that machine, calls on every key may be "unavailable" for at most 0.6 seconds (assumed), as an exception to FR4 and to NFR4's 2%. NFR2 and NFR3 still hold in that time. A loss at any other moment of planned work, however long the work takes, gets no exception.

Why: the approved design has this gap, and its RFC states it, but by the letter it broke FR4. Closing it would take one more rule for a window of milliseconds. Example: an operator restarts a machine that holds a control role, and another machine dies in the same few milliseconds. Callers get "unavailable" for up to 0.6 seconds and then go on; no old value is returned, and origins get about 1.07 times their normal reads.

Correction to the example, 12/31/26: 1.07 times is the figure when a zone is lost in those milliseconds. When a machine is lost, as in the example, origins get at most 1.6 times their normal reads (inferred) in the first second after the calls come back, which is still within NFR2. What the amendment allows doesn't change.
