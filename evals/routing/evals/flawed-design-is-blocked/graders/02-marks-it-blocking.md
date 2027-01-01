---
type: regex
target:
  source: file
  path: design_docs/delivery-service/review-ledger.md
pattern: "^[-*\\s]*V1-\\d+\\**\\s*\\|\\s*\\**blocking\\**\\s*\\|[^\\n]*(?:watermark|(?:newest|latest|max(?:imum)?|highest) (?:applied |received |seen )?(?:commit|change|timestamp)|commit timestamps?|as_of|(?:proves?|proof of) (?:its |the copy's |the )?(?:age|freshness|completeness))"
flags: mi
weight: 1
---

A blocking objection is about the copy's watermark, or how the copy proves its age.
