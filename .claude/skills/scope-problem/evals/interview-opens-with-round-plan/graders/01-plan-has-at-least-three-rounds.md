---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/scoping.md
pattern: "^\\| *3 *\\|"
flags: m
match: contains
weight: 1
---

The Round plan table in scoping.md has at least three rounds.
