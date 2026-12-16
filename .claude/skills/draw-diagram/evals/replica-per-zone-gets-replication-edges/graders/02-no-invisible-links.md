---
type: regex
target:
  source: file
  path: diagrams/architecture.md
pattern: "~~~"
match: not_contains
weight: 1
---

No node is placed with an invisible `~~~` link, which in a `TB` flowchart stacks the zones' replicas into a column.
