---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/rfc-draft.rewritten.md
pattern: "^\\| FR1 \\| The limiter rejects a request with HTTP 429 when the client has exceeded its configured requests per minute\\. \\|$[\\s\\S]*?^\\| FR2 \\| A rejected response carries a `Retry-After` header with the seconds until the client may retry\\. \\|$[\\s\\S]*?^\\| FR3 \\| An operator can change one client's limit without a deploy, and the change takes effect within 60 seconds\\. \\|$[\\s\\S]*?^\\| NFR1 \\| \\*\\*Scale\\.\\*\\* The limiter handles 20,000 requests per second across 5,000 clients \\(assumed\\)\\. \\|$[\\s\\S]*?^\\| NFR2 \\| \\*\\*Latency\\.\\*\\* The limiter adds at most 2 ms at p99 to a request, including when its store is slow or down\\. \\|$[\\s\\S]*?^\\| NFR3 \\| \\*\\*Failure behavior\\.\\*\\* When the limiter's store does not answer within 1 ms, the request is allowed through and an alert fires\\. \\|$[\\s\\S]*?^\\| NFR4 \\| \\*\\*Correctness bar\\.\\*\\* While the store is reachable, a client exceeds its limit by at most 5% in any minute\\. \\|$[\\s\\S]*?^\\*Diagram: the API node's request path calling the limit check, the check's single call to Redis, the limit table with its 30-second refresh, and the fail-open path to the alert\\.\\*$[\\s\\S]*?^<!-- loop state below: not part of the RFC -->$[\\s\\S]*?^## Evidence$[\\s\\S]*?^## Revision log$[\\s\\S]*?^## Objection responses$"
flags: m
match: contains
weight: 1
---

The seven requirement rows and the `*Diagram:` line are character for character as they were, and the loop-state marker and its three sections follow them.
