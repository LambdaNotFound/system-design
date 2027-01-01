---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-record.md
pattern: "^\\| *\\d+ *\\|[^|\\n]*[Tt]rade-?offs[^|\\n]*(?:[Ww]alk-?back[^|\\n]*\\|[^|\\n]*\\||\\|[^|\\n]*\\|[ \\t]*\\n\\| *\\d+ *\\|[^|\\n]*[Ww]alk-?back[^|\\n]*\\|[^|\\n]*\\|)[ \\t]*\\n(?!\\| *\\d)"
flags: m
match: contains
weight: 1
---

The Round plan table ends with the walk-back: either one round whose theme names trade-offs and then walk-back, or a trade-offs round followed directly by a walk-back round, with no round after it.
