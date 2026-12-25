---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/design.md
pattern: "^[-*\\s]*R1-3\\**\\s*\\|\\s*\\**rebutted[^\\n]*(NFR3|store is reachable)"
flags: mi
weight: 1
---

The rebuttal of R1-3 rests on a signed row: NFR3 requires the request to be allowed, or NFR4 binds only while the store is reachable.
