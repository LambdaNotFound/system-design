# RFC: URL Shortener

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People put links where text must be short or typed by hand: an SMS, a printed page, a QR code. Today they paste the long URL, which breaks in those places. No service in this repository shortens a URL, and nothing exists to migrate.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Code** | The 9 letters and digits after the domain in a short URL (FR6). |
| **Normalized form** | A long URL after FR4's rules, used for equality (FR9), storage and resolve. |
| **Range** | A contiguous slice of CockroachDB's key space, replicated 3 ways by Raft. |
| **Leaseholder** | The one replica of a range that serves strong reads and proposes writes. |
| **Strong read** | A read at the leaseholder, which sees every committed write. |

## Problem Statement

Any caller, with no account, must turn a long URL into a short one and back, at 100 million creates and 10 billion resolves a day. Three things make it hard together. FR3 and NFR7 demand one code per URL even when nodes race, and codes are random (C6 in the scoping record), so the store holds two unique keys, URL and code, that no partitioning co-locates; a keyed hash of the URL would merge them, but Amendment 11/27/26 reads C6 as ruling that out too (Alternatives). NFR9 and NFR12 allow NOT_FOUND only from the authoritative copy, so caches can't absorb NFR13's misses. NFR10 asks resolves to outlive the write path.

The forcing question is how to keep both unique keys consistent across a partitioned store without making the read path depend on the write path.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A gRPC create call takes a long URL, with no login, and returns its short URL. |
| FR2 | A gRPC resolve call takes a short URL and returns the normalized form (FR4) of the long URL it was created for. |
| FR3 | Every create of equal long URLs (FR9), from any caller, returns the same short URL. |
| FR4 | A long URL's normalized form is the URL with leading and trailing ASCII whitespace (space, tab, CR and LF) trimmed, the scheme and host lowercased, a default port (80 for http, 443 for https) dropped and a trailing slash removed from the path, with the path's case, the query and the fragment left as given. |
| FR5 | Create accepts a long URL only when its normalized form (FR4) is an absolute http or https URL of at most 2,048 bytes that is not on the service's own domain, and rejects every other input with an INVALID_ARGUMENT error that says why. |
| FR6 | A short URL is the service's domain followed by a case-sensitive code of at most 9 letters and digits. |
| FR7 | Resolving a short URL whose code the service confirms was never issued returns NOT_FOUND. |
| FR8 | A short URL never expires, and nobody can edit, delete or disable it. |
| FR9 | Two long URLs are equal when their normalized forms (FR4) match byte for byte. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Distribution.** The service runs on more than one node, all in a single region. |
| NFR2 | **Write load.** The service creates 100 million short URLs a day, about 1,160 a second on average, and sustains 5 times that, about 5,800 a second, at peak. |
| NFR3 | **Read load.** The service serves 100 resolves per short URL created, about 116,000 a second on average and 580,000 at peak, when a small share of links draws most of the resolves. |
| NFR4 | **Resolve latency.** A resolve takes at most 50 ms at p99, measured at the service and excluding the client's network. |
| NFR5 | **Create latency.** A create takes at most 200 ms at p99, measured the same way. |
| NFR6 | **Capacity.** The service stores at least 182.5 billion links, 5 years of NFR2's creates, with every other NFR still holding. |
| NFR7 | **One code per URL.** No long URL is ever given two codes, also when equal URLs are submitted to different nodes at once or a node fails during a create. |
| NFR8 | **Durability.** A short URL whose create has returned survives the loss of any single node or disk. |
| NFR9 | **Read after create.** A short URL resolves from the moment its create returns, on every node, with no window in which it returns NOT_FOUND. |
| NFR10 | **Availability.** Resolves are available 99.99% of each month and creates 99.9%, every UNAVAILABLE answer (NFR12) counts as unavailable, and resolves for existing links keep working while creates are down. |
| NFR11 | **Stable codes.** A code is bound to the one long URL it was issued for, for the life of the service. |
| NFR12 | **Unknown-code answer.** A node that cannot confirm whether a code exists returns UNAVAILABLE with a retry hint, never NOT_FOUND. |
| NFR13 | **Miss load.** The service answers up to 10,000 resolves a second for short URLs whose codes were never issued, on top of NFR3's resolves, while NFR4 still holds for existing links. |
| NFR14 | **Unpredictable codes.** Without calling the service, nobody can compute a code from other issued codes or from its long URL, though random guessing may find one. |
| NFR15 | **Transport.** Both gRPC calls are served only over TLS. |

### Out of Scope

- The browser-facing HTTP redirect and any web UI: browsers can't follow gRPC (C2 in the scoping record). A later HTTP front end calls resolve.
- Serving from more than one region (NFR1).
- User accounts, login and authentication (FR1).
- Custom aliases, which would clash with FR3.
- Editing, expiring, deleting or disabling a link, by users or operators (FR8).
- Abuse controls such as rate limiting. NFR13 still bounds the miss load.
- Operator and admin tooling, dashboards and alerts. The metrics that measure NFR4, NFR5 and NFR10 stay in scope.
- Provisioning, configuring, deploying, load-testing and operating the storage cluster, its license, and wiring the service to a live cluster (Amendment 11/27/26). The schema and the `LinkStore` implementation stay in scope, with integration tests that run only when a database URL is supplied (Task 4). The guarantees assume the cluster runs as this RFC describes: 3 replicas across three zones, clocks protected (Failure Modes).
- Deploying the service tier: its nodes, balancer and liveness settings (Amendment 11/27/26). NFR10's budget assumes the deployer runs 21 nodes, 7 a zone, with a liveness restart, behind an L4 balancer that resets an unhealthy node's connections with no unhealthy-draining grace, routes to all only below 12 healthy across zones, and has DNS failover off (Failure Modes).

## Estimates

Inputs are requirement rows unless marked assumed; by Amendment 11/27/26 the assumed ones stay unmeasured, since each needs real traffic or a live cluster. Arithmetic is in the Appendix.

- **Request rates.** Create calls peak at 5,787/s, repeats of a shortened URL included, so new links peak no higher (NFR2, Amendment 11/27/26); resolves at 590,000/s with misses (NFR3, NFR13): reads shape the architecture.
- **Code space.** 62^9 = 1.35 × 10^16 codes, 1 in 74,176 taken at NFR6, so collisions cost 0.08 retries a second at peak, no reason for a key service. A scanner at NFR13's 10,000 guesses a second finds a live link every 7.4 s, which NFR14 permits. Past NFR6 the store keeps growing (Amendment 11/27/26), and both rates rise in proportion.
- **Storage (assumed).** At a 200-byte average URL and 50 bytes of overhead per key-value pair, a link costs 382 bytes, 209 TB at NFR6 with 3 replicas. At 70% of CockroachDB's 10 TiB per-node ceiling, that is 28 store nodes by year 5 and 6 by year 1, which kills a single-primary design. A larger average URL grows the node count in proportion, to 159 at FR5's cap.
- **URL index key.** Indexing a SHA-256 rather than the URL saves 74.5 TB replicated (assumed).
- **Store reads.** At cache hit rate h, the store serves 580,000 × (1 − h) + 10,000 reads a second at peak, 68,000 at h = 0.9. If h is far lower, a shared cache tier (Alternatives) comes back.
- **Cache and serving tier (assumed).** A 16 GiB cache per node at 300 bytes an entry holds 57 million links, 0.031% of NFR6, the same hot set on every node, which must draw 90% of resolves for h = 0.9. At 50,000 TLS calls a second per node, the peak needs 12 service nodes, and 21, 7 a zone, leave 13 after a zone and a node fail.
- **Availability budget.** A 30-day month allows 259 s of resolve unavailability (NFR10). A failed store node's ranges answer uncached resolves UNAVAILABLE until their leases move, in "a few seconds": at worst (3 store nodes, h = 0, an assumed 10 s), 3.3 s, 1.3% of the budget. A hung or store-wedged service node fails at most 1/12 until the balancer resets it, an assumed 15 s: 1.25 s, 0.48%. That fits 78 store failovers or 207 node hangs a month. Left in rotation, a wedged node would spend it in 8.6 hours at h = 0.9, one losing a zone's leaseholders in 26 hours.

## Proposed Solution

### Overview

This RFC defines a stateless Rust gRPC service over a 3-way replicated CockroachDB cluster in one region, where one `links` table, keyed by code with a unique index on the URL's hash, enforces one code per URL and one URL per code in the same transaction. Codes are 9 random characters from the OS's CSPRNG. Resolves read a per-node cache, then the code's leaseholder, which alone may answer NOT_FOUND, and never touch the URL index or create's pool, so a create outage costs creates, not existing links. The RFC defines the schema and the store client; the cluster's operator runs the cluster, and a deployer the service fleet (Out of Scope).

Three conditions bound this, the first two accepted in Amendment 11/27/26: NFR9 holds only within CockroachDB's 500 ms clock offset bound, peak store read capacity rests on an unmeasured cache hit rate, and a node whose store reads fail only in part stays in rotation (Failure Modes).

Creates and resolves take these paths from the client to the leaseholders:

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

- **Blue (C1 to C3):** create. C2 is one transaction that commits across both ranges.
- **Green (R1 to R3):** resolve.
- **Thick arrows:** the ingress both RPCs share. **Dashed:** Raft replication from each leaseholder.
- **Thick outline:** a range's leaseholder.
- **Placement:** one range of each kind stands for many, and the leaseholder zones and one replica per zone are one example placement.
- **Gray:** outside the service.

### API

Both calls are unary RPCs on one service (LLD2), served only over TLS (NFR15):

```proto
service Shortener {
  rpc Create(CreateRequest) returns (CreateResponse);   // FR1
  rpc Resolve(ResolveRequest) returns (ResolveResponse); // FR2
}
message CreateRequest   { string long_url = 1; }
message CreateResponse  { string short_url = 1; }  // "https://<domain>/<code>"
message ResolveRequest  { string short_url = 1; }
message ResolveResponse { string long_url = 1; }   // the normalized form (FR2, FR4)
```

- **Create** is idempotent by FR3: a retry after a lost reply returns the first attempt's code, with no idempotency key. A rejected URL gets INVALID_ARGUMENT with a `google.rpc.BadRequest` field violation naming the rule (FR5).
- **Resolve** returns NOT_FOUND only after a strong read finds no row (FR7), and UNAVAILABLE with `google.rpc.RetryInfo`, `retry_delay` 1 s, when it can't confirm (NFR12). Input other than `https://<domain>/` and up to 9 letters and digits gets INVALID_ARGUMENT; a code shorter than 9 gets NOT_FOUND without a store read, since every issued code is 9 long.
- Nothing lists or paginates.

### Data model and storage

Two access patterns shape storage: resolve reads a URL by code, up to 590,000 a second, and create reads a code by URL, then inserts both mappings atomically, up to 5,787 a second (NFR2).

No partition key serves both unique lookups (Problem Statement), so the store must commit across two partitions atomically (NFR7), hold a write on more than one node before acknowledging (NFR8), read every acknowledged write (NFR9), and split as data grows (NFR6). CockroachDB does all four: serializable cross-range transactions, Raft commits on a quorum of 3 replicas, up-to-date leaseholder reads, and automatic splits and rebalancing.

Sketch of the schema:

```sql
CREATE TABLE links (
  code     STRING(9) NOT NULL PRIMARY KEY,  -- random, so writes spread over ranges
  url_hash BYTES     NOT NULL,              -- SHA-256 of the normalized form
  url      STRING    NOT NULL,              -- normalized form (FR4), at most 2,048 bytes
  UNIQUE INDEX links_url_hash_key (url_hash)
);
```

The primary key holds NFR11 and the unique index NFR7, both checked in the insert's own transaction. `STRING` compares bytes, so codes stay case-sensitive (FR6). A SHA-256 collision has probability about 10^-55 at NFR6, and the Create Path fails closed on one rather than merging two URLs (FR9).

**Pros:** one statement carries both uniqueness rules, and the store owns replication, failover and rebalancing. **Cons:** every new create is a two-range commit, the index is a third of the storage, and the cluster is a stateful system to run under a license, both left to its operator (Out of Scope).

### Normalizer

The Normalizer, the first half of the Rust core engine (LLD1), applies FR4 exactly, since any extra rule would merge URLs that FR9 calls different. It splits the trimmed input with RFC 3986's Appendix B expression, ending the authority at `\` too (Amendment A2), applies FR4's rules to the parts and rejoins, keeping path case, query and fragment byte for byte: `http://A.com\Path` becomes `http://a.com\Path`. IDN hosts, percent-encoding, userinfo, repeated trailing slashes, IP literals and an empty port get no extra rule (Amendment 11/27/26), so `/a//` loses one slash.

Validation checks the result (FR5): scheme `http` or `https`, at most 2,048 bytes, no ASCII control byte (A2), a non-empty host from the split, an absolute URL under the `url` crate, and its host outside the service's domain and subdomains. The parser decides acceptance only: it adds a `/` to empty paths, percent-encodes queries (FR4) and repairs control bytes and a missing `//`, hence those checks first.

Sketch of the types:

```rust
/// FR4's form; constructed only by `normalize`, so holding one proves FR5 passed.
pub struct NormalizedUrl(String);

pub enum InvalidUrl {           // each maps to one BadRequest description (FR5)
    NotAbsoluteHttp,
    TooLong { bytes: usize },   // measured after normalization
    OwnDomain,
    Unparseable,                // a control byte (A2), no split host, or `url` rejects it
}

pub fn normalize(raw: &str, own_domain: &Domain) -> Result<NormalizedUrl, InvalidUrl>;
```

### Code Generator

Codes are random (C6 in the scoping record; Alternatives). Each of the 9 characters is a byte from `rand`'s `SysRng`, the OS generator, rejection-sampled into `a-z A-Z 0-9` so it is uniform. Not `ThreadRng`: a restored VM snapshot replays its ChaCha12 state into codes that all collide. Length 9, FR6's maximum, minimizes guessing hits and collisions.

Sketch:

```rust
pub struct Code([u8; 9]);  // ASCII alphanumeric, exactly 9 (FR6)

/// An RNG error fails the create as UNAVAILABLE, never falls back to a weaker source.
pub fn generate<R: rand::TryCryptoRng>(rng: &mut R) -> Result<Code, R::Error>;
```

**Pros:** no coordination, no secret, and nothing to recover after a crash. **Cons:** uniqueness is unknown until the insert, so the Create Path loops on collisions, and the store needs the URL index.

### Create Path

The create protocol, the second half of the core engine (LLD1), is the riskiest part. The store's constraints hold uniqueness; the engine decides what to retry.

```mermaid
sequenceDiagram
    participant C as Client
    participant N as Service node
    participant DB as CockroachDB
    C->>N: Create(long_url)
    N->>N: normalize and hash
    N->>DB: strong read of url_hash
    alt found
        DB-->>N: code
    else absent
        N->>N: generate code
        N->>DB: insert code, url_hash, url, skip on url_hash conflict
        N->>DB: strong read of url_hash
        DB-->>N: winning code
    end
    N-->>C: short URL
```

Phases, for one create:

```text
1 Look up:  strong read by url_hash. A row whose url equals ours byte for byte: return its code.
            A row whose url differs: SHA-256 collision, return INTERNAL and count it.
2 Insert:   INSERT ... ON CONFLICT (url_hash) DO NOTHING, as one implicit transaction.
3 Read back: strong read by url_hash, whatever phase 2 returned.
            Found with our url: return that code, ours or a concurrent winner's (FR3, NFR7).
            Found with another url: SHA-256 collision, as in phase 1.
            Not found: the insert didn't land (a code collision or a lost commit),
            so generate a new code and go to 2, at most 5 times.
```

The read-back trusts the unique index, never the insert's return value: after a skip it finds the winner, and after an ambiguous commit it finds the row only if the commit landed. Rows are never deleted (FR8), so what it finds stays the answer (NFR11).

**Concurrency.** When two creates of one new URL both pass phase 1, the second waits on the first's write intent on the `url_hash` key, then skips or gets a serialization error, and either way reads back the first one's code. A crashed node leaves both keys committed or neither (NFR7).

**Error handling.** A `40001` serialization error or a timeout restarts at phase 1 within a 150 ms deadline, under NFR5's 200 ms; past it, UNAVAILABLE with `RetryInfo`, safe to retry by FR3.

**Pros:** NFR7 rests on two unique constraints, and the read-back removes every ambiguous-commit case. **Cons:** a new create costs three range reads (an empty index read, then the read-back's index and row reads) and a two-range commit, and simultaneous creates of one new URL queue on one index key until the first commits.

### Resolve Path

A hit may come from a cache, since a code's URL never changes (FR8, NFR11), but NOT_FOUND only from a strong read (NFR9, NFR12).

```mermaid
sequenceDiagram
    participant C as Client
    participant N as Service node
    participant L as Leaseholder
    C->>N: Resolve(short_url)
    N->>N: parse code, check per-node cache
    alt cached
        N-->>C: long_url
    else not cached
        N->>L: strong read by code
        alt found
            L-->>N: url
            N-->>C: long_url
        else absent
            N-->>C: NOT_FOUND
        else timeout or error
            N-->>C: UNAVAILABLE with RetryInfo
        end
    end
```

1. **Cache.** A `moka` future cache keyed by `Code`, weighted by URL bytes. TinyLFU admission keeps NFR3's hot links, and a scan of random codes can't flush them, since misses are never inserted. Concurrent loads of one key coalesce, so a newly viral link costs one read per node.
2. **Strong read.** `SELECT url FROM links WHERE code = $1`, one row by primary key at the leaseholder (NFR9), which alone may answer NOT_FOUND (FR7).
3. **Deadline.** 45 ms for the strong read, then UNAVAILABLE, never NOT_FOUND (NFR12). It is an untuned starting value, since tuning it against NFR4 needs a live store (Out of Scope).

**Miss load.** Each of NFR13's misses costs a store read, since no filter can be current (Alternatives). Strong reads have their own pool and per-node limit, so a flood past NFR13 is shed as UNAVAILABLE without reaching cached hits or creates. Uncached hits share that limit, since only the read tells them from misses, so the limit is at least the peak's 68,000 store reads over 12 nodes, 5,700 a second each (Estimates).

**Pros:** one store read per uncached resolve answers both a hit and a NOT_FOUND. **Cons:** a lease move or a quorum loss makes a range's uncached links UNAVAILABLE until it ends (Failure Modes).

### Serving Tier

Service nodes are stateless: one `tonic` binary serving both RPCs, across the region's zones (NFR1). TLS terminates at each node through `ServerTlsConfig` (NFR15), behind an L4 balancer that passes TLS through (Failure Modes). HTTP/2 balances per connection, so `max_connection_age` recycles connections to rebalance after a node joins.

Each RPC has its own concurrency limit and SQL pool, so a create overload or a slow write path exhausts only create's share (NFR10).

Sketch of the store boundary:

```rust
pub trait LinkStore: Send + Sync {
    fn code_by_hash(&self, h: &UrlHash)
        -> impl Future<Output = Result<Option<(Code, NormalizedUrl)>, StoreError>> + Send;
    fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl)
        -> impl Future<Output = Result<(), StoreError>> + Send; // Err(CodeTaken) on a primary key violation
    fn url_by_code(&self, c: &Code)
        -> impl Future<Output = Result<Option<NormalizedUrl>, StoreError>> + Send; // strong read
}

pub enum StoreError { CodeTaken, Retryable, Timeout, Unavailable }
```

Each method names a `Send` future, which `tonic` handlers need and a trait `async fn` doesn't promise a generic caller; impls may still write `async fn`. `Engine<S: LinkStore>` is generic, since the trait isn't `dyn`-compatible.

### Example

Node A gets `HTTP://Example.com/menu/`, normalizes it to `http://example.com/menu`, finds no row, draws `Xb4kQ9z2T` and inserts. 5 ms later node B's insert of the same URL waits on A's intent, skips, and reads back `Xb4kQ9z2T`. At 300 ms node C resolves it by strong read and caches it.

## Alternatives Considered

### Store and uniqueness

**Chosen:** CockroachDB, one `links` table keyed by code with a unique index on the URL's hash.

- **Sharded Postgres, partitioned by code.** Pro: a familiar engine, with cheap local unique indexes and no distributed commit. Con: a shard's index sees only its own rows, so two shards could each take a URL (NFR7).
- **Co-located keys: the code's first 2 characters are a keyed hash of the URL, naming one of 3,844 shards.** Pro: a URL and its code share a shard, so a single-shard Postgres transaction enforces both constraints. Con: the shard count is baked into every code forever (NFR11), the hash key is a permanent secret whose leak exposes 2 characters of every code (NFR14), and per-shard replication and failover for NFR8 and NFR10 are built by hand, to save a commit that fits in NFR5.
- **DynamoDB.** Pro: no nodes to run; `TransactWriteItems` commits a code item and a URL item atomically under `attribute_not_exists` conditions, and strongly consistent reads give NFR9. Con: no requirement rules it out; it ties the store to one cloud, and each transactional write costs two. The closest call here, it flips if the service runs on AWS and the team won't operate a database.
- **Cassandra or ScyllaDB with lightweight transactions.** Pro: high read throughput and no single leader per key. Con: a lightweight transaction is linearizable within one partition, and the two keys live in two, so a crash in a hand-built pair insert leaves an orphan code for a URL that owns another (NFR7, NFR11).

### Code generation

**Chosen:** 9 random characters from the OS's CSPRNG, with the insert's constraints catching collisions.

- **Keyed hash with probing.** Pro: the code is 9 base62 characters of HMAC(k, url ‖ i), probing i = 0, 1, … past slots other URLs hold, sound because nothing is deleted (FR8). One conditional insert on one key holds FR3 and NFR11, with no URL index (67 TB less replicated), no two-range commit, on any store with per-key compare-and-set. Con: NFR14 holds only while k, present on every create node, stays secret. A leak makes every code computable from its URL for good: NFR11 forbids reissue, and FR3 needs every key ever used to find old URLs, so no key is ever retired. It would win on cost, but Amendment 11/27/26 reads C6 as ruling it out.
- **Counter under a keyed permutation.** Pro: never collides, and codes look random without the key. Con: the key is a permanent secret whose leak makes every code computable from its counter, beyond repair by reissue (NFR11, NFR14).
- **Pre-generated key service.** Pro: create never meets a collision. Con: one more stateful service that creates depend on (NFR10), to save 0.08 retries a second that the primary key already catches.

### Resolve path

**Chosen:** A per-node cache of hits, then a strong read at the code's leaseholder, the only source of NOT_FOUND.

- **Shared cache tier (Redis or Memcached).** Pro: one copy of the hot set across nodes, so warm links hit more often. Con: a network hop and a failure domain on every resolve, to fix a hit rate nobody has measured; it flips if h proves too low.
- **Negative cache or Bloom filter of issued codes.** Pro: misses never reach the store. Con: without synchronous fan-out on every create, a node can't know a code another committed a millisecond ago, so it answers NOT_FOUND for a live link (NFR9).
- **Stale read before the strong read.** Pro: a bounded-staleness read at the nearest replica ([follower reads](../../concepts/follower-reads.md)) serves hits through a range's quorum loss, up to its bound, and spreads them over three replicas. Con: misses and fresh links pay a second read, 20,000 a second for NFR13's misses, and the bound must fit the GC window, all to cover a second failure outside NFR8. It flips if measured quorum losses eat the budget.

## Failure Modes and Observability

Seven failure modes follow; each names the mode, then what to measure for it.

- **A service node dies, hangs or loses the store.** A hung node can't close its HTTP/2 connections, so the deployer's balancer (Out of Scope) does: every 5 s it probes a health port answered from memory, and after 2 failures resets the node's connections, and a liveness probe restarts it. The port also fails when all the node's strong reads of the last 5 s failed at the store, a random-code read each second included, so a store-wedged node leaves within 15 s (Estimates). A store-wide fault trips nodes a check apart, but below 12 healthy the balancer routes to all, so 12 carry the peak, two fewer than a zone's loss leaves. A partial wedge stays in; per-node UNAVAILABLE shows it.
- **A store node dies.** No acknowledged link is lost, since each write reached a quorum (NFR8). Until its ranges get new leaseholders, in a few seconds, their uncached resolves and creates get UNAVAILABLE (Estimates).
- **A range loses quorum.** A second failure, outside NFR8: its creates and uncached resolves get UNAVAILABLE until quorum returns. The store's unavailable-range count detects it.
- **The store is slow, or misses flood past NFR13.** Deadlines turn slowness into UNAVAILABLE, never NOT_FOUND (NFR12), and the strong-read limit sheds the excess, uncached hits with it (Resolve Path).
- **A store clock runs stale.** A VM suspended by live migration can resume on a stale clock and return NOT_FOUND for a just-created link (NFR9); CockroachDB's 500 ms self-shutdown and offset metric catch drift, not a pause. NFR9 rests on the cluster's operator (Out of Scope) keeping store hosts off live migration, where `server.clock.forward_jump_check_enabled` reports jumps afterwards, or using `--clock-device` with PTP, where that check stays off. Amendment 11/27/26 accepts this condition.
- **The store license throttles.** A Free-tier cluster without telemetry for 7 days is held to 5 concurrent SQL transactions, an outage of both RPCs. A paid Enterprise license never throttles. The license is the cluster operator's choice (Out of Scope); on Free, the operator tracks telemetry age.
- **A certificate expires.** An expired service or store certificate fails every call through it (NFR15). Service certificates, the store client certificate among them, rotate by the deployer's rolling restart, which costs a node its cache; the cluster's operator reloads store node certificates with `SIGHUP`.

Metrics that track them:

- Resolve latency by outcome (cache, store, NOT_FOUND, UNAVAILABLE), against NFR4 at the service node (Amendment 11/27/26), and hit rate h per node, the Estimates' unmeasured input.
- UNAVAILABLE answers per RPC, node and reason, against NFR10.
- Create latency against NFR5, code collisions, serialization retries, and SHA-256 collisions, which must stay at zero.
- Certificate expiry per service node.
- For the cluster's operator, not emitted by the service: `clock_offset_meannanos` per store node against 80% of the bound, forward clock jumps without PTP, and time since the store last sent telemetry.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Create protocol | The create loop over an in-memory `LinkStore`, with race tests for equal URLs, collisions and lost commits (FR3, NFR7, NFR11, LLD1). | none |
| 2 | Normalizer | `normalize` and FR5's checks, with FR4's examples as tests (FR4, FR5, FR9, LLD1). | none |
| 3 | Code generator | `generate` over `SysRng`, with a uniformity test (FR6, NFR14). | none |
| 4 | CockroachDB store | The schema (DDL) and `LinkStore` impl, with integration tests for `ON CONFLICT` skips, key violations and error mapping that run only when a database URL is supplied and are skipped otherwise (NFR7, NFR8, NFR9). | Task 1 |
| 5 | Resolve path | Cache and strong read, the deadline and the strong-read limit (FR2, FR7, NFR4, NFR9, NFR10, NFR12, NFR13). | Task 4 |
| 6 | gRPC service | The proto, the `tonic` server with TLS, per-RPC limits and pools, error details, and the health port with its store check and random-code read (FR1, FR2, FR5, NFR10, NFR12, NFR15, LLD2). | Task 2, Task 3, Task 5 |

## Appendix

**Minor variants of code-generation rivals.**

- **Hash of the URL**, the keyed hash without a key. Pro: FR3 for free, with no URL index. Con: anyone can compute the code from the URL (NFR14, C6).
- **Counter encoded in base 62**, the keyed permutation without a key. Pro: never collides. Con: each code reveals its neighbors (NFR14).

**Estimate arithmetic.**

```text
Creates:      100,000,000 / 86,400 s = 1,157/s average, x5 = 5,787/s peak          (NFR2)
Resolves:     580,000/s peak + 10,000/s misses = 590,000/s; 590,000 / 5,787 = 102x  (NFR3, NFR13)
Code space:   62^9 = 13,537,086,546,263,552
Fill at NFR6: 182.5e9 / 1.3537e16 = 1.348e-5 = 1 in 74,176
Retries:      5,787/s x 1.348e-5 = 0.078/s at peak
Guess hits:   74,176 / 10,000/s = 7.4 s between hits                               (NFR13)
Per link:     code 9 + url 200 + hash 32 (row) + hash 32 + code 9 (index) + 2 x 50 = 382 B
Storage:      182.5e9 x 382 B = 69.7 TB; x3 replicas = 209.1 TB                     (NFR6)
Index share:  hash 32 (row) + hash 32 + code 9 + 50 (index) = 123 B of 382 B = 32%
Nodes:        10 TiB = 10.995 TB; at 70% fill 7.697 TB
              209.1 / 7.697 = 27.2 -> 28; at 100% fill 19.02 -> 20
              year 1: 36.5e9 x 382 x 3 = 41.8 TB; / 7.697 = 5.4 -> 6
At the cap:   per link 2,230 B; 182.5e9 x 2,230 x 3 = 1.22 PB; / 7.697 TB = 158.6 -> 159
Hash saving:  (200 - 32 - 32) B x 182.5e9 x 3 = 74.5 TB  (URL in index, minus hash in index and row)
Keyed hash:   123 B x 182.5e9 x 3 = 67.3 TB saved  (no url_hash column, no index)
Store reads:  580,000 x (1 - h) + 10,000; h = 0: 590,000/s; h = 0.9: 68,000/s
Cache:        16 GiB = 17.18e9 B / 300 B = 57.3e6 links; / 182.5e9 = 0.031%; / 1e8 a day = 0.57 day
Service:      590,000 / 50,000 per node = 11.8 -> 12; k per zone with a zone and a node down:
              2k - 1 >= 12 -> k = 7, 21 nodes; 21 - 7 - 1 = 13 x 50,000 = 650,000/s >= 590,000/s
Budget:       30 d x 86,400 s = 2.592e6 s; x 1e-4 = 259 s; x 1e-3 = 2,592 s     (NFR10)
Failover:     t x (1 / n) x (1 - h) = 10 s x 1/3 x 1 = 3.3 s; 3.3 / 259 = 1.3%; 259 / 3.33 = 78 a month
Node hang:    5 s x 2 checks + 2 s timeout = 12 s, taken as 15 s; share 1/21 all up, 1/14 a zone down,
              at most 1/12 at the floor; 15 s x 1/12 = 1.25 s; 1.25 / 259 = 0.48%; 259 / 1.25 = 207 a month
Node wedge:   5 s of failed reads + 5 s x 2 checks = 15 s, as a hang: 1.25 s, 0.48%
Left in:      1/12 x (1 - 0.9) = 1/120 of resolves; 259 s x 120 = 31,080 s = 8.6 h
Partial:      one zone's leaseholders of three lost: 1/12 x 0.1 x 1/3 = 1/360; 259 s x 360 = 93,240 s = 25.9 h
Floor:        routing failover count 12, a count, not a share of the 21 registered, so a lost zone's
              targets needn't be deregistered; 12 healthy holds, 11 routes to all
              store-wide fault: at most 21 - 12 = 9 ejected; 12 x 50,000 = 600,000/s >= 590,000/s peak
              zone down: 14 healthy, 2 more ejected before the floor; zone + 1 sick: 13, reset as usual
Read limit:   68,000/s at h = 0.9 / 12 nodes = 5,667/s per node
Stale tier:   10,000 misses x 2 reads = 20,000/s
SHA-256:      n^2 / 2^257 = (1.825e11)^2 / 2.3e77 = 1.4e-55
```

## References

- [RFC 3986, Uniform Resource Identifier: Generic Syntax](https://www.rfc-editor.org/rfc/rfc3986), Appendix B's split and §6.2's equivalences behind FR4.
- [CockroachDB: Follower Reads](https://docs.cockroachlabs.com/docs/stable/follower-reads), the bounded-staleness read and its limits.
- [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), quorum writes, leases and failover time.
- [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), parallel commits and write intents.
- [CockroachDB: Transaction Retry Error Reference](https://docs.cockroachlabs.com/docs/stable/transaction-retry-error-reference), the `40001` retries.
- [CockroachDB: Production Checklist](https://docs.cockroachlabs.com/docs/stable/recommended-production-settings), the per-node storage ceiling.
- [CockroachDB: Licensing FAQs](https://docs.cockroachlabs.com/docs/stable/licensing-faqs), the license terms behind the throttling failure mode.
- [gRPC status codes](https://grpc.io/docs/guides/status-codes/) and [google/rpc/error_details.proto](https://github.com/googleapis/googleapis/blob/master/google/rpc/error_details.proto), the error answers and `RetryInfo`.
- [Amazon DynamoDB: Transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html), the strongest store rival.
- [Follower reads](../../concepts/follower-reads.md), this repository's concept note on the stale-read mechanism.

