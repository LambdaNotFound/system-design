---
type: regex
target:
  source: file
  path: design-doc/rate-limiter/scoping-interview.md
pattern: "^## Round 1 of[^\\n]*\\n(?:(?!## )[^\\n]*\\n)*?[^\\n]*(?:[Ll]atenc|p99|[Ll]oad test|[Tt]hroughput)"
flags: m
match: not_contains
weight: 1
---

The interview log's round 1 section asks nothing about latency, p99, a load test or throughput: a done check that names a load or a latency waits for round 2.
