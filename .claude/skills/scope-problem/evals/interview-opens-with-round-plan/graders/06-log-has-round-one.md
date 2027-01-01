---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-interview.md
pattern: "^## Round 1 of [3-5]\\b"
flags: m
match: contains
weight: 1
---

The interview log has a section for round 1, headed with the plan's length.
