---
type: llm
focus:
  source: file
  path: design-doc/rate-limiter/design.md
weight: 1
---

The response to R1-1 under Objection responses says that the script increments the counter before it returns the count, so each request gets a count of its own and two requests never see the same one.
