# CLAUDE.md

System-design learning notes: design docs, concept notes, and small Rust implementations.

- `design_docs/<slug>/` holds one system: `requirements.md` (signed-off requirements), `scoping-record.md` (its working record), `scoping-interview.md` (the scoping questions and answers), `rfc-draft.md` (the RFC with its loop state), `review-ledger.md` (the review ledger), `rfc.md` (the exported RFC).
- `concepts/<slug>.md` are notes on building blocks. `src/<slug>/` is one Rust crate per system.
- Each system has one kebab-case slug, used unchanged in folder names. No number prefixes.
- Dates are `MM/DD/YY`.
- Commit only when the user asks. `/new-design` is the standing exception: it commits each stage of its loop without asking, staging only the design's folder and the README. Messages read `MM/DD/YY: <slug>: <what changed>`.
