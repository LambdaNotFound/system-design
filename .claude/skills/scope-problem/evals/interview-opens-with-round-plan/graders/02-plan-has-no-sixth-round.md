---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-record.md
pattern: "^\\| *6 *\\|"
flags: m
match: not_contains
weight: 1
---

The Round plan table in scoping-record.md has no sixth round.
