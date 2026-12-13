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

### Reading

- *Designing Data-Intensive Applications*, chapter 8, "The leader and the lock" and fencing tokens.
- *Designing Data-Intensive Applications*, chapter 5, failover and split-brain under "Handling Node Outages".

## Open

- V1-1: your answer, a rebuttal or the fence you would trust and why.
- V1-2 to V1-5: not discussed yet.
- No fix is chosen, and the design is unchanged. A fix runs through `/review-design delivery-service` on the objection IDs you pick.
