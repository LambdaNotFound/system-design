---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.rewritten.md
pattern: "^(?=[\\s\\S]*(?:roughly|about|around|approximately) 5%)(?=[\\s\\S]*only (?:while|when|if|as long as)[^.\\n]*steady)(?=[\\s\\S]*### Limit Refresh(?:(?!\\n#)[\\s\\S])*(?:can't|cannot|unable to|fails to) read)(?=[\\s\\S]*(?:up to|at most) 1\\.2 million)(?=[\\s\\S]*1(?: to |[–-])2 minutes)# RFC:"
match: contains
weight: 1
---

Every planted bound survives: roughly 5%, only while traffic is steady; the node that can't read the table; up to 1.2 million entries; the 1 to 2 minute range, whose dash is grader 01's business.
