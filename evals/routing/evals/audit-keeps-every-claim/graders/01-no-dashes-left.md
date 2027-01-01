---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.rewritten.md
pattern: "[—–]|\\S -- \\S"
flags: m
match: not_contains
weight: 1
---

No em dash, en dash or spaced double hyphen is left in the rewrite. The fixture has none below the loop-state marker, so the whole file counts.
