# Netflix architecture: files placed early, viewers steered live

This diagram shows how files move out to edge sites before evening, and how three control regions rank those sites for each player without carrying any video. Drawn from `design_docs/netflix/rfc.md` (Overview `*Diagram:` brief, Data model and storage, Placement and Fill, Steering and Failover).

```mermaid
flowchart TB
  source[("Durable store")]:::external
  team(["Content team, operators"]):::external

  subgraph edge [Edge sites]
    full("Full sites<br/>hold every file")
    local("Providers' own sites<br/>hold popular titles")
  end

  subgraph regions [Control regions ×3]
    controller("Placement controller<br/>one, leased")
    play("Play servers<br/>rights in memory")
    rights[("Rights store<br/>CockroachDB")]:::store
    positions[("Position store<br/>Cassandra")]:::store
  end

  players(["Players"]):::external

  source ==>|new files| full
  team -->|releases, drains| play
  full ==>|nightly fill| local
  controller -->|files to hold| edge
  edge -->|room, titles held| play
  full ==>|the rest| players
  local ==>|most streams| players
  play <-->|reports, ranked servers| players
  play <-->|titles, rights| rights
  play <-->|positions| positions

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style regions fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style edge fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** the service's own servers. **Green:** stores copied across the three regions. **Gray:** outside the service.
- **Thick** is video, **thin** is control. No video passes through a control region.
