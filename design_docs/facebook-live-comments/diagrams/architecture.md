# Facebook Live Comments architecture: one owner per broadcast, proof before showing

This diagram shows how a comment reaches the one server that orders its broadcast, and how the choice and the removals come back to every phone. Drawn from `design_docs/facebook-live-comments/rfc-draft.md` (Overview `*Diagram:` brief, Gateways, Broadcast Loop, Taking Back, Page servers).

```mermaid
flowchart TB
  phones(["Phones"]):::external
  graph_(["Friend and block graph"]):::external
  classifier(["Classifier"]):::external
  outside(["Moderation, video"]):::external

  subgraph region [Region]
    gateways("Gateways ×600")
    owners("Comment servers ×30<br/>one owns each broadcast")
    pages("Page servers ×12")
    store[("CockroachDB, 72 machines<br/>comments, picks,<br/>owners, beats")]:::store
  end

  phones <==>|posts up, comments down| gateways
  phones <-.->|echo every 2 s| gateways
  gateways -->|pages, ended broadcasts| pages
  gateways <==>|posts up, rounds down| owners
  gateways <-.->|echo every second| owners
  graph_ -->|block lists| gateways
  graph_ -->|friends, new blocks| owners
  classifier <-->|scores for text| owners
  outside -->|removals, start, end| owners
  pages -->|reads, late removals| store
  owners ==>|rounds, beats| store

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** the service's own servers, across three zones. **Green:** the store. **Gray:** outside the service.
- **Thick** is comments, choices and removals (a round holds all three), **thin** is everything beside that path, **dashed** is the echoes that prove a phone knows every removal.
