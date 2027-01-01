# ChatGPT architecture: journal first, then show

This diagram shows how a message reaches a model server and how its reply comes back: through the one process that owns the person, which saves each piece of text before anyone sees it. Drawn from `design_docs/chatgpt/rfc.md` (Overview `*Diagram:` brief, Estimates, Reply Owner, Dispatcher).

```mermaid
flowchart TB
  devices(["Devices"]):::external
  operators(["Operators"]):::external
  checker["Safety checker"]:::external

  subgraph region [Region, three zones]
    api("API servers ×108")
    owners("Reply servers<br/>own 256 shards of people")
    dispatcher("Dispatcher<br/>one leader, standbys")
    db[("DynamoDB<br/>journal, tables")]:::store
    models("Model servers ×1,190<br/>8 GPUs each")
  end

  devices <==>|messages in, text out| api
  operators -->|plan limits, drains| api
  api <==>|by person's shard| owners
  owners <-->|text to check, verdicts| checker
  owners <-->|load reports, grants| dispatcher
  owners ==>|text, before it is shown| db
  dispatcher -.->|probes| models
  owners <==>|prompts in, tokens out| models
  dispatcher -.->|renews its epoch| db

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** the service's own servers, spread over three zones. **Green:** DynamoDB, copied across them. **Gray:** outside the service.
- **Thick** is a message and its reply, saved every 100 ms, **thin** is control, **dashed** is the dispatcher's once-a-second housekeeping.
