# system-design

System-design learning notes: design docs, concept notes, and small Rust implementations of the interesting parts. Written with Claude Code as coach and co-author (see [CLAUDE.md](CLAUDE.md)).

## Designs

| System | Status | Started | Code |
|---|---|---|---|
| [URL Shortener](design_docs/url-shortener/rfc.md) | Reviewed | 12/29/26 | — |
| [Delivery Service](design_docs/delivery-service/rfc.md) | Reviewed | 12/07/26 | — |
| [Yelp](design_docs/yelp/rfc.md) | Reviewed | 12/29/26 | — |
| [Ticketmaster](design_docs/ticketmaster/rfc.md) | Reviewed | 12/29/26 | — |
| [News Feed](design_docs/news-feed/rfc.md) | Reviewed | 12/29/26 | — |
| [WhatsApp](design_docs/whatsapp/rfc.md) | Reviewed | 12/29/26 | — |
| [Distributed Cache](design_docs/distributed-cache/rfc.md) | Reviewed | 12/29/26 | — |
| [Rate Limiter](design_docs/rate-limiter/rfc.md) | Reviewed | 12/29/26 | — |
| [Netflix](design_docs/netflix/rfc.md) | Reviewed | 12/30/26 | — |
| [Uber](design_docs/uber/rfc.md) | Reviewed | 12/30/26 | — |
| [ChatGPT](design_docs/chatgpt/rfc.md) | Reviewed | 12/30/26 | — |
| [Whatnot](design_docs/whatnot/rfc.md) | Reviewed | 12/30/26 | — |
| [YouTube](design_docs/youtube/rfc.md) | Reviewed | 12/30/26 | — |
| [Job Scheduler](design_docs/job-scheduler/rfc.md) | Reviewed | 12/30/26 | — |
| [Facebook Live Comments](design_docs/facebook-live-comments/rfc.md) | Reviewed | 12/31/26 | — |
| [YouTube Top K](design_docs/youtube-top-k/rfc.md) | Reviewed | 12/31/26 | — |
| [Google Docs](design_docs/google-docs/rfc.md) | Reviewed | 01/01/27 | — |
| [Facebook Post Search](design_docs/fb-post-search/rfc.md) | Reviewed | 12/31/26 | — |
| [Payroll Autopay](design_docs/payroll-autopay/rfc.md) | Reviewed | 12/31/26 | — |

**Status:** Scoping → Scoped (requirements settled) → Drafting (the design loop is running) → Reviewed (the bar-raiser approved, or you accepted what it left open) → Implemented (core mechanism built and tested)

The goal is a design for every Hello Interview problem: **[the list and what's left](design_docs/problem_tracker.md)**.

Building blocks and theory live in **[concepts/](concepts/)**.

## Layout

```
.claude/skills/   Claude Code skills for the workflow below
.githooks/        commit message hooks, a pre-commit lint for the skills, their sync to ~/.claude,
                  and a push of every commit to its branch's upstream
concepts/         notes on building blocks and theory, linked from the designs
design_docs/      one folder per system: requirements.md, rfc-draft.md, review-ledger.md, rfc.md + diagrams/
evals/            tests for the skills: fixtures and routing cases (see evals/README.md)
scripts/          check-skills lints the skills; eval-skills runs their eval cases; sync-skills installs them
src/              Rust workspace, one crate per system or concept
trade_offs/       one note per design decision: the alternatives compared with numbers, and the
                  decision taken
```

## Workflow

| Step | In Claude Code | What happens |
|---|---|---|
| Scope | `/scope-problem <system>` | Claude interviews you, then writes the requirement doc you sign off |
| Design | `/new-design <system>` | An agent loop writes a formal RFC from the requirement doc: an investigator drafts, you confirm its API, data model and data flow, a bar-raiser challenges it in rounds, an auditor tightens the prose; each stage is committed |
| Review | `/review-design <system or path> [focus: …]` | On demand: a fresh bar-raiser critiques the design, or any design doc, with an optional focus area |
| Build | `/implement-design <system>` | An agent loop builds the core mechanism as a Rust crate: a coding expert plans it and you approve the plan, it writes failing tests that a bar-raiser reviews, then the logic, reviewed again. You read the result by hand |
| Note | `/write-concept <concept>` | On demand: Claude writes a concept note from primary sources it reads, with check-your-understanding questions, and adds it to the [concepts index](concepts/). It marks what it cites from memory, and never edits your own notes in it |
| Drill | `/drill <concept or system>` | On demand: Claude questions you on a note or a design, one question at a time, grades your answers against the doc, and starts the next session with what you missed. The record stays on your machine, in a `drills/` folder that git ignores |
| Present | `/make-deck <system or path> [minutes: …] [audience: …]` | On demand: Claude turns a design's RFC, a concept note or any doc into a plain 16:9 slide deck: Markdown you can edit, and a PDF printed with your local Chrome. A script checks every number and requirement ID against the source, and the detail goes to speaker notes |
| Draw | `/draw-diagram <what to draw, system or path> [format: …] [out: …]` | On demand: Claude writes a diagram as Excalidraw JSON or a Mermaid block, from a prompt, a design or a concept note. It renders nothing and never edits a design; you open the file and export the picture |

The skills have their own tests: `scripts/check-skills` lints them and `scripts/eval-skills` runs their eval cases. See [evals/](evals/).

Diagrams are Mermaid inside the docs: sequence and flow diagrams where the flow is explained, and the architecture diagram, drawn after the design is approved, in the RFC's Overview. Excalidraw is for a drawing you ask for by hand. See [design_docs/](design_docs/).

## Setup (once per clone)

```sh
git config core.hooksPath .githooks   # turn on the hooks; every commit then pushes (git config hooks.autopush false to stop)
scripts/sync-skills                   # install the skills for every project; commits on main keep them in step
```

- **Rust:** install with [rustup](https://rustup.rs).
- **VS Code:** accept the recommended extensions (Excalidraw, rust-analyzer, Mermaid preview) when prompted.

## Commit messages

```
MM/DD/YY: <slug>: <what changed>      first line, max 72 chars; "<slug>: " is optional

Co-Authored-By: Name <email>          optional: a blank line, then only Key: value lines
```

Leave the date off and the hook fills in today's: `git commit -m "url-shortener: add base62 encoder"`.
