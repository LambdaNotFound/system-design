# YouTube architecture: encode once, serve under four-minute grants

This diagram shows how a video's bytes and the decision to show it take separate paths from the creator to the viewer, and meet only at an edge site. Drawn from `design_docs/youtube/rfc.md` (Overview `*Diagram:` brief, Encoding, Checker, Edge Serving).

```mermaid
flowchart TB
  creators(["Creators' apps"]):::external
  checker["Checker"]:::external

  subgraph region [Region, three zones]
    api("API servers ×N")
    catalog[("Catalog<br/>CockroachDB")]:::store
    leader("Encoding leader<br/>one, elected")
    workers("Encoding workers<br/>500,000 cores")
    store[("Object store<br/>originals, versions")]:::store
    copies[("Decision copies<br/>one per zone")]:::store
    play("Play servers ×N")
    home("Home servers<br/>one per piece and zone")
  end

  sites("Edge sites ×3,000<br/>500 TB each")
  viewers(["Viewers' players"]):::external

  creators ==>|parts of a file| api
  api ==>|fragments| store
  api -->|uploads, settings, decisions| catalog
  catalog -->|work by due time| leader
  leader -->|tasks| workers
  store <==>|originals out, versions in| workers
  workers -->|ready versions| catalog
  workers ==>|low-quality copy| checker
  checker -->|allow or block| api
  catalog -.->|changefeed| copies
  copies -->|decisions, as_of| play
  store ==>|missing pieces| home
  play -->|4-minute grants| sites
  home ==>|one copy per site| sites
  sites ==>|pieces, seconds left| viewers

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** the service's own servers. **Green:** stores, each kept across the three zones. **Gray:** outside the service.
- **Arrows** point the way data moves. **Thick** is video bytes, **thin** is decisions and control, **dashed** is the changefeed, which lags at most 30 s.
