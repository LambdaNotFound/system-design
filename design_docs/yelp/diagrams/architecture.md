# Yelp architecture: one primary for changes, copies for reads

This diagram shows which servers read the primary, which read its copies, and how reviews reach the review-checking service. Drawn from `design_docs/yelp/rfc.md` (Overview `*Diagram:` brief, Estimates, Data model and storage, Search Index, Review Ledger, Pages and the outbox).

```mermaid
flowchart TB
  apps(["Apps"]):::external
  checker["Review-checking<br/>service"]:::external

  subgraph region [Region, zones A B C]
    search("Search servers ×6<br/>in every zone<br/>whole country in memory")
    pages("Page servers<br/>in every zone")
    writes("Write servers<br/>in every zone")
    locks("Lock servers ×3<br/>one per zone")
    primary[("PostgreSQL primary<br/>zone A")]:::leader
    copies[("Read copies ×5<br/>zones A, B and C")]:::store
  end

  apps -->|GET /search| search
  apps -->|"GET /businesses/{id}"| pages
  apps -->|reviews, owner changes| writes
  checker <-->|"decisions in,<br/>reviews out"| writes
  pages -->|"business,<br/>20 reviews"| copies
  pages -->|"own<br/>review"| primary
  search -.->|"poll,<br/>every 5 s"| primary
  search -.->|"start, if<br/>no primary"| copies
  writes ==>|every change| primary
  locks -.->|30 s lease| primary
  primary -->|log| copies

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers; **green:** databases, the primary with a thick outline; **gray:** outside the design.
- **Solid arrows:** requests and the database log; **thick arrow:** every change; **dashed arrows:** background work.
- "Own review" is the signed-in author's review. Lock servers grant the primary its lease by majority. The primary can run in any zone; zone A is an example.
