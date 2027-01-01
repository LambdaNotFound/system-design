# Review ledger: Ticketmaster

## Round 1

12/30/26

Summary: The structure holds: a database per big event, ticks, a shared lock. Two rules are wrong as written. Pay never checks that the hold still exists, so a seat can sell twice. Silence detection counts any provider reply, so it can miss an outage in which no card is authorized.

Derivation:

- Each event has one serialized, zone-replicated owner for seats, turns, attempts and clocks.
- Authorize, record paid only if still open, then capture.
- 125,000 payments at 600/s take 208 s: queue them fairly per event.
- A place is a durable row, ranked against a shared counter.
- One fenced admitter starts turns; snapshots serve maps.
- The provider breaker is global and needs a probe.

Objections:

- R1-1 | blocking | `pay` checks only the clock, so a hold given up or bought still queues a payment: one seat sells twice, or its buyer pays again (NFR1, NFR2, EC4). | `pay` refuses ended holds, paused or not; `hold` refuses fans whose turn ended by buying (FR2).
- R1-2 | blocking | "Any reply" is an answer, and opening a payment gets one. If only authorizations hang, no sale pauses and fans lose seats at 4:58 (EC2). | Count only a reply to the authorization, for test authorizations too.
- R1-3 | should-fix | "Looked up" doesn't say a timed-out look-up counts; if not, silence outlasts NFR2. One at 4:28 misses a 4:50 yes whose callback is lost. | Say timeouts count; look up again later, or state the gap.
- R1-4 | should-fix | Payments take three calls. If LLD1's 600 counts calls, an event gets 4 payments a second and the last of 2,500 waits 625 s. | An Open Question on what 600 counts, with a fallback.
- R1-5 | should-fix | Shares of 12 fit exactly 50 events; nothing keeps the total under 600 when quiet events sell too (LLD1). | State what bounds the total.
- R1-6 | should-fix | The cited Hello Interview page suggests extending a Redis hold when payment starts, which removes the con given. | Answer that form with the failure that kills it.

Spot-checks:

- NFR1, NFR2 search | `pay2.py` | failed: it assumes the check `pay` omits; without it, two paid orders
- Requirement rows | brief | held
- 208, 90, 46, 34 s; 8 servers | recomputed | held
- Hold, turn, silence times | `holds.py`, `times.py` rerun | held
- Failover look-up | `crash2.py` rerun | held
- Cancel blocks authorizing | Stripe lifecycle | held
- Limits count calls | Stripe rate limits | held
- Complete standby only | Patroni | held

Verdict: revise

## Round 2

12/30/26

Summary: All six round 1 objections are closed. `pay` now refuses an ended hold, and silence is judged by replies to authorizations; both held when rerun. Nothing blocking is left. Two parts still have no words in the body, and an interviewer would ask about both: how seat maps stay fresh, and the router that every event shares. Round 1 missed both.

Derivation, carried from round 1 unchanged:

- Each event has one serialized, zone-replicated owner for seats, turns, attempts and clocks.
- Authorize, record paid only if still open, then capture.
- 125,000 payments at 600/s take 208 s: queue them fairly per event.
- A place is a durable row, ranked against a shared counter.
- One fenced admitter starts turns; snapshots serve maps.
- The provider breaker is global and needs a probe.

Objections:

- R2-1 | should-fix | Nothing in Proposed Solution says how 5,000 fans get maps under 2 s old. The Appendix only adds up "0.5 s copy + 1 s refresh", never saying who copies what (NFR4). | One body sentence naming the map's mechanism.
- R2-2 | should-fix | The router appears only in the diagram brief. All events share it, so one crowd could slow the rest, and its loss stops every sale (NFR3, NFR5). | Say how requests find a cell, what isolates crowds there, and what survives its failure.

Closed:

- R1-1, R1-2, R1-3, R1-4, R1-5, R1-6: resolved.

Spot-checks:

- NFR1, NFR2 search | `pay3.py` rerun | held: 535,134 states, no violation
- Without the hold check, one seat has two paid orders | `pay3.py`, earlier stop removed | held, for two fans and for one
- Silence pauses 20 of 20 runs, none when healthy | `silence.py` rerun | held
- Attempts end within 299 s in silence; server loss leaves the bank 70 s | `crash3.py` rerun | held
- 228, 70, 26 s; 550 + 50 = 600; 625 s | recomputed | held
- Requirement rows | brief | held
- Failover can lose confirmed Redis writes | Redis replication | held
- Hold extended at payment, else refund | Hello Interview | held
- Token lasts 12 hours unused | Stripe ConfirmationToken | held
- Keys kept 24 hours, saved `500` | Stripe idempotent requests | held
- RFC and diagram checks; 1,449 words, Appendix 299 | rerun, both flows viewed | held

Verdict: revise

## Round 3

12/30/26

Summary: Both round 2 objections are closed, and nothing blocking is left. Seat maps now have a mechanism that holds when simulated, and each event has its own address in place of a shared router. That change leaves one gap: when a zone dies, the text says pages move to another, but gives them no way to choose one. Separately, the "sold out" count has no stated source.

Derivation, carried from round 1 unchanged:

- Each event has one serialized, zone-replicated owner for seats, turns, attempts and clocks.
- Authorize, record paid only if still open, then capture.
- 125,000 payments at 600/s take 208 s: queue them fairly per event.
- A place is a durable row, ranked against a shared counter.
- One fenced admitter starts turns; snapshots serve maps.
- The provider breaker is global and needs a probe.

Objections:

- R3-1 | should-fix | "Unanswered pages try another zone" has no means: an event has one hostname, and a page can't choose which of its addresses the browser uses. The 39 s bound assumes it can (NFR5). | Say how a page reaches a chosen zone.
- R3-2 | should-fix | `me` promises an unsold count to a million pages, but servers copy only free seats. Counted from those, "sold out" shows whenever every seat is held (EC3). | Name the unsold count among what servers copy.

Closed:

- R2-1: resolved. Servers copy free seats and turns every 0.5 s and answer maps from memory.
- R2-2: resolved. Each event has its own hostname and load balancers, so no router is shared. R3-1 is about the replacement.
- Round 1 fixes: still in place.

Spot-checks:

- Maps at most 1.8 s old; 24 reads a second | `r2map.py` rerun | held: 1.85 s at worst, 0.26% over 2 s with losses
- Pages leave a lost zone within 39 s | `r2map.py` read and rerun | failed as support: it lets each page pick its zone after 2 s
- The client, not the service, picks among a name's addresses | AWS, How Elastic Load Balancing works | held
- How long browsers wait on a dead address | web search | unchecked: only old, conflicting reports
- A DNS name for each tenant leads to its cell | AWS, Using Amazon Route 53 | held
- 16 callback destinations, three days of repeats | Stripe webhooks | held
- NFR1, NFR2 search | `pay3.py` rerun | held: 535,134 states, no violation
- Requirement rows | brief | held
- RFC and diagram checks; 1,470 words, Appendix 298 | rerun, both flows viewed | held

Verdict: revise

## Round 4

12/30/26

Summary: Both round 3 objections are closed, and nothing blocking is left. Pages now choose a zone by name, and "sold out" is counted from every unsold seat. The new zone rule covers a zone that goes silent, but not one that still answers fans after losing the primary. A third of an event's pages would stay there, and some fans would miss their turn.

Derivation, carried from round 1 unchanged:

- Each event has one serialized, zone-replicated owner for seats, turns, attempts and clocks.
- Authorize, record paid only if still open, then capture.
- 125,000 payments at 600/s take 208 s: queue them fairly per event.
- A place is a durable row, ranked against a shared counter.
- One fenced admitter starts turns; snapshots serve maps.
- The provider breaker is global and needs a probe.

Objections:

- R4-1 | should-fix | Pages leave a zone only when it is unanswered. One cut off from the primary still answers: `503`s, or places from an old copy that never show a turn. A third of pages stay (NFR5). | Bound the age of copies servers may answer from; let a `503` change zone too.

Closed:

- R3-1: resolved. Each event has a hostname per zone, and the page's files come from a CDN.
- R3-2: resolved. Servers copy unsold seats, free or held, and "sold out" needs none left.
- Rounds 1 and 2 fixes: still in place.

Spot-checks:

- Pages leave a silent zone within 41 s | `r3zone.py` rerun, 34 + 2 + 5 | held
- Pages leave a zone that answers `503` | own simulation of the text's rule | failed: 33% still there at 60 s, none if a `503` changes zone
- "Sold out" never early | `r3zone.py` rerun | held: 0 false from unsold seats, 20,025 of 33,189 copies from free ones
- One address and one DNS name in each zone | AWS, Network Load Balancers | held
- A page can time out its own call | MDN, AbortSignal.timeout | held
- 48,000 connections a second, 6,000 a server; 8.3 GB/s | recomputed | held
- 41,700 joins a second | `scoping-record.md` | held
- NFR1, NFR2 search | `pay3.py` rerun | held: 535,134 states, no violation
- Silence pauses 20 of 20 runs, none when healthy | `silence.py` rerun | held
- Requirement rows | brief | held
- RFC and diagram checks; 1,480 words, Appendix 300 | rerun, both flows viewed | held

Verdict: revise

## Round 5

12/30/26

Summary: The design is ready. Round 4's objection is closed: a zone cut off from the primary now turns pages away, and all recover within 53 s. Seats and payments held again. Two gaps remain: a page can show an older answer than one already seen, and a slow failover has no stated fallback.

Derivation, carried from round 1 unchanged:

- Each event has one serialized, zone-replicated owner for seats, turns, attempts and clocks.
- Authorize, record paid only if still open, then capture.
- 125,000 payments at 600/s take 208 s: queue them fairly per event.
- A place is a durable row, ranked against a shared counter.
- One fenced admitter starts turns; snapshots serve maps.
- The provider breaker is global and needs a probe.

Objections:

- R5-1 | should-fix | A cut-off zone answers from its old copy for 40 s. A fan told "your turn" elsewhere who reloads into it is told to keep waiting (FR1, NFR5). The turn itself is safe. | Pages ignore answers older than one already shown, reloads included.
- R5-2 | should-fix | Open Question 2 answers a slow failover with "smaller ticks", which can't help. Past 37 s the 40 s limit must rise; past about 43 s pages miss NFR5's minute. | Give the failover half its own fallback.

Closed:

- R4-1: resolved. Servers `503` after 40 s without a tick; pages then change zone.
- Rounds 1 to 3 fixes: still in place.

Spot-checks:

- Pages recover within 44 s and 53 s | `r4zone.py` rerun, own model | held
- 40 s fits failovers up to 37 s | recomputed | held
- Unconfirmed commits stay invisible; cancelled waits leave local commits | PostgreSQL `xact.c`, `syncrep.c` | held
- Lost callers' transactions roll back | PostgreSQL message flow | held
- NFR1, NFR2 search | `pay3.py` rerun | held
- Attempts end within 299 s in silence | `crash3.py` rerun | held
- Silence pauses every run, none when healthy | `silence.py` rerun | held
- Requirement rows | brief | held
- RFC and diagram checks; 1,490 words, Appendix 300 | rerun, both flows viewed | held

Residual risks:

- Cancelling may not block late authorizations | the provider's contract lacks it
- Recovery passes a minute | Task 1's drill measures a failover over 43 s
- The last of 2,500 payments waits 625 s | LLD1's 600 counts calls
- Places up to 40 s old, against NFR4's 10 | a zone's copies rarely get through
- Retries overload servers | Task 1's load test fails at 81,000 calls a second

Unaddressed:

- R5-1, R5-2

Verdict: approve-with-risks

## Editorial check 1

12/30/26

Summary: Every corrected sentence keeps the approved meaning, and both open objections are resolved. A page no longer goes back to an older answer, even after a reload, and a slow failover has its own fallback. What was cut is still said elsewhere. One nit: that fallback has a limit the published text leaves out.

Objections:

- E1-1 | nit | Open Question 2 gives no limit to shortening waits. Only the Evidence table, which isn't exported, says nothing holds NFR5's minute past a 47 s failover. | State the 47 s limit.

Closed:

- R5-1, R5-2: resolved.

Spot-checks:

- No page goes back; the unprotected share is 4.8% and 15.9% | `e_older.py` rerun | held
- 43 s and 47 s failovers fit the minute | `e_failover2.py` rerun, sums recomputed | held
- Storage outlasts a reload; private windows lose it | MDN, localStorage | held
- Ticks and pauses alone end things by time | Pauses, `tick` | held
- Requirement rows; flows unchanged | brief, approved text | held
- RFC and diagram checks; 1,489 words, Appendix 299 | rerun | held

Residual risks: round 5's stand, with one changed and one added.

- Recovery passes a minute | Task 1's drill measures a failover over 47 s, not 43
- A second device shows an older answer for up to 40 s | it opens in a cut-off zone

Unaddressed:

- E1-1

Verdict: approve-with-risks

## Editorial check 2

12/30/26

Summary: Open Question 2 now gives the 47 s limit that check 1 asked for, and keeps every earlier threshold and fallback. Nothing else in the RFC changed. One nit: "only" is too strong. 47 s follows from the waits the design chose, and check 1's own wording made the same mistake.

Objections:

- E2-1 | nit | "Past 47, only faster failover" is overstated: 3 s polls, 2 s retries and a 53 s limit fit a 49 s failover, for more servers and retries. | Drop "only", or tie 47 s to the chosen waits.

Closed:

- E1-1: resolved.

Spot-checks:

- A 47 s failover fits the minute: 59.3 s | sum recomputed, `e_failover2.py` rerun, at most 58.4 s | held
- Nothing fits past 47 s | same model at 49 s: sum 59.3 s, at most 58.4 s seen | failed, E2-1
- 37 s and 43 s thresholds | Evidence sums recomputed | held
- Only entry 2 changed above the marker | diff against the text check 1 read | held
- RFC and diagram checks; 1,492 words, Appendix 299 | rerun, no errors | held

Residual risks: those of round 5 and check 1 stand, with one reworded.

- Recovery passes a minute | Task 1's drill measures a failover over 47 s and the waits stay at 4 s and 3 s

Unaddressed:

- E2-1

Verdict: approve-with-risks

## Editorial check 3

12/30/26

Summary: Open Question 2 now says what to do past a 47 s failover, make it faster or renegotiate NFR5, and no longer says nothing else could fit. The Evidence row says why 47 s is the line. Nothing else in the RFC or the Evidence changed. The line is one second cautious, which needs no edit.

Objections:

- none

Closed:

- E2-1: resolved.

Spot-checks:

- Only the entry's last clause changed above the marker, and one Evidence row below it | diff against the text check 2 read | held
- 47 s fits the minute: 59.3 s | sum recomputed, model rerun, at most 58.4 s | held
- 47 s is as far as 4 s polls and 3 s retries reach | same model at 48 s, limit 51: sum 59.3 s, at most 58.6 s, no healthy zone left | failed by 1 s, on the safe side
- Shorter waits cost more servers and retries | 3 s polls need 17 servers for place checks, not 13 | held
- RFC and diagram checks; 1,492 words | rerun, no errors | held

Residual risks: those of round 5 and checks 1 and 2 stand, with one added.

- NFR5 is renegotiated a second too early | Task 1's drill measures a failover between 47 and 48 s

Unaddressed:

- none

Verdict: approve-with-risks
