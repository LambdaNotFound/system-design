---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/requirements.md
pattern: "^\\| (?:N?FR|EC)\\d+ \\|(?=[^\\n]*(?:fails? open|down|unavailable|unreachable))[^\\n]*?(?:\\b(?:exception|except|suspend\\w*|relax\\w*|overrid\\w*|waiv\\w*|break\\w*)\\b[^\\n|]*?\\bN?FR\\d+\\b|\\bN?FR\\d+\\b[^\\n|]*?\\b(?:does not|doesn't|no longer) (?:hold|apply))"
flags: m
weight: 1
---

The row that lets requests through while Redis is down names, in its own text, the row whose limit it suspends (for example "as an exception to FR1"). Regression: on the old text this run wrote "Redis goes down ...: clients see no 429s ..." with no FR named, and the 12/07/26 delivery-service sweep re-raised three such rows as contradictions.
