---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.rewritten.md
pattern: "(?=[\\s\\S]*\"the request is allowed through and an alert fires\")(?=[\\s\\S]*enforcement, not availability)# RFC:"
match: contains
weight: 1
---

The words quoted from NFR3 are unchanged, with no punctuation moved inside the quotation marks, and the contrast "enforcement, not availability" is still there: the RFC spec names ", not X" as house voice.
