# Seat rows vs expiring locks for Ticketmaster

Design: [ticketmaster](../design_docs/ticketmaster/rfc.md) · Compared with: Hello Interview's [Ticketmaster](https://www.hellointerview.com/learn/system-design/problem-breakdowns/ticketmaster) · Raised by: review round 1, R1-6 ([ledger](../design_docs/ticketmaster/review-ledger.md)) · Decided: 12/30/26, seat rows, by the staff-engineer persona in the user's place

## The question

A fan picks seats and gets 10 minutes to pay. Something has to remember that hold, end it on time, and decide what happens when the 10 minutes run out while the bank is still thinking.

## The two answers

| | Hello Interview: a lock that expires | This design: a row that is ended |
| --- | --- | --- |
| Where a hold lives | One Redis key per seat, with a 10-minute time limit | The seat's row in PostgreSQL |
| What ends it | Redis, by itself | A call once a second, which skips holds with a payment running |
| Double sale prevented by | The database, when the seat is marked sold | The database, when the hold is taken |
| A hold lost in a failover | Possible: Redis confirms a write before copying it | Not possible: confirmed once a second zone has it |
| The second of two payers | Is charged, then refunded automatically | Doesn't exist: their hold was refused |
| Extra systems | Redis | None |

Redis is an in-memory data store whose keys can delete themselves after a set time ([redis](../concepts/redis.md)). Both answers sell each seat once. They differ in who finds out late.

## Where they part

```mermaid
sequenceDiagram
    participant A as Ana
    participant B as Bo
    participant R as Redis
    participant DB as Database
    A->>R: lock seat 11 for 10 minutes
    R-->>A: yours
    Note over R: fails before copying the lock,<br/>and the replica takes over
    B->>R: lock seat 11 for 10 minutes
    R-->>B: yours
    A->>DB: paid: mark seat 11 sold to Ana
    DB-->>A: sold
    B->>DB: paid: mark seat 11 sold to Bo
    DB-->>B: refused, already sold
    Note over B: has paid, and gets a refund
```

Hello Interview names the milder form of this, a lock that expires during payment, and answers with a generous time limit, an extension when payment starts, and a refund for the rest. That is a fair price for a rare case. Two signed rows here don't allow it:

- **EC1** says a fan keeps the seats until their payment ends, even past the 10 minutes. An extension covers that, until a failover forgets the extension.
- **NFR5** says losing a machine never changes what a fan was told. "Yours for 10 minutes" is such a promise.

Two more rows are awkward with keys that expire alone. An operator's pause must stop every clock at once (FR5), which would mean rewriting each key's time limit. And one account may not exceed its seat limit (NFR1), a count that sits naturally in the same transaction as the hold.

**Speed isn't the argument.** One event sees 500 hold attempts a second, and simulated holds in PostgreSQL finish within 101 ms at the 99th percentile. Redis would be faster, and nobody would notice.

## When the expiring lock is better

- Losing a hold now and then is acceptable, and refunds are cheap. Most shops are in this position.
- There's no pause and no promise about payments that run long.
- Holds are far more frequent than one database can take, for example one sale without separate databases per event.

Hello Interview's other good answer sits between the two: the row carries an expiry time, and whoever wants the seat may take it once that time has passed. It needs no Redis and no sweeper, and this design is that answer plus "never while a payment runs".

## Other differences

| Topic | Hello Interview | Here |
| --- | --- | --- |
| Waiting line | Redis sorted set, by time of arrival, with pushed updates | A random draw from one stored number, so each server works out places in memory (FR1) |
| Telling fans their place | Server-sent events or WebSocket | Each page asks every 7 seconds: 143,000 requests/s for a million fans, on 8 servers. Pushing needs 5 million open connections |
| Seat map | Names server-sent events as a good answer, then says it wouldn't use them here: at a huge sale the map empties before the eyes, so a waiting line comes first | A page with a turn asks every second; the map is at most 1.8 s old |
| Search and the event page | Two of its three core requirements: [Elasticsearch](../concepts/elasticsearch.md) fed by the database's change log, cached results, a CDN | Out of scope: fans arrive by a link |

The last row matters most for an interview. A candidate who follows this design would skip two thirds of what Hello Interview asks for.

[Server-sent events](../concepts/realtime-updates.md) would fit one place here: the 5,000 fans who have a turn. That is 5,000 connections per event in place of 5,000 requests a second, and a fresher map.

## In an interview

Cover viewing, searching and booking first, with the Redis lock for holds, as expected. Then raise the failure unasked: "If Redis fails over, it can forget a lock, so two people may pay. The database still sells the seat once, and the other gets a refund." If the interviewer says refunds are unacceptable, move the hold into the seat's row and say what it costs: a job that ends holds, and a database that must take every hold.

## Check your understanding

1. In the diagram, the lock is extended by 5 minutes when Ana starts to pay. Which failures does that fix, and which one is left?
2. An operator pauses a sale with 3,000 holds running. Describe the work in each design, and what goes wrong if it's interrupted halfway.
3. Ten times as many fans attempt holds on one event. Which design reaches its limit first, and what is the next step for it?

## Sources

- **Read 12/31/26:** the [RFC](../design_docs/ticketmaster/rfc.md) and its review ledger, for every figure not listed below, and Hello Interview's article.
- **This note's own arithmetic:** 143,000 requests/s (1 million fans ÷ 7 s).
