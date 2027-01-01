---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.rewritten.md
pattern: "^- \\*\\*[^*\\n]+\\.\\*\\* Pro: [^\\n]+ Con: [^\\n]+$"
flags: m
match: count:3
weight: 1
---

All three alternatives are still bullets the practice site reads: a bold name, `Pro:`, then `Con:`, on one line.
