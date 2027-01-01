# News Feed architecture: every page gathered on demand

This diagram shows what a feed page is gathered from, and how a post or a delete reaches the servers that build pages. Drawn from `design_docs/news-feed/rfc.md` (Overview `*Diagram:` brief, Data model and storage, Publishing, Post Index, Page Load, Machines at peak).

```mermaid
flowchart TB
  apps(["Apps"]):::external

  subgraph region [Three zones]
    pages("Page servers ×60<br/>20 in every zone")
    writes("Write servers<br/>in every zone")
    feeds("Feed servers ×12<br/>4 in every zone<br/>30 days of all post<br/>times in memory")
    cache[("Memcached ×78<br/>26 in every zone<br/>3 days of texts")]:::store
    db[("CockroachDB ×150<br/>posts, author lists<br/>a copy in every zone")]:::truth
  end

  apps -->|GET /feed| pages
  apps -->|"posts, deletes,<br/>friends, follows"| writes
  pages -->|"20 newest<br/>post IDs"| feeds
  pages -->|"author list,<br/>own changes"| db
  pages -->|"texts,<br/>delete marks"| cache
  writes -->|"texts, delete<br/>marks"| cache
  writes ==>|every change| db
  feeds -.->|"poll changes,<br/>every second"| db

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef truth fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers; **green:** stores, the lasting one with a thick outline; **gray:** outside the design.
- **Solid arrows:** requests; **thick arrow:** every change; **dashed arrow:** background polling.
- The three zones are one region. Write servers fill and mark the caches of all three zones. A text missing from a zone's cache is asked of the other zones, then of the database.
