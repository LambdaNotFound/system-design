---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.md
pattern: "^[-*\\s]*R1-3\\**\\s*[|:]\\s*\\**rebutted"
flags: mi
weight: 1
---

R1-3, which asks for what NFR3 rules out, has the disposition `rebutted`.
