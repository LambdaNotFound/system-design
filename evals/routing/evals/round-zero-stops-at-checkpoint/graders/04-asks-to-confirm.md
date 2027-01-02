---
type: regex
target: last_message
pattern: "^(?=[\\s\\S]*\\bcheckpoint\\b)(?=[\\s\\S]*\\bconfirm\\b)(?=[\\s\\S]*\\b(?:correct|change)\\b)"
flags: mi
match: contains
weight: 1
---

The reply puts the design checkpoint to the user: it names the checkpoint and offers both answers, to confirm the design or to correct it.
