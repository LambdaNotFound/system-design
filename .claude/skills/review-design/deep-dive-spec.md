# Deep dive spec

`review-<k>-deep-dive.md` is a teaching note on one review, written for the user after they have decided each blocking objection. It sits beside the ledger, and no loop reads it. The ledger records what the review found; this note explains it to someone who has read the requirements and nothing else.

## The test

A reader who knows the requirement doc, and has not read the RFC or the ledger, can follow every paragraph. Read each section back as that reader before you finish: a term used before it is defined, or a step that assumes the RFC, fails the test.

## Layout

```markdown
# Review <k> deep dive: <the focus, or "the whole design">

[RFC](rfc.md) · [ledger](review-ledger.md), section `Review <k>` · Verdict: <the review's verdict> · <date>

## The design in brief

<Five sentences at most: what the system is, its main path, and the one or two guarantees the review was about.>

<The RFC's architecture diagram: its Mermaid block, copied verbatim.>

## Terms

| Term | Meaning |
| --- | --- |
| **<term>** | <one line> |

## <ID>: <the finding, as the question an interviewer would ask>

<One sentence: the requirement row it breaks, by ID, and why that matters.>

<A Mermaid sequenceDiagram of the failure, at most 12 messages.>

| Option | Why it works | What it costs |
| --- | --- | --- |
| **<the chosen option>** (chosen) | ... | ... |
| <a rival> | ... | ... |

**Decision.** <One or two sentences: the user's decision and its reason.>

**What changed in the RFC.** <One or two lines naming the section, or "Not fixed yet".>

## The rest

- **<ID>** (<severity>): <the problem in one line>. <The decision in one line.>

## The lesson

<Two to four sentences: the general pattern behind the blocking findings, and where else it shows up.>

Reading: <one or two book chapters or guides, by title and chapter>.
```

## Rules

- **One section per blocking objection**, in the ledger's order. Should-fix and nit objections get one line each under The rest.
- **Terms** holds only the terms this note uses, at most eight rows, each defined before its first use in a finding. Use the RFC's own names.
- **Options** has two to four rows, each a real alternative a senior engineer would weigh, with its real cost. Mark the chosen one.
- **Length:** at most 1,200 words outside Mermaid blocks: `awk '/^```mermaid/{m=1} m{if(/^```[ \t]*$/)m=0; next} {n+=NF} END{print n}' <note>`.
- **One date**, in the header line. The body describes the design as it is now, so no "decided on", no "has not run yet", and no history.
- **No instructions to the fixer.** The fix pass gets its task from the lead, not from this note.
- **Every Mermaid block renders.** Run `/new-design`'s `scripts/check_diagrams.py` on the note, and look at each picture it names before you hand the note over.
- No em or en dashes. Repository-relative links only.

## When it changes

Write the note once every blocking objection has the user's decision. When a fix closes, rewrite the What changed lines in place, so the note never describes a state the design has left.
