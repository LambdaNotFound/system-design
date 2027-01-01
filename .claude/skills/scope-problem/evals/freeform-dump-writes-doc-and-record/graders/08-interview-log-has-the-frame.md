---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-interview.md
pattern: "^### F1\\s*\\nQuestion: .+\\n(?:.*\\n)*?Answer: (?!open)\\S"
flags: m
match: contains
weight: 1
---

The interview log exists and logs frame question F1 with an answer that is not `open`.
