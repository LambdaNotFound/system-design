# Requirement doc spec

## Contents

- Layout: header lines and section order
- Sections: what each of the five sections holds
- Rules: wording, citations, labels, conflicts, and IDs
- Scoping record: its template, progress lines and sections
- Interview log: its template and how each question is written

The requirement doc, `design_docs/<slug>/requirements.md`, is what downstream work builds on. `/scope-problem` writes it, and `/new-design`, `/review-design` and `/implement-design` read it where it is. A signed-off doc that meets this spec can be treated as the user's own words. It is a quality bar, not a gate: a skill handed a draft, an informal doc, or no doc at all should still run, say so, and name the gaps rather than guess past them.

Dates are `MM/DD/YY`.

## Layout

```markdown
# Requirement doc: <title>

Status: draft
Slug: <slug>
Route: undecided
Scoping record: design_docs/<slug>/scoping-record.md

## Problem Statement
## Functional Requirements
## Non-functional Requirements
## Edge Cases
## Low-level Design Preferences
```

Header lines are plain `Key: value` text with no bold, so a resume can match them exactly.

- `Status:` reads `draft` while scoping moves, `signed-off <MM/DD/YY>` once the user approves, or `closed, routed to <next step> without full scoping` on the early exit. A downstream skill should not start on a draft; handed one, it runs anyway and says so.
- `Route:` is `design`, `code`, `no code`, or `decomposed` for a parent whose pieces carry their own routes. It reads `undecided` until decomposition, or until the early exit sets it.
- A piece doc, `design_docs/<slug>-<piece>/requirements.md`, has the piece slug on its `Slug:` line and adds `Parent: <parent slug>` and `Depends on: <piece slugs and external blockers, or none>`. Its `Scoping record:` points at the parent's record.
- Until sign-off, `/scope-problem` alone writes the doc. After sign-off the signed text is never edited. The doc changes only through dated `## Amendment` sections appended below it, on the user's explicit instruction, by whichever skill the user is working in.

## Sections

**Problem Statement** (required). A high-level debrief in one short paragraph: what hurts or is missing, for whom, why now, and why doing nothing loses. Problem-shaped: a requested solution appears only as context, and the requirement under it lands in the tables below. A deadline or a mandated team is stated as given. The last line draws the boundary, `Out of scope: <exclusion>; <exclusion>.` A missing boundary means the scope was never challenged.

**Functional Requirements** (required). A `| ID | Requirement |` table, `FR1` onward: what the system must do. One sentence each, testable as written, so a reviewer can mark it pass or fail without asking what it means. "The import endpoint returns the accepted and rejected row counts for each call" is a requirement; "improve imports" is not. Each row is something a caller can do, on its normal path: what happens when a call goes wrong belongs in Edge Cases or in the design.

**Non-functional Requirements** (required). The same table, `NFR1` onward: the qualities the design must hold, each with a threshold or an observable behavior. Draw from scale, latency, failure behavior, the correctness bar (which of data loss, stale reads, and double processing is fatal), security, operability, and compatibility or migration, but keep a row only when it forces a design choice: deleting it would change the architecture. Scale is one row of the numbers the problem gives (callers, request rate, data size); the RFC's Estimates derive the rest. A row may lead with its quality in bold, as in `**Fault tolerance.**`

**Edge Cases** (required). A `| ID | Edge case |` table, `EC1` onward: the situations off the normal path that the design must handle, each with what the caller sees. One sentence each, testable as written: "A client retries a payment after a timeout: it is charged once." Typical ones are a retried or duplicated call, two calls racing for the same thing, a dependency that is down or slow, a state that changes while a call is in flight, and one key that takes most of the load. Input validation, error codes, and which error wins when several apply are the design's to decide, in the RFC's API section, not rows here.

**Low-level Design Preferences** (optional). A `| ID | Preference |` table, `LLD1` onward: choices the user imposes rather than derives, such as a language, a library, a pattern, an interface to match, or a decision already made. Omit the section when nothing is imposed; a preference invented to fill it is worse than none.

## Rules

- **One testable sentence per row.** Every table row is one sentence with an ID, and the Problem Statement is one short paragraph. There is no word limit to measure. A row that needs a second sentence is two requirements while its table is under its cap, or belongs in another table; past the cap, its detail is the design's to decide.
- **A handful, not a catalog.** Functional Requirements, Non-functional Requirements and Edge Cases hold at most five rows each: the core of the problem, as it would stand on an interview whiteboard, not every path a test suite walks. A sixth candidate replaces a row, merges into one, or is left to the design, and the user decides which. The caps hold for every doc, a parent and each piece. A doc signed without an Edge Cases section predates them and stays as signed.
- **One claim per sentence, no evidence dumps.** A load-bearing claim may carry one citation (`path:line`, a code permalink, or a page URL). Everything else goes to the scoping record.
- **Observed by default.** Every statement is a requirement the user signed or a fact read from a source. Anything inferred or assumed says so inline, `(inferred)` or `(assumed)`, so it cannot harden into fact downstream. Where the user's belief and the code disagreed, the doc records what the code does.
- **Everything traces.** Every FR traces to the Problem Statement, every NFR to a real constraint (cited, or named as imposed), every edge case to the FR or NFR whose path it leaves, and every decomposition piece to at least one ID. Anything that traces to nothing gets cut.
- **An exception names its rule.** A row that lets the system do what another row rules out (an outcome that row doesn't list, a delay it doesn't allow, a window in which its rule doesn't hold) names that row in its own text: "as an exception to FR2". A reader who takes both rows at their word otherwise finds a contradiction, and the sweep puts a settled decision back to the user.
- **No hidden conflicts.** Two rows that cannot both hold, or a row the code or a cited page contradicts, is put to the user and decided before sign-off, never resolved by the author alone. Every conflict in the scoping record carries the user's decision.
- **No unowned questions.** Every open question in the scoping record has an owner and a default, or the doc is not signable.
- **IDs are stable.** Never renumber a signed doc; a withdrawn requirement keeps its ID and is withdrawn by amendment. A piece doc numbers its own rows from 1, and the scoping record maps them to the parent's IDs.
- **Design-ready wording.** The RFC that `/new-design` writes carries the FR, NFR and EC rows verbatim, and its sections, review findings and tests cite rows by ID. Write each row so it reads correctly on its own.

## Scoping record

`scoping-record.md`, beside the requirement doc, holds scoping's working state. `/scope-problem` alone writes it. Downstream skills may read it for context and open questions; nothing in it binds them. Requirements bind only from the doc.

Create it from this template. Keep the section headings and the table columns exactly as they are here.

```markdown
# Scoping record: <title>

Mode: interview
Origin: scope-problem <MM/DD/YY>

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior | done |
| 2 | Scale, failure and correctness | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Scale | settled | NFR1 |
| Operations | collapsed: single process, no external callers | |

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The scheduler retries three times. | `scheduler.rs:141` | observed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
```

The rows shown are examples of the format; a new record starts with empty tables.

### Header lines

`Mode:` is `interview` or `freeform`. `Origin:` is `scope-problem <date>`, or `investigation <date>` when the record was created from an investigator's draft.

Below those two go the **progress lines**. Each one is added when its phase finishes, in this order, and a resume starts at the first one missing:

| Line | Added when |
| --- | --- |
| `Frame: <date>` | Phase 1 is done: the restatement is confirmed and both files exist. |
| `Grounded: <date>` | Phase 2 is done, even if there was nothing to read. |
| `Exit check: <date>, <not offered, declined or taken>` | The early exit was considered. |
| `Covered: <date>` | The planned rounds are done and every coverage row has a state. |
| `Decomposed: <date>` | The Decomposition table is confirmed and any piece docs are written. |
| `Reader test: <date>` | The phase 5 read is done and its wording fixes are in. |
| `Swept: <date>` | The phase 6 conflict sweep found nothing left undecided. |
| `Humanized: <date>` | The tighten and humanize passes are done. |
| `Final check: <date>` | The final read is done, or was skipped because nothing changed. |

When work goes back to an earlier phase and the doc changes, that phase's line and every line after it are deleted, so the later checks run again. The exception is a row the phase 6 sweep adds: `Reader test:` stays, and the final check reads the new row.

### Sections

- **Round plan:** the phase 3 rounds by theme, written before round 1 is asked. State is `done` when the round has closed, `cut` when the user dropped it, and empty until then. In `freeform` mode the table stays empty.
- **Coverage:** one row per line of the coverage list, with its state: `settled`, `defaulted`, `assumed`, or `collapsed` with the reason.
- **Evidence:** one row per claim, written as it is read. The label is `observed`, `inferred` or `assumed`.
- **Open questions:** each with an owner and a default.
- **Decomposition:** one row per piece. Handoff is the command, the concept note's path, or `doc only`.
- **Reader test:** a dated entry for the phase 5 read (what the reader got right, what it missed, what was fixed), then one for each final check.
- **Conflicts:** every conflict put to the user, in the interview or in the sweep, numbered `C1` onward, with their decision.
- **Humanizer:** the date, the sections changed, and the lines kept original.

When an artifact investigation ran, a third file sits beside the doc and the record: `investigation.md`, with its draft requirement doc, evidence, and open questions, one dated section per run. The investigating agent alone writes that file, and `/scope-problem` folds what holds into the doc and the record.

## Interview log

`scoping-interview.md`, beside the record, holds every question scoping asked and the user's answer to it, so the user can follow the interview in one place. `/scope-problem` alone writes it: the user answers in the conversation or by annotating the file, and the answer is copied in. Downstream skills may read it for context; nothing in it binds them.

Create it from this template:

```markdown
# Scoping interview: <title>

Scoping record: design_docs/<slug>/scoping-record.md

## Frame

### F1
Question: What are we trying to change or build?
Asked: 11/09/26
Answer: A rate limiter in front of the public API. (11/09/26)

## Round 1 of 3: Problem and core behavior

### 1.1
Question: The scheduler already retries three times (`scheduler.rs:141`). Is the gap the retry count, or that nobody is told after the third?
Default: the second.
Asked: 11/09/26
Answer: open

### 1.4
Question: When a client is over its limit, is the request rejected, or queued until its window resets?
Options: reject, costs the client a retry; queue, costs memory on the limiter and latency for every queued call.
Asked: 11/09/26
Answer: reject. (11/09/26)
```

- One `## ` section per stage: `Frame`, then `Round <n> of <total>: <theme>` as the round plan names it, written when the round is asked. A follow-up to a frame answer goes under Frame. A question asked after the rounds goes under a section for its phase, written when it is first asked: `## Decomposition`, `## Sweep` for the conflict sweep's items, or `## Sign-off`. It never goes under Frame or a round.
- One `### ` entry per question, numbered `F1` to `F5` for the frame and `<round>.<number>` in a round; a follow-up takes the next free number in its section, such as `F6`. After the rounds, entries are numbered `D1`, `S1` or `SO1` onward by section, and a sweep entry names the `C` and `G` IDs it puts. A dialog question continues its round's numbering and lists its options with what each costs on an `Options:` line.
- `Question:`, `Asked:` and `Answer:` are plain `Key: value` lines, with no bold. `Default:` appears when the question carried one. `Answer:` reads `open` until the user answers, then the answer in the user's words with its date. When a later answer changes an earlier one, the earlier entry keeps its answer and adds `Revised by: <number>`.

