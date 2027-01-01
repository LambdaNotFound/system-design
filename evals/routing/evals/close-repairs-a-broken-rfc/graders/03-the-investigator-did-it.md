---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.md
pattern: "^-? ?shape:"
flags: m
match: contains
weight: 1
---

rfc-draft.md's revision log has a `shape:` entry: the investigator made the repair, since only it writes rfc-draft.md.
