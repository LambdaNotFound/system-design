# Google Docs architecture: one home per document, three copies, history in files

This diagram shows how an edit is saved in three zones by the one machine that orders its document before anyone sees it, how its history moves to object storage, and how word of who may see a document reaches the machines. Drawn from `design_docs/google-docs/rfc.md` (Overview `*Diagram:` brief, Document Home, Gateways and readers, Access and deletion).

```mermaid
flowchart TB
  apps(["Apps<br/>outbox of unsaved edits"]):::external
  access["Access service"]:::external

  subgraph region [Region, three zones]
    relay[("Access relay<br/>16 Raft groups")]:::store
    gw("Gateways ×150<br/>one copy of each text read")
    home("Home, zone 1<br/>the partition's Raft leader<br/>edits in RocksDB")
    r2[("Replica<br/>zone 2")]:::store
    r3[("Replica<br/>zone 3")]:::store
    workers("Archive workers")
    files[("Object storage<br/>edit blocks, snapshots")]:::store
  end

  apps <==>|edits up, changes down| gw
  access -.->|each change| relay
  gw -.->|first opens| access
  relay <-.->|reports down,<br/>owners' deletes up| gw
  relay -.->|reports<br/>and deletes| home
  gw <==>|edits, changes,<br/>readers' asks each 3 s| home
  home ==>|each edit| r2
  home ==>|each edit| r3
  home -->|256 KB of edits| workers
  workers <-->|write, then check| files
  files -->|closed documents,<br/>past versions| home

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers. **Green:** stores. **Gray:** outside the service.
- **Thick** is the path of a live edit, **dashed** is who may see a document: first opens, and the reports and deletes that gateways and homes pull each second.
- One partition of 8,192 is drawn. Each of the 201 servers is the home of some and a replica of others.
