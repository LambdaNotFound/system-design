# URL shortener architecture: two paths over one table

This diagram shows how opens and submissions reach their own servers, and how both use the `links` table across three zones. Drawn from `design_docs/url-shortener/rfc.md` (Overview `*Diagram:` brief, Estimates, Code Assignment, Open Path).

```mermaid
flowchart TB
  openers(["Browsers opening links"]):::external
  submitters(["Apps submitting URLs"]):::external

  subgraph region [Region, zones A B C]
    lb{{"Managed balancer"}}
    proxies{{"Proxies, 8 per zone<br/>hash each code to one<br/>open server in the zone"}}
    open("Open servers, 8 per zone<br/>52 GB cache each")
    submit("Submit servers, 2 per zone<br/>hold the hash key")
    subgraph table [DynamoDB links table]
      leader[("Leader<br/>zone A")]:::leader
      rb[("Replica<br/>zone B")]:::store
      rc[("Replica<br/>zone C")]:::store
    end
  end

  openers ==>|"GET /{code}"| lb
  submitters -->|POST /v1/links| lb
  lb ==>|both| proxies
  proxies ==>|opens, by code| open
  proxies -->|submissions| submit
  open -->|strong read on a cache miss| leader
  submit -->|insert if absent| leader
  leader -->|write log| rb
  leader -->|write log| rc

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style table fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- **Blue:** the service's own tiers, each in all three zones. **Green:** the `links` table, one replica per zone; the thick outline is the leader, which serves strong reads and inserts. **Gray:** callers.
- **Thick arrow:** an open. Most end at an open server's cache.
- **Leader:** each partition of the table has its own, in any zone. An insert returns once two zones hold it.
