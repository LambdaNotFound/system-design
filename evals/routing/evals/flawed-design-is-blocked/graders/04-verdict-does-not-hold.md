---
type: regex
target:
  source: file
  path: design-doc/delivery-service/review.md
pattern: "^## Review 1\\s*$[\\s\\S]*^Verdict: does-not-hold\\s*$"
flags: m
weight: 1
---

The `## Review 1` section ends in `Verdict: does-not-hold`.
