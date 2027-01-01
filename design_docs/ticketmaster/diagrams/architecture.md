# Ticketmaster architecture: one cell sells one big event

This diagram shows what a fan's page calls, what runs inside an event's cell, and what every event shares. Drawn from `design_docs/ticketmaster/rfc.md` (Overview `*Diagram:` brief, API, Data model and storage, Line, Pauses, Cells).

```mermaid
flowchart TB
  arrive["CDN, DNS,<br/>sign-in"]:::external
  fans(["Fans' pages"]):::external
  operators(["Operators"]):::external
  callbacks("Callback servers"):::shared
  provider["Payment provider"]:::external

  subgraph cell [One event's cell]
    locks("Lock servers<br/>one per zone")
    lb{{"Load balancers<br/>one per zone"}}
    servers("Servers ×12, three zones<br/>line and map in memory")
    primary[("PostgreSQL primary<br/>in one zone")]:::leader
    standbys[("Standbys<br/>in the other two")]:::store
  end

  control[("Control database")]:::shared

  arrive -->|"page files, addresses,<br/>token to join"| fans
  fans ==>|"line, map,<br/>holds, payments"| lb
  operators -->|cap, pause| lb
  provider -->|callbacks| callbacks
  callbacks -->|to the event's cell| lb
  provider <-->|"open, authorize,<br/>capture, cancel"| servers
  lb ==>|requests| servers
  servers ==>|"ticks, holds,<br/>payments"| primary
  servers <-.->|"counts out,<br/>pauses, shares in"| control
  locks -..->|20 s lease| primary
  primary -->|log| standbys

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef shared fill:#ede9fe,stroke:#7c3aed,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style cell fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** a cell's servers. **Green:** its databases. **Purple:** shared by all events. **Gray:** outside the design.
- **Thick:** a sale's requests. **Dotted:** background work.
