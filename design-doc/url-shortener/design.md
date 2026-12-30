# RFC: URL Shortener

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Today people paste long URLs into texts, printed pages and QR codes, where they don't fit or are hard to type.

## Problem Statement

One long URL must have one code forever (FR3), through races and crashes (EC1, EC2). The forcing question is how to give each URL exactly one code while answering "not found" only when it is certain (EC4).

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
- **Store reads.** With 90% of opens cached (assumed), the table serves 58,000/s + EC3's 10,000/s = 68,000/s at peak. Uncached, the hottest link (1% of opens, assumed) would draw 5,800/s from a key that serves 3,000.
- **Cache.** One copy per zone makes first opens miss 3 in 100 (NFR1). At 52 GB a server, links dropped too early add at most 7% (assumed, Appendix).
- **Open servers.** 590,000/s ÷ 50,000/s each (assumed) = 12. Eight in each of three zones leave 16 after a zone loss, with 25% spare for uneven routing.

## Proposed Solution

### Overview

This RFC defines a URL shortener whose code is a keyed hash of the long URL, so one atomic insert both finds and creates a link. Submit servers insert; separate open servers answer from memory or the table. It meets NFR4 only if caches answer 90% of opens, and the store is down at most 15 minutes a month and answers 99.95% of reads within 40 ms (Open Question 1).

*Diagram: per zone, load balancers hashing each code to one of eight open servers with caches, two submit servers with the hash key, and a replica of the links table.*

Deep dives: Code Assignment, where races could give two codes, and the Open Path, where sharing could hide a live link.

### API

HTTPS only; plain HTTP redirects.

- `POST /v1/links` with `{"url": "..."}`: `200 {"short_url": "..."}`, new or not, so retries are safe (EC2). `400`: not an absolute `http` or `https` URL, or over 2,048 bytes. `503`: unknown outcome, retry.
- `GET /{code}`: `301` to the normalized URL (FR2). `404`: never issued. `503`: try again later (EC4). Errors are `no-store`, so a browser can't keep a `404` past the code's issue (FR1).

Redirects are permanent, as links are (FR4). One a browser remembers escapes any later takedown.

### Data model and storage

Opens read a row by code; submissions insert or find one. Nothing looks up by URL:

```text
links
  code  string, partition key
  url   string, normalized
```

It lives in DynamoDB, a managed key-value store, partitioned by key and replicated across three zones. A write returns once two hold it (NFR3), and a conditional insert is atomic per key (EC1).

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

**Why a URL never gets two codes.** Every server tries a URL's codes in one order, passing only codes another URL holds (1 in 74,000 by year 5). Rows never change, so all stop at the same code: of two people at once, one wins and the other finds that row (EC1), as does a retry after a crash (EC2).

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

Open servers share no process or key with submit servers, so opens outlive submissions (NFR4). A strong read sees every write acknowledged before it began; a cheaper, eventual one may not. Each open has 40 ms (NFR2):

```text
1. shape   not 9 letters and digits: 404.
2. cache   hit: 301. Only rows are cached.
3. read    one strong read per code at a time per server: 20 ms, one retry.
4. answer  row: cache it, 301. No row: 404. Error or deadline: 503 (EC4).
```

The deadline alone bounds reads in flight: 50,000/s × 40 ms = 2,000 a server, cold cache included.

**One copy per zone.** Each zone's load balancers hash a code to one server. One 25% over its zone's mean load passes extra opens on, so a hot link can't overload it. Misrouting costs a miss, never a wrong answer.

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

**Never-issued codes (EC3).** One misprinted code can draw all 10,000/s. Each server reads a code at most every 10 ms, and at most two a zone get it: 600 reads/s, under the key's 3,000 (up to 400 servers, Appendix).

**Pros:** nothing to invalidate. **Cons:** a strong read per "not found"; path-aware load balancers.

## Alternatives Considered

### Code Assignment

**Chosen:** A keyed hash of the URL, claimed with one insert.

- **Random codes, plus a row from the URL's hash to its code.** Pro: no key to keep or leak, and no transaction: a retry finishes a half-done pair. Con: two inserts a link, 26 TB more, and every repeat must check both rows landed (FR1).
- **A plain hash.** Pro: no secret. Con: whoever works out the function finds codes from guessed URLs (NFR5), with no key to replace.

### Store

**Chosen:** DynamoDB, one table keyed by code.

- **CockroachDB, a distributed SQL database.** Pro: any cloud, and easy new queries. Con: 11 nodes to operate (Appendix), and a stale clock can hide a fresh link (FR1).

### Open Path

**Chosen:** An in-memory cache split by code within each zone, over strong reads.

- **A private cache per server.** Pro: hot links spread by themselves. Con: all 24 miss a link once: if 20% of links draw 80% of opens, hits stop at 83% (NFR4).
- **A shared Redis cache.** Pro: one warm copy survives restarts. Con: losing this added dependency sends all 580,000/s to the table (NFR4).

## Failure Modes and Observability

Five failure modes matter for this design:

- **A zone is lost.** A third of opens fail for 10 s (assumed), until health checks drop it. The store elects new leaders; other caches are warm.
- **The store is slow or down.** Submissions and uncached opens get `503`. NFR4's 259 s a month allow 15 minutes down beside late reads and a lost zone (Appendix). An outage like DynamoDB's almost 3 hours in October 2025 misses it: accepted.
- **Caches go cold.** Servers restart one at a time, as store reads settle; the table absorbs each one's 24,200/s.
- **A submit server has the wrong key or normalizing rules.** Old URLs would get second codes (FR3), so it starts only if known URLs give known codes. An offline copy restores a lost key.
- **The key leaks.** Its holder can compute the code of any URL they guess, for issued links forever (FR4). For new links, submissions pause until no server can write with the old key, then look for a URL's old-key codes before claiming with a new key (FR3).

Metrics that track:

- Failed opens (NFR4), cache hit rate, reads in flight, store latency.

## Open Questions

1. **Do caches answer 90% of opens, with the hottest link at 1%?** Current design: assumed. At 80%, the store's outage and late-read allowances halve.
2. **Does an open server carry 50,000 requests/s?** Current design: assumed. If not, the fleet grows.
3. **What would a backup in another region cost?** Current design: assumed none. It adds 57 TB, doubled writes and a key copy.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Code Assignment | Races, lost replies (FR3, NFR5, EC1, EC2, LLD1). | none |
| 2 | Open Path | Cache, shared reads, spacing (FR2, EC3, EC4). | none |
| 3 | Links table | Insert and strong read (FR1, FR4, NFR3). | **DynamoDB** (external, read quota) |
| 4 | Servers | API, routing, key check and change, zones (NFR2, NFR4). | Tasks 1, 2, 3 |
| 5 | Load test | Open Questions 1 and 2, zone loss (NFR1, NFR2, NFR4). | Task 4 |

## Appendix

**Core functions.**

```rust
pub fn normalize(raw: &str) -> Result<NormalizedUrl, InvalidUrl>;
pub async fn shorten<S: LinkStore + Sync>(store: &S, key: &Key, raw: &str)
    -> Result<Code, SubmitError>;
```

**Arithmetic behind the bounds.**

- Failure budget: 0.01% × 30 days × 86,400 s = 259 s of all opens failing. The table answers 68,000 ÷ 590,000 = 11.5% of them.
- Zone loss: 10 s to drop its servers (assumed) × 1/3 = 3.3 s. Leader elections: 10 s (assumed) × 1/3 × 11.5% = 0.4 s.
- Store: 900 s down × 11.5% = 104 s. Late reads: 0.05% × 11.5% × 2,592,000 s = 149 s. With zone loss, 257 s.
- Cache: 10 billion opens a day × 10% missed ÷ 3 zones = 333 million links; kept 4 days on average (assumed) × 311 B = 414 GB ÷ 8 servers = 52 GB.
- Read spacing: 10,000/s ÷ 3 = 3,333/s a zone, over 25% spare of its 193,000/s, spans 7% of its servers. 3,000 ÷ 100/s = 30 servers may read one code.
- Cold server: 580,000/s ÷ 24 = 24,200/s; with 68,000/s, 92,200/s. The table absorbs double its previous peak, 136,000/s.
- Collisions: 62^9 = 1.35 × 10^16 codes ÷ 182.5 billion links = 74,000.
- Second row: 143 B × 182.5 billion = 26 TB (32 B hash, 9 B code, 2 B names, 100 B overhead).
- CockroachDB: 211 B × 182.5 billion × 3 copies = 116 TB, over 11 TB (10 TiB) a node = 11 nodes.
- Cassandra as the store: a lost zone needs no failover, but an insert takes several Paxos rounds, and repairs need scheduling.
- A scrambled counter for codes: no collisions, but FR3 still needs the second row, plus an allocator.

## References

- [DynamoDB: Read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html), what a strong read sees.
- [DynamoDB: PutItem](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_PutItem.html), the conditional insert that returns the row already there.
- [DynamoDB: Partition key design](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html), the 3,000 read and 1,000 write limits.
- [DynamoDB: On-demand capacity](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/on-demand-capacity-mode.html), growth to double the previous peak.
- [DynamoDB: Conditional writes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/WorkingWithItems.html#WorkingWithItems.ConditionalUpdate), the check against an item's latest version that orders claims.
- [HAProxy: Configuration Manual](https://docs.haproxy.org/3.0/configuration.html), consistent hashing with bounded load.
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
| Claims on one code are ordered: item writes are atomic, and a conditional write checks "the most recently updated version of the item" | Working with items, Conditional writes, https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/WorkingWithItems.html, read 12/29/26 | observed |
| A write is acknowledged once two of three replicas in different zones persist it; only the leader serves writes and strong reads; a new leader waits out the old lease, "a couple of seconds" | Amazon DynamoDB, USENIX ATC 2022, sections 3, 6.1 and 6.2, https://www.usenix.org/system/files/atc22-elhemali.pdf, read 12/29/26 | observed |
| Data is replicated across three zones; the store has no practical table size limit; the default quota is 40,000 reads/s a table, adjustable | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/disaster-recovery-resiliency.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/ServiceQuotas.html, read 12/29/26 | observed |
| One partition, so one key, serves at most 3,000 strong reads/s and 1,000 writes/s | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/burst-adaptive-capacity.html, read 12/29/26 | observed |
| A read of a missing item and a refused conditional write both consume capacity | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/read-write-operations.html, read 12/29/26 | observed |
| The table instantly absorbs double its previous peak, and can be warmed ahead | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/on-demand-capacity-mode.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/warm-throughput.html, read 12/29/26 | observed |
| Every item carries 100 B of storage overhead; attribute names count | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/CapacityUnitCalculations.html, read 12/29/26 | observed |
| Random codes need no transaction: claim the row from hash to code, insert the code row, and let any retry finish the pair. Two writes a link; the second row is 143 B, 26 TB in all | R1-5's steps: the hash row's atomic claim fixes one code per URL. A code already taken needs a conditional repoint of the hash row | inferred |
| A row is 211 B and storage 56.8 TB | NFR1: 200 B URL (assumed) + 9 B code + 2 one-letter names = 211 B; (211 + 100) × 182.5 billion | assumed |
| 68,000 store reads/s; 90% of opens cached | NFR1 and EC3: 580,000 × 0.1 + 10,000. The 90% rests on the 7% row below; Task 5 measures it | assumed |
| First opens miss at most 3 in 100 with one copy per zone. With 24 private caches, hits stop at 76% if every link draws 100 opens and at 83% if 20% of links draw 80% | NFR1's 100 opens a link; a link with n opens over c copies misses c × (1 - (1 - 1/c)^n) times, computed this session. Spilled opens add a few copies of the hottest links only | inferred |
| Links dropped from a cache too early add at most 7% of opens, at 52 GB a server | none yet. Kept 4 days on average (assumed) at 311 B an entry in memory (assumed): 333 million × 4 × 311 B ÷ 8 servers. Task 5 replays a skewed trace against that size | assumed |
| Consistent hashing sends one key to one server, and adding or removing one of N servers moves 1/N of requests | Envoy, Supported load balancers, https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/upstream/load_balancing/load_balancers, read 12/29/26 | observed |
| A server past a set share of the mean load passes requests to another chosen by the hash; 125% is the low end of the reasonable range. The bound counts concurrent requests, which stand in for load here | HAProxy 3.0 Configuration Manual, `hash-balance-factor`, https://docs.haproxy.org/3.0/configuration.html, read 12/29/26 | observed |
| At most two servers a zone read one flooded code, and 30 are reached only near 435 servers | EC3: 3,333/s a zone against 25% of a server's 24,200/s (6,040/s) fits one server, with a second taking any spill. In general 3,333 ÷ (0.25 × 193,333) = 6.9% of a zone's servers; 30 ÷ 0.069 = 435. It assumes the other servers sit near the mean | inferred |
| The hottest link draws 1% of opens | none yet; Task 5 measures it. A cache is needed for any link above 3,000 / 580,000 = 0.5% | assumed |
| One open server carries 50,000 requests/s | none yet; Task 5 measures it | assumed |
| Health checks drop a lost zone in 10 s; leader elections finish in 10 s | none yet; Task 5's zone-loss drill measures both | assumed |
| NFR4's 259 s cover one lost zone (4 s), 15 minutes of store outage (104 s) and 0.05% of store reads late (149 s): 257 s | NFR4: 0.0001 × 2,592,000 s = 259.2 s. The table answers 68,000 / 590,000 = 11.5% of opens, EC3's included as EC4 counts them; at 80% hits, 126,000 / 590,000 = 21.4%, so the allowances about halve | assumed |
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

## Objection responses

- R1-1 | accepted | The 84% reproduces, so 21 private caches can't reach 90% at that skew. Each zone's load balancers now hash a code to one open server, so first opens miss at most 3 times in 100. The skew and memory behind the other 7% are stated: 52 GB a server, a link kept four days on average, both assumed and measured by Task 5. Private caches are now a rejected alternative.
- R1-2 | accepted | One budget, split in the Appendix: 4 s for a lost zone, 104 s for 15 minutes of store outage, 149 s for 0.05% of store reads late, 257 of 259 s. The Overview states the tighter 15 minutes and 99.95%, and Failure Modes the 15 minutes.
- R1-3 | accepted | The cap is gone, not resized. The 40 ms deadline already bounds reads in flight at 2,000 on a server at its full 50,000 opens/s, so a cold server sheds nothing by count.
- R1-4 | accepted | Failure Modes now answers a leak. Issued codes stay computable from guessed URLs, since FR4 makes them permanent. A new key protects new links: submissions pause until no server can write with the old one, then each looks for its URL's old-key codes before it claims. That recovery is what a plain hash lacks, so its rejection stands.
- R1-5 | accepted | The rejected version is now the pair of inserts without a transaction. It loses on two inserts a link against one, 26 TB more, and a check on every repeat that both rows landed. Its real advantage, no key to keep or leak, is stated.
- R1-6 | accepted | Routing by code, not fleet size, now sets how many servers read one code: at most two a zone, 600 reads/s. The Appendix shows the bound holds up to 400 servers.
