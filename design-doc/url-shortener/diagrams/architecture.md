# URL shortener architecture: where create and resolve go

This diagram shows which ranges a create commits across and which a resolve reads, from client to CockroachDB leaseholder. Drawn from `design-doc/url-shortener/rfc.md` (Overview `*Diagram:` brief, Data model, Create Path, Resolve Path, Serving Tier).

```mermaid
flowchart TB
  clients(["Clients, no login (FR1)"]):::external

  subgraph region [Region, zones A B C]
    lb{{"L4 balancer, TLS passed through"}}

    subgraph svc [Service node ×21]
      server("tonic server<br/>Create, Resolve, TLS ends here")
      cache[("moka cache<br/>hits only")]
      rpool("strong-read pool")
      cpool("create SQL pool")
    end

    subgraph crdb [CockroachDB]
      subgraph coderange [code range]
        code_l[("leaseholder<br/>zone A")]:::leader
        code_b[("replica<br/>zone B")]
        code_c[("replica<br/>zone C")]
      end
      subgraph idxrange [url_hash index range]
        idx_l[("leaseholder<br/>zone B")]:::leader
        idx_a[("replica<br/>zone A")]
        idx_c[("replica<br/>zone C")]
      end
    end
  end

  clients ==>|gRPC over TLS| lb
  lb ==>|TCP| server
  server -->|R1. get code, a hit returns the URL| cache
  server -->|R2. on a miss| rpool
  rpool -->|R3. strong read by code| code_l
  server -->|Create| cpool
  cpool -->|C1. read url_hash, C2. write index key, C3. read back url_hash| idx_l
  cpool -->|C2. write row, C3. read row| code_l
  code_l -.->|Raft| code_b
  code_l -.->|Raft| code_c
  idx_l -.->|Raft| idx_a
  idx_l -.->|Raft| idx_c

  classDef default fill:#f8fafc,stroke:#475569,color:#1e293b
  classDef leader fill:#f8fafc,stroke:#1e293b,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  linkStyle 2,3,4 stroke:#16a34a,color:#16a34a
  linkStyle 5,6,7 stroke:#2563eb,color:#2563eb
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style svc fill:#f8fafc,stroke:#94a3b8,color:#475569
  style crdb fill:#f8fafc,stroke:#94a3b8,color:#475569
  style coderange fill:#f1f5f9,stroke:#cbd5e1,color:#475569
  style idxrange fill:#f1f5f9,stroke:#cbd5e1,color:#475569
```

- **Blue (C1 to C3):** create. C2 is one transaction that commits across both ranges, so a URL never gets two codes (NFR7). C3 trusts the unique index, not the insert's return value.
- **Green (R1 to R3):** resolve. Only R3's strong read may answer NOT_FOUND (NFR9, NFR12). Resolve never touches the index range or the create pool, so a create outage costs creates, not existing links (NFR10).
- **Boxes:** one service node of 21 (7 per zone, stateless) and one range of each kind of many. The `links` table is 3-way replicated; the code range holds rows by primary key `code`, the index range holds `links_url_hash_key`.
- **Thick arrows:** the ingress both RPCs share. **Dashed:** Raft replication from each leaseholder.
- **Thick outline:** the range's leaseholder. Which zone holds each leaseholder is one example placement; the RFC doesn't fix it, nor that the three replicas sit in three different zones.
- **Gray:** outside the service.
