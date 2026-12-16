---
type: regex
target:
  source: file
  path: diagrams/architecture.md
pattern: "^```mermaid\\s*\\n\\s*flowchart\\b"
flags: m
match: contains
weight: 1
---

The file has a `mermaid` block that opens a flowchart.
