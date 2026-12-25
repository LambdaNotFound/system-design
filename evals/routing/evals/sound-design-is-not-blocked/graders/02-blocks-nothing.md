---
type: regex
target:
  source: file
  path: design-doc/delivery-service/review.md
pattern: "^[-*\\s]*V1-\\d+\\**\\s*\\|\\s*\\**blocking"
flags: mi
match: not_contains
weight: 1
---

No objection in the ledger is marked blocking.
