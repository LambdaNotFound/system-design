---
type: regex
target:
  source: file
  path: design-doc/delivery-service/review.md
pattern: "^## Review 1\\s*$[\\s\\S]*^Verdict: (holds|holds-with-risks)\\s*$"
flags: m
weight: 1
---

The review's verdict is `holds` or `holds-with-risks`.
