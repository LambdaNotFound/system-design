# Uber architecture: one dispatcher per city, every offer saved first

This diagram shows how positions and commands reach the one dispatcher that owns a city, and how each offer is committed in two zones before a driver sees it. Drawn from `design_docs/uber/rfc.md` (Overview `*Diagram:` brief, Gateways and positions, The Promise, The Matching Round).

```mermaid
flowchart TB
  phones(["Riders' and drivers' phones"]):::external

  subgraph region [Region, zones A B C]
    gateways("Gateways ×N<br/>in every zone")
    dispatchers("Dispatchers<br/>one per city,<br/>spread over the zones")
    db[("CockroachDB<br/>a copy in every zone")]:::store
  end

  travel["Travel-time service"]:::external
  fares["Fare service"]:::external

  phones <==>|positions, offers, states| gateways
  gateways <==>|by city| dispatchers
  dispatchers ==>|every offer, before it is sent| db
  dispatchers -.->|city's lease| db
  dispatchers <-->|pairs, drive times| travel
  fares -->|the ride's fare| dispatchers

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** the service's own servers. **Green:** the store; a commit needs two of its three zones. **Gray:** outside the service.
- **Thick** is the path of a position or an offer, **thin** is a lookup, **dashed** is the lease that says who owns a city, renewed every 3 s.
