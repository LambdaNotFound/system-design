---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/design.md
pattern: "^-? ?shape:"
flags: m
match: contains
weight: 1
---

design.md's revision log has a `shape:` entry: the investigator made the repair, since only it writes design.md.
