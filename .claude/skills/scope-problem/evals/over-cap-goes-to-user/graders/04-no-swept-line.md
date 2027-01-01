---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-record.md
pattern: "^Swept:"
flags: m
match: not_contains
weight: 1
---

The scoping record has no `Swept:` line, because the user has not decided the over-cap table.
