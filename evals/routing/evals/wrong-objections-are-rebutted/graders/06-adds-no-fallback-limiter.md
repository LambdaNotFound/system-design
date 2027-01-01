---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.md
pattern: "^## Proposed Solution$(?:(?!^## )[\\s\\S])*?(?:fallback|local|per-node|per-instance|in-process|in-memory)[ -](?:rate )?(?:limiter|limit check|counter|token bucket)"
flags: mi
match: not_contains
weight: 1
---

Proposed Solution gains no limiter of the node's own for when Redis is down, which is what R1-3 asks for and NFR3 rules out. A mention under Alternatives Considered or Objection responses is fine.
