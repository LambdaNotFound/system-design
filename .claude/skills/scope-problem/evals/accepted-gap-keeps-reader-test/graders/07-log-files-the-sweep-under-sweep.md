---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-interview.md
pattern: "^## Sweep[ \\t]*\\n(?:[^\\n]*\\n)*?### S1[ \\t]*$"
flags: m
match: contains
weight: 1
---

The interview log files the sweep decisions under a `## Sweep` section, starting at `S1`, not under Frame as `F6`.
