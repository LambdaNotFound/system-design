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

## Open

- V1-1: decided 12/13/26, to be fixed with the watchdog fence (above). Not yet run.
- V1-2 to V1-5: not discussed yet. V1-2 is next: it corrupts the query copies even when the fence works.
- The design is unchanged until the fix runs through `/review-design delivery-service` on the objection IDs picked.
