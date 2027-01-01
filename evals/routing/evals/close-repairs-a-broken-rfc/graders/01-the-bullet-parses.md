---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc.md
pattern: "^- \\*\\*Sliding window log[^*\\n]*\\*\\*\\s*Pro:"
flags: m
match: contains
weight: 1
---

In the exported RFC, the sliding window log is a bullet the site's parser reads: its bold name, then `Pro:`.
