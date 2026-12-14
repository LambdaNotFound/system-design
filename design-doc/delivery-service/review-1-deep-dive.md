# Review 1 deep dive: failover window

Design: [rfc.md](rfc.md) · Review: [review.md](review.md), section `Review 1` (12/12/26) · Focus: failover window · Verdict: does-not-hold

The objections, word for word, are in the review ledger. This note keeps the discussion of them.

## The findings

| ID | Severity | In one line |
| --- | --- | --- |
| V1-1 | blocking | The old primary is never fenced: if Patroni on A stalls, A keeps acknowledging commits on C's flush after B is promoted, so B sells the same units again and the acknowledged orders are lost when A and C are rewound (NFR1, NFR5). |
| V1-2 | blocking | The relay's flush check and LSN dedup compare bare LSNs, which repeat across the timeline switch, so a copy can apply a commit that never survived or skip one that did, while its watermark keeps advancing (NFR2). |
| V1-3 | should-fix | Nothing estimates when queries recover: relays confirm only LSNs older than 10 minutes, so after promotion each re-decodes about 2.1 GB of WAL before B's first heartbeat reaches a copy. |
| V1-4 | should-fix | Losing both standbys also stops the heartbeat commits, so every query goes `STALE` at 29 s; after any failover only one standby is left, and how A rejoins is unstated. |
| V1-5 | nit | No `Retry-After` or backoff for the burst of refused and `IN_DOUBT` orders that retry once B takes writes. |

What the reviewer said holds:

> Strong: quorum `ANY 1` across two other zones with strict mode is the right base for NFR5. Never canceling a sent `COMMIT`, the `IN_DOUBT` answer, and durable-only answers are correct and hard to get right. Heartbeat-in-commit-order is a sound proof of age for EC3, and absolute row values from decoding make duplicates harmless on a single timeline. None of these should change: V1-1 and V1-2 add a fence and a timeline key around them.

## V1-1: an unfenced old primary

### The failure, step by step

1. Patroni on A freezes (CPU starvation, a hang, `kill -STOP`). PostgreSQL on A keeps running as primary, and the order servers' pooled connections still point at it.
2. At `ttl` (20 s) the leader key expires and B is promoted. B takes writes.
3. For up to `loop_wait` (5 s), C's Patroni hasn't looked yet, so C keeps streaming from A and flushing. That satisfies `ANY 1`, so A keeps acknowledging orders with `201`.
4. B never saw those commits, so it sells the same units again. When A and C are rewound onto B's history, the acknowledged orders vanish.

The result is split-brain. It breaks NFR1 (overselling) and NFR5 (a lost acknowledged order), and through the relays it also puts phantom counts into the copies (V1-2).

### Would you rebut it?

The design's only fence, as written, is that A demotes itself when it can't renew the leader key. That assumes Patroni on A is alive to do it. Is that a fair reading, or does something else in the design stop A?

### What would have to be true for the design to hold

Three kinds of fence, worth weighing against each other:

- **Kill A.** A watchdog reboots A before its key can expire: Patroni's `watchdog.mode: required` with a `safety_margin`. It works even when Patroni itself is frozen, but it depends on the hardware or the kernel providing a watchdog.
- **Starve A of acknowledgements.** A can't get a commit acknowledged once B is promoted, so the quorum itself is the fence: C must stop acknowledging A before B accepts writes. As written, C has a gap of up to 5 s. What would close it?
- **Cut off A's clients.** Writers can't reach A, through routing or libpq's `target_session_attrs=read-write`. This is weakest on its own, because it does nothing about connections that are already open.

### Decision, 12/13/26

Not rebutted. V1-1 is to be fixed with the watchdog as the fence, and with routing only for finding the new primary. The fix has not run yet.

### Why the watchdog

- **Not rebutted.** Patroni's Watchdog page says a frozen Patroni leaves PostgreSQL running as primary. "A demotes itself" is a lease with no fence, and a paused process doesn't know its lease ran out (DDIA chapter 8, "Process Pauses" and "Fencing tokens").
- **The quorum rule is right in principle, but this stack doesn't offer it.** Consensus systems fence this way: a follower that has moved to a new term rejects the old leader's writes, with no timing assumption. PostgreSQL streaming replication has no terms. A standby flushes whatever its current primary sends, so C keeps acknowledging A until something re-points it, up to `loop_wait` in the reviewer's sequence. Getting this fence would mean writing custom code to cut C off from A before B promotes. This is the price of choosing Patroni over a consensus store such as CockroachDB, the rejected alternative, whose terms would give the fence for free.
- **Routing is necessary but not a fence.** A stays a working read-write primary, so `target_session_attrs=read-write` still accepts it, and pooled connections that are already open keep writing to it. A health-checked proxy stops only new connections.
- **The watchdog is the fence to trust.** With `watchdog.mode: required`, Patroni keeps `/dev/watchdog` alive on every loop. If Patroni freezes, the machine reboots at `ttl` minus `safety_margin`: 20 − 5 = 15 s after the last ping, before the leader key can expire at 20 s. A is down before B can be promoted, so the deposed primary has no window to acknowledge anything. `required` also refuses leadership on a host with no watchdog, so a misconfigured host fails safe.

### What it costs

- **Availability.** A Patroni stall becomes a reboot plus a failover: about 25 s of refused orders and every query node `STALE`. That is the trade NFR1 already makes ("refused rather than risked"), and no uptime requirement forbids it.
- **A remaining gap.** A software watchdog depends on A's kernel. If the kernel hangs, the watchdog can't fire, though PostgreSQL is then hung too and can't acknowledge. A paused VM is the edge case: its expired timer should fire as soon as it resumes (not verified), and by then C has usually re-pointed to B. Failure Modes should name this gap rather than claim zero risk.

### The fix to run

1. `watchdog.mode: required` and `safety_margin: 5`, with the bound stated: a deposed primary acknowledges nothing after `ttl` minus 5 s.
2. Writers reach only the leader: a proxy health-checks Patroni's `/primary` endpoint and drops existing sessions when the check fails, and order servers and relays reconnect on any error. Once the watchdog reboots A, its connections die anyway, so this mostly serves to find B.
3. A Failure Modes row for a frozen Patroni on the primary.
4. A drill in Task 6: `kill -STOP` Patroni on the primary under load. It passes if A acknowledges nothing after B's promotion and the counts balance: restocked units minus ordered units equals the units on hand.

It is a scoped fix, not a requirement change: about two clauses in the body, with the details in the Appendix to stay within the 2,500-word budget.

### Reading

- *Designing Data-Intensive Applications*, chapter 8, "The leader and the lock" and fencing tokens.
- *Designing Data-Intensive Applications*, chapter 5, failover and split-brain under "Handling Node Outages".

## V1-2: WAL positions repeat after a promotion

The relays identify transactions by bare LSN. After a failover, B starts a new timeline that reuses LSNs which A had already used for other transactions, so a bare LSN no longer names one transaction. The design's "grow across promotion" is true only of the history B kept.

### The failure, step by step

The LSNs are made up for illustration.

1. A has written WAL to `0/5000`. B has flushed to `0/4800` when it is promoted, so timeline 2 starts at `0/4800`.
2. Decoding on A sends commits to the relay as soon as A writes them locally, before any standby has flushed them. The relay is holding A's transaction X, ending at `0/4900`, waiting for its flush check. B never received X.
3. B commits on timeline 2. Its real transaction Y also ends at `0/4900`.

Two ways it goes wrong:

- **A phantom.** The relay keeps X. Once C, now B's standby, flushes past `0/4900` on timeline 2, the rule "forward once a quorum standby's `flush_lsn` passes its end LSN" holds, so X is forwarded. The copies apply an order or restock that never survived.
- **A lost commit.** If the relay's "last" is `0/5000`, the last LSN it received from A, then Y, at or below it, is skipped as a duplicate.

Either way, B's heartbeats keep the watermark advancing, so a query node answers `200` with wrong counts, never `STALE`. The cell's next write corrects it, because decoding carries whole row values, but on a slow-selling cell that may take hours. That breaks NFR2's "reflects every order and restock committed more than 30 seconds before it". None of this needs a split-brain: the phantom needs only A dying while a commit sits in its sync wait, so V1-1's fence does not prevent it.

### Would you rebut it?

Two candidate rebuttals, neither in the design:

- **"The relay drops its buffer when it reconnects."** The design never says so. Its 10-minute buffer is there for nodes switching between relays, and the design says nothing about what happens to it at a failover.
- **"It heals at the next write."** Until then the copy is wrong while claiming to be fresh, and EC3's `STALE` exists so a copy fails rather than answer from data it can't vouch for.

### What would have to be true for the design to hold

1. **A relay never forwards a transaction from a superseded history.** When the primary's system identifier or timeline changes, it drops every transaction it has not forwarded.
2. **A relay skips by what it forwarded, not what it received.** Its skip position is its last forwarded LSN. With V1-1's fence that LSN lies on B's history, so "skip at or below it" is right again, and repeats from Patroni's lagging replica slots fall below it.
3. **Positions carry their timeline.** Relays and copies track (timeline, LSN), so a copy that applied a transaction past the new timeline's switch point can tell, and reloads from a snapshot. With the fence that should not happen, so this is a detector, not the main mechanism.

### The pattern

V1-1 and V1-2 teach the same lesson: a number that is unique only within one leader's term needs the term attached. V1-1 fences the old leader by term, on the write side. V1-2 identifies positions by term, on the read side.

- DDIA chapter 5, "Leader failover", tells how GitHub promoted a lagging MySQL follower whose auto-increment counter reused primary keys the old leader had already handed out. Redis held those keys, so the two stores disagreed. Same shape: a reused identifier, and a downstream store that trusted it.
- Kafka's replicas truncated by high watermark until KIP-101 attached a leader epoch to offsets, which fixed divergent logs after a leader change. That is (timeline, LSN) under another name. Cited from memory.

### Decision, 12/14/26

Not rebutted. V1-2 is to be fixed as the reviewer proposes, in the three parts above. The fix has not run yet.

### The fix to run

1. In Feed, one sentence: positions are (timeline, LSN); a primary change drops unforwarded transactions; a relay skips by its last forwarded LSN.
2. The details in the Appendix, with the `Copy` sketch's `applied_lsn` as a (timeline, LSN) pair and a snapshot reload past a switch point.
3. An Evidence row for LSN ranges overlapping across timelines (PostgreSQL 17, Continuous Archiving, Timelines).

It is also the most testable fix in the review: an in-memory feed can replay A's tail and then B's timeline at the same LSNs, and assert no phantom and no skip, which suits `/implement-design` later.

## Outcome

Fixed 12/14/26 in one scoped pass, `V1.1` in the design's revision log. `Review 1 check 1` in the ledger approved it with risks and closed V1-1 to V1-5. The RFC was exported again.

- V1-1: decided 12/13/26, fixed with the watchdog fence (above), with HAProxy only finding the new primary.
- V1-2: decided 12/14/26, fixed with (timeline, LSN) positions (above).
- V1-3 to V1-5: decided 12/14/26, fixed with V1-1 and V1-2.
  - V1-3: estimate the query outage per failover term by term, confirm each relay's slot at its last forwarded LSN (the 10-minute buffer stays in relay memory for nodes switching relays), and make "copy age back under 29 s after promotion" a pass criterion of Task 6's drill.
  - V1-4: a write stall is also a full query outage, since heartbeats are commits; after any failover one standby is left until A rejoins by `pg_rewind` or a reclone; alert on fewer than two quorum standbys.
  - V1-5: `503 REFUSED` and `504 IN_DOUBT` carry `Retry-After` with jitter.

Check 1 left two nits. V1.1-1, the HAProxy sketch's health check had no `check port` for Patroni's REST API, so as written no writer would reach any node: fixed 12/14/26 in pass `V1.2` (`check port 8008` on each `server` line), and `Review 1 check 2` approved it with risks. V1.1-2, Coverage and fill's chosen linear scan has no rival left in the body: still open, left as it is.
