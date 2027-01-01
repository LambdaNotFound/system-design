# RFC: URL Shortener

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People paste long URLs into texts, printed pages and QR codes, where they don't fit or are hard to type.

## Problem Statement

The forcing question is how to give each URL exactly one code forever (FR3), through races and crashes (EC1, EC2), while answering "not found" only when certain (EC4).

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
- Other regions, or losing this one.

## Estimates

- **Storage.** 182.5 billion links × 311 B (assumed) = 56.8 TB before replication, so the table is partitioned.
- **Store reads.** With 90% of opens cached (assumed), the table serves 58,000/s + EC3's 10,000/s = 68,000/s at peak. Uncached, the hottest link (1%, assumed) would draw 5,800/s from a key serving 3,000.
- **Cache.** One copy per zone makes first opens miss 3 in 100 (NFR1). At 52 GB a server, links dropped too early add at most 7% (assumed, Appendix).
- **Servers.** 590,000/s ÷ 50,000/s each (assumed) = 12 open servers and 12 proxies. Eight of each per zone leave 16 after a zone loss, at 36,900/s each.

## Proposed Solution

### Overview

This RFC defines a URL shortener whose code is a keyed hash of the long URL, so one atomic insert both finds and creates a link. It meets NFR4 only if caches answer 88% of opens, the store is down at most 10 minutes a month and answers 99.95% of reads within 40 ms (Open Question 1).

Opens and submissions have separate servers:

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

- **Blue:** tiers in every zone; **green:** replicas; **gray:** callers.
- **Thick arrows** carry opens; **thick outline**, each partition's leader.

Deep dives: Code Assignment, where races could give two codes, and the Open Path, where sharing could hide a live link.

### API

HTTPS only; plain HTTP redirects.

- `POST /v1/links` with `{"url": "..."}`: `200 {"short_url": "..."}`, new or not, so retries are safe (EC2). `400`: not an absolute `http` or `https` URL, or over 2,048 bytes. `503`: unknown outcome, retry.
- `GET /{code}`: `301` to the normalized URL, permanent like the link (FR2, FR4). `404`: never issued. `503`: try again later (EC4). Errors are `no-store`, so a browser can't keep a `404` past the code's issue (FR1).

### Data model and storage

Opens read a row by code; submissions insert or find one:

```text
links
  code  string, partition key
  url   string, normalized
```

It lives in DynamoDB, a managed key-value store, replicated across three zones. A write returns once two hold it (NFR3), and a conditional insert is atomic per key (EC1).

### Code Assignment

A URL's codes are `HMAC-SHA256(key, probe, normalized URL)`, cut to 9 base-62 characters, for probes from 0 up. The core is Rust (LLD1):

```rust
trait LinkStore {
    /// Atomic insert if absent. After an error it may have landed.
    fn claim(&self, code: &Code, url: &NormalizedUrl)
        -> impl Future<Output = Result<Claim, StoreError>> + Send;
}
enum Claim {
    Won,
    Held(NormalizedUrl), // same URL: use this code; another: next probe
}
```

**Why a URL never gets two codes.** Every server tries a URL's codes in one order, passing only codes another URL holds (1 in 74,000 by year 5). Rows never change, so all stop at the same code: of two simultaneous submissions, one wins and the other finds that row (EC1), as does a retry after a crash (EC2).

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

**Repeats.** One key takes 1,000 writes/s, so servers cache results and share claims in flight. After 180 ms: `503` (NFR2).

**Pros:** one row per link, no allocator, and known codes don't help find others (NFR5). **Cons:** the normalizing rules can never change; a key change adds a read to every submission.

### Open Path

Open servers share no process or key with submit servers, so opens outlive submissions (NFR4). A strong read sees every write acknowledged before it began; an eventual one may not. Each open has 40 ms (NFR2):

```text
1. shape   not 9 letters and digits: 404.
2. cache   hit: 301. Only rows are cached.
3. read    one strong read per code at a time per server: 20 ms, one retry.
4. answer  row: cache it, 301. No row: 404. Error or deadline: 503 (EC4).
```

That bounds a server's reads in flight to 2,000.

**One copy per zone.** A managed balancer feeds each zone's proxies, which hash a code to one server. Each proxy counts the opens it sends a server and passes on only those over its eighth of 45,000/s. Even with a zone lost, only a viral link or a flood spills. Misrouting costs a miss, never a wrong answer.

**Sharing reads safely.** Opens of one code share a read, but "no row" goes only to those that arrived before it began. Later ones share the next, or a link returned mid-read could get a false `404` (FR1):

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

**Never-issued codes (EC3).** One misprinted code can draw all 10,000/s. Each server reads a code at most every 10 ms, and a zone sends it to one server, two if it spills: 600 reads/s at any fleet size, under the key's 3,000.

**Pros:** nothing to invalidate. **Cons:** a strong read per "not found"; a proxy tier to run.

## Alternatives Considered

### Code Assignment

**Chosen:** A keyed hash of the URL, claimed with one insert.

- **Random codes, plus a row from the URL's hash to its code.** Pro: no key to leak, and a retry finishes a half-done pair. Con: two inserts a link, 26 TB more; every repeat must check both rows landed (FR1).
- **A plain hash.** Pro: no secret. Con: whoever works out the function finds codes from guessed URLs (NFR5), with no key to replace.

### Store

**Chosen:** DynamoDB, one table keyed by code.

- **CockroachDB, a distributed SQL database.** Pro: any cloud, easy new queries. Con: 11 nodes to operate (Appendix), and a stale clock can hide a fresh link (FR1).

### Open Path

**Chosen:** An in-memory cache split by code within each zone, over strong reads.

- **A private cache per server.** Pro: hot links spread by themselves; no proxies. Con: all 24 miss a link once: if 20% of links draw 80% of opens, hits stop at 83% (NFR4).
- **A sharded, replicated Redis cache.** Pro: no proxies, warm through restarts; a lost shard costs only its share. Con: still a tier to run; every open server reads a flooded code, so the key's limit caps the fleet at 30 (EC3).
- **A CDN.** Pro: `301`s answered near readers, with no proxies or large caches. Con: open servers still answer misses, and AWS's, at $300,000 a month in request fees (Appendix), commits to 99.9% (NFR4).

## Failure Modes and Observability

Five failure modes matter:

- **A zone or machine is lost.** Until health checks drop it, 10 s (assumed), a zone fails a third of opens, a proxy or open server 1 in 24.
- **The store is slow or down.** Submissions and uncached opens get `503`. NFR4 allows 10 minutes down a month (Appendix); DynamoDB's October 2025 outage, almost 3 hours, misses it: accepted.
- **Caches go cold.** A returning zone's empty caches raise store reads to 242,000/s, so the table is warmed ahead for all 590,000/s.
- **A submit server has the wrong key or normalizing rules.** Old URLs would get second codes (FR3), so it starts only if known URLs give known codes. An offline copy restores a lost key.
- **The key leaks.** Its holder can turn guessed URLs into codes, for issued links forever (FR4). For new links, submissions pause until no server can write with the old key, then check a URL's old-key codes before claiming with a new one (FR3).

Metrics that track:

- Failed opens (NFR4), cache hit rate, spilled opens, reads in flight, store latency.

## Open Questions

1. **Do the caches' 90% and the store's 99.95% hold, with the hottest link at 1%?** Current design: assumed. Below 88% cached, NFR4 fails.
2. **Does an open server or a proxy carry 50,000 requests/s?** Current design: assumed. If not, that tier grows.
3. **What would a backup in another region cost?** Current design: assumed none. It adds 57 TB, doubled writes and a key copy.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Code Assignment | Races, lost replies (FR3, NFR5, EC1, EC2, LLD1). | none |
| 2 | Open Path | Cache, shared reads, spacing (FR2, EC3, EC4). | none |
| 3 | Links table | Insert, strong read, warming (FR1, FR4, NFR3). | **DynamoDB** (external, read quota) |
| 4 | Servers | API, proxies, key check and change, zones (NFR2, NFR4). | Tasks 1, 2, 3 |
| 5 | Load test | Open Questions 1 and 2, zone loss (NFR1, NFR2, NFR4). | Task 4 |

## Appendix

**Core functions.**

```rust
pub fn normalize(raw: &str) -> Result<NormalizedUrl, InvalidUrl>;
pub async fn shorten<S: LinkStore + Sync>(store: &S, key: &Key, raw: &str)
    -> Result<Code, SubmitError>;
```

**Arithmetic behind the bounds.**

- Failure budget: 0.01% × 30 days × 86,400 s = 259 s. The table answers 68,000 ÷ 590,000 = 11.5% of opens.
- Zone loss: 10 s (assumed) × 1/3 = 3.3 s. Elections: 10 s (assumed) × 1/3 × 11.5% = 0.4 s. Each lost machine: 10 s ÷ 24 = 0.4 s.
- Store: 600 s down × 11.5% = 69 s. Late reads: 0.05% × 11.5% × 2,592,000 s = 149 s. With zone loss, 222 s; 37 s spare.
- Cache: 10 billion opens a day × 10% missed ÷ 3 zones = 333 million links; kept 4 days (assumed) × 311 B = 414 GB ÷ 8 servers = 52 GB.
- Reads in flight: 50,000/s × 40 ms = 2,000 a server.
- Returning zone: 193,000/s + 10% of 387,000/s + 10,000/s = 242,000/s; unwarmed, the table absorbs double its peak, 136,000/s. Warming: $75.
- CDN, list price: 300 billion opens a month × $0.01 per 10,000 = $300,000.
- Collisions: 62^9 = 1.35 × 10^16 codes ÷ 182.5 billion links = 74,000.
- Second row: 143 B × 182.5 billion = 26 TB (32 B hash, 9 B code, 2 B names, 100 B overhead).
- CockroachDB: 211 B × 182.5 billion × 3 copies = 116 TB, over 11 TB a node = 11 nodes.
- Cassandra: inserts take several Paxos rounds.
- A scrambled counter: FR3 needs the second row, plus an allocator.
- Managed balancers splitting codes by first character: fixed rules can't spill, so with a zone lost a link above 4% of opens overloads its servers (NFR4).

## References

- [DynamoDB: Read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html), what a strong read sees.
- [DynamoDB: PutItem](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_PutItem.html), the conditional insert that returns the row already there.
- [DynamoDB: Partition key design](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html), the 3,000 read and 1,000 write limits.
- [DynamoDB: On-demand capacity](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/on-demand-capacity-mode.html), growth to double the previous peak.
- [DynamoDB: Warm throughput](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/warm-throughput.html), the load a table is warmed for ahead of time.
- [DynamoDB: Conditional writes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/WorkingWithItems.html#WorkingWithItems.ConditionalUpdate), the check against an item's latest version that orders claims.
- [Envoy: Load balancers](https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers), the consistent hashing the proxies use.
- [AWS: Rule condition types](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/rule-condition-types.html), the managed path rules rejected for the Open Path.
- [Amazon CloudFront: Pricing](https://aws.amazon.com/cloudfront/pricing/pay-as-you-go/) and [Service Level Agreement](https://aws.amazon.com/cloudfront/sla/), the CDN rival's fee and commitment.
- [Amazon DynamoDB, USENIX ATC 2022](https://www.usenix.org/system/files/atc22-elhemali.pdf), writes held by two of three zones, and leader failover.
- [AWS: DynamoDB event of October 2025](https://aws.amazon.com/message/101925/), the outage cited under Failure Modes.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.txt), which statuses a browser may cache.
- [RFC 3986: URI Generic Syntax](https://www.rfc-editor.org/rfc/rfc3986.txt), why FR3's rules never change the page.
- [CockroachDB: Operational FAQs](https://docs.cockroachlabs.com/docs/stable/operational-faqs) and [Production Checklist](https://docs.cockroachlabs.com/docs/stable/recommended-production-settings), that rival's clock bound and node size.
- [Cassandra: Data manipulation](https://cassandra.apache.org/doc/latest/cassandra/developing/cql/dml.html), the cost of that rival's atomic insert.
- *System Design Interview*, vol. 1, the URL shortener chapter, the usual hash and counter designs.
- *Designing Data-Intensive Applications*, ch. 9, linearizability.

