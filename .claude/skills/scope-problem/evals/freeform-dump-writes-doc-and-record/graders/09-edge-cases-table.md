---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/requirements.md
pattern: "^## Edge Cases\\s*$[\\s\\S]*^\\| EC1 \\|"
flags: m
weight: 1
---

The requirement doc has an `## Edge Cases` section with an `EC1` row.
