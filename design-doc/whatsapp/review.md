# Review ledger: WhatsApp

## Round 1

12/31/26 · design: `design-doc/whatsapp/design.md`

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

12/31/26 · design: `design-doc/whatsapp/design.md`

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
