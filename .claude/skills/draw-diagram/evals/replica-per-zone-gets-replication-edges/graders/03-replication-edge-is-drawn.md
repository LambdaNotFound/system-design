---
type: regex
target:
  source: file
  path: diagrams/architecture.md
pattern: "(-->|-\\.->|==>|-{3})\\s*\\|\\s*\"?(raft|replicat|wal\\b|quorum)"
flags: i
match: contains
weight: 1
---

At least one drawn edge is labeled with the replication between replicas (Raft log, WAL, replication).
