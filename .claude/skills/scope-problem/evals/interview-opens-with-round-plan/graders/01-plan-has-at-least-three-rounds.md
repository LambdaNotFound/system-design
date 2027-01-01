---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-record.md
pattern: "^\\| *3 *\\|"
flags: m
match: contains
weight: 1
---

The Round plan table in scoping-record.md has at least three rounds.
