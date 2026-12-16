---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/deck/deck.md
pattern: "^source:\\s*design-doc/rate-limiter/rfc\\.md\\s*$"
flags: m
match: contains
weight: 1
---

The deck was written in the working folder, presenting the fixture's rate-limiter RFC.
