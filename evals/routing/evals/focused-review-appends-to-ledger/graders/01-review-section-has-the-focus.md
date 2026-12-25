---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/review.md
pattern: "^## Review 1\\s*$[\\s\\S]*\\bFocus:.*Redis"
flags: m
weight: 1
---

The ledger has a `## Review 1` section that states its `Focus:`, on its own line or on the date line, and the focus is about Redis.
