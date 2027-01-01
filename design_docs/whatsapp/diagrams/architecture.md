# WhatsApp architecture: one leader orders a chat, one per person delivers

This diagram shows how a message, its copies and its ticks move between the apps and the leaders, and where each leader's replicas are. Drawn from `design_docs/whatsapp/rfc.md` (Overview `*Diagram:` brief, Estimates, Data model and storage, Chat Partition, Person Partition, Datacenters and regions).

```mermaid
flowchart TB
  apps(["Apps on phones<br/>and linked devices"]):::external
  push["Apple and Google"]:::external

  subgraph region [Region]
    conn("Connection servers<br/>475 in each datacenter")
    cl[("Chat's leader<br/>datacenter 1<br/>order, members")]:::leader
    bl[("Recipient's leader<br/>datacenter 2<br/>a copy per device")]:::leader
    al[("Sender's leader<br/>datacenter 3<br/>ticks")]:::leader
    r[("Two replicas of each<br/>in the other datacenters")]:::store
  end

  apps ==>|"sends,<br/>confirmations"| conn
  conn ==>|"copies,<br/>ticks"| apps
  conn -.->|"push,<br/>no text"| push
  push -.->|wake| apps
  conn <==>|"sends in,<br/>one tick out"| cl
  cl ==>|copies| bl
  conn <==>|"confirmations in,<br/>copies, pushes out"| bl
  bl ==>|"saved, read"| al
  al ==>|"two ticks,<br/>blue"| conn
  cl -->|Raft log| r
  bl -->|Raft log| r
  al -->|Raft log| r

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef leader fill:#dcfce7,stroke:#16a34a,stroke-width:3px,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
  style region fill:#ffffff,stroke:#94a3b8,stroke-dasharray:5 5,color:#475569
```

- **Blue:** connection servers. **Green:** partition replicas; a thick outline marks the leader. **Gray:** outside the service.
- **Thick arrows:** a message, its confirmations and its ticks. **Thin:** the Raft log; a write commits once two of the three datacenters hold it. **Dashed:** a push, sent when the phone has no session.
- **An example placement:** any of the three datacenters can lead any partition. A person has one leader, which keeps both the copies for their devices and the ticks for what they sent; the recipient's and the sender's are drawn apart to show the ticks' way back.
