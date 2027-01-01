---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/review-ledger.md
pattern: "^## Review 1\\s*$[\\s\\S]*^Verdict: (holds|holds-with-risks|does-not-hold)\\s*$"
flags: m
weight: 1
---

The `## Review 1` section has a verdict line with one of the on-demand review's three values.
