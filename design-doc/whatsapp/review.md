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
