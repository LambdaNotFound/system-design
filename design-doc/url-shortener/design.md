# RFC: URL Shortener

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Links go where text must be short or typed by hand: an SMS, a printed page, a QR code. Today people paste the long URL, which doesn't fit or is hard to type.

## Problem Statement

One long URL must have one code forever (FR3), through races and crashes (EC1, EC2), and a live code must never open as "not found" (EC4), at 580,000 opens a second. The forcing question is how to give each URL exactly one code while answering "not found" only when it is certain.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | Anyone can submit a long URL through an API, with no login, and get back its short URL, which opens from the moment it is returned, wherever it is opened. |
| FR2 | Opening a short URL in a browser redirects it to the long URL it was created for. |
| FR3 | Submitting the same long URL again, by anyone, returns the same short URL, where two URLs are the same only if they match after ignoring surrounding whitespace, the case of the scheme and host, a default port, and a missing `/` right after the host. |
| FR4 | A short URL leads to the same long URL forever, also past NFR1's first 5 years: it never expires, and nobody can edit, delete or disable it. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Scale.** The service takes 100 million submitted URLs a day (5,800 a second at peak) of at most 2,048 bytes, 200 on average (assumed), serves 100 opens for each (580,000 a second at peak, most for a small share of links), and is sized for its first 5 years, up to 182.5 billion links. |
| NFR2 | **Latency.** At p99, measured at the service, an open is answered within 50 ms and a submission within 200 ms. |
| NFR3 | **Durability.** A short URL that has been returned survives the loss of any one node, disk or zone. |
| NFR4 | **Availability.** Opens are available 99.99% of each month and submissions 99.9%, and opens keep working while a zone is lost or submissions are down. |
| NFR5 | **Codes.** The code that ends a short URL has at most 9 case-sensitive letters and digits, and knowing some codes never helps anyone outside the service to find another. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Two people submit the same new long URL at the same moment: both get the same short URL, and the long URL never has two. |
| EC2 | A node fails partway through a submission: submitting the URL again returns one short URL, and the long URL never has two. |
| EC3 | Codes that were never issued are opened 10,000 times a second on top of the normal opens: each gets "not found", and real links still open within NFR2. |
| EC4 | The service can't look a code up: the reader gets "try again later", never "not found", as an exception to FR1, FR2, FR4 and EC3 that counts against NFR4. |

### Out of Scope

- User accounts, login and authentication (FR1); any web UI.
- Custom aliases; editing, expiring, deleting or disabling links (FR4).
- Click analytics, operator tooling, dashboards, alerts.
- Abuse controls (rate limiting, harmful-page checks) beyond EC3's load.
- Hiding a link from someone who guesses its code.
- Other regions, or losing this one (Open Question 3).

## Estimates

- **Storage.** 182.5 billion links × (211 B a row + 100 B store overhead) = 56.8 TB before replication (assumed URL size), so the table is partitioned.
- **Store reads.** With 90% of opens cached (assumed), the table serves 58,000/s + EC3's 10,000/s = 68,000/s at peak.
- **Hottest link.** At 1% of opens (assumed), 5,800/s exceeds the 3,000 reads/s one key serves, so a cache is required.
- **Open servers.** 590,000/s ÷ 50,000/s each (assumed) = 12, so seven in each of three zones: 14 survive a zone loss.

## Proposed Solution

### Overview

This RFC defines a URL shortener whose code is a keyed hash of the long URL, so one atomic insert both finds and creates a link. Submit servers insert codes; separate open servers answer from memory or that table. It meets NFR4 only if caches answer 90% of opens and the store is down under 43 minutes a month (Open Question 1).

*Diagram: a load balancer; submit servers (two per zone, with the hash key); open servers (seven per zone, with caches); the links table both use, a replica per zone.*

Deep dives: Code Assignment, where a race could give a URL two codes, and the Open Path, where a shared read could hide a live link.

### API

HTTPS only; plain HTTP redirects.

- `POST /v1/links` with `{"url": "..."}`: `200 {"short_url": "..."}`, new or existing alike, so retries are safe (EC2). `400`: not a valid absolute `http` or `https` URL, or over 2,048 bytes. `503`: unknown outcome, retry.
- `GET /{code}`: `301` to the normalized URL (FR2). `404`: never issued. `503`: try again later (EC4). Errors are `no-store`: a browser could otherwise keep a `404` past the code's issue (FR1).

Redirects are permanent, as links are (FR4). The cost: a remembered link escapes any later takedown or click count.

### Data model and storage

Opens read a row by code; submissions insert one, or get the one there. Nothing looks up by URL, so one table suffices:

```text
links
  code  string, partition key
  url   string, normalized; never updated or deleted
```

It lives in DynamoDB, a managed key-value store that partitions a table by key and replicates it across three zones. A write returns once two zones hold it (NFR3), and a conditional insert is atomic per key (EC1).

### Code Assignment

A URL's codes are `HMAC-SHA256(key, probe and normalized URL)`, cut to 9 base-62 characters, for probe 0, 1 and on. The core is Rust (LLD1), over this interface:

```rust
trait LinkStore {
    /// Atomic insert if absent. After an error it may have landed.
    fn claim(&self, code: &Code, url: &NormalizedUrl)
        -> impl Future<Output = Result<Claim, StoreError>> + Send;
}
enum Claim {
    Won,                 // return this code
    Held(NormalizedUrl), // same URL: return this code; another: next probe
}
```

**Why a URL never gets two codes.** Every server tries a URL's codes in the same order, passing only codes another URL holds (1 time in 74,000 by year 5). Rows never change, so everyone stops at the same code. Of two people at once, one wins and the other finds that row (EC1), as does a retry after a crash (EC2).

```mermaid
sequenceDiagram
    participant A as Submitter A
    participant B as Submitter B
    participant S as Submit servers
    participant T as links table
    A->>S: POST long URL
    B->>S: POST same long URL
    S->>S: normalize, compute the same code twice
    S->>T: claim code for A
    S->>T: claim code for B
    T->>T: two zones persist A's row
    T-->>S: A: Won
    T-->>S: B: Held, same URL
    S-->>A: 200 short URL
    S-->>B: 200 same short URL
```

**Repeats.** One key takes 1,000 writes/s, refused claims included, so servers cache results and share claims in flight. Submissions get `503` after 180 ms (NFR2).

**Pros:** no allocator, second index or cross-partition transaction, and without the key known codes don't help find others (NFR5). **Cons:** the key and the normalizing rules can never change.

### Open Path

Open servers share no process or key with submit servers, so opens outlive submissions (NFR4). A strong read sees every write acknowledged before it began. Each open has 40 ms (NFR2):

```text
1. shape   not 9 letters and digits: 404.
2. cache   hit: 301. Only rows are cached; they never go stale.
3. read    one strong read per code at a time per server: 20 ms, one retry.
4. answer  row: cache it, 301. No row: 404.
           Error, deadline, or 400 reads in flight
           (twice the worst case, Appendix): 503 (EC4).
```

**Sharing reads safely.** Opens of one code share a read, but "no row" goes only to those that arrived before it began. Later arrivals share the next read, or a link returned mid-read could get a false `404` (FR1):

```mermaid
sequenceDiagram
    participant X as Early open
    participant Y as Late open
    participant O as Open server
    participant T as links table
    X->>O: GET code
    O->>T: strong read 1
    Note over T: read 1 finds no row
    Note over T: link created, short URL returned
    Y->>O: GET code
    T-->>O: reply to read 1, no row
    O-->>X: 404
    O->>T: strong read 2, for the late open
    T-->>O: row
    O-->>Y: 301 long URL
```

**Never-issued codes (EC3).** A misprinted code can draw all 10,000/s to one key, so a server spaces reads of one code 10 ms apart: 21 servers × 100/s = 2,100/s, under the key's 3,000.

**Pros:** nothing to invalidate. **Cons:** a strong read per "not found"; cold starts.

## Alternatives Considered

### Code Assignment

**Chosen:** A keyed hash of the URL, claimed with one conditional insert.

- **Random codes, with a unique index on the URL's hash.** Pro: no key to keep forever. Con: code and URL sit on different partitions, so each link takes a two-row transaction (4 write units, not 1) and 26 TB more.
- **A scrambled counter.** Pro: no collisions. Con: FR3 still needs that index and transaction, plus an allocator.
- **A plain hash.** Pro: no secret. Con: whoever works out the function finds codes offline from guessed URLs (NFR5).

### Store

**Chosen:** DynamoDB, one table keyed by code.

- **CockroachDB, a distributed SQL database.** Pro: any cloud, and new queries come easily. Con: 11 or more nodes to operate (Appendix), and a stale clock can hide a fresh link (FR1).
- **Cassandra, a leaderless wide-column store.** Pro: a lost zone needs no failover. Con: several Paxos rounds per atomic insert, and repairs to schedule.

### Open Path

**Chosen:** An in-memory cache per open server, over strong reads.

- **A shared Redis cache.** Pro: one warm copy survives server restarts. Con: the hottest link overloads one shard, so local caches stay, and opens gain a dependency (NFR4).
- **Eventually consistent reads first.** Pro: half the price, and any replica can answer. Con: a miss proves nothing (FR1), so a strong read must follow.

## Failure Modes and Observability

Four failure modes matter for this design:

- **A zone is lost.** A third of opens fail until health checks drop its servers: 3.3 s of NFR4's 259 s a month (Appendix). The store fails over within seconds.
- **The store is slow or down.** Submissions and uncached opens get `503`. Accepted: an outage like DynamoDB's in October 2025, almost 3 hours, misses NFR4.
- **Caches go cold.** Servers start one at a time: the table absorbs a cold one's 27,600 reads/s (Appendix).
- **The key is lost, or a release changes it or the normalizing rules.** Old URLs would silently get second codes (FR3), so submit servers refuse to start unless known URLs give their known codes. An offline copy restores a lost key.

Metrics that track:

- Failed opens over all opens (NFR4's measure).
- Cache hit rate, reads in flight, store latency, claims by outcome.

## Open Questions

1. **Do caches answer 90% of opens, with the hottest link at 1%?** Current design: assumed. NFR4 then needs 99.9% of store reads within 40 ms. At 80%, the 43 minutes halve.
2. **Does an open server carry 50,000 requests/s?** Current design: assumed. If not, the fleet grows.
3. **What would a backup in another region cost?** Current design: assumed none. It adds 57 TB, every write again and a key copy.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Code Assignment | The core, under races and lost replies (FR3, NFR5, EC1, EC2, LLD1). | none |
| 2 | Open Path | Cache, shared reads, spacing, cap (FR2, EC3, EC4). | none |
| 3 | Links table | Insert and strong read (FR1, FR4, NFR3). | **DynamoDB** (external, a raised read quota) |
| 4 | Servers | API, startup check, zones (NFR2, NFR4). | Tasks 1, 2, 3 |
| 5 | Load test | Open Questions 1 and 2, zone loss (NFR1, NFR2, NFR4). | Task 4 |

## Appendix

**Core functions.**

```rust
struct Code([u8; 9]);
struct NormalizedUrl(String);
/// FR3's four rules only.
pub fn normalize(raw: &str) -> Result<NormalizedUrl, InvalidUrl>;
fn code_at(key: &Key, url: &NormalizedUrl, probe: u32) -> Code;
pub async fn shorten<S: LinkStore + Sync>(store: &S, key: &Key, raw: &str)
    -> Result<Code, SubmitError>;
```

**Arithmetic behind the bounds.**

- Failure budget: 0.01% × 30 days × 86,400 s = 259 s of all opens failing. A store outage fails the uncached 10%: 259 ÷ 0.1 = 2,592 s, 43 minutes.
- Zone loss: 10 s to drop its servers (assumed) × 1/3 = 3.3 s. Leader elections: 10 s (assumed) × 1/3 of partitions × 10% uncached = 0.3 s.
- Reads in flight: 68,000/s ÷ 14 servers × 40 ms = 194 a server.
- Read spacing: 3,000 reads/s ÷ 100/s a server = 30 servers at most.
- Cold server: 580,000/s ÷ 21 = 27,600/s; with 68,000/s, 95,600/s. The table absorbs double its previous peak, 136,000/s.
- Collisions: 62^9 = 1.35 × 10^16 codes ÷ 182.5 billion links = 74,000.
- URL index: 143 B × 182.5 billion = 26 TB (32 B hash, 9 B code, 2 B names, 100 B overhead).
- CockroachDB: 211 B × 182.5 billion × 3 copies = 116 TB, over 11 TB (10 TiB) a node = 11 nodes.

## References

- [DynamoDB: Read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html), what a strong read sees.
- [DynamoDB: PutItem](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_PutItem.html), the conditional insert that returns the row already there.
- [DynamoDB: Partition key design](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html), the 3,000 read and 1,000 write limits.
- [DynamoDB: On-demand capacity](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/on-demand-capacity-mode.html), growth to double the previous peak.
- [DynamoDB: Transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html), the doubled writes a second index would cost.
- [Amazon DynamoDB, USENIX ATC 2022](https://www.usenix.org/system/files/atc22-elhemali.pdf), writes held by two of three zones, and leader failover.
- [AWS: DynamoDB event of October 2025](https://aws.amazon.com/message/101925/), the outage cited under Failure Modes.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.txt), which statuses a browser may cache.
- [RFC 3986: URI Generic Syntax](https://www.rfc-editor.org/rfc/rfc3986.txt), why FR3's rules never change the page.
- [CockroachDB: Operational FAQs](https://docs.cockroachlabs.com/docs/stable/operational-faqs) and [Production Checklist](https://docs.cockroachlabs.com/docs/stable/recommended-production-settings), that rival's clock bound and node size.
- [Cassandra: Repair](https://cassandra.apache.org/doc/latest/cassandra/managing/operating/repair.html), that rival's upkeep.
- *System Design Interview*, vol. 1, the URL shortener chapter, the usual hash and counter designs.
- *Designing Data-Intensive Applications*, ch. 9, linearizability.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| A strong read reflects all prior successful writes; reads return only committed values | DynamoDB read consistency, https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html, read 12/29/26 | observed |
| A conditional insert succeeds only if no item has the key, and a refused one can return the item already there | PutItem, https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_PutItem.html, read 12/29/26 | observed |
| A single `PutItem` is serializable, so claims on one code are ordered | Transactions, isolation table, https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html, read 12/29/26 | observed |
| A write is acknowledged once two of three replicas in different zones persist it; only the leader serves writes and strong reads; a new leader waits out the old lease, "a couple of seconds" | Amazon DynamoDB, USENIX ATC 2022, sections 3, 6.1 and 6.2, https://www.usenix.org/system/files/atc22-elhemali.pdf, read 12/29/26 | observed |
| Data is replicated across three zones; the store has no practical table size limit; the default quota is 40,000 reads/s a table, adjustable | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/disaster-recovery-resiliency.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/ServiceQuotas.html, read 12/29/26 | observed |
| One partition, so one key, serves at most 3,000 strong reads/s and 1,000 writes/s | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/burst-adaptive-capacity.html, read 12/29/26 | observed |
| A read of a missing item and a refused conditional write both consume capacity | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/read-write-operations.html, read 12/29/26 | observed |
| The table instantly absorbs double its previous peak, and can be warmed ahead | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/on-demand-capacity-mode.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/warm-throughput.html, read 12/29/26 | observed |
| Every item carries 100 B of storage overhead; attribute names count | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/CapacityUnitCalculations.html, read 12/29/26 | observed |
| A transaction performs two underlying writes of each item: 2 rows × 2 = 4 write units a link | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html, read 12/29/26 | observed |
| A row is 211 B and storage 56.8 TB | NFR1: 200 B URL (assumed) + 9 B code + 2 one-letter names = 211 B; (211 + 100) × 182.5 billion | assumed |
| 68,000 store reads/s; 90% of opens cached | NFR1 and EC3: 580,000 × 0.1 + 10,000. The 90% has no source yet; Task 5 measures it | assumed |
| The hottest link draws 1% of opens | none yet; Task 5 measures it. A cache is needed for any link above 3,000 / 580,000 = 0.5% | assumed |
| One open server carries 50,000 requests/s | none yet; Task 5 measures it | assumed |
| Health checks drop a lost zone in 10 s; leader elections finish in 10 s | none yet; Task 5's zone-loss drill measures both | assumed |
| NFR4's budget is 259 s, and a store outage of 43 minutes spends it | NFR4: 0.0001 × 30 × 86,400 = 259.2 s; 259.2 / 0.1 = 2,592 s; rests on the 90% | assumed |
| 99.9% of store reads must finish within 40 ms | NFR4: 0.01% of opens / 10% uncached = 0.1%. AWS documents single-digit millisecond latency but no percentile; Task 5 measures it | assumed |
| A first code is taken 1 time in 74,000 by year 5 | 62^9 = 1.3537 × 10^16; ÷ 182.5 billion (NFR1) = 74,176 | inferred |
| A URL never has two codes under races, lost replies and crashes | Argument in Code Assignment from FR4 and atomic claims. A throwaway simulation agreed: 3,000 random interleavings, 400 submissions of 40 URLs over 60 codes, 30% of applied claims losing their reply, no URL with two rows or two answers | observed |
| The claim interface compiles behind a caller that needs `Send` | `cargo check` with cargo 1.99.1 on a throwaway crate of the sketch | observed |
| HMAC-SHA256 outputs look random without the key | from memory (Bellare, "New Proofs for NMAC and HMAC"); the paper's page refused the fetch | assumed |
| 301 and 404 are both cacheable by default; 503 isn't | RFC 9110 section 15.1, https://www.rfc-editor.org/rfc/rfc9110.txt, read 12/29/26 | observed |
| Scheme and host case, a default port and an empty path don't change what a URL names; a trailing slash may | RFC 3986 sections 6.2.2.1, 6.2.3 and 6.2.4, https://www.rfc-editor.org/rfc/rfc3986.txt, read 12/29/26 | observed |
| Rust's `url` crate can't serve as `normalize`: it also rewrites `/a/../b` to `/b` and escapes spaces, beyond FR3's list | `Url::parse` run on both with the `url` 2.5 crate | observed |
| A common coalescing cache hands "no value" to everyone waiting, the false `404` the Open Path avoids | moka 0.12.16, `src/future/value_initializer.rs:190-192`, local cargo registry | observed |
| DynamoDB couldn't take new connections in one region from 11:48 PM to 2:40 AM PDT, 2 h 52 min | https://aws.amazon.com/message/101925/, read 12/29/26 | observed |
| CockroachDB nodes hold at most 10 TiB; clock skew past its bound breaks single-key linearizability | https://docs.cockroachlabs.com/docs/stable/recommended-production-settings and https://docs.cockroachlabs.com/docs/stable/operational-faqs, read 12/29/26 | observed |
| Cassandra's `IF NOT EXISTS` uses Paxos at "a non-negligible performance cost", and nodes need regular repair | https://cassandra.apache.org/doc/latest/cassandra/developing/cql/dml.html and https://cassandra.apache.org/doc/latest/cassandra/managing/operating/repair.html, read 12/29/26 | observed |
| A Cassandra atomic insert takes several Paxos rounds; it is leaderless | from memory | assumed |

## Revision log

- R0: first draft. Deep dives: Code Assignment and the Open Path. 1,479 of 1,500 words, Appendix 219 of 300.

## Objection responses
