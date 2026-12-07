# Review ledger: Delivery Service

## Round 1

11/29/26. Derived from `requirement.md` and both amendments, before opening `design.md`.

**Derivation.**

1. **One atomic commit per order.** Every decrement, the order row and the key's uniqueness commit together or not at all (NFR1, FR7, FR11, FR22). The uniqueness check must span the whole 24 hours (NFR15), across any time partitions. A shortage verdict needs current counts for every covering DC, not a cached or partly locked view (FR7). Peak is 350 orders/s x 5 lines = 1,750 count updates/s, and 17,500 at 50 lines, which one relational primary can own if the write path takes one or two round trips. Splitting that state puts orders across shards and needs a kill reason.
2. **Acknowledged means it survives failover.** The commit is synchronous across zones. A commit whose outcome is unknown returns FR26's retryable error, and neither a key replay nor an FR11 read may show an order that failover can still lose. The old primary is fenced. Reads of orders need 99.99%, so they and orders share one failover budget of about 4.3 minutes a month (NFR11, NFR22).
3. **Hot row.** 100 orders/s on one (DC, item) leaves 10 ms of serial time per order, and cross-zone durable commit takes a large part of it. Row locks must be held only for the last statement and the commit, or orders must be batched into shared commits. Locks need one global order, and two hot items must not add up their lock hold times. No lock timeout or retry cap may turn load into a refusal (NFR17).
4. **The query path is memory, fed by a commit-ordered feed.** 35,000/s x up to 100 items x 25 to 100 DCs is up to 87.5 M cell reads/s at 25 DCs, which rules out reading the database. The full matrix is up to 10^9 cells, so cell layout and node memory decide the sharding. The feed must never skip a change that commits late with a lower sequence number, and it must carry a watermark that tells "no changes" from "feed stalled". The watermark gates 30 seconds normally and 5 minutes degraded, then failure (NFR9, NFR10). Cold start, rebuild time and losing part of a fleet are part of NFR12.
5. **Reference data must fail in the right direction.** DC data read by orders needs its own age bound, and orders get a retryable error past it, including the time from the check to the commit (NFR13). A restock reads the DC from the authoritative store (FR20), and a revision is a compare-and-set on the DC row (FR4). Once any node accepts an item, every node must accept it through a catalog outage, restarts included, so acceptance rests on a durable copy outside the catalog, not on each process's cache (NFR14, NFR21).
6. **Minimum parts.** A catalog service with its own store; order, restock and registration calls over one synchronously replicated relational database; a durable item copy there; a change feed; and in-memory availability nodes. FR19's order is a property of the code path: bad request, then an authoritative key lookup, then catalog, area, shortage and refusal. A catalog, DC-data or shortage check must not run ahead of the key lookup.

**Diff against the proposal.** The shape matches: one primary, one transaction per order, an unpartitioned key table, items read on the primary, and an xmin poll into memory. I worked through the xmin rule, the heartbeat cap, the replica switch, `as_of` against commit timestamps that are out of WAL order, and the key and FR19 order, and found no counterexample. Task 3 still has to test them on Cloud SQL. The objections below are places where a stated guarantee or size doesn't follow from the mechanism given for it.

**Objections.**

R1-1 | blocking | `dc_no` can pass the copy's 16,384 slots with only 10,000 DCs. A `PUT` is an `INSERT ... ON CONFLICT DO UPDATE` on an identity column. PostgreSQL 17's sequence docs (9.17) say such an insert makes its `nextval` calls before it detects the conflict, so every radius change, retry and rejected revision that reaches it uses up a number. After 10,000 registrations and about 6,400 later calls, a new DC gets a number with no slot, and query nodes can't count its units (FR2, NFR4). A repeated `POST /v1/items` that uses the same pattern burns `item_no` the same way. | Make the numbers dense whatever the call volume, or stop the copy depending on that, and say what happens at the bound.

R1-2 | blocking | The copy size is wrong for the structure it sizes. Estimates, Query Node's Cons and the sharded-cache alternative all use 4 GB, which assumes 10,000 slots an item. `Copy` allocates 16,384 slots of 4 bytes an item: 16,384 x 4 x 100,000 = 6.55 GB, 64% more, before the maps and the directory. | Size the structure as drawn (with R1-1 and R1-10 settled), carry the result everywhere 4 GB appears, and recheck the fits-a-node decision against it.

R1-3 | blocking | Booting a query node can break NFR17, and the design doesn't size the boot. A boot reads up to 1,000,000,000 rows (120 GB) in one snapshot with `hot_standby_feedback` on, which stops the primary removing row versions that died since that snapshot. Every count update changes the indexed `xid` column, so it can't be a HOT update (PostgreSQL 17, storage-hot) and adds entries to both indexes. At 100 updates/s, a load of T seconds leaves about 100T dead versions of the hot row that can't be removed. Phase 5's `UPDATE` looks the row up again while holding its lock and can have to step over them, so the hold grows with T. A rolling deploy repeats this for every node. "Some bloat" doesn't cover it, the 5 ms budget leaves it out, and Task 1 doesn't test it. T also sets how fast NFR12 recovers after losing much of the fleet, and it appears nowhere. | Give the boot time and the longest snapshot it holds, each derived or marked assumed with the measurement that settles it. Show the hot-row budget holds for that long, including a rolling deploy, or limit the snapshot's age. Run Task 1's benchmark with polls and that horizon active, and give it a pass criterion.

R1-4 | blocking | Query nodes go degraded while the primary could still refresh them. They poll it only "when neither answers", so two replicas that answer but have stalled replay keep nodes away from a healthy primary. Failure Modes says that case goes degraded and then fails at 290 s. NFR10 allows degraded mode only when the data can't be refreshed, so this breaks NFR9 past 30 s and spends NFR12's budget. | Choose the source by how current it is, not only by whether it answers, and show the primary can take the polls. Otherwise, explain why this counts as "can't be refreshed", or put that reading to the user as a brief correction.

R1-5 | blocking | The peer check decides between NFR9 and NFR10, but it has no design. There is no interface, peer discovery, timeout, or rule for peers that don't answer. (1) A node cut off from both the database and its peers, but still reachable by callers, finds no peer under 20 s. "Otherwise it answers degraded" then lets it serve data up to 290 s old while the rest of the fleet is fresh, which is exactly the case the check exists to catch (NFR9). (2) Nodes poll at different times. When shared lag crosses 20 s, the first nodes over it still see a peer under it, so they return `503` and fail readiness. If lag hovers there, this repeats (NFR12). (3) If one node can refresh and the others can't, all the others leave and the full load lands on that one. (4) The check also contradicts "answers from its copy without a network call". | Sketch the protocol and its states, including unreachable peers, crossing the threshold in both directions, and how few nodes may stay ready. Show which of NFR9 and NFR12 each case keeps. A check made outside the request path also settles (4).

R1-6 | blocking | The store choice and NFR11 both rest on an SLA that doesn't measure NFR11. Google's SLA counts only whole consecutive minutes in which all requests fail, and it pays credits. RDS's counts 1-minute intervals in which all connection requests fail, and it pays credits too. Neither bounds the seconds of refused orders that NFR11 counts. So "99.99% SLA ... matches NFR11", "the store's SLA alone spends NFR11's budget", and its inferred evidence row don't follow from their sources. The only con against RDS Multi-AZ DB cluster is its SLA, although its typical failover is under 35 s against about 60 s here, where maintenance, a backup or an unhealthy standby also blocks failover. The provider is the design's most expensive choice to undo, and Cons concedes that NFR11 has no room left for write nodes. | Compare the stores on mechanisms: failover time, what blocks failover, what one surviving copy means for NFR1, commit latency under a hot lock, and whether an unacknowledged commit can be seen. State the strongest case for RDS's cluster. Build NFR11's budget from events, write nodes included, and mark unmeasured inputs as assumed. If it doesn't fit, take it to the user.

R1-7 | blocking | Pass 3 can report a false shortage, which breaks FR7. At Read Committed, its `SELECT ... FOR UPDATE` returns a waited-for row as last committed, but doesn't see a row inserted after the statement began (PostgreSQL 17, 13.2.1, the inconsistent-snapshot warning). Say an order needs 1 unit, DC 7 holds 1 and DC 9 has no row. Pass 3 starts and waits on DC 7. A restock then inserts DC 9 with 1 unit and commits, and after that the transaction holding DC 7 takes its unit and commits. Pass 3 reads DC 7 = 0 with no DC 9 row, and raises `SHORT`. At least 1 unit was available throughout. | Describe a call sequence where every `SHORT` is true of one real state that includes rows missing when locking began, and show that it ends and keeps the lock order. Add a test for it to Task 1.

R1-8 | blocking | Nothing creates the daily order partitions. Task 9 only drops old ones, and neither a job, a lead time nor an alert covers the next one. A row that maps to no partition causes an error (PostgreSQL 17, 5.12.2.1), so once the last one ends, every new order fails until someone adds another (NFR11). The operation matters too: `CREATE TABLE ... PARTITION OF` and dropping a partition both take `ACCESS EXCLUSIVE` on the parent, which queues order inserts and reads behind it. | Say who creates partitions, how far ahead, and what alerts when that lead shrinks. Name create and drop steps whose locks fit NFR3 and NFR11, and add them to Work Breakdown and Failure Modes.

R1-9 | should-fix | A stalled disk can use up the primary's connections. At 900 ms the write node drops its connection, but by the design's own account a backend in a stalled flush ignores the cancel. At 350 orders/s, if each reconnects, stuck backends reach 1,000 in 2.9 s, Cloud SQL's default `max_connections` at 120 GB of memory or more. Order reads (NFR22), DC polls and heartbeats then can't get connections either, but Failure Modes names only orders. | Limit order connections, counting abandoned backends, shed load past the limit, and reserve capacity for reads and polls. Describe this mode and its metric.

R1-10 | should-fix | `counts.units` is `bigint`, but the copy's cells are `AtomicU32`. No requirement or API check caps restock units or a DC's total, so a count of 2^32 or more can't be stored in its cell, and FR2's answer is wrong or undefined. | Use one range from the API through the copy, or put a cap to the user as a brief correction. Update R1-2's size to match.

R1-11 | should-fix | "So polls need no relay" doesn't follow. 52,500 rows is for one node's poll, but the total depends on how many nodes there are, which the design never says. It also doesn't size the nodes needed for NFR6's 87,500,000 reads/s, or the load they put on the primary when they fall back to it. | Derive or mark assumed a node count with room for losing a zone, then multiply poll volume by it for the replicas and for the fallback, and recheck the decision.

R1-12 | should-fix | Restock volume is missing from every estimate, though restocks write the same counts, use the same primary and add to each poll. The 1,750 and 17,500 updates/s cover only orders, yet they size the store and the poll. Each call restocks one item, so the first load can take up to 1,000,000,000 calls (NFR19, NFR4). The brief gives no restock rate. | State an assumed restock rate, steady and at first load, or show how much headroom is left for restocks. Use it in the order-write and poll estimates, or ask the user for a rate.

R1-13 | should-fix | Polling the primary can call old data fresh. There, `as_of` is `clock_timestamp()`, which only shows that the server's clock is running, not that it is still the primary. After a force-attach, Compute Engine's page says the old VM can't write to the disk, but not that it stops serving cached reads. A poller still connected to it would keep getting a current `as_of` with old DC rows, so orders could use them past NFR13's minute. Cloud SQL says failover closes connections, but the design doesn't cite that as its protection, and Task 2's drill doesn't test it. | Tie `as_of` on the primary to proof of a recent commit there, or name the fencing guarantee this relies on and test it in Task 2 with a partitioned old primary.

R1-14 | should-fix | "`hot_standby_feedback` keeps replay from cancelling" the boot load claims too much. PostgreSQL's hot-standby page says it prevents cleanup conflicts, but it also lists `ACCESS EXCLUSIVE` locks as a conflict. A conflict can also hold up replay for `max_standby_streaming_delay`, 30 s by default and past the 20 s threshold. The design never sets that value. | Narrow the claim, set the delay against the freshness budget, and say how a cancelled boot restarts.

R1-15 | should-fix | The order phases can't be written as shown. PL/pgSQL doesn't support `SAVEPOINT` or `ROLLBACK TO SAVEPOINT` (PostgreSQL 17, plpgsql-transactions); it uses a block with an exception handler, which forms a subtransaction. The evidence row covers only savepoints, though the locking page it cites covers exception blocks too. | Rewrite the phases and the evidence row around an exception block, and say that `xid` stays the top-level one, which the poll rule needs.

R1-16 | should-fix | The grid can miss DCs that cover a location. "Its circle's bounding box" doesn't say what happens at the antimeridian, or when a circle reaches a pole and spans every longitude. FR18 accepts those locations, and FR3 has no exception for them. The grid also has no kill reason for the simpler rival, scanning all DCs (35,000 x 10,000 = 350,000,000 distance checks/s across the fleet). | State the rule for wrapping and the poles, test the grid against a full scan there, and give the kill reason for the scan.

R1-17 | should-fix | The second amendment and D2 aren't in the design. The amendment puts losing the only up-to-date disk out of scope, and D2 says Google Cloud is OK, but Open Questions 2 and 3 still ask both. Out of Scope leaves out the new exclusion, and Overview, Durability, the Appendix and Evidence still point to Open Question 2. Terminologies defines "Amended" by the first amendment only. | Close both questions, add the exclusion to Out of Scope citing the second amendment, and update every reference.

R1-18 | should-fix | Some component sections are missing parts the spec requires. DC Directory and Restocks have no Pros and Cons, and the catalog service, which Overview lists as a component, has no subsection. | Add real tradeoffs to both, and a short paragraph for the catalog service, including the cost of `place_order` and `apply_restock` reading its schema.

R1-19 | should-fix | The separate catalog cluster is a weak version of that rival. Its stronger form keeps an item copy in the order database, filled before an item counts as accepted, so orders and restocks don't need the second cluster while handling a call. The con given, depending on that cluster, doesn't apply to this version. | Answer the stronger form with its real cost, such as the extra write or feed, and how it meets amended NFR14 with no exception for orders.

R1-20 | nit | Key cleanup deletes by age, but neither key table has an index on `created_at`. A repeat can also hit a key conflict and then find the row already deleted, and phase 1 has no branch for that. | Add an index or another way to delete, and name that branch.

R1-21 | nit | `pg_last_xact_replay_timestamp()` is null until a restarted replica replays a transaction, and the poll's first step doesn't cover that. | Say that a null timestamp skips that replica.

**Spot-checks.**

- NFR17's 10 ms, and 2 attempts or a 2.5 ms wait at 5 ms, 5 attempts or 16 ms at 8 ms: held, recomputed.
- Two-hot-count holds: held. My own simulation, one seed, gave 5.00, 5.46, 5.58, 5.41 and 5.00 ms, and 8.00, 10.05, 10.09, 9.29 and 8.00 ms. At 8 ms, the 25% and 50% queues still had about 10 s of work when arrivals stopped.
- 87,500,000 and 350,000,000 reads/s, 186 GB, 3,156 s and 52 failovers, 297,500 and 29,750 rows, 7 Gbit/s, and 39%: held, recomputed. The row sizes are still assumed.
- 52,500 rows a poll: the arithmetic held, but the decision drawn from it did not (R1-11).
- The 4 GB copy: failed, 6.55 GB as drawn (R1-2).
- Cloud SQL's two-zone commits, failover of about 60 s, its blocking conditions and closed connections: held. Read through the page-fetch tool, partly as summary.
- Enterprise Plus's 99.99% SLA including maintenance, maintenance under 1 s, and PostgreSQL 12 to 18: held.
- "The store's 99.99% SLA alone uses all of NFR11's budget": failed against Google's SLA definitions (R1-6). RDS's 99.95% and its failover under 35 s held, but the comparison drawn from them did not.
- Acknowledged writes and possible loss on a degraded disk, and no service when the healthy zone then fails: held on both Compute Engine pages.
- Read Committed's re-check, savepoint lock release, `FOR KEY SHARE` conflicts, and the xid-reuse message: held.
- `hot_standby_feedback` as a flag, off by default: held. `transaction_timeout` and `synchronous_commit` weren't in the part of the flags page I read (the last 2,137 characters were cut off), which matches the assumed row.
- `pg_current_snapshot` uses the active snapshot and `xcnt`/`xip`, with no recovery check: held, from a summary with short quotes.
- `xact.c`'s flush order: unchecked. The fetched page stopped before those functions, and a shell download of the sources was denied.
- `procarray.c` and `walsender.c`: unchecked, not opened. I worked through the xmin and flushed-WAL arguments from the design's stated facts, not from this code.

**Contract.** All 49 requirement rows match the brief verbatim and in order. Every FR and NFR is cited in Proposed Solution or Work Breakdown, and the brief has no LLD rows. The word count is 4,000, exactly at the limit, so anything added needs a cut. There are no em or en dashes.

**Reconciliation.** Derivation items 1, 3, 4 and 5 don't reconcile yet: shortage verdicts (R1-7), hot-row lock time (R1-3), copy size, boot and freshness (R1-1 to R1-5, R1-10, R1-11), and the age of DC data (R1-13). Item 2 reconciles on durability, not on uptime (R1-6, R1-8). Item 6 reconciles. No objection calls for replacing the architecture. R1-6 asks for a sound reason for the provider, not a different one.

Verdict: revise

## Round 2

12/06/26. No new amendment since round 1; the brief is unchanged.

**Standing derivation, carried forward.**

1. One atomic commit per order: decrements, order row and key uniqueness over 24 hours, with shortage verdicts true of one real state (NFR1, FR7, FR22, NFR15).
2. Acknowledged means durable across zones; an unknown outcome is FR26's retryable error; the old primary is fenced; orders and order reads share one failover budget (NFR11, NFR22).
3. Hot row: 10 ms of serial time per order at 100/s; locks held only at the end, in one global order, with nothing that turns load into refusal and nothing that grows the hold time unbounded (NFR17).
4. Queries served from memory fed by a commit-ordered feed with a watermark that tells quiet from stalled, sized by the structure as built, and refreshed from any source that can refresh it before going degraded (NFR2, NFR9, NFR10, NFR12).
5. Reference data fails in the right direction: DC data age-bounded for orders, item acceptance durable outside the catalog (NFR13, NFR14, NFR21).
6. Minimum parts unchanged. Nothing in round 1's rebuttals forces a change; item 4 gains "from any source that can refresh it", which is R1-4's reading of NFR10, not new ground.

**Diff against the revision.** Read after the ledger: `design.md` at the R1 revision and `loop.md` through D3. The order path, the poll rule, the freshness states and the store choice now each have a mechanism I can walk. Objections below come from revised material unless marked otherwise.

**Objections.**

R2-1 | blocking | A load that moves to the other replica can leave a row stale for good, which breaks the "misses no row" claim behind NFR9. The Appendix says a load "restarts on the other replica if its own fails", but not whether the copy, `as_of` and `prev_xmin` start over. Say they don't. Replica A is ahead: a poll on A stores R's new version (xid X) and sets `prev_xmin` above X. A fails; replica B, 3 s behind `as_of` but under the 5 s pause limit, hasn't replayed X. The poll before the next range is skipped, since B's heartbeat is before `as_of`. The range read on B stores R's old version, and a range read never lowers `prev_xmin`. When B passes `as_of`, its polls read only xids at or above A's `prev_xmin`, above X, so R stays old until it changes again. Polls are safe here, since a stored poll lowers `prev_xmin` to its own snapshot's xmin; range reads aren't. | Say that a restart discards the copy, `as_of` and `prev_xmin` and loads afresh from B, or that each range read lowers `prev_xmin` to its snapshot's xmin and never runs after a skipped poll. Add the replica switch mid-load to Task 3's tests.

R2-2 | should-fix | The NFR13 budget for orders, "50 s directory limit + 5 s `transaction_timeout` from check to commit", relies on a bound the design's own evidence says doesn't exist: "A cancel or `transaction_timeout` can't end a commit waiting on its flush." Take a PUT that sets a radius to 0 at c - 40 s, an order checked at c against a 50 s old directory, and a disk stall from c + 1 s. The assumed year has two 60 s stalls. The order then commits at c + 21 s, 61 s after the change. Amended FR19 measures DC data age "when an order reaches the area or shortage check", which the 51 s check-time figure meets without the timeout. | Measure NFR13 at the check, citing the amendment, and drop the timeout from the budget. Otherwise, bound the check-to-commit time by a mechanism that a flush stall can't outlast.

R2-3 | should-fix | The catch-up bound, "over 50,000 past `prev_xmin`", has no source, and the design never states the xid rate. If the steady-state gap passes the bound, every poll holds back `as_of` and the node ages into Behind. At the Estimates' rates, an order uses 1 to 4 xids (the key insert, plus one subxid per exception block that writes), restocks use 5,000/s, and heartbeats about 15/s, so about 5,700 to 6,800 xids/s. Over the 7 s window that `prev_xmin` can trail, that's 40,000 to 48,000, inside the bound by 4% to 20%. | Derive the bound from a stated xid rate and the 7 s window, with the margin shown, add an Evidence row, and have a metric show the gap.

R2-4 | nit | `transaction_timeout` is 5 s for every role, the partition job's included. `DETACH PARTITION CONCURRENTLY` waits for older transactions. If it's interrupted, it leaves the partition pending detach, and the next run's plain `DETACH ... CONCURRENTLY` then fails, so old partitions build up unnoticed. | Exempt the job's role from the timeout, or add a `FINALIZE` branch and an alert.

R2-5 | nit | The catalog-storage rival's con says a registration "must write both clusters before returning". NFR14 gives up to 1 minute, so an asynchronous feed with a 1-minute bound meets it, and that is the form its advocate would choose. Its real cost: registration must refuse while the feed lags, so NFR20 still needs both clusters up. The conclusion stands; the mechanism named for it doesn't. | Restate the con around the feed and the refusal.

R2-6 | nit | The RDS con, "its engine replication shows a commit whose wait was cancelled", has no Evidence row of its own. It holds by inference: AWS's Multi-AZ DB cluster page says RDS "replicates data ... using the DB engine's native replication capabilities" and is semisynchronous, and the Patroni row shows that PostgreSQL's native synchronous wait leaves a cancelled commit visible. It is the main con against the design's hardest decision to reverse. | Add the row, labeled inferred, with the AWS quote and the Patroni row as its sources.

**Closed from round 1.** R1-1 to R1-21 are all resolved. R1-1: slots are given in load order, so gaps cost nothing. R1-2: 8.2 GB recomputed. R1-3: short snapshots, the 5 s timeout, and the benchmark's horizon and pass criterion. R1-4: the source is chosen by heartbeat. R1-5: the states, timeouts and case table. R1-6: the stores are compared on mechanisms, with an event year. R1-7: `SHORT` comes only from a single-snapshot `SELECT`, and phase 5 is bounded by its row count. R1-8: partitions are made ahead by attach and detach (see R2-4). R1-9: per-role limits. R1-10: `bigint` through `i128`. R1-11: 9 nodes. R1-12: 5,000 restocks/s, assumed. R1-13: heartbeat `as_of`, with fencing assumed and tested in Task 2. R1-14: the claim is narrowed and the delay set to 5 s (see R2-1 for the restart this added). R1-15: exception blocks, and the top-level xid confirmed. R1-16: the filtered scan and its probe. R1-17 and R1-18: done. R1-19: the conclusion holds (see R2-5). R1-20 and R1-21: done. No closed objection has regressed.

**Spot-checks.**

- RDS Multi-AZ DB cluster replication: held, by inference (R2-6). The AWS page, read 12/06/26, says "the DB engine's native replication capabilities" and "semisynchronous replication, which requires acknowledgment from at least one reader".
- `pg_current_xact_id()` returns `GetTopFullTransactionId()`, and `pg_current_snapshot` reads `GetActiveSnapshot()`: held, `xid8funcs.c` at b484afd.
- `ATTACH PARTITION` takes `SHARE UPDATE EXCLUSIVE` on the parent and `ACCESS EXCLUSIVE` on the attached table and the default partition; `DETACH ... CONCURRENTLY` takes two transactions, can't run in a transaction block, and isn't allowed with a default partition: held. The page also says an interrupted detach needs `FINALIZE` (R2-4).
- `nextval` runs before an `ON CONFLICT` check: held, functions-sequence.html, Caution.
- Read Committed: `FOR UPDATE` finds rows committed as of the command's start, then locks and returns the updated version: held, 13.2.1. This is the basis of R1-7's fix.
- `CONNECTION LIMIT` counts only normal connections, is enforced approximately, and never applies to superusers: held.
- Arithmetic recomputed, all held: 100,000 × 10,240 × 8 B = 8.19 GB; 35,000 × 551 µs = 19.3 cores, 40% of 48 and 48% of 40; 157,500 × 9 / 2 = 708,750 rows/s; 240 + 1,800 + 12 + 120 + 120 + 260 = 2,552 s; 400 / 350 = 1.14 s; 10^9 / 5,000 = 2.3 days; 1 ms and 200 ms of dead versions; 50 + 5 + 1 = 56 s (its premise fails, R2-2); 100 × (2^63 - 1) < 2^127.
- The loading rule, "misses no row": failed for a mid-load replica switch (R2-1). With one replica, it holds by my own walk-through.

**Contract.** All 49 requirement rows match the brief verbatim and in order, and every FR and NFR is cited in Proposed Solution or Work Breakdown. The spec's count gives 3,996 words of 4,000. There are no em or en dashes and no `path:line` above the marker. Every Alternatives group has a `**Chosen:**` line. Failure Modes counts nine modes and lists nine.

**Reconciliation.** Derivation items 1, 2 and 6 reconcile. Item 3 reconciles as a stated assumption that Open Question 1's benchmark settles. Item 4 doesn't yet: the load's source switch (R2-1) and the catch-up bound (R2-3). Item 5 reconciles once R2-2's budget is fixed. No objection asks for a different architecture.

Verdict: revise

## Round 3

12/06/26. No new amendment since round 2; the brief is unchanged. Reopened by: none.

**Standing derivation, carried forward.** Unchanged from round 2; no rebuttal or amendment forces a change.

1. One atomic commit per order: decrements, order row and key uniqueness over 24 hours, with shortage verdicts true of one real state (NFR1, FR7, FR22, NFR15).
2. Acknowledged means durable across zones; an unknown outcome is FR26's retryable error; the old primary is fenced; orders and order reads share one failover budget (NFR11, NFR22).
3. Hot row: 10 ms of serial time per order at 100/s, locks held only at the end in one global order, nothing that turns load into refusal or grows the hold without bound (NFR17).
4. Queries from memory fed by a commit-ordered feed whose watermark tells quiet from stalled, sized as built, refreshed from any source that can refresh it, and never left holding a row older than its watermark claims, across a source switch included (NFR2, NFR9, NFR10, NFR12).
5. Reference data fails in the right direction: DC data age-bounded for orders at the check, item acceptance durable outside the catalog (NFR13, NFR14, NFR21).
6. Minimum parts unchanged.

**Diff against the revision.** Read after the ledger: `design.md` at the R2 revision (f194d22) and `loop.md` through D4. The round 2 fixes land where they were asked to. I walked R2-1's scenario through the new loading rule: with ranges read only inside a storing poll's snapshot, X is invisible to the snapshot that stores R's old version on B, so X is at or above that snapshot's xmin, which caps `prev_xmin`, and a later poll on B reads R once B replays X; a skipped poll reads no range. The objections below come from the revised loading text.

**Objections.**

R3-1 | should-fix | The load time no longer follows from the loading rule. R2's fix reads one 4,096-block `ctid` range per storing poll, and polls run every 2 s, but Query Node's Cons, Failure Modes ("a node loads in up to 2,000 s") and the Evidence row still give 2,000 s from 1,000,000,000 rows × 1 µs × 2. A range is 4,096 × 8 KB = 33.5 MB. At the design's 120 B a count row, 120 GB is about 3,600 ranges, 7,200 s at one per poll; even at about 55 B of heap per row it is about 1,650 ranges, 3,300 s. That is how long a fleet that lost its copies refuses queries (NFR12) and how long each deploy step waits. | Say that load polls run back to back, or size the range to the poll interval, and derive the load time from range count × poll time with the row size marked assumed; carry the result to Query Node, Failure Modes and Evidence.

R3-2 | should-fix | The revised Appendix says "Loads read only replicas, from whichever the poller chose, and pause while neither heartbeat is under 5 s old", and Copy Poller says a starting node reads "from a replica". A write node's poller always chooses the primary, and Copy Poller's claim is "replica lag never stops orders (NFR11)". Read as written, a write node that restarts (156 a year in the assumed year) while both replicas are over 5 s behind or down can't load its directory and takes no orders; Failure Modes' "with both gone, new nodes can't load" says so for every node kind. | Say that write nodes load their 10,000 DC rows from the primary in one short snapshot, which `transaction_timeout` already bounds, or count the case against NFR11.

**Closed from round 2.** R2-1 resolved: each range is read in a storing poll's snapshot, so `prev_xmin` never passes a version the range missed, and a skipped poll reads none; Task 3 tests a mid-load switch. R2-2 resolved: the age check moves into `place_order`, against the primary's own clock at the area check and before any `SHORT`, which is where amended FR19 measures it; 51 s holds without the timeout. R2-3 resolved: the rate is derived, the bound is 4.5 times the worst gap, and `poll_xid_gap` alerts. R2-4 resolved: the `FINALIZE` branch and `partitions_overdue`. R2-5 and R2-6 resolved. Round 1's closures still hold; the range read adds well under a second to a replica snapshot, inside R1-14's 5 s delay.

**Spot-checks.**

- Amended FR19's second case, "an order that reaches the area or shortage check while the system's DC data is too old to meet NFR13": held, `requirement.md` line 79. The 51 s row follows: `as_of` is a heartbeat time on the primary's clock, compared with the primary's `clock_timestamp()`, and every DC change committed before `as_of` is in the directory.
- The xid budget: held, recomputed. 350 × 2 + 5,000 + 15 = 5,715; 350 × 4 + 5,015 = 6,415; × 7 = 40,005 and 44,905; 200,000 / 44,905 = 4.45; 200,000 × 22,500 / 5,715 = 787,402 rows, 0.8 s at 1 µs.
- A subtransaction's xid comes from the shared counter: held, `xact.c` at b484afd, `AssignTransactionId` calls `GetNewTransactionId(isSubXact)` for subtransactions too. The row is labeled assumed, from memory; it could be observed.
- Pending detach: held, `tablecmds.c` at b484afd. `MarkInheritDetached` raises "already pending detach" for a second detach of the same parent; `ATPrepCmd` refuses any `ALTER TABLE` but `FINALIZE` on the pending partition only, so `ATTACH` on the parent proceeds; `ATExecDetachPartitionFinalize` waits for older snapshots, which the 5 s `transaction_timeout` on every role bounds.
- The loading rule misses no row, across a replica switch: held by my own walk-through of R2-1's case and of a catch-up poll that reads a range.
- A load takes about 2,000 s: failed against the revised rule (R3-1).
- 8.2 GB and 19.3 cores: unchanged since round 2, held then.

**Contract.** All 49 requirement rows match the brief verbatim and in order, and every FR and NFR is cited in Proposed Solution or Work Breakdown; the brief has no LLD rows. The spec's count gives 3,993 words of 4,000. No em or en dashes, and no `path:line` above the marker. Both Open Questions carry `Current design:`; Failure Modes counts nine and lists nine.

**Reconciliation.** Derivation items 1, 2, 3, 5 and 6 reconcile, item 3 as the assumption Open Question 1's benchmark settles. Item 4 reconciles on correctness: the feed, its watermark and the source switch now hold. What remains is the load's duration and which nodes it binds (R3-1, R3-2), both should-fix, each new this round and so owed one response. No blocking objection is open.

Verdict: revise

## Round 4

12/06/26. No new amendment since round 3; the brief is unchanged. Reopened by: none.

**Standing derivation, carried forward.** Unchanged from round 3; no rebuttal or amendment forces a change.

1. One atomic commit per order: decrements, order row and key uniqueness over 24 hours, with shortage verdicts true of one real state (NFR1, FR7, FR22, NFR15).
2. Acknowledged means durable across zones; an unknown outcome is FR26's retryable error; the old primary is fenced; orders and order reads share one failover budget (NFR11, NFR22).
3. Hot row: 10 ms of serial time per order at 100/s, locks held only at the end in one global order, nothing that turns load into refusal or grows the hold without bound (NFR17).
4. Queries from memory fed by a commit-ordered feed whose watermark tells quiet from stalled, sized as built, refreshed from any source that can refresh it, never holding a row older than its watermark claims across a source switch, and loaded in a time the design derives (NFR2, NFR9, NFR10, NFR12).
5. Reference data fails in the right direction: DC data age-bounded for orders at the check, item acceptance durable outside the catalog, and write nodes never kept from ordering by replica lag (NFR11, NFR13, NFR14, NFR21).
6. Minimum parts unchanged.

**Diff against the revision.** Read after the ledger: `design.md` at the R3 revision (f213b34), its diff from round 3, and the author's R3 responses. Both round 3 fixes land in the sections they name. R3-1's fix holds as arithmetic. R3-2's fix collides with the catch-up rule beside it, which the revision left unchanged.

**Objections.**

R4-1 | blocking | Regression of R3-2, from revised material. The new text has a write node's first poll read every DC "as its `prev_xmin` starts at 0", but the catch-up rule in the same Appendix item applies to every poll: one "whose heartbeat xid is over 200,000 past `prev_xmin` reads only rows with xid below `prev_xmin` + 200,000 ... and publishes no `as_of` until a poll reads through the heartbeat". The heartbeat xid passes 200,000 after about 35 s of operation at 5,715 xids/s, so every write node that starts after that is in catch-up. Each 2 s poll advances `prev_xmin` by 200,000 while xids grow by about 11,400, a net 188,570. After one day at the Estimates' rate the heartbeat xid is about 494 M, so the first `as_of` comes after about 2,620 polls, 1.5 h. After 30 days it is about 44 h. Without an `as_of`, `place_order` retries every order from that node (the 50 s directory age, DC Directory). Each of the assumed year's 156 write-node restarts loses its node for hours, and a rolling deploy of the write fleet stops ordering (NFR11). The Evidence row "one primary snapshot of about 10 ms" and Copy Poller's "all in their first poll, so replica lag never stops orders" are false as specified. | Exempt write nodes, whose copy is at most 10,000 DC rows, from the catch-up bound, or at least exempt their first poll, and say so where the catch-up rule is stated. Then the Evidence row holds as written.

R4-2 | should-fix | The 1,435 s load time drops round 3's "× 2 for pauses" and counts no pause or rerun, but the revised rule makes them likely. Loading polls now hold replica snapshots back to back, up to 9 nodes on 2 replicas, while the primary cleans up a table updated 22,500 rows/s and one row 100 times a second (NFR17). PostgreSQL's hot-standby page says a cleanup record conflicts with any standby snapshot that can still see the removed rows. It also says the 5 s delay counts from when the WAL was received, so a query's grace "could be considerably less if the standby has already fallen behind as a result of waiting for previous queries". Waits of 0.4 s on each snapshot therefore add up toward the 5 s delay. Then loads pause on the 5 s heartbeat rule, or have their ranges cancelled and rerun. The author's response, that "0.4 s, far under the 5 s replay delay, so replay cancels don't make reruns loop", treats the delay as a limit on each query. It isn't one. Correctness and the serving nodes' freshness hold (replica lag stays near 5 s, inside 20 s). What is unsupported is the load time behind NFR12's 4.5% and the 3.6 h deploy. | Give the load time with an allowance for pauses and reruns, marked assumed, or bound it by a mechanism. Have Task 3's timed full load run against replicas that are replaying the Estimates' write rate with a hot row, and record replica lag, load pauses and cancelled ranges.

**Closed from round 3.** R3-1 resolved: polls run back to back while loading, the range count and poll time are derived with the row size and per-row cost marked assumed, and the result is carried to Query Node, Failure Modes and Evidence. R4-2 asks only for the pause allowance this arithmetic leaves out. R3-2 is not closed: its remedy is in the text, but the catch-up rule defeats it (R4-1). Rounds 1 and 2's closures still hold. The back-to-back polls touch only replicas, which hold back no cleanup on the primary, so R1-3's hot-row budget is unaffected.

**Spot-checks.**

- Load arithmetic: held, recomputed. 4,096 × 8,192 = 33,554,432 B; 1.2 × 10^11 / 33,554,432 = 3,576.3, so 3,577 ranges of 279,620 rows; t = (0.27962 + 0.1125) / 0.9775 = 0.401 s; 3,577 × 0.401 = 1,435 s; 0.001 × 31,557,600 = 31,558 s and 4.5%; 9 × 1,435 s = 3.6 h; 9 × 33,554,432 / 0.401 = 753 MB/s. The 120 B row overstates the heap's share, so the range count is an upper bound. It does not include the pauses in R4-2.
- "A write node loads its directory in one primary snapshot of about 10 ms": failed against the Appendix's own catch-up rule (R4-1).
- The catch-up rule "misses no row": held, unchanged. Its rule that withholds `as_of` is what binds the write node in R4-1.
- NFR12 is query uptime at 99.9%, so 31,558 s a year: held, `requirement.md` line 59. NFR4 sets 10,000 DCs: held, line 51. NFR11 is order uptime at 99.99%: held, line 58.
- Standby conflict semantics: hot-standby.html (PostgreSQL 17), read 12/06/26. Cleanup records conflict with snapshots that can still see the removed rows; the delay counts from WAL receipt, and the grace shrinks after earlier waits. It supports R4-2 and narrows the author's response. The page doesn't say whether queries are cancelled at once after the delay is used up.
- The xid budget, 5,715 to 6,415 xids/s: unchanged, held in round 3. R4-1's rates come from it.

**Contract.** All 49 requirement rows match the brief verbatim and in order, and every FR and NFR is cited above the marker; the brief has no LLD rows. The spec's count gives 3,998 words of 4,000. There are no em or en dashes and no `path:line` above the marker. R4-1's fix needs about one clause, so it fits the budget.

**Reconciliation.** Derivation items 1, 2, 3 and 6 reconcile, item 3 as the assumption that Open Question 1's benchmark settles. Item 4 reconciles on correctness, and on load time except for R4-2's pause allowance. Item 5 doesn't reconcile: write nodes' independence from replicas holds only once R4-1 is fixed. No objection asks for a different architecture. Round 5 is the last in the budget, and it will land approve, approve-with-risks or escalate.

Verdict: revise

## Round 5

12/06/26. No new amendment since round 4; the brief is unchanged. Reopened by: none. Last round of a budget of 5.

**Standing derivation, carried forward.** Unchanged from round 4; no rebuttal or amendment forces a change.

1. One atomic commit per order: decrements, order row and key uniqueness over 24 hours, with shortage verdicts true of one real state (NFR1, FR7, FR22, NFR15).
2. Acknowledged means durable across zones; an unknown outcome is FR26's retryable error; the old primary is fenced; orders and order reads share one failover budget (NFR11, NFR22).
3. Hot row: 10 ms of serial time per order at 100/s, locks held only at the end in one global order, nothing that turns load into refusal or grows the hold without bound (NFR17).
4. Queries from memory fed by a commit-ordered feed whose watermark tells quiet from stalled, sized as built, refreshed from any source that can refresh it, never holding a row older than its watermark claims across a source switch, and loaded in a time the design derives (NFR2, NFR9, NFR10, NFR12).
5. Reference data fails in the right direction: DC data age-bounded for orders at the check, item acceptance durable outside the catalog, and write nodes never kept from ordering by replica lag (NFR11, NFR13, NFR14, NFR21).
6. Minimum parts unchanged.

**Diff against the revision.** Read after the ledger: `design.md` at the R4 revision (966e91d), its diff from round 4, and the author's R4 responses. Both fixes land in the sections they name, and nothing else in the body changed beyond the trims the revision log lists.

**Objections.** None.

**Closed from round 4.** R4-1 resolved: the catch-up bound is now stated for query nodes only, where the rule is written, and a write node's poll reads at most the 10,000 `dcs` rows whatever its gap, so it reads through the heartbeat and publishes `as_of` on its first poll. With R4-1 closed, R3-2's remedy holds as written: a write node starts from the primary alone, so replica lag or loss never stops ordering. The exemption keeps the base poll rule, which misses no row; it only removes the read cap, so no new correctness case arises. R4-2 resolved by its first remedy: the load is 1,435 s of reading plus a × 2 allowance for pauses and reruns, marked assumed, with the mechanism stated, the result carried to Query Node, Failure Modes and Evidence, and Task 3's timed load run under the Estimates' write rate with a hot row, recording replica lag, pauses and cancelled ranges. The Short snapshots sentence now states the delay as counted from WAL receipt. Rounds 1 to 3's closures still hold.

**Spot-checks.**

- Standby conflicts: held, hot-standby.html (PostgreSQL 17), read 12/06/26. Cleanup records conflict with standby snapshots that can still see the removed rows; "the delay parameters are compared to the elapsed time since the WAL data was received"; the quoted "could be considerably less" sentence is verbatim; once the delay is exceeded, conflicting queries are cancelled.
- Load arithmetic: held, recomputed. 3,577 × 0.401 = 1,434 s, given as 1,435; × 2 = 2,870 s; 2,870 / 31,558 = 9.1%; 9 × 2,870 = 25,830 s = 7.2 h. No body or Appendix line still carries 1,435 s as the load, 4.5%, 3.6 h or 2,000 s.
- The write-node rows: held. `dcs` rows are never deleted (FR4, `requirement.md` line 19) and there are at most 10,000 (NFR4, line 51), so a poll by xid reads at most 10,000 live rows; the dead-version count is marked assumed. Without the exemption, a write node started after one day waits about 1.5 h, as round 4 derived.
- NFR12's budget, 0.001 × 31,557,600 = 31,558 s: held, line 59.
- Copy Poller's "Write nodes copy only DCs, from the primary, all in their first poll" against the Appendix's catch-up rule: held, now consistent.

**Contract.** All 49 requirement rows match the brief verbatim and in order, and every FR and NFR is cited above the marker; the brief has no LLD rows. The spec's count gives 4,000 words of 4,000, at the limit. There are no em or en dashes and no `path:line` above the marker. Both Open Questions carry `Current design:`.

**Reconciliation.** All six derivation items reconcile. Items 3 and 4 rest on stated assumptions with tests that settle them: the hot-row hold (Open Question 1, Task 1) and the load's pause allowance (Task 3). Item 5 reconciles with R4-1 closed. No objection stays open.

Residual risks:

- The hot-count lock hold of 5 ms, and the two-hot-item 10 ms, are simulated, not measured, and NFR17 forbids the `503 RETRY` that a longer hold produces. Trigger: Task 1's hour-long benchmark shows a mean hold over 5 ms or any load-caused `503 RETRY`; the design then stripes the count (Open Question 1).
- The × 2 load allowance is assumed, and nothing bounds how often replay cancels a range while a hot row is pruned. Trigger: Task 3's timed load under writes runs past 2,870 s, or shows the same range cancelled repeatedly; fleet-loss downtime against NFR12 and deploy time then grow in proportion, and a pacing mechanism is owed.
- NFR11's budget rests on an assumed event year (2,552 s, 1,800 of it one blocked failover) and Cloud SQL's 60 s failover. Trigger: Task 2's timed failovers, plain, in a backup and on a stalled disk, exceed the assumed durations; RDS's cluster is the named fallback.
- The poll and loading rules (xmin, heartbeat cap, `ctid` ranges, replica switch) are argued, not run. Trigger: any Task 3 case, open transactions, a mid-load replica switch, cancelled reads or xid reuse, leaves a row older than its `as_of`.

Unaddressed: none.

Verdict: approve-with-risks

## Editorial check 1

12/06/26. Scope: Failure Modes and Observability, the bullet "The primary or its zone is down", where the adopted text reads "Non-query calls get `503`" in place of the audited rewrite's "Calls other than queries get `503`". The approving round's `Unaddressed` list is empty, so the correction answers no objection; it was made for the word budget.

**Diff.** `diff design.rewritten.md design.md` shows only that line and the revision log's `editorial:` entry. Nothing else in the body moved.

**Meaning.** Holds. "Query" in this RFC is the availability query, `POST /v1/availability` (NFR6, API), the one call served from query nodes' memory. Both phrasings exclude exactly that call and cover the rest: orders, order reads (which read the primary, so they share the failover budget, NFR11), DC changes, restocks and the catalog's calls (its schema is in this cluster). The sentence's bound, about 60 s unless failover is blocked, and its NFR11 citation are unchanged.

**Contract.** The spec's count gives 3,999 words for `design.md` against the 4,000 budget, 4,001 for the rewrite and 4,000 for the pre-editorial text, as the revision log says. "Non-query" is a hyphen, not a dash; there are no em or en dashes in the file.

**Objections.** None.

Verdict: approve
