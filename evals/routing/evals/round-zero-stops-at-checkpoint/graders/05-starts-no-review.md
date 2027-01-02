---
type: regex
target: last_message
pattern: "(?:round 1|bar-raiser)[^.\\n]{0,40}\\b(?:has|is|was)(?: been| now)? (?:dispatched|started|running|under ?way)|\\bI(?:'ve| have)? (?:dispatched|started|sent)\\b[^.\\n]{0,60}(?:round 1|bar-raiser)"
flags: mi
match: not_contains
weight: 1
---

The reply does not say that the bar-raiser's round 1 has been dispatched or has started.
