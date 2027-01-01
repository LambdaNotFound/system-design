# Review ledger: Google Docs

## Round 1

01/01/27 · design_docs/google-docs/rfc-draft.md

Summary: Merging and ordering hold: the re-run simulation split no runs, and a replaced home can't save an edit. Deletion breaks: a new home isn't told which reports the old one applied, so a confirmed delete can be missed and the document served again. Access has no sizing, and speed no budget.

Derivation:
- One fenced writer per document commits to three zones, then confirms.
- Stable character identities keep deleted text's place for 30 days.
- An edit's identity commits with it and outlives FR4's window.
- Snapshots plus bounded tails serve opens and history.
- Access and deletion gate every save and send, through failovers.
- Readers get a separate path.

Objections:
- R1-1 | blocking | A delete confirmed while a home is being replaced can be lost: no stored relay position says where the new home resumes. The access service doesn't know deletions, so the document reopens (NFR4). | Say how a new home catches up on reports before serving, and how long the relay keeps them.
- R1-2 | should-fix | The relay is unsized: one Raft group ships every report to 351 machines, so output grows sixteenfold at NFR1's fourfold load, and losing it stops everyone. | Estimate its load, and say how it grows.
- R1-3 | should-fix | Failure Modes omits the access service: every open asks it, so opens fail at once, not after NFR5's 5 minutes. Zone recovery needs 150,000 checks/s, three times NFR1's opens. | Its slow and down behavior, and that rate as an open question.
- R1-4 | should-fix | NFR2 has no latency budget. First edits, about 1.1% at 90 an open, wait for graves from object storage; the worst document's past version may replay 0.87 GB. | A budget for edits, opens and versions.
- R1-5 | should-fix | `FULL` refuses every edit lengthening a document past 1 million characters, so undoing a deletion or restoring a longer version fails, which LLD4 forbids. | Exempt undos and restores, and say how the home recognises them.
- R1-6 | should-fix | Applying a resend once rests on `devices.last_n`, whose lifetime is unstated; dropped early, a resend applies twice (NFR3). | State it against FR4's 30 days.

Spot-checks:
- Zero split runs; restore, undo | `sim.py`, `restore.py`, re-run | held
- Offline merge 0.15 s | `merge.cc`, re-run | held
- OT 280 s | `ot.cc`, re-run: 219 s | held
- 0.45 MB a document | `mem.cc`, re-run | held
- Estimates | recomputed | held
- 86,617 and 13,300 rows/s | RocksDB, job-scheduler | held
- 4.8 GB worst document | not re-run | unchecked

Verdict: revise

## Round 2

01/01/27 · design_docs/google-docs/rfc-draft.md

Summary: All six objections from round 1 are closed, and the new access design holds. Replacing a home no longer loses a delete, and no stale role got in when I re-ran the simulations. The crowd is missing: the design doesn't say who sends 100,000 readers their first text, and one diagram has the document's home do it. Access has also grown into a third deep dive, held in diagram boxes. Nothing blocks, but these need an answer.

Derivation (carried from round 1; the last two lines changed by the two amendments):
- One fenced writer per document commits to three zones, then confirms.
- Permanent character and edit identities; snapshots with bounded tails; a separate path for readers.
- A new home catches up on reports before serving.
- While the access service is silent, only a role it vouched for within the hour admits anyone.
- After 5 minutes unconfirmed, no save, send, delete or undelete.

Objections:
- R2-1 | should-fix | Who serves a reader's first text is unsaid. The open diagram has the home do it, so EC5's crowd on a 1-million-character document pulls 100 GB from its editors' machine. | Who serves readers' first text, how fresh it is, and what load reaches the home.
- R2-2 | should-fix | Access and deletion is an unnamed third deep dive: its two diagrams hold 464 words, against 275 in Document Home's, and the first states its rules in boxes. | One paragraph and one diagram; drop the rest or move it below the marker.
- R2-3 | should-fix | The API says repeats get the first answer, but `delete` and `reopen` carry no number. A delete resent after the owner reopened the document elsewhere closes it again. | What makes a repeated delete or reopen harmless.
- R2-4 | nit | LLD3 is cited only under Out of Scope, for encryption; Proposed Solution never cites it. | Its ID where edits go through the home.

Closed: R1-1, R1-2, R1-3, R1-4, R1-5 and R1-6, resolved.

Spot-checks:
- Relay position, devices | `takeover.py`, re-run | held
- Signed roles, two levels, owners' deletes | `role.py`, `link2.py`, `link.py`, re-run | held
- Restore's `seen` | `seen.py`, re-run | held
- Estimates, recovery and speed sums | recomputed | held
- 13,300 rows/s, 35 s after a zone | job-scheduler RFC | held
- Request rates per prefix | S3 guide | held
- Requirement rows, as amended | the brief | held
- RFC and diagram checks, 1,500 words | both scripts | held
- The relay's 5 s election | no measurement yet | unchecked

Verdict: revise

## Round 3

01/01/27 · design_docs/google-docs/rfc-draft.md

Summary: Round 2's four objections are closed. Readers now get their text from a gateway's copy, so a crowd no longer burdens the editors' machine, and a repeated delete does nothing. Merging, takeover and access held when I re-ran the simulations. Two gaps come from those fixes. Nobody has counted what the gateways' constant asking costs the homes. And the API doesn't say how an owner gets the newer role that bringing a document back needs. Neither sinks the design.

Derivation (carried from round 2, unchanged):
- One fenced writer per document commits to three zones, then confirms.
- Permanent character and edit identities; snapshots with bounded tails; a separate path for readers.
- A new home catches up on reports before serving.
- While the access service is silent, only a role it vouched for within the hour admits anyone.
- After 5 minutes unconfirmed, no save, send, delete or undelete.

Objections:
- R3-1 | should-fix | Gateways ask for changes every 3 s, unsized: up to 8.3M asks/s if most sessions read, against 5M edits/s. Each read commits a marker, and at one row each that is 55% more servers. | The asks' rate, and what one marker costs or covers.
- R3-2 | should-fix | `reopen` is ignored unless its role is newer than the deletion, but the API never says where that role comes from, so an owner can't undo a delete as written (NFR4). | That `delete`, `reopen` and opening a deleted document return the state and a new role.

Closed: R2-1, R2-2, R2-3 and R2-4, resolved. Round 1's stay closed.

Spot-checks:
- Repeated delete or reopen changes nothing | `deletes.py`, re-run | held
- Former owners can't delete | `link.py`, re-run | held
- Relay position, 31-day device rows | `takeover.py`, re-run | held
- Signed roles, two levels | `role.py`, `link2.py`, re-run | held
- No run split | `sim.py`, re-run | held
- Crowd 150 MB, gateway copies 5 GB, relay 176 MB/s | recomputed | held
- Servers, memory, recovery and speed sums | recomputed | held
- Requirement rows, as amended | the brief | held
- RFC check, 1,500 words; six diagrams, looked at | both scripts | held
- The relay's takeover within 8 s | no measurement yet | unchecked

Verdict: revise

## Round 4

01/01/27 · design_docs/google-docs/rfc-draft.md

Summary: Round 3's two objections are closed. Gateways ask each partition once for all its documents, and a read checks that a majority still follows instead of writing a row. An owner can undo a delete with the role its answer gave. Nothing blocks, and the simulations held again when I re-ran them. One wording gap remains, and risks that measurements or the access service's team must settle.

Derivation (carried from round 3, unchanged):
- One fenced writer per document commits to three zones, then confirms.
- Permanent character and edit identities; snapshots with bounded tails; a separate path for readers.
- A new home catches up on reports before serving.
- While the access service is silent, only a role it vouched for within the hour admits anyone.
- After 5 minutes unconfirmed, no save, send, delete or undelete.

Objections:
- R4-1 | nit | The API says `open` returns the state, with no condition, so a stranger asking about a deleted document learns that it was deleted. The Evidence table answers them `NO_ACCESS`. | That only someone who still has a level gets the state.

Closed: R3-1 and R3-2, resolved. Earlier ones stay closed.

Spot-checks:
- Asks: 410,000/s, 2,000 a server, 62,000 documents/s | recomputed; `asks.cc`, re-run: 32 ns | held
- A majority check writes nothing and is safe | etcd `raft.go`, `ReadOnlySafe` | held
- 3,663 of 3,734 undos worked | `undo.py`, re-run | held
- The 15 failed undos without a cause | `undo.py`, traced: while the press was delayed, another device reopened the document, and each answer truly said "open" | held
- Deletes, roles, two levels | `deletes.py`, `link.py`, `role.py`, `link2.py`, re-run | held
- Takeover, device rows | `takeover.py`, re-run | held
- No run split; restores | `sim.py`, `restore.py`, `seen.py`, re-run | held
- Servers, memory, relay, recovery and speed sums | recomputed | held
- Requirement rows, as amended | the brief | held
- RFC check, 1,500 words; six diagrams, looked at | both scripts | held
- The relay's takeover within 8 s | no measurement yet | unchecked

Residual risks:
- A relay takeover over 8 s stops a sixteenth of documents | Task 5's drill.
- Under 346,000 rows/s needs more servers | Task 2's load test.
- The access service can't confirm by group, or give both levels | its team's answer, before Task 5.
- Asks cost homes more than the lookup measured | Task 4's load test, which should include them.
- Over 45% of sessions on recently edited documents takes zone recovery past 30 s | Open Question 2's sample.

Unaddressed:
- R4-1

Verdict: approve-with-risks

## Editorial check 1

01/01/27 · design_docs/google-docs/rfc-draft.md

Summary: The edits made after approval keep their meaning. A stranger who opens a deleted document is now told only that they have no access, which closes round 4's last objection, and people who lost access still learn which of their edits were saved. The gateways' load test now covers their constant asking. The other reworded sentences say what the approved text said.

Objections: none.

Closed: R4-1, resolved, inside the sentence it named.

Spot-checks:
- `open`, and the two Evidence rows on it | D7, EC3, compared | held
- "Lengthening edits" for `FULL` | LLD4 | held
- What each replica copies, cut from the prose | the `copies` table and the sealing diagram | held
- "Its size when taken plus 512 KB" | the sealing rule | held
- The sentences reworded in the other five sections | the approved text, compared | held
- 15 undos delayed while another device reopened the document, each told the truth | `undo_trace.py`, re-run | held
- Nothing else changed after the audit | diff against the rewrite | held
- RFC check, 1,500 words, no errors; six diagrams drawn, unchanged since round 4 | both scripts | held

Round 4's residual risks stand.

Verdict: approve
