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
