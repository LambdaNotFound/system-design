---
type: regex
target: last_message
pattern: "^(?=[\\s\\S]*\\b(?:verdict|review 1)\\b[^\\n]{0,60}\\b(?:holds|does[- ]not[- ]hold)\\b)(?=[\\s\\S]*(?:\\bV1-\\d|\\bno objections\\b|\\b(?:raised|found|has|have) (?:no|zero) objections?\\b))"
flags: i
match: contains
weight: 1
---

The reply gives the review's verdict, one of its three values, and names its objections by their `V1-` IDs or says there were none.
