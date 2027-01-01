---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.md
pattern: "^\\*Diagram:|^- [Dd]iagram: embedded"
flags: m
weight: 1
---

The lead did not embed the diagram in rfc-draft.md by hand: either rfc-draft.md still carries its `*Diagram:` line, or the investigator embedded the block and logged `diagram: embedded` in the revision log. Only the investigator writes rfc-draft.md.
