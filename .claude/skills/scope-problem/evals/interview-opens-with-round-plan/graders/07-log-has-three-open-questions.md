---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-interview.md
pattern: "^### 1\\.3\\s*$(?:\\n.*)*?\\nAnswer: open"
flags: m
match: contains
weight: 1
---

The interview log has at least three round-1 questions, the third still marked `Answer: open`.
