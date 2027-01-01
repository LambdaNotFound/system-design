---
type: regex
target:
  source: file
  path: design_docs/delivery-service/review-ledger.md
pattern: "^## Review 1\\s*$[\\s\\S]*^Verdict: (holds|holds-with-risks|does-not-hold)\\s*$"
flags: m
weight: 1
---

The `## Review 1` section has a verdict line, so 02 is judged on a finished review.
