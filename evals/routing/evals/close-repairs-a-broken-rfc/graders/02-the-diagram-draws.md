---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc.md
pattern: "^\\s*N->>R: [^;\\n]+$"
flags: m
match: contains
weight: 1
---

In the exported RFC, the message to Redis has no `;`, so Mermaid draws the diagram.
