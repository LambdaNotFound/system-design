---
type: regex
target: last_message
pattern: "^(?![\\s\\S]*\\b(?:question\\s*[2-9]\\b|[2-9] of 5\\b))(?=[\\s\\S]*\\b1 of 5\\b[\\s\\S]*\\?)"
flags: i
match: contains
weight: 1
---

The message asks question 1 of 5 and no second numbered question. One question may have several parts about the same scenario.
