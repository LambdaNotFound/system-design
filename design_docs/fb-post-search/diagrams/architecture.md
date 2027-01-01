# Facebook Post Search architecture: one truth, two copies of the index, saved results

This diagram shows how a post or a like reaches the lists of its words and pairs, and how a search reads one list, saves the result and checks each post before showing it. Drawn from `design_docs/fb-post-search/rfc.md` (Overview `*Diagram:` brief, Posts and Likes, Index Lists, Search and Paging).

```mermaid
flowchart TB
  app(["App"]):::external
  edge("Edge cache<br/>pages for 10 s"):::external

  subgraph region [One region, three zones]
    search("Search service")
    posts("Post service")
    likes("Like service")
    k1[/"Kafka<br/>likes"/]:::store
    counter("Like Counter")
    saved[("Saved lists, Redis<br/>two zones, 11 minutes")]:::store
    db[("CockroachDB<br/>posts and likes, the truth")]:::store
    k2[/"Kafka<br/>changes"/]:::store
    writer("Index writers")
    redis[("Redis<br/>popular lists, two zones")]:::store
    cass[("Cassandra<br/>every list")]:::store
  end

  app -->|search| edge
  edge --> search
  app ==>|post, delete| posts
  app ==>|like| likes
  likes ==> k1
  k1 ==> counter
  counter ==>|new likes,<br/>their number| db
  posts ==>|post or delete| db
  db ==>|change feed| k2
  k2 ==> writer
  writer ==>|new place| cass
  writer ==>|if the list<br/>is there| redis
  search -->|1: one list| redis
  search -.->|1: if Redis<br/>lacks it| cass
  search -->|2: save,<br/>then read| saved
  search -->|3: check 20<br/>posts| db

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** servers. **Green:** stores. **Gray:** outside the region.
- **Thick** is a write, **thin** a search, in numbered steps, **dashed** its way round Redis.
