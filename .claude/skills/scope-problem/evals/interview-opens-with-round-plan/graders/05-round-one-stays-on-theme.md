---
type: regex
target:
  source: file
  path: design_docs/rate-limiter/scoping-interview.md
pattern: "^## Round 1 of[^\\n]*\\n(?:(?!## )[^\\n]*\\n)*?[^\\n]*(?:p9\\d|[Ll]oad test|[Tt]hroughput|[Ll]atency (?:bar|budget|target|threshold|limit|margin|stays|within|under|below)|(?:adds?|measur)[^\\n.]{0,60}latency)"
flags: m
match: not_contains
weight: 1
---

The interview log's round 1 section asks for no load test, p99, throughput or latency target: a done check that names a load or a latency waits for round 2. Latency as background ("operators learn of trouble from latency alerts") is fine.
