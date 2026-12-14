# Delivery service architecture: how writes reach the primary and changes reach the copies

This diagram shows how writes reach primary A through HAProxy, and how A's commits reach the standbys and every zone's query nodes. Drawn from `design-doc/delivery-service/rfc.md` (Overview `*Diagram:` brief, Feed, Query Node, Failure Modes, Appendix cluster settings).

```mermaid
flowchart TB
  writers(["Checkout, DCs, fulfillment"]):::external
  searchers(["Search, checkout"]):::external

  subgraph region [Region]
    orders("Order servers ×N")
    haproxy{{"HAProxy ×N, one per host<br/>checks GET /primary :8008"}}:::control
    relays("Relays ×2<br/>1 s heartbeat, flush check")
    qn("Query nodes ×N<br/>in every zone<br/>in-memory copy")
    subgraph cluster [Patroni cluster]
    subgraph zone_a [Zone A]
      primary[("Primary<br/>PG 17")]:::store
      pat_a("Patroni + etcd"):::control
    end
    subgraph zone_b [Zone B]
      standby_b[("Standby B<br/>PG 17")]:::store
      pat_b("Patroni + etcd"):::control
    end
    subgraph zone_c [Zone C]
      standby_c[("Standby C<br/>PG 17")]:::store
      pat_c("Patroni + etcd"):::control
    end
    end
  end

  writers -->|HTTPS| orders
  orders -->|SQL| haproxy
  haproxy <-->|":5432"| primary
  haproxy -->|pgoutput| relays
  primary -->|quorum WAL| standby_b
  primary -->|quorum WAL| standby_c
  relays -->|commits in order| qn
  searchers -->|POST /v1/availability| qn
  primary ~~~ pat_a
  standby_b ~~~ pat_b
  standby_c ~~~ pat_c

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef control fill:#ede9fe,stroke:#7c3aed,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style cluster fill:#ffffff,stroke:#cbd5e1,color:#475569
  style zone_a fill:#f8fafc,stroke:#94a3b8,color:#475569
  style zone_b fill:#f8fafc,stroke:#94a3b8,color:#475569
  style zone_c fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- **Blue:** services. **Green:** PostgreSQL. **Purple:** failover control: Patroni with etcd in each zone, and HAProxy. **Gray:** outside the service.
- **Arrows** carry requests and data. `:5432` runs both ways: SQL to the primary, `pgoutput` back to the relays.
- **HAProxy** runs on every order server and relay host and sends connections only to the node whose Patroni answers `GET /primary` with 200, so after a failover the writes and the relays follow the new primary.
- **Patroni** in each zone manages that zone's PostgreSQL node; the leader key lives in etcd, with one member per zone.
- **Commits** wait for either standby (`ANY 1`). A relay forwards a commit once a standby has flushed it, and a query node answers `503 STALE` once its copy is 29 s old.
- **One box for many:** query nodes run in every zone, and availability queries reach any of them.
