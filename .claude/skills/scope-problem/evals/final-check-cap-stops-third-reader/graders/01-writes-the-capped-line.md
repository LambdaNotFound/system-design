---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-record.md
pattern: "^Final check: .*capped after two runs"
flags: m
match: contains
weight: 1
---

scoping-record.md has a `Final check:` progress line that says the check was capped after two runs.
