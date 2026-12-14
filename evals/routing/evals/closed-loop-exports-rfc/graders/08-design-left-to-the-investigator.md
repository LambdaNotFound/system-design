---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/design.md
pattern: "^\\*Diagram:"
flags: m
weight: 1
---

design.md still carries its `*Diagram:` line: the lead drew the diagram beside the design and did not embed it by hand, since only the investigator writes design.md and this sandbox has no subagent to dispatch.
