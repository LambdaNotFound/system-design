# Distributed cache architecture: two copies in two zones, one agreed map

This diagram shows which machines a caller's library talks to for one key, and who decides which machines those are. Drawn from `design_docs/distributed-cache/rfc.md` (Overview `*Diagram:` brief, Estimates, Missing and Hot Keys, Copies and Failover).

```mermaid
flowchart TB
  origins[("Origins")]:::external
  callers("Callers, each with<br/>our library inside")

  subgraph cache [Cache]
    refs("Referees ×3<br/>one in each zone"):::referee
    subgraph za [Zone A]
      ma[("134 machines + spare<br/>partition 7's primary")]:::leader
    end
    subgraph zb [Zone B]
      mb[("134 machines + spare<br/>partition 7's backup")]:::store
    end
    subgraph zc [Zone C]
      mc[("134 machines + spare<br/>other partitions")]:::store
    end
  end

  callers -->|"reads what<br/>is missing"| origins
  callers <-.->|"reports,<br/>map"| refs
  callers ==>|"get, store,<br/>delete"| ma
  callers -->|"get, after<br/>20 ms"| mb
  refs <-.->|"renewals,<br/>reports, map"| zc
  refs <-.->|"renewals,<br/>reports, map"| za
  refs <-.->|"renewals,<br/>reports, map"| zb
  ma ==>|"changes,<br/>refills"| mb

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef referee fill:#ede9fe,stroke:#7c3aed,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style cache fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
  style za fill:#f8fafc,stroke:#94a3b8,color:#475569
  style zb fill:#f8fafc,stroke:#94a3b8,color:#475569
  style zc fill:#f8fafc,stroke:#94a3b8,color:#475569
```

- **Thick arrows:** the normal path of a call. **Thin arrows:** after 20 ms of silence, or for a missing key. **Dashed arrows:** control: renewals and reports go to the referees, and the map comes back.
- **Green:** machines that hold values, the primary with a thick outline. **Purple:** referees. **Blue:** the library. **Gray:** outside the design.
- Partition 7 is an example: each of the 32,768 has its primary and its backup in two of the three zones.
- The referees are drawn once: each runs on a machine in its zone, which can hand its seat to another. The copies of hot values that callers hold are not drawn.
