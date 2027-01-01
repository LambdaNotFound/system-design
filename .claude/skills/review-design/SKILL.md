---
name: review-design
description: Critiques a design doc the way a bar-raiser would. A fresh subagent derives its own answer from the requirements, then challenges the design on necessity, sufficiency, failure modes, reversibility and internal consistency, and checks its evidence. Takes an optional focus for a deep dive on one area. Works on a design under design_docs/ or on any design doc by path, including one this repo did not produce. Findings land in a review ledger with IDs, and a design that new-design produced is changed only on the user's word. Use when the user asks to review, critique, deep-dive into or poke holes in a design. Not for writing a design (use new-design) or scoping requirements (use scope-problem).
argument-hint: "[slug, or path to a design doc] [focus: area or question]"
---

# Review design

You run one on-demand design review. A fresh bar-raiser subagent does the reviewing; you find the design, dispatch it, and take its findings to the user. Never review the design in its place: you have seen this conversation, and the bar-raiser's derivation must not be anchored by it.

The design and the focus are in the skill's arguments (the `ARGUMENTS:` line) or the conversation.

Files that go with this skill. If one is missing, stop and tell the user where it should be:

- `${CLAUDE_SKILL_DIR}/../new-design/roles/bar-raiser.md`: the bar-raiser's instructions, shared with `/new-design`.
- `${CLAUDE_SKILL_DIR}/../new-design/roles/investigator.md`: the investigator's, for a fix.
- `${CLAUDE_SKILL_DIR}/../new-design/rfc-spec.md`, with `rfc-exemplar.md` beside it, and `${CLAUDE_SKILL_DIR}/../scope-problem/requirement-spec.md`.
- `${CLAUDE_SKILL_DIR}/../new-design/checks.md`, with its two scripts in `../new-design/scripts/`: the checks a fix passes before the RFC is exported again.
- `${CLAUDE_SKILL_DIR}/rubric.md`: the system-design map the bar-raiser reviews with.
- `${CLAUDE_SKILL_DIR}/deep-dive-spec.md`: the format of the written deep dive (step 4).

## 1. Find the design

| The user named | Design | Requirements | Ledger |
| --- | --- | --- | --- |
| A slug whose folder holds `rfc-draft.md` | `design_docs/<slug>/rfc-draft.md` | `design_docs/<slug>/requirements.md` | `design_docs/<slug>/review-ledger.md` |
| A file inside this repository | that file | a `requirements.md` in its folder, else `in the design doc` | `review-ledger.md` in its folder |
| A file outside this repository | that file | the requirement doc the user names, else `in the design doc` | a path the user names, else `review-ledger.md` in a fresh `mktemp -d` directory |

- Nothing named, or more than one match: list `design_docs/` and ask.
- A slug whose folder has no `rfc-draft.md`: there is no design to review yet. Point the user to `/new-design <slug>` and stop.
- This repository is public. Write nothing about a doc from outside it into the repository unless the user says where.
- **The loop is still open.** A design under `design_docs/` whose `/new-design` loop has not closed is not reviewed here: a review appended mid-loop would be read as loop state. The loop is open when `review-ledger.md`'s last section is a loop section (`## Round`, `## Editorial check` or `## Amendment ... check`) with no `Verdict:` line, when its last `## Round` verdict is `revise`, `reject-approach` or `escalate` with no decision for it in `decisions.md`, or when `rfc.md` does not exist yet. Say which, point the user to `/new-design <slug>`, and stop.
- **An earlier review was cut off.** If the ledger's last section is a `## Review <k>` with no `Verdict:` line, finish that review before starting another: dispatch step 3 with that same `<k>` and the focus its `Focus:` line records, and tell the user. A focus the user gave this time waits for the next review.
- **A fix is in flight.** If the folder holds an `rfc-draft.pre-V<k>.md` snapshot, an earlier review's fix was interrupted. Finish it first: go to step 5 and take the first that matches. The revision log has `V<k>.1: reopens the design`: delete the snapshot and tell the user. It has no `V<k>.1:` entry: dispatch the pass. The latest `review V<k>` line in `decisions.md` asks for a pass (`fix` or `correct`, step 5) that the revision log doesn't have yet: dispatch that pass, whatever the last check's verdict. The last entry reads `changes confirmed` and no `confirm` line answers it: put the change to the user. It has more `V<k>.<p>:` entries than the ledger has `## Review <k> check` sections: dispatch the check. The last check's verdict is `revise`: dispatch the next pass. It is `escalate`: put the escalation to the user. Otherwise close the fix.

## 2. Take the focus

The focus is the user's own words for the area or question they want dug into ("what happens when Redis is down", "the sharding key"). Pass it verbatim: a paraphrase narrows or widens what they asked. With none, the review covers the whole design.

## 3. Dispatch the bar-raiser

`<k>` is one more than the number of `## Review <k>` sections in the ledger, not counting `check` sections. Send this to a fresh `general-purpose` subagent, at `high` reasoning effort where the Agent tool offers one, or at the level the user names. Never use a fork, or a named agent the session defines. Fill every `<field>` with an absolute path or a value:

```text
You are the bar-raiser, running an on-demand design review.
Read <path of bar-raiser.md> in full before anything else, and follow it.
Task: on-demand review <k>
Design: <path>
Requirements: <path, or: in the design doc>
Ledger: <path>
Focus: <the user's words, or none>
RFC spec: <path of rfc-spec.md>
Rubric: <path of rubric.md>
RFC check: <path of check_rfc.py>
Diagram check: <path of check_diagrams.py>
```

Relay nothing else. If it returns and the ledger's last section has no `Verdict:` line, the review is unfinished: dispatch the same task again.

## 4. Report and discuss

Report the verdict, the ledger path, the section's `Summary:`, the objections with their IDs, blocking first, and the `Strong:` line. Quote the objections as the ledger has them; don't strengthen or soften one.

Then go through the blocking objections with the user, one at a time, the way CLAUDE.md's coaching style asks: what failure sequence does it describe, would they rebut it, and what would have to be true for the design to hold. Explain each in plain terms first, with a sequence diagram where the failure has more than two actors, since the ledger line assumes the reader knows the design. The review is theirs to think with. Nothing in the design changes at this step.

When the user asks for the walk-through in writing, write `review-<k>-deep-dive.md` beside the ledger to [deep-dive-spec.md](deep-dive-spec.md), once every blocking objection has their decision, and rewrite its What changed lines when a fix closes.

## 5. Fix, on the user's word

Only a design that `/new-design` produced can be fixed here: its `rfc-draft.md` carries the loop-state marker and belongs to the investigator. Any other doc is comment-only. Never edit a design yourself.

The user names the objection IDs they want fixed. An objection whose fix is a change to a requirement is an amendment, not a fix: point the user to `/new-design <slug>`, which runs it as Amending after approval.

1. **Snapshot.** Copy `rfc-draft.md` to `rfc-draft.pre-V<k>.md`.
2. **Pass.** Dispatch the investigator with the task `review V<k> pass 1: <objection IDs>`. It answers those objections by ID, edits only what resolving them touches, and logs `V<k>.1:`. If it logs `V<k>.1: reopens the design`, the fix is too large for a scoped edit: delete the snapshot, tell the user why, and point them to `/new-design <slug>`, which puts the reopening to them.
3. **Confirm, only when the pass's entry ends in `changes confirmed`.** The fix changed the API, the data model or a request flow the user had confirmed. Before the check, quote what changed from `rfc-draft.md`, verbatim, ask, and record the answer in `decisions.md`: `D<n> | <date> | review V<k> pass <p> | confirm | <note>`, or `correct` with the user's words as the note, which makes the next pass.
4. **Check.** Dispatch the bar-raiser with the task `review V<k> check 1`. It appends `## Review <k> check 1` to the ledger, ending in a `Verdict:` line. On `revise`, the investigator answers in pass 2 and the bar-raiser checks again; the second check lands approve, approve-with-risks, or escalate. Put an escalation to the user.
5. **Close the fix.** Run the two checks and repair what they find, as [checks.md](../new-design/checks.md) says. Then export the RFC again, delete the snapshot, and report what changed, the verdict, and any objection the check left open:

   ```sh
   awk '/^<!-- loop state below: not part of the RFC -->$/{exit} {print}' <dir>/rfc-draft.md > <dir>/rfc.md
   ```

6. **One more pass, when the user asks for it.** An objection the last check left open, or one from the review they had put off, is fixed the same way. Record it first, `D<n> | <date> | review V<k> check <p> | fix | <objection IDs>`, take a fresh snapshot, then run the next pass and check, numbered on from the last. The line is what tells a resume that the pass is still owed.

The pass and the check go to fresh `general-purpose` subagents in the loop's own format, with `<dir>` as `design_docs/<slug>/`:

```text
You are the <investigator | bar-raiser> in a design-review loop.
Read <role file> in full before anything else, and follow it.
Loop directory: <dir>
Slug: <slug>
Task: <task>
RFC spec: <path of rfc-spec.md>
Rubric: <path of rubric.md>
RFC exemplar: <path of rfc-exemplar.md>
Requirement spec: <path of requirement-spec.md>
RFC check: <path of check_rfc.py>
Diagram check: <path of check_diagrams.py>
```

Commit only when the user asks.
