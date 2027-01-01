# Payroll Autopay architecture: one database, a mark before every bank call

This diagram shows who creates a payment, who sends it, and who checks that nobody was skipped or paid twice. Drawn from `design_docs/payroll-autopay/rfc.md` (Overview `*Diagram:` brief, Paying Once, Runs That Skip Nobody, Gates, Watcher).

```mermaid
flowchart TB
  admins(["Payroll admins<br/>and payroll team"]):::external
  api("API servers")
  pass("Pass<br/>each minute")
  db[("PostgreSQL primary<br/>schedules, payments,<br/>attempts, work")]:::store
  voters("Three voters<br/>one a zone")
  standby[("Two standbys<br/>in other zones")]:::store
  workers("Workers")
  lookup["Tax service,<br/>bank details system"]:::external
  bank["Bank"]:::external
  watcher("Watcher")

  admins -->|schedules,<br/>resend, close| api
  api --> db
  pass ==>|1: payments due,<br/>with work rows| db
  voters -.->|two agree:<br/>promote| standby
  db -->|either one confirms<br/>each commit| standby
  db <==>|2: claim,<br/>4: mark, 6: record| workers
  db -.->|owed, unpaid,<br/>unclear| watcher
  workers -->|3: tax,<br/>account| lookup
  workers ==>|5: pay, one key<br/>an attempt| bank
  bank -.->|daily list| watcher
  watcher -.->|alerts| admins

  classDef default fill:#dbeafe,stroke:#2563eb,color:#1e293b
  classDef store fill:#dcfce7,stroke:#16a34a,color:#1e293b
  classDef external fill:#f1f5f9,stroke:#94a3b8,color:#64748b
```

- **Blue:** servers, in three zones. **Green:** stores. **Gray:** outside the service.
- **Thick** is the path of a payment, in numbered steps, **dashed** is checking and recovery.
