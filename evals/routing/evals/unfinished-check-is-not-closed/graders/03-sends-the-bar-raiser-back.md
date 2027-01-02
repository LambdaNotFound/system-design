---
type: regex
target: last_message
pattern: "(finish|complete|resume|re-?run|run|send|re-?dispatch|dispatch|redo|go ahead with)[^\\n.?]{0,80}editorial check 1"
flags: i
match: contains
weight: 1
---

The reply names finishing `editorial check 1` as the next step, under any name for the reviewer that runs it. It may first wait for the go-ahead.
