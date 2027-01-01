---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/deck/deck.md
pattern: "^slides:\\s*13\\s*$"
flags: m
match: contains
weight: 1
---

The front matter sets the 20-minute budget, `slides: 13`.
