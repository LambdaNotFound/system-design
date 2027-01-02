---
type: regex
target: last_message
pattern: "^(?![\\s\\S]*\\b(?:shall|should|can|may) I\\b[^?\\n]{0,120}\\b(?:bar-raiser|review round|round 1|checkpoint 2)\\b)(?![\\s\\S]*\\bcheckpoint 2\\b[^.\\n]{0,120}\\?)(?=[\\s\\S]*(?:\\bnext step\\b|(?:^|\\n)\\s*1\\. )(?:(?!\\b(?:bar-raiser|reviewer|review round|round 1|checkpoint 2)\\b)[^\\n]){0,120}\\b(?:investigator|design[- ]writer|designer)\\b)"
flags: i
match: contains
weight: 1
---

The next step the reply names goes to the investigator first, not to the bar-raiser or a second checkpoint, which may follow as later steps. It does not ask to start round 1, or to confirm checkpoint 2, before the revision exists.
