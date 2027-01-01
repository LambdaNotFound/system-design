# Whatnot architecture: one owner per show, commit before announcing

This diagram shows how a bid reaches the one server that owns its show, and how nothing is announced to viewers until the store holds it. Drawn from `design_docs/whatnot/rfc.md` (Overview `*Diagram:` brief, Estimates, Auction Owner, Charging).

```mermaid
flowchart TB
  phones(["Viewers' phones"]):::external
  seller(["Seller's app"]):::external

  subgraph region [Region, three zones]
    gateways("Gateways ×60")
    owners("Auction servers ×6<br/>one owns each show")
    db[("CockroachDB<br/>shows, history, sales, cards")]:::store
    charges("Charge workers")
  end

  video["Video provider"]:::external
  payments["Payment provider"]:::external

  phones <==>|bids up, states down| gateways
  seller <-->|auctions, video reports| gateways
  gateways <==>|bids, then committed states| owners
  owners -.->|heartbeats| gateways
  owners ==>|batches of changes| db
  video -->|list of live shows| owners
  db -->|sales due| charges
  charges <-->|charges| payments

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** the service's own servers. **Green:** the store; a commit needs two of its three zones. **Gray:** outside the service.
- **Thick** is the path of a bid and the state it makes, **thin** is everything beside it, **dashed** is the heartbeat that keeps countdowns running.
