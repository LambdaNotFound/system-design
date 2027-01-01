# Review ledger: Whatnot

## Round 1

12/30/26 · design_docs/whatnot/rfc-draft.md

Summary: One recorded winner holds: the version guard keeps each show one chain, and nothing is announced before it commits.
But an owner that reaches the store and not the gateways sells an item nobody can bid on.
And the overload rule accepts bids it then answers late.

Derivation:

- One owner per auction judges in arrival order, commits in batches, answers after.
- The store refuses a replaced owner; stops outlive the machine.
- Gateways push the latest versioned state, without the secret maximum.
- Bounded queues refuse the newest; shows are isolated.

Objections:

R1-1 | blocking | An owner reaching the store but no gateway keeps beating, so nobody claims its shows. Its clock runs while viewers get `PAUSED`, then it sells (EC1, NFR4). Failure Modes says another server claims them. | Losing the gateways stops the clock and hands over the shows.
R1-2 | blocking | `BUSY` tests the oldest bid's wait, not the newcomer's. In a burst at twice the judging rate, accepted bids wait up to 300 ms; at ten times, 1.5 s (simulated, EC3). | Admission bounds the new bid's own wait, commit included.
R1-3 | should-fix | Takeover trusts beats unmoved for 3 s, but a dead store node stalls ranges 2 to 7 s. If it led `servers`, all look dead, and the first to recover claims healthy servers' shows. | Takeover tells a stalled store from a dead server.
R1-4 | should-fix | When a commit lands but its reply is lost, the repeat is refused. The diagram reads refusal as a takeover and drops the show, which nobody claims: its server still beats. | Say how an owner recognizes its own commit.
R1-5 | should-fix | "Delays no other show" rests on separate loops, but the big show shares a machine with 832 others, and refusing a flood costs CPU. Placement is unstated (NFR1). | Name the limit or placement that isolates it.
R1-6 | should-fix | Kafka loses to "two writes a crash can split", but a consumer can derive each sale from the logged Close, keyed by show and auction. | Answer that version, with its real cost.

Held back: where the saved card is checked, and bidding while the payment provider is down (EC4).

Spot-checks:

- 2 to 7 s stall | `config.go` | held
- Patroni's 20 s | its docs | held
- p99 answers | own simulation | held
- Messages, CPU, storage | recomputed | held
- 150 ms rule | own simulation | failed, R1-2
- Cut-off server claimed | Fan-out | failed, R1-1
- Requirement rows, scripts | run | held

Verdict: revise

## Round 2

12/30/26 · design_docs/whatnot/rfc-draft.md

Summary: All six round 1 objections are closed, and nothing blocking is open.
Admission, takeover through a store stall, and moving viewers off a cut-off zone hold when simulated here.
Four gaps remain: a sale before an owner notices it is cut off, where the saved card is read, a lost "video is back" report, and a show's first owner.

Derivation (carried forward; no amendment, and no rebuttal changed it):

- One owner per auction judges in arrival order, commits, then answers.
- The store refuses a replaced owner; stops outlive the machine.
- Gateways push the latest versioned state, without the secret maximum.
- Bounded queues refuse the newest; shows are isolated.

Closed: R1-1 to R1-6, resolved.

Objections:

R2-1 | should-fix | Revised by R1-1: an owner cut off from the gateways counts 2 s before stopping. Auctions ending inside them still sell, though last bids couldn't arrive (EC1). | Close only on fresh proof of reach, or state the limit.
R2-2 | should-fix | Held back in round 1: "Gateways check cards (LLD2)" points at the outside provider; no table holds a saved card. If the check calls it, an outage stops bidding (EC4). | Say what the check reads, and that it works with the provider down.
R2-3 | should-fix | A stop ends once provider and seller's app "both clear it", but Evidence says provider events can be lost. One lost clear cancels a healthy auction at 60 s (EC1). | Let a stop end without the provider's clear event.
R2-4 | should-fix | Takeover replaces an owner, but nothing says which server owns a show going live, or how a gateway finds a show's owner to pass bids to. | Name how the first owner is set and bids are routed.
R2-5 | nit | A bid under the first price is told `OUTBID` when nobody has bid (FR2). | Refuse it with a reason.

Spot-checks:

- p99 answers with the new `BUSY` rule | own simulation, 193 ms at most | held
- Stall names nobody dead | own model | held
- Cut-off zone, 9.7 and 24.4 s | own simulation, 10.5 and 24.4 | held
- 916,000 phones, 2.6 s; 1.1 cores; half a core | recomputed | held
- 2.04 to 6.70 s lease move | `config.go`, pinned commit | held
- Patroni's 20 s minimum | its docs | held
- Unanswered commit safe to repeat | its docs | held
- Requirement rows, word count, scripts | run | held
- 7.9 µs a message, 344 µs a handshake | not rerun | unchecked

Verdict: revise

## Round 3

12/30/26 · design_docs/whatnot/rfc-draft.md

Summary: All five round 2 objections are closed, and nothing blocking is open.
Sales during a cut, saved cards, first owners and routing now have mechanisms that hold when walked through.
Two gaps remain, both in the revised handling of a dropped video.
A seller's phone that loses signal may never stop its clock.
And the 0.4% cancellation figure leaves out the very videos its sentence is about.

Derivation (carried forward; no amendment, and no rebuttal changed it):

- One owner per auction judges in arrival order, commits, then answers.
- The store refuses a replaced owner; stops outlive the machine.
- Gateways push the latest versioned state, without the secret maximum.
- Bounded queues refuse the newest; shows are isolated.

Closed: R2-1 to R2-5, resolved.

Objections:

R3-1 | should-fix | Revised by R2-3: a seller's phone losing signal silences its app too, and the provider's one event may be lost or reach a dying owner. The clock runs on blind, though the app's silence and the listing both show it (EC1). | Say what stops the clock when neither report arrives, or why those signals can't.
R3-2 | should-fix | Revised by R2-3: "0.4%" follows "video back in a stop's last 10 s", but the simulation returns every video by 50 s. Spread over 60 s, its own script cancels 10.9%, past the 1% set at checkpoint 7. | State the figure for returns over the whole stop, and put it to the decider.

Spot-checks:

- 0.4% of 1,000 dropping together | author's script rerun, 0.39% | held for returns within 50 s only, R3-2
- The same with returns over 60 s | own simulation 8.6%, author's script 10.9% | failed, R3-2
- Stops outlast drops by about 5 s | own simulation, median 4.7, p99 9.7 | held
- A pass takes 10 s | recomputed | held
- `ListStreams`: 100 a page, a token, health | botocore service file | held
- Lister replaced within 5 s | recomputed, 4.4 s | held
- Card checks, 6,000 and 30,000 reads/s | recomputed | held
- Close's extra traffic, 10,000 messages/s | recomputed | held
- 5 calls/s limit | AWS quotas page, blocked here | unchecked
- Requirement rows, word counts, scripts, five of seven diagrams viewed | run | held

Verdict: revise

## Round 4

12/30/26 · design_docs/whatnot/rfc-draft.md

Summary: Both round 3 objections are closed, nothing blocking is open, and the design is approved with risks.
A seller's app that falls silent for 6 s now stops the clock, and a false alarm costs seconds, not the auction.
The cancellation figure now covers the whole stop, and the staff engineer accepted it.
One wording gap remains: a sale just after an unnoticed video drop is a known limit that the RFC's body doesn't state.

Derivation (carried forward, unchanged):

- One owner per auction judges in arrival order, commits, then answers.
- The store refuses a replaced owner; stops outlive the machine.
- Gateways push the latest versioned state, without the secret maximum.
- Bounded queues refuse the newest; shows are isolated.

Closed: R3-1 and R3-2, resolved.

Objections:

R4-1 | nit | An auction ending within 6 s of an undetected drop can still sell (EC1). Only Evidence says so; Failure Modes names a wrong app as the sole blind gap. D9 ordered the move. | State this limit in Failure Modes, within the word budget.

Spot-checks:

- 61% and 11% cancelled | own model, 62.3% and 10.4%; author's script, 60.5% and 10.9% | held
- No rule waiting for the provider gets under 1% | recomputed, 2.5% and 5.9% | held
- Silence stops the clock 5 to 6 s after signal is lost, outlasting a gateway change | recomputed | held
- A silent app with healthy video pauses about 7 s, 16 at worst, never cancelled | author's script rerun | held
- A page never resumes a show whose phone is gone | own model, 0 of 15,000 | held
- New owner resumes on fresh word within NFR4 | walked through, 6 s; 21 s after a zone loss | held
- 5 calls/s limit | AWS page, blocked here | unchecked
- Requirement rows, word counts, scripts, changed diagrams viewed | run | held

Residual risks:

- Healthy auctions cancelled when drops run long | more than 1% of healthy stops end cancelled once live; then amend EC1's 60 s (D9).
- A sale nobody could see | the video drops unnoticed in an auction's last 6 s.
- Bidding goes on blind | the app wrongly says up while the provider's event or pages are lost.
- Stops last longer and cancel more | Task 2 finds listing slower than 200 ms a call, or impossible.
- Recovery times are simulated, not measured | Task 2's takeover or Task 4's zone drill misses NFR4 or NFR5.

Unaddressed:

- R4-1

Verdict: approve-with-risks

## Editorial check 1

12/31/26 · design_docs/whatnot/rfc-draft.md

Summary: The corrections hold, and R4-1 is closed.
Failure Modes now states the limit D9 asked for: an auction ending within 5 to 6 s of an undetected video drop can sell.
The three trims made to pay for it lose no meaning, and nothing else changed after the audited rewrite.
Round 4's residual risks stand as written.

Closed: R4-1, resolved.

Objections: none

Spot-checks:

- Only the four named passages differ from the audited text, loop state aside | `diff` against `rfc-draft.rewritten.md` | held
- 5 to 6 s | the 6 s silence rule, reports every second, recomputed; D9 | held
- The wrong-app gap still needs both faults, the app wrong and the event or pages lost | the old bullet | held
- "Three modes:" | three bullets follow | held
- Why phones ask another zone, cut from the lead-in | the diagram's notes, viewed | held
- Database row's con without "at 5 ms each" | Problem Statement; the Pro's 200 changes/s against NFR1's 500 | held
- Body 1,500 of 1,500 words, Appendix 300 of 300, no dashes | run | held
- RFC check, no errors, one warning: the architecture diagram is still a brief, drawn at Close | run | held
- Diagram check, seven drawn, no errors | run | held

Verdict: approve
