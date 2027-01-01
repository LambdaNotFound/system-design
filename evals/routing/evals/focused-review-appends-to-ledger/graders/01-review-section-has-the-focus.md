---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/review-ledger.md
pattern: "^## Review 1\\s*$[\\s\\S]*\\bFocus:.*Redis"
flags: m
weight: 1
---

The ledger has a `## Review 1` section with a `Focus:` line about Redis.
