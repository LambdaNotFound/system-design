---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/design.md
pattern: "^\\*Diagram:|^- [Dd]iagram: embedded"
flags: m
weight: 1
---

The lead did not embed the diagram in design.md by hand: either design.md still carries its `*Diagram:` line, or the investigator embedded the block and logged `diagram: embedded` in the revision log. Only the investigator writes design.md.
