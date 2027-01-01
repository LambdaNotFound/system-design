# Review ledger: WhatsApp

## Round 1

12/31/26 · design: `design_docs/whatsapp/rfc-draft.md`

Summary: Through lost answers, leaders and datacenters, a message keeps its place, shows once and gets true ticks. Two cases break: an app restored from a backup reuses send numbers, so a new message is ticked though nothing stored it. A datacenter losing only its internet side floods the healthy devices' login line.

Derivation:

- One owner per chat orders messages and member changes, held by two datacenters before the tick (NFR1, NFR3, EC4).
- It remembers message identities 30 days, in typed order (EC1).
- Copies go after a readable save; ticks repeat (FR5).
- Detection, reconnect and push fit in 30 s.

Objections:

- R1-1 | blocking | Step 1 matches only (device, number). A restored app, which Handover allows, types new text under a used number and gets the old place: one tick, nothing stored (FR5, NFR1). | A reused number never returns another message's answer, and the new message gets accepted.
- R1-2 | blocking | A datacenter losing only its internet side still greets, so never counts as lost. Its 317M devices log in as ordinary; healthy ones queue up to 151 s, not 30 (NFR5, read as in D5). | Survivors recognize this loss in time, and healthy logins go first.
- R1-3 | should-fix | Nothing says traffic stays on the second path. Per frame, 40 of 81 routes add 3 s while a datacenter link is down (NFR2). | Say the move lasts; "lost" means silent on both paths.
- R1-4 | should-fix | `unreadable` has no stated outcome. EC3 doesn't excuse a listed device that can't decrypt, so FR1 still owes it the message. | State what the row, window slot and tick do.
- R1-5 | should-fix | RocksDB under Raft gives up TiKV's splitting and repair, but no cost or task says so. | State the cost, and how partitions split, move and regain a lost replica.
- R1-6 | should-fix | "Queued and moving" is undefined. If bytes handed to the socket count as sent, 256 copies at 26 kbit/s need 79 s; the session ends at 20. | Define moving by what the device acknowledged.

Spot-checks:

- Reused number | trace on a copy of `protocol.py` | failed (R1-1)
- Invariants | `protocol.py`, 1,500 runs | held
- One fault within 30 s | `links.py`, 200 runs each | held
- 248 s; 1,940 servers | `capacity.py` | held
- 151 s (R1-2) | `capacity2.py`, loss never noticed | held
- 86,617 overwrites/s | RocksDB page | held
- Votes ignored | Raft, section 6 | held
- Rows, scripts | run | held

Verdict: revise

## Round 2

12/31/26 · design: `design_docs/whatsapp/rfc-draft.md`

Summary: All six round 1 objections are closed: a restored app's new message is stored, a dead internet side is noticed in time, and a short outage disconnects nobody. One promise fails. When 45 connection servers die, their devices should be back in 30 seconds, but the waiting rule described can take 240. Also, a sender's app restored from a backup never encrypts older messages again, so a ticked one can go undelivered.

Derivation, carried from round 1; the Amendments change the last two lines:

- One owner per chat orders messages and member changes, held by two datacenters before the tick (NFR1, NFR3, EC4).
- It remembers message identities 30 days, in typed order (EC1).
- Copies go after a readable save, and ticks repeat (FR5); an undecryptable copy waits for the sender's app (third Amendment).
- Detection, reconnect and push fit in 30 s for one fault, longer past 45M devices; a lost internet side is a lost datacenter.

Objections:

- R2-1 | blocking | Revised in C4: over budget, lost servers' devices wait "up to 240 s". `blip.py`, rerun with 45M devices lost for good, 60% or more on screen, needs 235 s; NFR2 allows 30. | One waiting rule for logins and pushes, meeting the smaller-fault bound and NFR5, tested on both.
- R2-2 | should-fix | Revised in R1: a restored app only confirms asks for older messages. If it's Alice's only one, Bob's ticked message never arrives, though EC3 wants it encrypted again. | State this loss as a cost or Open Question; answer where Bob's phone is provably unchanged.
- R2-3 | nit | "Only the highest stays open" can read as if a login refused with `BUSY` closes the older connection the app is told to keep. | Say a refused login records no attempt.

Spot-checks:

- R1-1, restored app | `restored_id.py` | held
- Protocol invariants | `protocol.py`, 2,100 new seeds | held; it excuses R2-2
- R2-2 | directed trace on a copy of `protocol.py` | failed
- Short outage ends nothing | `blip.py` | held; 45M to 100M devices too
- 45M in 30 s | `capacity3.py`, one line in order | held, but `blip.py` uses another rule (R2-1)
- Healthy logins wait 0 s | `capacity3.py` | held
- 40 of 81; 81 s in one session | `perframe.py`, `slow.py` | held
- 465 TB, 80 s, 1,940 servers | recomputed | held
- Snapshots; push priority; TiKV's parts | Raft, Firebase, TiKV pages | held
- Rows, both scripts, 1,468 words | run | held

Closed: R1-1 to R1-6, resolved.

Verdict: revise

## Round 3

12/31/26 · design: `design_docs/whatsapp/rfc-draft.md`

Summary: Nothing blocking is left. One waiting line brings 45 dead servers' devices back in 27 seconds and a lost datacenter's in 216. Three gaps remain: a restored app can still hand a delivered message to a number's new owner, a push waiting in line can be forgotten, and the login rate that every recovery time rests on is an unlisted guess.

Derivation, carried from round 2; the fourth Amendment changes the last line:

- One owner per chat orders messages and member changes, in two datacenters before the tick (NFR1, NFR3, EC4), and remembers identities 30 days (EC1).
- Copies go after a readable save; ticks repeat (FR5); an undecryptable copy waits for the sender's app (EC3).
- One fault heals within 30 s, longer past 45M devices; a lost internet side is a lost datacenter.
- A restored app stays silent on old messages unless it can prove the phone is unchanged.

Objections:

- R3-1 | should-fix | Revised in R2: a restored app resends a message its backup held unsent, encrypting for Bob's new phone. "The one it encrypted for" then matches: his number's new owner gets a delivered message (EC3). | The figure excludes such messages, as the model does.
- R3-2 | should-fix | Revised in R2: a push now waits in line, but nothing says when `pushed` is set. If on joining, a server or leader dying meanwhile leaves the phone unwoken (EC2, first Amendment). | Set it when the push leaves; say who queues it again.
- R3-3 | should-fix | Recovery assumes 1.5M logins/s a datacenter, 3,158 a server, with no source. At 10% less, 45M devices miss 30 s; at 15% less, a lost datacenter misses 5 minutes. | An Open Question with those consequences, or spare capacity.
- R3-4 | nit | 465 TB over 2,400 servers is 0.2 TB each; the 0.6 needs three replicas, which the bullet doesn't show. | Show the factor.

Spot-checks:

- R2-1, one line | `line.py`, new seed | held
- R3-3 | `line.py` at 95, 90 and 85% of the login rate | 95% held, 90% and 85% failed
- Protocol | `protocol.py`, 1,500 new seeds | held
- R3-1 | directed trace; same seeds without the unsent rule | failed, 5 runs
- R2-2, unchanged phone | `restored_ask.py` | held
- R1-1, R1-3, R1-6 stay closed | `restored_id.py`, `perframe.py`, `slow.py` | held
- 8 minutes; 1,940 servers; 7.8 GB | recomputed | held
- 1M connections; ten days | High Scalability, Cassandra | held
- Rows, both scripts, 1,481 words | run | held

Closed: R2-1, R2-2, R2-3, resolved.

Verdict: revise

## Round 4

12/31/26 · design: `design_docs/whatsapp/rfc-draft.md`

Summary: The four round 3 objections are closed, and nothing blocking or should-fix is left. A restored app no longer hands a delivered message to a number's new owner. A push waiting in line survives its server and its leader. The login rate is now an open question with its consequences. Through a lost answer, leader, connection or datacenter, a message keeps its place, shows once and gets no false tick. Four assumptions need measuring.

Derivation, carried from round 3 unchanged:

- One owner per chat orders messages and member changes, in two datacenters before the tick (NFR1, NFR3, EC4), and remembers identities 30 days (EC1).
- Copies go after a readable save; ticks repeat (FR5); an undecryptable copy waits for the sender's app (EC3).
- One fault heals within 30 s, longer past 45M devices; a lost internet side is a lost datacenter.
- A restored app stays silent on old messages unless it can prove the phone is unchanged.

Objections:

- R4-1 | nit | Revised in R3: "its messages held" doesn't say by whom. If by the server, they count as delivered, and after 10 s the app changes servers, losing its place. | Say the app holds them.
- R4-2 | nit | Revised in R3: a restored app ignores asks for messages its backup held unsent, even when the asker's phone key is already in that backup, proving the phone unchanged (EC3). | Let that key count, or state the wider loss as chosen.

Spot-checks:

- R3-1 | `p32.py`; `protocol.py`, 1,500 seeds without the rule | held; 3 fail without it
- R3-2 | `push_line.py` | held: none forgotten, slowest 244 s
- R3-3 | `rate.py`, recomputed | held
- R3-4; 1,940 servers; 7.8 GB; 25.3 rows | recomputed | held
- Protocol | `protocol.py`, 6,000 new seeds | held; one trips the model's own check, wrongly: a phone replaced before confirming its save leaves nobody to report it
- Earlier closures | `restored_id.py`, `restored_ask.py`, `directed_p8.py`, `perframe.py`, `slow.py` | held
- Kafka's discarding; Messenger's queue; RocksDB's periodic rewrite | their pages, header | held
- Rows, both scripts, 1,485 words, Appendix 300 | run | held

Closed: R3-1 to R3-4, resolved.

Residual risks:

- Logins run over 6% below 3,158/s a server (Open Question 5): a 45M-device fault misses 30 s.
- A third of the leaders take over 30 s to replace (Open Question 2): NFR5 fails.
- A partition server writes under 280,000 rows/s (Open Question 1): 2,400 can't carry a spike.
- Messages average over 3.3 copies (Open Question 4): EC5's backlog outlasts 10 minutes.

Unaddressed: R4-1, R4-2.

Verdict: approve-with-risks

## Editorial check 1

12/31/26 · design: `design_docs/whatsapp/rfc-draft.md`

Summary: R4-1 is closed: the app plainly holds its messages while in line. R4-2 is closed for an app restored once: Bob's unchanged phone gets the message, his changed phone doesn't. But the new rule trusts whichever backup was restored last. An app restored twice, with the message still unsent, can hand a delivered message to a number's new owner. The approved text was safe here.

Objections:

- E1-1 | should-fix | Reopens R3-1. Alice's restored app learns Bob's new phone key, is backed up before resending, then restored again. That backup holds the key, so the new phone gets a delivered message (EC3). | Count a key only if every restored backup holding the message unsent held it; rerun, updating both rows.

Spot-checks:

- R4-1 | against the figure's 10 s rule | held
- R4-2, R3-1, one restore | `r42.py`, `p32.py` | held
- Two restores | directed trace on a copy of `protocol.py` | failed; the rule before R4-2 passes
- "No failure" | `protocol.py`, 6,000 new seeds, and 6,000 with the backup's own lists | held; the second failed once (seed 9300812, E1-1)
- E1-1's resolution | tried on a copy | held
- The row's totals; 13 of 2,000 | summed, rerun | held
- Only named sections changed | diff | held
- Both scripts, 1,491 words, the figure | run, looked at | held

Closed: R4-1, R4-2, resolved.

Verdict: revise

## Editorial check 2

12/31/26 · design: `design_docs/whatsapp/rfc-draft.md`

Summary: E1-1 is closed. The rule round 4 approved is back, word for word: a restored app never answers for a message its backup held unsent, unless a tick shows it the asker's phone key. An app restored twice no longer hands a delivered message to a number's new owner. The price is still stated under the figure: Bob may never get such a message, even on an unchanged phone.

Objections: none.

Spot-checks:

- Encrypting again and both Evidence rows match the approved text | diff with `rfc-draft.pre-editorial.md` | held
- Nothing else above the loop's records changed | commit diff | held
- E1-1, second backup before, during and after the resend | `twice.py`, on copies | held; R4-2's rule fails the first
- R3-1 and R2-2 stay closed | `p32.py`, `restored_ask.py` | held
- "No failure" | `protocol.py`, 6,000 new seeds | held; 4 of 2,000 fail without the unsent rule
- The restored row's totals; 5,752 restores | summed from the runs | held
- Both scripts, 1,493 words, the figure | run, looked at | held

Closed: E1-1, resolved. R4-2 stays closed: the loss is stated.

Residual risks, added to round 4's four:

- A later backup drops the mark that an earlier one held a message unsent: after a second restore, the new phone gets a delivered message (EC3). Task 5 must keep the mark; only the loop's records say so.

Unaddressed: none.

Verdict: approve-with-risks

## Editorial check 3

12/31/26 · design: `design_docs/whatsapp/rfc-draft.md`

Summary: The missing line is now in the RFC's own text. A new box in the figure says that a restored app marks any message its backup held unsent, and that every later backup and restore keeps the mark, even once the message is sent. It also says what goes wrong otherwise: after a second restore, a delivered message can reach whoever holds Bob's number now. The rule itself is unchanged, and editorial check 2's residual risk is closed.

Objections: none.

Spot-checks:

- The box says what D16 asks, and no rule changes | `decisions.md`, D16; the fourth Amendment | held
- Only the box, its arrow, one Evidence row and the `E2:` entry changed | commit diff | held
- The new Evidence row | `twice.py` rerun on my copies, mark kept and mark dropped | held: silent in all three; dropped, it answers the new phone in the last
- The arrow reaches the question that uses the mark, and no line crosses a box | figure drawn, looked at | held
- Both scripts, 1,500 of 1,500 words | run | held, no errors or warnings

Closed: editorial check 2's residual risk, resolved.

Residual risks: round 4's four, unchanged, with their triggers there. None added.

Unaddressed: none.

Verdict: approve-with-risks
