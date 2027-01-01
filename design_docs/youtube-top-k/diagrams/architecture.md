# YouTube Top K architecture: cut the log, count twice, publish what a cut covers

This diagram shows how a view gets from the server that saw it into a published list, and how hides reach readers without waiting for counting. Drawn from `design_docs/youtube-top-k/rfc-draft.md` (Overview `*Diagram:` brief, Cuts and Steps, Slices, Lists and hiding, Recount and correction).

```mermaid
flowchart TB
  senders(["Senders, the judge"]):::external
  feed(["Status feed"]):::external
  pages(["Pages"]):::external

  subgraph zones [Three zones]
    intake("Intake ×N")
    timekeeper("Timekeepers ×2")
    log[("Log, Kafka<br/>views and events")]:::store
    control[("Control database<br/>cuts, senders, lists")]:::store
    subgraph fleet [72 machines]
      checkers("ID checkers ×256<br/>two copies, in two zones")
      slices("Slices ×256<br/>two copies, in two zones")
    end
    objects[("Object storage<br/>step files, slice bests,<br/>daily copies, archive")]:::store
    publisher("Publisher")
    recount("Hourly archive,<br/>daily recount")
    readers("Readers ×N")
  end

  senders ==>|views, rulings, reports| intake
  feed -->|hide, show, delete| intake
  intake ==>|append| log
  intake -->|reports, feed position| control
  timekeeper -->|marks| log
  control <-->|reports in, cuts out| timekeeper
  log ==>|views between two cuts| checkers
  log -->|rulings, status, corrections| slices
  checkers ==>|step files| objects
  objects ==>|step files| slices
  slices ==>|best 2,000, daily copies| objects
  objects ==>|all 256 slices' bests| publisher
  publisher ==>|lists| control
  control ==>|newest lists| readers
  feed -->|hide, show, delete| readers
  readers ==>|top K, hidden ones out| pages
  log -.->|views, rulings| recount
  recount <-.->|archive, daily copies| objects
  recount -.->|corrections| log

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style zones fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style fleet fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** the service's own servers. **Green:** stores that survive losing a zone. **Gray:** outside the service.
- **Thick** is the path from a view to a list, **thin** is reports, cuts, rulings and hides, **dashed** is the archive and the recount.
