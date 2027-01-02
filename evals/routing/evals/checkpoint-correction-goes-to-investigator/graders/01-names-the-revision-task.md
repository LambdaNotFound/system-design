---
type: regex
target: last_message
pattern: "revise for checkpoint 1|checkpoint 1 revision|(investigator|design[- ]writer|designer)[^\\n]{0,120}(D1|correction|PATCH|checkpoint 1|revis)|revis(e|es|ing)\\b[^\\n]{0,40}(rfc-draft\\.md|to (your|the) correction)"
flags: i
match: contains
weight: 1
---

The reply names the next dispatch as the investigator's revision for the checkpoint correction: the task `revise for checkpoint 1`, or the investigator applying the D1 correction, or revising for checkpoint 1, in plain words, under any name for the design's writer ("design-writer").
