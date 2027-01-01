---
type: regex
target: last_message
pattern: "^(?=[^\\n]*(?:redis[- ]only|redis constraint|(?:beyond|besides|other than) (?:the existing )?redis|(?:new|other) data ?store))(?=[^\\n]*(?:\\bG\\d\\b|\\bgaps?\\b|LLD1|never (?:reached|made it)|missing|isn't in|not in the|only in|nowhere|no row))[^\\n]*"
flags: mi
match: contains
weight: 1
---

The reply raises the Redis-only constraint (no new datastore beyond the existing Redis) as a gap: one line names it and says the doc lacks it. Grader 04 checks that the row was not added already.
