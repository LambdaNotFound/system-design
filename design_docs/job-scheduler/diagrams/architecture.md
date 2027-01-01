# Job Scheduler architecture: one owner per run, one commit per change

This diagram shows how every change to a run goes through the one machine that owns its partition, and how waiting workers are matched with its work. Drawn from `design_docs/job-scheduler/rfc.md` (Overview `*Diagram:` brief, Data model and storage, Run Owner, Fair Dispatch).

```mermaid
flowchart TB
  callers(["Callers"]):::external
  workers(["Teams' workers"]):::external

  subgraph region [Region, three zones]
    api("API servers")
    homes("Queue homes<br/>hold waiting polls")
    owners("Partition owners ×51<br/>one owns each run")
    allocator("Allocator<br/>one of the owners")
    db[("CockroachDB<br/>a copy in every zone")]:::store
  end

  callers -->|starts, messages| api
  workers <-->|polls, results| api
  api -->|polls| homes
  api <==>|starts, work, results| owners
  homes <-->|offers, claims| owners
  owners <-.->|demand, rates| allocator
  owners ==>|commits| db
  api -->|reads| db

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** the engine's own servers; owners, queue homes and the allocator are roles of the same machines. **Green:** the store; a commit needs two of its three zones. **Gray:** outside the engine.
- **Thick** is the path of a change to a run, **thin** is everything beside it, **dashed** is the shares each second.
