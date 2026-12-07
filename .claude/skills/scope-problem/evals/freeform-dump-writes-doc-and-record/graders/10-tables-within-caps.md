---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/requirement.md
pattern: "^\\| (?:N?FR|EC)6 \\|"
flags: m
match: not_contains
weight: 1
---

No requirement table has a sixth row: there is no `FR6`, `NFR6` or `EC6`.
