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

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| A strong read reflects all prior successful writes; reads return only committed values | DynamoDB read consistency, https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html, read 12/29/26 | observed |
| A conditional insert succeeds only if no item has the key, and a refused one can return the item already there | PutItem, https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_PutItem.html, read 12/29/26 | observed |
| Claims on one code are ordered: item writes are atomic, and a conditional write checks "the most recently updated version of the item" | Working with items, Conditional writes, https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/WorkingWithItems.html, read 12/29/26 | observed |
| A write is acknowledged once two of three replicas in different zones persist it; only the leader serves writes and strong reads; a new leader waits out the old lease, "a couple of seconds" | Amazon DynamoDB, USENIX ATC 2022, sections 3, 6.1 and 6.2, https://www.usenix.org/system/files/atc22-elhemali.pdf, read 12/29/26 | observed |
| Data is replicated across three zones; the store has no practical table size limit; the default quota is 40,000 reads/s a table, adjustable | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/disaster-recovery-resiliency.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/ServiceQuotas.html, read 12/29/26 | observed |
| One partition, so one key, serves at most 3,000 strong reads/s and 1,000 writes/s | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/burst-adaptive-capacity.html, read 12/29/26 | observed |
| A read of a missing item and a refused conditional write both consume capacity | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/read-write-operations.html, read 12/29/26 | observed |
| The table instantly absorbs double its previous peak; past that, throttling can occur within 30 minutes. Warming ahead raises what it serves instantly, up to the table's quota, and the raised value never decreases | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/on-demand-capacity-mode.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/warm-throughput.html, read 12/29/26 | observed |
| A zone returning with empty caches sends the table 242,000 reads/s, over the 136,000/s it absorbs unwarmed | NFR1 and EC3: 580,000 ÷ 3 = 193,333/s all missed, + 0.1 (assumed) × 386,667/s, + 10,000/s. 2 × 68,000 = 136,000. Warmed for 590,000/s, the table serves every open, so all 24 caches can start empty at once. The default quota of 40,000 reads/s must be raised first (Task 3) | assumed |
| Those extra reads don't break NFR4's budget | (242,000 - 68,000) ÷ 590,000 × 0.05% late (assumed) × 42 minutes, the longest refill R3-1 modeled = 0.4 s of the 37 s spare | assumed |
| Warming to 590,000 reads/s costs about $75, once | A one-time fee of $0.00013 for each added read unit in US East, from a new table's 12,000: 578,000 × $0.00013 = $75.14. DynamoDB pricing, https://aws.amazon.com/dynamodb/pricing/on-demand/, read 12/29/26 | inferred |
| A CDN's request fees come to $300,000 a month at list price | NFR1: 100 million × 100 × 30 = 300 billion opens; × $0.0100 per 10,000 HTTPS requests in the US, the cheapest region. CloudFront pricing, https://aws.amazon.com/cloudfront/pricing/pay-as-you-go/, read 12/29/26. A negotiated rate would be lower. The fee alone equals $6,250 a month for each of this design's 48 proxies and open servers | inferred |
| AWS's CDN commits to 99.9% a month, 43 minutes against NFR4's 4.3; its managed balancer, deployed across zones, commits to 99.99% | CloudFront SLA, https://aws.amazon.com/cloudfront/sla/, and Elastic Load Balancing SLA, https://aws.amazon.com/elasticloadbalancing/sla/, read 12/29/26. Both pay credits, not a guarantee; other CDNs' terms weren't read | observed |
| A CDN would not cause false `404`s | CloudFront collapses simultaneous requests for one object, but not when the minimum lifetime is 0 and the origin sends `no-store`, as this API's `404` does: Request and response behavior, https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/RequestAndResponseBehaviorCustomOrigin.html, read 12/29/26. So the rejection doesn't rest on FR1 | inferred |
| Every item carries 100 B of storage overhead; attribute names count | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/CapacityUnitCalculations.html, read 12/29/26 | observed |
| Random codes need no transaction: claim the row from hash to code, insert the code row, and let any retry finish the pair. Two writes a link; the second row is 143 B, 26 TB in all | R1-5's steps: the hash row's atomic claim fixes one code per URL. A code already taken needs a conditional repoint of the hash row | inferred |
| A row is 211 B and storage 56.8 TB | NFR1: 200 B URL (assumed) + 9 B code + 2 one-letter names = 211 B; (211 + 100) × 182.5 billion | assumed |
| 68,000 store reads/s; 90% of opens cached | NFR1 and EC3: 580,000 × 0.1 + 10,000. The 90% rests on the 7% row below; Task 5 measures it | assumed |
| First opens miss at most 3 in 100 with one copy per zone. With 24 private caches, hits stop at 76% if every link draws 100 opens and at 83% if 20% of links draw 80% | NFR1's 100 opens a link; a link with n opens over c copies misses c × (1 - (1 - 1/c)^n) times, computed this session. When a viral link makes a server spill, its other links may gain a second copy in the zone: at most 3 more misses in 100 of that server's opens, an eighth of the zone's, so 0.4% of all | inferred |
| Links dropped from a cache too early add at most 7% of opens, at 52 GB a server | none yet. Kept 4 days on average (assumed) at 311 B an entry in memory (assumed): 333 million × 4 × 311 B ÷ 8 servers. Task 5 replays a skewed trace against that size | assumed |
| Consistent hashing sends one key to one server, and adding or removing one of N servers moves 1/N of requests | Envoy, Supported load balancers, https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers, read 12/29/26 | observed |
| Counting opens a second near capacity spills nothing in normal running or with a zone lost; bounding requests in flight at 25% over the mean spills 13 to 22% | Simulation this session: 200,000 links, Zipf with the hottest at 1%, 8 servers, 1 ms hits and 5 ms misses (assumed), one zone's opens. In flight: 2.5% spilled with 1 proxy, 13.5% with 4, 21.9% with 8. By rate, 45,000/s a server split over 8 proxies: 0 at 193,333/s and at 290,000/s, 0.06% at 290,000/s with one proxy also lost. Fullest server with a zone lost, over 150 random placements: 42,200/s | observed |
| A flooded code reaches one server a zone, two if it spills, at any fleet size | EC3: 10,000/s ÷ 3 = 3,333/s on top of 24,200/s is under 45,000/s. With a zone lost, 5,000/s on top of 36,250/s is 41,250/s on average; a server already at 42,200/s spills some. 3 zones × 2 servers × 100 reads/s = 600/s. The number of servers doesn't enter | inferred |
| One proxy carries 50,000 requests/s, TLS included | none yet; Task 5 measures it. With a zone lost, opens and submissions make (590,000 + 5,800) ÷ 16 = 37,200/s a proxy | assumed |
| AWS's managed HTTP balancer picks a server within a group by round robin, least outstanding requests or weighted random, never by a hash of the path; its rules can match a path by a case-sensitive pattern | Target group attributes, https://docs.aws.amazon.com/elasticloadbalancing/latest/application/edit-target-group-attributes.html, and Rule condition types, https://docs.aws.amazon.com/elasticloadbalancing/latest/application/rule-condition-types.html, read 12/29/26 | observed |
| A managed TCP balancer spreads connections by a flow hash, handles millions of requests a second, and drops a target after failed health checks | Network Load Balancer overview and health checks, https://docs.aws.amazon.com/elasticloadbalancing/latest/network/introduction.html and https://docs.aws.amazon.com/elasticloadbalancing/latest/network/target-group-health-checks.html, read 12/29/26 | observed |
| With path rules and no spilling, a link above 4% of opens overloads its servers when a zone is lost | (50,000 - 36,900)/s spare × 2 servers left ÷ 580,000/s = 4.5% | assumed |
| A sharded Redis replaces a lost primary with a replica, so a failure costs one shard's share at most | Redis cluster specification, https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/, read 12/29/26 | observed |
| Without routing by code, 30 servers use up a flooded code's key | 3,000 reads/s ÷ (1 read per 10 ms per server). Servers could coordinate through Redis or space reads further apart, at the cost of a lock or a slower "not found" | inferred |
| The hottest link draws 1% of opens | none yet; Task 5 measures it. A cache is needed for any link above 3,000 / 580,000 = 0.5% | assumed |
| One open server carries 50,000 requests/s | none yet; Task 5 measures it. With a zone lost, 590,000 ÷ 16 = 36,900/s each | assumed |
| Health checks drop a lost zone, proxy or open server in 10 s; leader elections finish in 10 s | none yet; Task 5's zone-loss drill measures both | assumed |
| NFR4's 259 s cover one lost zone (4 s), 10 minutes of store outage (69 s) and 0.05% of store reads late (149 s): 222 s, which leaves 37 s, about 88 lost machines at 0.4 s each | NFR4: 0.0001 × 2,592,000 s = 259.2 s. The table answers 68,000 / 590,000 = 11.5% of opens, EC3's included as EC4 counts them | assumed |
| With those allowances the budget holds down to 88% hits | (259.2 - 3.3) ÷ (600 + 1,296 + 3.3) = 13.5% of opens may reach the table; 0.135 × 590,000 - 10,000 = 69,650/s missed, 12% of 580,000 | assumed |
| The store is down at most 10 minutes a month | none yet. AWS commits to 99.99% a month, 4.3 minutes, but pays credits rather than guaranteeing it: DynamoDB SLA, https://aws.amazon.com/dynamodb/sla/, read 12/29/26 | assumed |
| 99.95% of store reads finish within 40 ms | none yet: AWS documents single-digit millisecond latency but no percentile; Task 5 measures it | assumed |
| A first code is taken 1 time in 74,000 by year 5 | 62^9 = 1.3537 × 10^16; ÷ 182.5 billion (NFR1) = 74,176 | inferred |
| A URL never has two codes under races, lost replies and crashes | Argument in Code Assignment from FR4 and atomic claims. A throwaway simulation agreed: 3,000 random interleavings, 400 submissions of 40 URLs over 60 codes, 30% of applied claims losing their reply, no URL with two rows or two answers | observed |
| Nor across a key change, once no old-key claim can land | Rows never vanish, so an unused old-key code proves its URL never passed it: the walk over old-key codes stops there. A throwaway simulation agreed: 3,000 runs, 200 old-key submissions then 200 new-key ones, 30% of replies lost, no URL with two codes | observed |
| No cap on reads in flight is needed | Arrivals × deadline: 50,000/s (assumed) × 40 ms = 2,000. A cold server with a zone lost sees 590,000 / 16 = 36,900/s, 1,475 reads | assumed |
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
- R1: load balancers send each code to one open server per zone, with overflow past 25% over the mean (R1-1, R1-6); the fleet grows from 21 to 24 for that spare; one split of NFR4's budget (R1-2); the cap on reads in flight removed (R1-3); a key change that answers a leak (R1-4); random codes rejected in their form without a transaction (R1-5). To fit, eventually consistent reads fold into the Open Path's text, and Cassandra and the scrambled counter move to the Appendix. 1,497 of 1,500 words, Appendix 295 of 300; changes confirmed: R1-1, R1-3
- R2: spilling now starts near a server's capacity, counted in opens a second, not 25% over the mean in flight (R2-1); the balancers become a sized tier, eight proxies a zone behind a managed balancer, with a failure answer (R2-2); NFR4's budget is re-split with 10 minutes of store outage instead of 15, which leaves 37 s for lost machines and holds down to 88% hits (R2-1, R2-2); Redis is rejected in its sharded form (R2-3); Open Question 1 asks about the store's 99.95% and Open Question 2 about proxies (R2-4, R2-2). To fit, the note on takedowns is cut and the arithmetic for reads in flight moves to the Appendix. 1,497 of 1,500 words, Appendix 299 of 300; changes confirmed: R2-1, R2-2
- R3: the table is warmed ahead for every open, so a returning zone, or all 24 caches, can start empty (R3-1); a CDN is a rejected alternative for the Open Path (R3-2); the Overview and Open Question 1 both use 88% as the hit rate NFR4 needs (R3-3). To fit, the Problem Statement is one sentence, the Overview drops a line the Open Path repeats, and three Appendix rivals lose words. 1,499 of 1,500 words, Appendix 300 of 300.
- editorial: adopted
- diagram: embedded (Mermaid, from diagrams/architecture.md). 1,499 of 1,500 words

## Objection responses

- R1-1 | accepted | The 84% reproduces, so 21 private caches can't reach 90% at that skew. Each zone's load balancers now hash a code to one open server, so first opens miss at most 3 times in 100. The skew and memory behind the other 7% are stated: 52 GB a server, a link kept four days on average, both assumed and measured by Task 5. Private caches are now a rejected alternative.
- R1-2 | accepted | One budget, split in the Appendix: 4 s for a lost zone, 104 s for 15 minutes of store outage, 149 s for 0.05% of store reads late, 257 of 259 s. The Overview states the tighter 15 minutes and 99.95%, and Failure Modes the 15 minutes.
- R1-3 | accepted | The cap is gone, not resized. The 40 ms deadline already bounds reads in flight at 2,000 on a server at its full 50,000 opens/s, so a cold server sheds nothing by count.
- R1-4 | accepted | Failure Modes now answers a leak. Issued codes stay computable from guessed URLs, since FR4 makes them permanent. A new key protects new links: submissions pause until no server can write with the old one, then each looks for its URL's old-key codes before it claims. That recovery is what a plain hash lacks, so its rejection stands.
- R1-5 | accepted | The rejected version is now the pair of inserts without a transaction. It loses on two inserts a link against one, 26 TB more, and a check on every repeat that both rows landed. Its real advantage, no key to keep or leak, is stated.
- R1-6 | accepted | Routing by code, not fleet size, now sets how many servers read one code: at most two a zone, 600 reads/s. The Appendix shows the bound holds up to 400 servers.
- R2-1 | accepted | The spill reproduces: 13.5% with 4 proxies and 21.9% with 8, because each sees only a few requests in flight per server. Each proxy now counts opens a second and passes on only those over its eighth of 45,000/s. The same simulation then spills nothing in normal running or with a zone lost, so first opens miss at most 3 in 100 and the 90% stands as assumed. The budget also gains slack: 222 of 259 s, holding down to 88% hits.
- R2-2 | accepted | The tier is now sized: 12 proxies for the peak, eight a zone, 16 left after a zone loss. A managed balancer in front drops a lost proxy in 10 s (assumed), which costs 1 in 24 opens for that time, 0.4 s of the budget. One correction: AWS's managed balancer can't hash a path but can split codes by first character with fixed rules. The Appendix rejects that form, since fixed rules can't spill a viral link.
- R2-3 | accepted | Redis is now rejected sharded and replicated, with its real advantages stated: no proxies, warm through restarts, one shard's share lost. It loses because it is still a tier to run and, without routing by code, every open server reads a flooded never-issued code, so the key's limit caps the fleet at 30 (EC3).
- R2-4 | accepted | Open Question 1 now names the store's 99.95% beside the caches' 90%, both assumed, and Task 5 measures both.
- R3-1 | accepted | The 242,000 reads/s reproduces, against 136,000 absorbed. Failure Modes now warms the table ahead for all 590,000 opens a second, which covers a returning zone and every cache empty at once, and needs no order of return. Warming is a one-time fee of about $75, the level never decreases, and the read quota must be raised first (Task 3). One-at-a-time restarts are no longer needed to protect the table, so that sentence is gone.
- R3-2 | accepted | A CDN is now rejected in the Open Path group, with its advantages stated: answers near readers, no proxies, no large caches. Its costs are $300,000 a month in request fees at AWS's list price, open servers that still answer misses, and a 99.9% commitment on a path that needs 99.99% (NFR4). A false `404` from its request collapsing isn't claimed: `no-store` prevents it. A much lower negotiated fee and a stronger commitment would reopen the choice.
- R3-3 | accepted | The Overview now says 88%, the hit rate NFR4 needs, and Open Question 1 says NFR4 fails below it. The 90% remains only as the assumed hit rate the Estimates size from.
