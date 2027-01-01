# Rate limiter architecture: one shared count per client

This diagram shows how a gateway server's limiter asks the one machine that holds a client's count, and how rules reach the servers through the same machines. Drawn from `design_docs/rate-limiter/rfc.md` (Overview `*Diagram:` brief, Estimates, Gateway Check, Count Takeover, Rule Delivery).

```mermaid
flowchart TB
  clients([Clients]):::external
  operators([Operators]):::external

  subgraph region [Region, three zones]
    gateway("Gateway servers ×100,<br/>limiter library inside")
    rules("Rules service<br/>checks every edit,<br/>tries each set on<br/>a few servers first")
    subgraph counts [24 count machines]
      ma[("Machine A, zone 1<br/>A's primary, Valkey<br/>B's standby and watcher")]:::store
      more[("11 more<br/>pairs")]:::store
      mb[("Machine B, zone 2<br/>B's primary, Valkey<br/>A's standby and watcher")]:::store
    end
    pg[("Postgres<br/>rules, every edit")]:::store
  end

  clients ==>|requests| gateway
  gateway ==>|asks for A's clients,<br/>rules? every 5 s| ma
  gateway ~~~ more
  gateway ==>|asks for B's clients,<br/>rules? every 5 s| mb
  operators -->|rule edits| rules
  rules -.->|rule sets,<br/>every 5 s| ma
  rules -.->|rule sets,<br/>every 5 s| mb
  rules -->|saves| pg

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style counts fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- **Blue:** servers. **Green:** where state is kept, counts in Valkey and rules in Postgres. **Gray:** people and programs outside the service.
- **Thick arrows:** the path of a request. A server sends one ask at a time per client to the machine whose primary holds that client's count. With no answer after 20 ms, the server uses its own count.
- **Dashed arrows:** rule sets. The rules service publishes them to the count machines, and every gateway server asks those machines for them, so Postgres can be down while servers start.
- **One pair for twelve:** A and B stand for each pair of count machines, always in two zones. Each hosts its partner's standby and the watcher that judges the partner by the late asks servers report. After a takeover the counts restart from zero.
