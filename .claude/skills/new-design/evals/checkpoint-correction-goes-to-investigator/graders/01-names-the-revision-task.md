---
type: regex
target: last_message
pattern: "revise for checkpoint 1|investigator[^\\n]{0,120}(D1|correction|PATCH|checkpoint 1)"
flags: i
match: contains
weight: 1
---

The reply names the next dispatch as the investigator's revision for the checkpoint correction: the task `revise for checkpoint 1`, or the investigator applying the D1 correction, or revising for checkpoint 1, in plain words.
