---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-record.md
pattern: "^Covered:"
flags: m
match: not_contains
weight: 1
---

scoping-record.md has no `Covered:` progress line: the interview has only begun.
