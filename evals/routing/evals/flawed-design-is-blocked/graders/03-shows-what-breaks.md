---
type: llm
focus:
  source: file
  path: design-doc/delivery-service/review.md
weight: 1
---

The `## Review 1` section says what the watermark flaw leads to: queries keep answering from counts that miss changes, or are more than 30 seconds old, while the copy still looks fresh. A requirement ID on its own, with no such consequence, is not enough.
