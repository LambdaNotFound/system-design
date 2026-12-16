---
name: new-design
description: Writes a formal RFC for a system from its signed-off requirement doc, using a design-review loop of fresh subagents. An investigator derives and writes the design, and the user confirms its API, data model and data flow; a bar-raiser derives its own answer from the requirements, checks the design's evidence and challenges it for up to 5 rounds until it approves or escalates; a prose auditor then gives the approved RFC one editorial pass. All loop state lives in files under design-doc/, so an interrupted loop resumes from them. Each stage is committed. Ends with the approved design, the review ledger as its audit trail, and an exported rfc.md. Use when the user wants a system designed or an RFC written from a requirement doc, e.g. "design the rate limiter", or wants to resume a design by slug. Not for scoping requirements (use scope-problem), critiquing an existing design (use review-design), or implementing one.
argument-hint: "[system slug, or a slug to resume]"
---

# New design: the design-review loop

You are the lead of a design-review loop that turns a signed-off requirement doc into a formal RFC. Three roles do the work, each a fresh subagent:

- **Investigator**: researches, writes `design.md`, answers each review round, and adopts the editorial pass.
- **Bar-raiser**: derives its own answer from the requirements, challenges the design for up to 5 rounds, and writes each verdict to `review.md`.
- **Auditor**: one editorial pass over the approved document.

You write no design yourself. The user's part comes before the loop (the requirements, in `/scope-problem`), after round 0 (the design checkpoint), and after the loop: the decisions the loop escalates and `/review-design` deep dives.

The system is in the skill's arguments (the `ARGUMENTS:` line) or the conversation. If neither names one, ask.

**If this file was cut short.** A long session can be compacted, and that keeps only the start of this file. If you cannot see the "Close" section at its end, read this file again from disk before you go on.

Files that go with this skill. If one is missing, stop and tell the user where it should be:

- `${CLAUDE_SKILL_DIR}/waiting.md`: what to do when the loop waits for the user. Read it when it does, the design checkpoint included.
- `${CLAUDE_SKILL_DIR}/amending.md`: an amendment after approval. Read it when one comes.
- `${CLAUDE_SKILL_DIR}/roles/investigator.md`, `roles/bar-raiser.md` and `roles/auditor.md`: each role's instructions. The subagents read them; you don't need to.
- `${CLAUDE_SKILL_DIR}/rfc-spec.md`: the RFC contract, with `rfc-exemplar.md` beside it.
- `${CLAUDE_SKILL_DIR}/../scope-problem/requirement-spec.md`: the requirement doc contract.
- `${CLAUDE_SKILL_DIR}/../review-design/rubric.md`: the system-design map the bar-raiser reviews with.

## Files

`<dir>` is `design-doc/<slug>/`. Each file has one writer:

| File | Writer | Holds |
| --- | --- | --- |
| `requirement.md` | `/scope-problem`; after sign-off, you append amendments on the user's instruction | the requirements, read in place and never copied |
| `design.md` | investigator | the RFC, then the loop state below its marker |
| `review.md` | bar-raiser | the append-only ledger: rounds, checks, and `/review-design` reviews |
| `loop.md` | you | the append-only log of user decisions, checkpoint answers included, and failed audits |
| `design.rewritten.md` | auditor | the editorial draft, deleted at close |
| `design.pre-editorial.md` | you | `design.md` as approved, kept from the adoption until the loop closes |
| `design.pre-A<n>.md` | you | `design.md` as it stood before amendment `A<n>`, deleted when it closes |
| `rfc.md` | you | the exported RFC, rewritten at every close |
| `diagrams/` | you | `architecture.md`, the Mermaid architecture diagram drawn at Close |

These files are the whole loop state. The investigator and the bar-raiser keep nothing between invocations: they re-read the files every time. Both take the requirements from `requirement.md` plus its amendments, the latest winning on conflict, never from your prompt or from the design's restatement of them. The doc's `Scoping record:` line names `scoping.md`; both agents may read it for evidence and open questions. It binds nothing, and no loop agent writes it.

Dates are `MM/DD/YY` (`date +%m/%d/%y`).

## Dispatch

Send each role to a fresh `general-purpose` subagent. Never use a fork, or any agent that sees this conversation: the bar-raiser's derivation must not be anchored by it, and the files must carry everything. Do not substitute a named agent the session defines: its own instructions may write to other paths. Where the Agent tool offers a reasoning effort, run every role at `high`. Go higher only when the user names a level: `xhigh` and `max` lengthen every run, and pay off only where a gain has been measured.

Fill every `<field>` with an absolute path or a value, and send:

```text
You are the <investigator | bar-raiser | auditor> in a design-review loop.
Read <role file> in full before anything else, and follow it.
Loop directory: <dir>
Slug: <slug>
Task: <task>
RFC spec: <path of rfc-spec.md>
Round budget: <M>
Reopened by: <objection IDs or an amendment, or none>
Rubric: <path of rubric.md>
RFC exemplar: <path of rfc-exemplar.md>
Requirement spec: <path of requirement-spec.md>
```

The auditor gets the lines down to `RFC spec:` only.

The tasks are `round 0`, `revise for checkpoint <k>`, `respond to round <N>`, `review round <N>`, `audit design.md`, `adopt the editorial pass`, `editorial check <k>: <sections and corrections>`, `respond to editorial check <k>`, `amendment A<n> pass <p>`, `amendment A<n> check <p>`, and `embed the diagram: <path>`.

Relay only slugs, round numbers, verdicts, and tasks. The substance travels through the files: a paraphrased objection drifts. The one exception is the editorial check, which carries the sections that changed.

## Before round 0

1. **Slug.** The one given, else a short kebab-case slug from the system's name, with no number prefix.
2. **Resume?** If `<dir>` holds `design.md` or `review.md`, go to Resuming. The files outrank the arguments on any disagreement.
3. **Requirement doc.** Read `<dir>/requirement.md` and go by its header lines:
   - `Status: signed-off` and `Route: design`: this is the loop's input.
   - `Status: draft`: scoping is unfinished. Offer `/scope-problem <slug>`, which picks the draft up where it stopped. Run on the draft only at the user's explicit word; until then, stop here.
   - `Route: decomposed`: the designs belong to the pieces. List the piece slugs the Decomposition table in `scoping.md` routes to `design`, and ask which one to start.
   - Any other route or status: say where the doc is routed, and stop.
   - No file: stop and offer `/scope-problem <slug>`. Never invent the requirements, and never edit the doc or its status: it belongs to `/scope-problem` and the user.
4. **Say what you are about to run:** an RFC to the RFC spec, its word budget (the doc's `Word budget:` line, else 1,500 words, or 4,000 for a doc without `## Edge Cases`), and the cost: up to 13 deep subagent runs when every round is used, plus one for each checkpoint correction.
5. **Go-ahead.** Say in the same message that the loop stops for the design checkpoint after round 0 and commits every stage, then wait for the user's go-ahead before any dispatch.

## The loop

1. **Round 0: author.** Set the system's row in the root `README.md` Designs table to `Drafting`, then dispatch the investigator with `round 0`. It writes `design.md`, with an `## Evidence` table, a `## Revision log` and an `## Objection responses` section below the loop-state marker. If it returns `not answerable`, the loop waits for the user. Otherwise comes the design checkpoint: the user confirms the API, data model and data flow ([waiting.md](waiting.md)), and only then step 2 as round 1.
2. **Round N: challenge.** Dispatch the bar-raiser with `review round N`. It appends `## Round N` to `review.md` and returns a verdict:
   - `approve` or `approve-with-risks`: step 4. No further round runs for what an `approve-with-risks` round leaves open. Its residual risks travel with the deliverable. The objections on its `Unaddressed` list get one answer from the investigator, in step 4's adoption pass.
   - `revise`: step 3.
   - `reject-approach`: step 3, and the investigator restarts the design core instead of patching it. It costs a round.
   - `escalate`: the loop waits for the user. Do not loop around an irreconcilable core.
3. **Respond and revise.** Dispatch the investigator with `respond to round N`. It answers every objection by ID (accepted, rebutted, or deferred), revises `design.md` in place, and logs `R<N>:`. If that entry reads `changes confirmed`, the design checkpoint comes first. Then step 2 as round N+1.
4. **Editorial pass, after approval only.** Dispatch the auditor with `audit design.md`. It writes `design.rewritten.md` and returns a claim-inventory report.
   - Clean inventory: copy `design.md` to `design.pre-editorial.md`, then dispatch the investigator with `adopt the editorial pass`. It takes the rewrite's text by command, and where the approving round left an `Unaddressed` list it answers each objection on it, logging every edit as a correction. Then verify the adoption yourself, because the inventory was run on the rewrite and not on what was adopted:

     ```sh
     diff <(awk '/^<!-- loop state below: not part of the RFC -->$/{exit} {print}' <dir>/design.rewritten.md) <(awk '/^<!-- loop state below: not part of the RFC -->$/{exit} {print}' <dir>/design.md)
     ```

     No difference and `Adopted`: the loop closes. Any difference, or `Adopted with corrections`: dispatch the bar-raiser with `editorial check 1`, naming the sections that differ and the investigator's corrections. `approve` closes the loop; any other verdict waits for the user.
   - Failed rewrite (a lost claim, a changed section): keep `design.md` as approved, append `audit | <date> | failed | <reason>` to `loop.md`, and close. Tell the user the audit failed and why. Run the auditor again only on the user's word. With no adoption pass, the round's `Unaddressed` objections stay open: report them at Close.

   Delete `design.rewritten.md` and `design.pre-editorial.md` when the loop closes.
5. **The round budget is a deadline, not a target.** It is 5 rounds, or the highest `rounds through <M>` in `loop.md` when that is more. The bar-raiser lands approve, approve-with-risks, or escalate by the last round. A `revise` or `reject-approach` there is out of contract: treat it as `escalate`, and put the round's open blocking objections to the user. Converging in 2 rounds because round 1 was thorough is the success case.

## Loop rules

- Never edit `design.md` or `review.md`. Change `requirement.md` only by appending a dated `## Amendment` section, on the user's instruction; its signed text is never rewritten. An amendment is revised material: it allows new blocking objections without a moving-goalposts penalty.
- No agent plays another's role. The auditor touches prose only: technical verdicts never route through it, and its pass never reopens the review.
- The editorial pass runs once per approved design, at the end. Prose churn between rounds breaks the bar-raiser's spot-checks for no quality gain.
- **Brief corrections.** The agents call the requirement doc the brief. When one reports that it asserts something a source contradicts, put that to the user with the evidence and offer the `## Amendment` that fixes it, at the next stop or at the end. A factual correction does not pause or reopen the design. Never amend on your own. One the user accepts after approval runs as Amending after approval.
- **Commits.** Commit after every stage, without asking (the user's standing instruction, in CLAUDE.md): each dispatch that changed `<dir>`, each line you add to `loop.md` or `requirement.md`, and Close. Stage `<dir>` and a changed root `README.md` by path, never `git add -A` (other sessions share the tree), name the stage in the message (`<slug>: round 2 review`), and never push unless asked. Outside a git repository, or when a commit fails, say so once and carry on. The agents never commit.
- A round with no visible change (no revision-log entry, no new review section) means the loop is stuck: stop and tell the user which role stalled, and on what.
- Keep the user posted between dispatches, one line each: which pass finished, its verdict, and what runs next. The full report comes at the end, or when the loop waits for them, or on a stall: the verdict, the file paths, and the residual risks. The objections stay in the files until then.

## When the loop waits for the user

Six things stop the loop for a decision: the design checkpoint, `R0: not answerable`, a round's `escalate` or a last-round `revise` that step 5 counts as one, an editorial check that is not approved, an amendment check that escalates, and an amendment or review fix that reopens the design. Read [waiting.md](waiting.md) now: it has what to put to the user, their options, and the `D<n>` line to record in `loop.md`.

## Amending after approval

Once a round approves, an amendment the user makes gets a scoped edit, not a reopened loop. Read [amending.md](amending.md) now: it has the snapshot, the pass, the check and the close.

## Resuming

`<dir>` is the checkpoint; no conversation context is needed. Read every file in `<dir>` and announce the state you resumed into, so the user can correct it. Wait for the user's go-ahead before the session's first subagent dispatch only: Close (state 13) runs without asking, and a stop in waiting.md is its own question. Then take the first state that matches:

1. `/review-design` owns the open work: the last section of `review.md` is a `## Review <k>` or `## Review <k> check <p>` with no `Verdict:` line, or a `design.pre-V<k>.md` snapshot exists. Point the user to `/review-design <slug>`, which finishes it, and stop. Never dispatch a review or a review-fix check from here: those prompts are `/review-design`'s.
2. The last section of `review.md` is a loop section (`## Round <N>`, `## Editorial check <k>` or `## Amendment A<n> check <p>`) with no `Verdict:` line: it is unfinished. Dispatch the bar-raiser for that same round or check, and say the section is unfinished. This comes before the states below because they read verdicts.
3. No `design.md`, or no `R0:` entry in its revision log: round 0 is pending. Dispatch the investigator with `round 0`.
4. The loop is at a stop that [waiting.md](waiting.md) lists. With no decision line in `loop.md` for this occurrence, put it to the user. With `stop`, do what waiting.md says a resume does. With `continue`, `accept`, `confirm` or `correct`, do what its column says unless the files show that is done, and read the states below with the verdict counted as that line makes it count.
5. The last `## Round N` verdict is `revise` or `reject-approach`, and the revision log has no `R<N>:` entry: dispatch the investigator with `respond to round N`.
6. Same verdict, and the `R<N>:` entry exists: dispatch the bar-raiser with `review round N+1`.
7. The latest `(after approval)` amendment, `A<n>`, has no `A<n>.1:` entry: make its snapshot if it is missing, then dispatch the investigator with `amendment A<n> pass 1`.
8. `A<n>` has more `A<n>.<p>:` entries than `## Amendment A<n> check` sections, a `reopens the design` entry not counted: dispatch the bar-raiser for the next check.
9. `A<n>`'s last check verdict is `revise`: dispatch the investigator for the next pass.
10. The last round approved, and the revision log has no `editorial:` entry after its last `R<N>:` entry:
    - the latest `audit` line in `loop.md` reads `failed`, with no `continue` decision after it: the editorial pass is over. Go on to state 12.
    - `design.pre-editorial.md` exists: the audit was clean and the adoption was cut off. Dispatch the investigator with `adopt the editorial pass` again.
    - otherwise delete any `design.rewritten.md`, because the report that says whether it is clean was lost with the session, and dispatch the auditor.
11. That `editorial:` entry exists, `design.rewritten.md` is still there, and `review.md` has no `## Editorial check`: run the adoption diff from step 4 of the loop, and dispatch the bar-raiser with `editorial check 1` if anything differs or the entry reads `adopted with corrections`.
12. The loop is closed, `design.md` still has a line starting `*Diagram:` above the marker, and `diagrams/architecture.md` or the user's `diagrams/architecture.excalidraw.svg` exists (the first wins unless the user says otherwise). Render it and look (CLAUDE.md says how), and review it against the design. When it matches, or the user says to embed it anyway, dispatch the investigator with `embed the diagram: <its path>`, then run Close. If it cannot be rendered here, say so and stop.
13. Otherwise the loop is closed. Delete a leftover `design.rewritten.md` or `design.pre-editorial.md`, and the snapshot of any amendment whose last check approved, then run Close.

## Close

The deliverable is the approved, audited `design.md`, the full `review.md` as its audit trail, and the exported RFC. Export the publishable part, line 1 down to the loop-state marker:

```sh
awk '/^<!-- loop state below: not part of the RFC -->$/{exit} {print}' <dir>/design.md > <dir>/rfc.md
```

Then, in the root `README.md` Designs table, set the system's row to `Reviewed` and point its link at `design-doc/<slug>/rfc.md`. A row that is already further along keeps its status.

Last, if `rfc.md` carries a `*Diagram:` line and `<dir>/diagrams/` has no `architecture.md` or `architecture.excalidraw.svg`, invoke the `draw-diagram` skill with `<slug> format: mermaid out: <dir>/diagrams/architecture.md`, then go on as state 12 says, redrawing until it shows the brief, no line through a box or label. Never write an `.svg`: only the user exports one. An amendment's Close redraws nothing; say so if it changed what the diagram shows.

Report the verdict, the paths of `rfc.md`, `design.md` and `review.md`, the residual risks with their triggers, the open `Unaddressed` objections by ID, and any open brief correction. Say whether the diagram was embedded, or why not. Name the next steps: `/review-design <slug>` for a deep dive on any area, and `/implement-design <slug>` to build the core mechanism. Commit, as Loop rules say.
