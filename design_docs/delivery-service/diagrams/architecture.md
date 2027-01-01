# Delivery service architecture: transactions in, changefeeds out

This diagram shows how calls reach the order servers and query nodes, how orders commit as transactions on a three-zone CockroachDB, and how its changefeeds keep the servers' copies current. Drawn from `design_docs/delivery-service/rfc.md` (Overview `*Diagram:` brief, Estimates, Order Transaction, Copy, Failure Modes).

```mermaid
flowchart TB
  writers(["Checkout, DCs, fulfillment"]):::external
  searchers(["Search, checkout"]):::external

  subgraph region [Region, zones A B C]
    orders("Order servers ×N<br/>in every zone<br/>DC directory copy")
    subgraph crdb [CockroachDB range]
      lh[("Leaseholder<br/>zone A")]:::leader
      rb[("Replica<br/>zone B")]:::store
      rc[("Replica<br/>zone C")]:::store
    end
    qn("Query nodes ×3<br/>one per zone<br/>in-memory copy, 6.6 GB")
  end

  writers -->|orders, DC changes, restocks, order reads| orders
  orders ==>|READ COMMITTED transactions| lh
  lh -->|Raft log| rb
  lh -->|Raft log| rc
  lh -.->|changefeed on dcs| orders
  lh -.->|changefeed on counts and dcs, resolved every 1 s| qn
  searchers -->|POST /v1/availability| qn

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style crdb fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- **Blue:** the service's own servers. **Green:** CockroachDB replicas, one per zone; the thick outline is the range's leaseholder. **Gray:** callers outside the service.
- **Thick arrow:** an order's transaction. It commits once the Raft log reaches two of the three zones, so a lost zone loses no acknowledged write.
- **Dashed arrows:** changefeeds. Order servers follow `dcs` for the DC directory, and each query node follows `counts` and `dcs`, applying changes up to each resolved timestamp and failing queries with `503 STALE` once its copy is 29 s old.
- **One box for many:** the range stands for every range of `counts`, `dcs` and the order tables, each with its own leaseholder. Order servers run in every zone, and each of the three query nodes carries peak load alone.
