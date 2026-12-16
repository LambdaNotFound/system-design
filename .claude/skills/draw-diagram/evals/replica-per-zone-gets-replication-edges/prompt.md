---
tags: [artifact, regression]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

/draw-diagram format: mermaid out: diagrams/architecture.md The architecture of an inventory service in one region with zones A, B and C. Show callers; order servers, query nodes and a store replica per zone; transactions in, changefeeds out. Checkout, DCs and fulfillment call the order servers, which run in every zone. Order servers write READ COMMITTED transactions to a CockroachDB cluster that keeps one replica of each range in each zone; a write commits once the Raft log reaches two of the three zones. Three query nodes, one per zone, each keep an in-memory copy fed by a changefeed on the counts and dcs tables, resolved every 1 s, and order servers follow a changefeed on dcs. Search and checkout call POST /v1/availability on the query nodes.
