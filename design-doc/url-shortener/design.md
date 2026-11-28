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

Inputs are requirement rows unless marked assumed; by Amendment 11/27/26 the assumed ones stay unmeasured. Arithmetic is in the Appendix.

- **Request rates.** Create calls peak at 5,787/s, repeats of a shortened URL included, so new links peak no higher (NFR2, Amendment 11/27/26); resolves at 590,000/s with misses (NFR3, NFR13): reads shape the architecture.
- **Code space.** 62^9 = 1.35 × 10^16 codes, 1 in 74,176 taken at NFR6, so collisions cost 0.08 retries a second at peak, no reason for a key service. A scanner at NFR13's 10,000 guesses a second finds a live link every 7.4 s, which NFR14 permits. Past NFR6 the store keeps growing (Amendment 11/27/26), and both rates rise in proportion.
- **Storage (assumed).** At a 200-byte average URL and 50 bytes of overhead per key-value pair, a link costs 382 bytes, 209 TB at NFR6 with 3 replicas. At 70% of CockroachDB's 10 TiB per-node ceiling, that is 28 store nodes by year 5 and 6 by year 1, which kills a single-primary design. A larger average URL grows the node count in proportion, to 159 at FR5's cap.
- **URL index key.** Indexing a SHA-256 rather than the URL saves 74.5 TB replicated (assumed).
- **Store reads.** At cache hit rate h, the store serves 580,000 × (1 − h) + 10,000 reads a second at peak, 68,000 at h = 0.9. If h is far lower, a shared cache tier (Alternatives) comes back.
- **Cache and serving tier (assumed).** A 16 GiB cache per node at 300 bytes an entry holds 57 million links, 0.031% of NFR6, the same hot set on every node, which must draw 90% of resolves for h = 0.9. At 50,000 TLS calls a second per node, the peak needs 12 service nodes, and 21, 7 a zone, leave 13 after a zone and a node fail.
- **Availability budget.** A 30-day month allows 259 s of resolve unavailability (NFR10). A failed store node's ranges answer uncached resolves UNAVAILABLE until their leases move, in "a few seconds": at worst (3 store nodes, h = 0, an assumed 10 s), 3.3 s, 1.3% of the budget. A hung or store-wedged service node fails at most 1/12 until the balancer resets it, an assumed 15 s: 1.25 s, 0.48%. Left in rotation, a wedged node would spend it in 8.6 hours at h = 0.9, one losing a zone's leaseholders in 26 hours.

## Proposed Solution

### Overview

This RFC defines a stateless Rust gRPC service over a 3-way replicated CockroachDB cluster in one region, where one `links` table, keyed by code with a unique index on the URL's hash, enforces one code per URL and one URL per code in the same transaction. Codes are 9 random characters from the OS's CSPRNG. Resolves read a per-node cache, then the code's leaseholder, and never touch the URL index or create's pool, so a create outage costs creates, not existing links. The cluster's operator runs the cluster, and a deployer the service fleet (Out of Scope).

Three conditions bound this, the first two accepted in Amendment 11/27/26: NFR9 holds only within CockroachDB's 500 ms clock offset bound, peak store read capacity rests on an unmeasured cache hit rate, and a node whose store reads fail only in part stays in rotation (Failure Modes).

Creates and resolves take these paths:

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
- **Placement:** one range of each kind stands for many, in one example placement.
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
- **Resolve** returns NOT_FOUND for a 9-character code only after a strong read finds no row (FR7), and UNAVAILABLE with `google.rpc.RetryInfo`, `retry_delay` 1 s, when it can't confirm (NFR12). Input other than `https://<domain>/` and up to 9 letters and digits gets INVALID_ARGUMENT; a code shorter than 9 gets NOT_FOUND without a store read, since every issued code is 9 long.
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

The Rust core engine's Normalizer (LLD1) applies FR4 exactly, since any extra rule would merge URLs that FR9 calls different. It splits the trimmed input with RFC 3986's Appendix B expression, ending the authority at `\` too (Amendment A2), applies FR4's rules to the parts and rejoins, keeping path case, query and fragment byte for byte: `http://A.com\Path` becomes `http://a.com\Path`. IDN hosts, percent-encoding, userinfo, repeated trailing slashes, IP literals and an empty port get no extra rule (Amendment 11/27/26), so `/a//` loses one slash.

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

The core engine's create protocol (LLD1) is the riskiest part. The store's constraints hold uniqueness; the engine decides what to retry.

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

The core engine (LLD1) runs this path, parsing as API says, over create's `LinkStore` (Serving Tier). A hit may come from a cache, since a code's URL never changes (FR8, NFR11), but a 9-character code's NOT_FOUND only from a strong read (FR7, NFR9, NFR12).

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

1. **Cache.** A `moka` future cache keyed by `Code`, weighted by URL bytes. TinyLFU admission keeps NFR3's hot links, and a scan of random codes can't flush them, since misses are never inserted. Concurrent loads of one key coalesce, so a newly viral link costs one read per node; a caller that joined a load re-reads on no row, so each NOT_FOUND's read began after its call (NFR9).
2. **Strong read.** `SELECT url FROM links WHERE code = $1`, one row by primary key at the leaseholder (NFR9).
3. **Deadline.** The engine races each read against an injected timer, 45 ms from the call's start, and on expiry drops it and answers UNAVAILABLE, never NOT_FOUND (NFR12); untuned against NFR4 without a live store (Out of Scope).

**Miss load.** Each of NFR13's misses costs a store read, since no filter can be current (Alternatives). Strong reads have their own pool and a per-node rate limit, which sheds a flood past NFR13 as UNAVAILABLE without reaching cached hits or creates. Uncached hits share it, so it allows at least 5,700 reads a second per node, the peak's 68,000 over 12 (Estimates).

**Pros:** one strong read tells an uncached hit from a NOT_FOUND. **Cons:** a lease move or a quorum loss makes a range's uncached links UNAVAILABLE until it ends (Failure Modes).

### Serving Tier

Service nodes are stateless: one `tonic` binary serving both RPCs, across the region's zones (NFR1). TLS terminates at each node through `ServerTlsConfig` (NFR15), behind an L4 balancer that passes TLS through (Failure Modes). HTTP/2 balances per connection, so `max_connection_age` recycles connections to rebalance after a node joins.

Each RPC has its own concurrency limit and SQL pool, so a create overload or a slow write path exhausts only create's share (NFR10).

Sketch of the store boundary:

```rust
pub trait LinkStore: Send + Sync {
    fn code_by_hash(&self, h: &UrlHash)
        -> impl Future<Output = Result<Option<(Code, NormalizedUrl)>, StoreError>> + Send;
    fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl)
        -> impl Future<Output = Result<(), InsertError>> + Send; // CodeTaken on a primary key violation
    fn url_by_code(&self, c: &Code)
        -> impl Future<Output = Result<Option<NormalizedUrl>, StoreError>> + Send; // strong read
}

pub enum StoreError { Retryable, Timeout, Unavailable }
pub enum InsertError { CodeTaken, Store(StoreError) }
```

Each method names a `Send` future, which `tonic` handlers need and a trait `async fn` doesn't promise. `Engine<S: LinkStore>` is generic, since the trait isn't `dyn`-compatible.

### Example

Node A gets `HTTP://Example.com/menu/`, normalizes it to `http://example.com/menu`, finds no row, draws `Xb4kQ9z2T` and inserts. 5 ms later node B's insert of the same URL waits on A's intent, skips, and reads back `Xb4kQ9z2T`. At 300 ms node C resolves it by strong read and caches it.

## Alternatives Considered

### Store and uniqueness

**Chosen:** CockroachDB, one table with a unique index on the URL's hash.

- **Sharded Postgres, partitioned by code.** Pro: a familiar engine, with cheap local unique indexes and no distributed commit. Con: a shard's index sees only its own rows, so two shards could each take a URL (NFR7).
- **Co-located keys: the code's first 2 characters are a keyed hash of the URL, naming one of 3,844 shards.** Pro: a URL and its code share a shard, so a single-shard Postgres transaction enforces both constraints. Con: the shard count is baked into every code forever (NFR11), the hash key is a permanent secret whose leak exposes 2 characters of every code (NFR14), and per-shard replication and failover for NFR8 and NFR10 are built by hand, to save a commit that fits in NFR5.
- **DynamoDB.** Pro: no nodes to run; `TransactWriteItems` commits a code item and a URL item atomically under `attribute_not_exists` conditions, and strongly consistent reads give NFR9. Con: no requirement rules it out; it ties the store to one cloud, and each transactional write costs two. The closest call here, it flips if the service runs on AWS and the team won't operate a database.
- **Cassandra or ScyllaDB with lightweight transactions.** Pro: high read throughput and no single leader per key. Con: a lightweight transaction is linearizable within one partition, and the two keys live in two, so a crash in a hand-built pair insert leaves an orphan code for a URL that owns another (NFR7, NFR11).

### Code generation

**Chosen:** 9 random characters from the OS's CSPRNG.

- **Keyed hash with probing.** Pro: the code is 9 base62 characters of HMAC(k, url ‖ i), probing i = 0, 1, … past slots other URLs hold, sound because nothing is deleted (FR8). One conditional insert on one key holds FR3 and NFR11, with no URL index (67 TB less replicated), no two-range commit, on any store with per-key compare-and-set. Con: NFR14 holds only while k, present on every create node, stays secret. A leak makes every code computable from its URL for good: NFR11 forbids reissue, and FR3 needs every key ever used to find old URLs, so no key is ever retired. It would win on cost, but Amendment 11/27/26 reads C6 as ruling it out.
- **Counter under a keyed permutation.** Pro: never collides, and codes look random without the key. Con: the key is a permanent secret whose leak makes every code computable from its counter, beyond repair by reissue (NFR11, NFR14).
- **Pre-generated key service.** Pro: create never meets a collision. Con: one more stateful service that creates depend on (NFR10), to save 0.08 retries a second that the primary key already catches.

### Resolve path

**Chosen:** A per-node cache of hits, then a strong read at the leaseholder.

- **Shared cache tier (Redis or Memcached).** Pro: one copy of the hot set across nodes, so warm links hit more often. Con: a network hop and a failure domain on every resolve, to fix a hit rate nobody has measured; it flips if h proves too low.
- **Negative cache or Bloom filter of issued codes.** Pro: misses never reach the store. Con: without synchronous fan-out on every create, a node can't know a code another committed a millisecond ago, so it answers NOT_FOUND for a live link (NFR9).
- **Stale read before the strong read.** Pro: a bounded-staleness read at the nearest replica ([follower reads](../../concepts/follower-reads.md)) serves hits through a range's quorum loss, up to its bound, and spreads them over three replicas. Con: misses and fresh links pay a second read, 20,000 a second for NFR13's misses, and the bound must fit the GC window, all to cover a second failure outside NFR8. It flips if measured quorum losses eat the budget.

## Failure Modes and Observability

Seven failure modes follow, then their metrics.

- **A service node dies, hangs or loses the store.** A hung node can't close its HTTP/2 connections, so the deployer's balancer (Out of Scope) does: every 5 s it probes a health port answered from memory, and after 2 failures resets the node's connections, and a liveness probe restarts it. The port also fails when all the node's strong reads of the last 5 s failed at the store, a random-code read each second included, so a store-wedged node leaves within 15 s (Estimates). A store-wide fault trips nodes a check apart, but below 12 healthy the balancer routes to all, so 12 carry the peak, two fewer than a zone's loss leaves. A partial wedge stays in; per-node UNAVAILABLE shows it.
- **A store node dies.** No acknowledged link is lost, since each write reached a quorum (NFR8). Until its ranges get new leaseholders, in a few seconds, their uncached resolves and creates get UNAVAILABLE (Estimates).
- **A range loses quorum.** A second failure, outside NFR8: its creates and uncached resolves get UNAVAILABLE until quorum returns. The store's unavailable-range count detects it.
- **The store is slow, or misses flood past NFR13.** Deadlines turn slowness into UNAVAILABLE, never NOT_FOUND (NFR12), and the strong-read limit sheds the excess, uncached hits with it (Resolve Path).
- **A store clock runs stale.** A VM suspended by live migration can resume on a stale clock and return NOT_FOUND for a just-created link (NFR9); CockroachDB's 500 ms self-shutdown and offset metric catch drift, not a pause. NFR9 rests on the cluster's operator (Out of Scope) keeping store hosts off live migration, where `server.clock.forward_jump_check_enabled` reports jumps afterwards, or using `--clock-device` with PTP, where that check stays off.
- **The store license throttles.** A Free-tier cluster without telemetry for 7 days is held to 5 concurrent SQL transactions, an outage of both RPCs. A paid Enterprise license never throttles. The license is the cluster operator's choice (Out of Scope); on Free, the operator tracks telemetry age.
- **A certificate expires.** An expired service or store certificate fails every call through it (NFR15). Service certificates, the store client certificate among them, rotate by the deployer's rolling restart, which costs a node its cache; the cluster's operator reloads store node certificates with `SIGHUP`.

Metrics that track them:

- Resolve latency by outcome (cache, store, NOT_FOUND, UNAVAILABLE), against NFR4 at the service node (Amendment 11/27/26), and hit rate h per node.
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
| 4 | CockroachDB store | The schema (DDL) and `LinkStore` impl, with integration tests for `ON CONFLICT` skips, key violations and error mapping that run only when a database URL is supplied (NFR7, NFR8, NFR9). | Task 1 |
| 5 | Resolve path | Parsing, cache, strong read, deadline and strong-read limit, over the in-memory `LinkStore`, with tests for a stalled or failing read, a joined miss and shedding (FR2, FR6, FR7, NFR4, NFR9, NFR10, NFR12, NFR13, LLD1). | Task 1 |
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

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The brief is signed off with all four sections and an `Out of scope:` line | `design-doc/url-shortener/requirement.md:3`, `:10` | observed |
| v1 at tag `url-shortener-v1` is excluded as a source for this design | `design-doc/url-shortener/scoping-interview.md`, F5 | observed |
| C6 forbids codes derived from the URL, so codes are random; its clash text weighs only an unkeyed hash ("anyone who knows a URL can compute its code") | `design-doc/url-shortener/scoping.md`, Conflicts C6; NFR14 | observed |
| Amendment 11/27/26: the storage cluster's provisioning, configuration, deployment, load testing, operation and license, wiring to a live cluster, and deploying the service tier (its nodes, balancer and liveness settings) are out of scope, with the schema, `LinkStore` and URL-gated integration tests in; NFR2 counts every create call, repeats included, which settles the old Q3, and NFR6 stays the floor; Q1, Q2 and Q4 to Q8 are decided as the RFC assumed, C6 ruling out a keyed hash too | `design-doc/url-shortener/requirement.md:53`, `:55`, `:57`, `:59` | observed |
| Edge cases deferred for the MVP | `design-doc/url-shortener/scoping-interview.md`, 6.1 | observed |
| Create returns the full short URL | `design-doc/url-shortener/scoping.md`, Open questions row 1 default | observed |
| 1,157 creates/s average, 5,787/s peak | NFR2: 100,000,000 / 86,400 x 5 | inferred |
| 62^9 = 1.354e16; 1 in 74,176 taken at NFR6; 0.078 collisions/s at peak; a guessing hit every 7.4 s at 10,000/s | FR6, NFR2, NFR6, NFR13; arithmetic in the Appendix | inferred |
| 382 B per link, 209 TB replicated at NFR6, 28 store nodes by year 5 and 6 by year 1 at 70% fill, 1.22 PB and 159 nodes at the cap | NFR6, FR5; the 200 B average URL stays assumed by Amendment 11/27/26 (Q1); 50 B per-pair overhead and the 70% fill target are none: `crdb_internal` range sizes on a live cluster would settle them, out of scope; arithmetic in the Appendix | assumed |
| Hashing the index key saves 74.5 TB, net of the 32 B hash column the row gains | (200 - 32 - 32) B x 182.5e9 x 3, on the assumed 200 B average; Appendix | assumed |
| A keyed-hash code needs no `url_hash` column or index, 123 B a link, 67.3 TB replicated less; the index is 32% of per-link storage | 123 B x 182.5e9 x 3; Appendix, on the assumed sizes | assumed |
| Store reads 580,000 x (1 - h) + 10,000 at peak, 68,000 at h = 0.9 | NFR3, NFR13; h is none, kept unmeasured by Amendment 11/27/26 (Q2) | assumed |
| 259 s/month resolve budget, 2,592 s create budget | NFR10, 30-day month | inferred |
| SHA-256 collision probability about 1.4e-55 at NFR6 | birthday bound n^2 / 2^257, n = 1.825e11 | inferred |
| With random codes, code and `url_hash` are independent keys, so no partitioning puts both on one partition; a keyed function of the URL would make them one key | C6 decides random codes; follows from the schema; the keyed route is the Alternatives' keyed hash | inferred |
| "The maximum recommended storage capacity per node is 10 TiB"; 320 GiB per vCPU; default replication factor 3 | https://docs.cockroachlabs.com/docs/stable/recommended-production-settings, Production Checklist, read 11/27/26 | observed |
| Failures tolerated = (replication factor - 1)/2, so 3 replicas tolerate one; writes commit on quorum | https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer, Replication Layer, read 11/27/26 | observed |
| An acknowledged write is on a quorum | same page: writes are committed once they reach quorum; the page doesn't state ack timing | inferred |
| The leaseholder is the only replica that serves strong reads; a new lease after a leaseholder failure "should complete within a few seconds" | same page, read 11/27/26 | observed |
| Ranges split at the default size; ranges rebalance as nodes come online | https://docs.cockroachlabs.com/docs/stable/architecture/distribution-layer, Distribution Layer, read 11/27/26 | observed |
| Default isolation is SERIALIZABLE; retry errors use SQLSTATE 40001 and need client-side restarts | https://docs.cockroachlabs.com/docs/stable/transaction-retry-error-reference, read 11/27/26 | observed |
| Cross-range commits use parallel commits; a transaction meeting a pending write intent waits in a queue or is aborted with a serialization error; default reads "always return data that is correct and up-to-date" | https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer, Transaction Layer, read 11/27/26 | observed |
| Clock skew beyond the bound can violate single-key linearizability | same page, read 11/27/26 | observed |
| Max offset defaults to 500 ms; a node out of sync with at least half the others shuts down; vMotion can suspend a VM so it "momentarily run[s] with a stale clock" and serves stale reads; `server.clock.forward_jump_check_enabled` alerts on a forward jump after the fact; `--clock-device` with a PTP clock protects against vMotion; monitor `clock_offset_meannanos` against 80% | https://docs.cockroachlabs.com/docs/stable/operational-faqs, Operational FAQs, read 11/27/26 | observed |
| `ON CONFLICT ... DO NOTHING` leaves a conflicting row unchanged and inserts the rest; a `UNIQUE` conflict without `ON CONFLICT` returns an error | https://docs.cockroachlabs.com/docs/stable/insert, read 11/27/26 | observed |
| A conflict on a constraint other than the `ON CONFLICT` target (the primary key, when it names `url_hash`) is still a duplicate key error, and `RETURNING` is empty on a skip | the INSERT page doesn't cover either; PostgreSQL semantics from memory; the read-back makes the Create Path independent of both; Task 4 tests them when a database URL is supplied | assumed |
| A unique secondary index is maintained in the inserting transaction | none read this session; follows from serializable transactions writing the index key as part of the row write; Task 4 tests a concurrent insert when a database URL is supplied | assumed |
| Bounded-staleness reads (the rejected stale-read alternative): single-statement, no index join, serve local replicas during partitions; `nearest_only` errors when no nearby replica can serve | https://docs.cockroachlabs.com/docs/stable/follower-reads, Follower Reads, read 11/27/26; `concepts/follower-reads.md:38`, `:50` | observed |
| Syntax `with_max_staleness(INTERVAL, [nearest_only])`; historical reads only within the GC window | https://docs.cockroachlabs.com/docs/stable/as-of-system-time, read 11/27/26 | observed |
| A stale read would serve hits during a range's quorum loss | the follower-reads page says partitions, not quorum loss; a replica cut off from its quorum is that case | inferred |
| From 24.3 one CockroachDB Software License; Free is for combined revenue under $10M and is throttled to 5 concurrent open SQL transactions after 7 days without telemetry; Enterprise "never throttles" and may disable telemetry | https://docs.cockroachlabs.com/docs/stable/licensing-faqs, Licensing FAQs, read 11/27/26 | observed |
| `ThreadRng` is ChaCha12, reseeded from `SysRng` every 64 kB; rand 0.10.4 recommends `SysRng` "for all secret generation where VM snapshots may be used" | https://docs.rs/rand/latest/rand/rngs/struct.ThreadRng.html, read 11/27/26 | observed |
| `SysRng` (feature `sys_rng`) implements `TryRng` and `TryCryptoRng` with error type `SysError` | https://docs.rs/rand/latest/rand/rngs/struct.SysRng.html, read 11/27/26 | observed |
| `rand::TryCryptoRng` is re-exported at the crate root, as the sketch writes it | none read; from memory of rand 0.9's re-exports; Task 3 compiles it | assumed |
| A restored snapshot replays `ThreadRng` output, so its codes collide with codes already issued | inferred from the rand page's snapshot warning and the primary key on `code` | inferred |
| Rejection sampling a byte into 62 symbols gives each symbol probability 1/62 | rejecting bytes >= 248 = 4 x 62 and taking the rest mod 62 leaves 4 bytes per symbol | inferred |
| The `url` crate (2.5.9) follows the WHATWG URL Standard, drops default ports, serializes an empty path as `/` and percent-encodes queries | https://docs.rs/url/latest/url/struct.Url.html, read 11/27/26 | observed |
| Amendment A2: for http and https the authority ends at the first `/`, `?`, `#` or `\`, so a `\` after the host starts the path and the path keeps its case; a normalized form holding an ASCII control byte (0x00 to 0x1F, or 0x7F) is not an absolute http or https URL and create rejects it with INVALID_ARGUMENT | `design-doc/url-shortener/requirement.md:61`, `:63`, `:65` | observed |
| Amendment A3: the core engine (LLD1) also implements the resolve path (Task 5), parsing the short URL, the per-node cache of hits, the strong read under its deadline and the per-node strong-read limit, over the same `LinkStore` boundary as create, built and tested in-process against no live store (Amendment A1) | `design-doc/url-shortener/requirement.md:67`, `:69` | observed |
| Before A3 the engine was the Normalizer and the create protocol only, so the RFC's "first half" and "second half" of LLD1 and Task 5's dependency on the CockroachDB store (Task 4) no longer held; Task 5 now builds on Task 1's in-memory `LinkStore` and `Engine` | `design-doc/url-shortener/design.md` at commit `fda0969`, Normalizer, Create Path and Work Breakdown; `design-doc/url-shortener/impl.md:5`, `:242`; `src/url-shortener/src/lib.rs:1`, `src/url-shortener/src/store.rs` (`MemStore`, `url_by_code`) | observed |
| The strong-read limit is a rate, not a concurrency cap: its floor is stated in reads a second, and a concurrency cap sheds nothing while the store is fast, so a flood past NFR13 would reach the store and slow creates; the 45 ms deadline bounds a rate limit's reads in flight at rate x 0.045 s, about 256 at 5,700 a second | Miss load floor (Estimates, Appendix Read limit); Little's law on the deadline | inferred |
| The engine, not the store, times the 45 ms deadline, by racing each read against an injected timer and dropping it when the timer wins: in-process tests run against no live store (A3), so a store-side statement timeout can't be what they check, and the create path's way, a `Clock` read only between store calls with a hung call bounded by the store client's own timeout, would let a stalled read answer when the client gives up rather than at 45 ms | Amendment A3; `design-doc/url-shortener/impl.md:156`; `Clock` has only `now()` in `src/url-shortener/src/create.rs:17` | inferred |
| A dropped strong read leaves the CockroachDB store client usable for the next call | none; Task 4's to test when a database URL is supplied | assumed |
| `moka` 0.12.16's `try_get_with` returns `Result<V, Arc<E>>` and inserts nothing on `Err`; `optionally_get_with` inserts nothing on `None`; concurrent calls on one absent key coalesce into one evaluation of `init`. The docs say neither what a waiting caller receives when `init` returns `Err` or `None` nor what happens when the evaluating caller is dropped (they say a panicking `init` restarts one of the remaining ones) | https://docs.rs/moka/latest/moka/future/struct.Cache.html, read 11/27/26 | observed |
| A coalesced miss could break NFR9: a resolve whose read began before a create committed shares its empty result with a resolve that joined after the create returned. A caller that joined a load (its own `init` never ran) and got no row reads again, so each NOT_FOUND comes from a read that began after the call answering it; each call still costs at most one store read, so Estimates' store-read rate holds, and the re-read is under the same per-node limit. The loader's read is timed by its starter's deadline inside `init`, and a joiner arrived later, so a joined wait ends before the joiner's own 45 ms | A3.1-3; the moka row above; Resolve Path steps 1 and 3 | inferred |
| Whether moka hands a waiting caller another evaluation when the evaluating caller is dropped, as on a client cancel | not in the docs (row above); Task 5's joined-miss tests drive it | assumed |
| The crate splits `InsertError { CodeTaken, Store(StoreError) }` from `StoreError { Retryable, Timeout, Unavailable }`, so only `insert` can report a taken code; `url_by_code` returns `Result<Option<NormalizedUrl>, StoreError>` | `src/url-shortener/src/store.rs:37` to `:40`, `:73`, `:97` | observed |
| A code shorter than 9 is confirmed never issued, so its NOT_FOUND without a store read meets FR7 and NFR12; only a 9-character code needs the strong read | Code Generator draws exactly 9 characters; `Code([u8; 9])` in `src/url-shortener/src/code.rs:18`; API's parse rule | inferred |
| `url` 2.5.9 reads a `\` after the host as the path's start (`http://A.COM\Path?Q#F` parses to host `a.com`, path `/Path`; `http://short.ly\@evil.example/` to host `short.ly`), percent-decodes the host (`http://sh%6Frt.ly/x` to `short.ly`), strips tab, CR and LF (`http://exa\tmple.com/` to `example.com`) and percent-encodes NUL, DEL and ESC, accepting every one of these inputs | a scratch `url = "=2.5.9"` probe of `Url::parse`, `cargo run --offline` with rustc 1.99.0, run 11/27/26; matches the R1-1 and R2-1 probes in `design-doc/url-shortener/impl-review.md:76`, `:101` | observed |
| `url` 2.5.9 also repairs a missing or malformed `//`: `https:A.com/Path`, `https:/A.com/Path`, `http:\\A.com\Path`, `http:/\A.com/x`, `http:///A.com/x` and `http://\A.com/x` each parse standalone to host `a.com`, where the amended split finds no authority in the first four and an empty one in the last two; joined to `https://short.ly/abc`, `https:A.com/Path` and `https:/A.com/Path` land on host `short.ly`, while every input with `//` and a non-empty split host (`https://A.com\Path`, `http://short.ly@evil.example/`, `http://sh%6Frt.ly/x`, `http://u@A.com:80/x`, `http://[::1]/x`) joins, against an http or an https base, to the host `Url::parse` gives it alone; `http://`, `http://:80/x` and `http://@/x` fail with `EmptyHost` | a scratch `url = "=2.5.9"` probe of `Url::parse` and `Url::join` beside a hand-written A2 split, `cargo run --offline` with rustc 1.99.0, run 11/27/26 | observed |
| An http or https URI is the scheme, `://` and an authority (`http-URI = "http" "://" authority path-abempty [ "?" query ]`, likewise https); "A sender MUST NOT generate an "http" URI with an empty host identifier. A recipient that processes such a URI reference MUST reject it as invalid." | RFC 9110, 4.2.1 and 4.2.2, https://www.rfc-editor.org/rfc/rfc9110.html, read 11/27/26 | observed |
| With the amended split, the authority the Normalizer lowercases ends where `url`'s does on a `\`. A form with no split host is not an absolute http or https URL (RFC 9110 row), and `url` would repair it into a host the split never lowercases and a client resolving it against the short URL's page may land on the service's own domain, so validation rejects it as `Unparseable`. Among accepted forms the split and `url` can still read the host differently, for example a percent-encoded host stored as `sh%6frt.ly` and read by `url` as `short.ly`, since FR4 gives percent-encoding no rule; with `//` present, `url`'s host is the one a client lands on, standalone or joined, so the own-domain check reads it. A control byte in the stored form would be handed back raw by resolve (FR2) while `url` accepted a repaired copy, so the control-byte check precedes the parse | the four rows above, FR2, FR4, FR5 | inferred |
| RFC 3986: scheme and host are case-insensitive and normalize to lowercase (6.2.2.1); an empty path normalizes to `/` and a default port is dropped (6.2.3); only scheme convention makes `/a` and `/a/` equivalent (6.2.4); Appendix B's split regex | https://www.rfc-editor.org/rfc/rfc3986, read 11/27/26 | observed |
| FR4's trailing-slash removal merges paths RFC 3986 treats as different; the user accepted this | interview 5.2, F7; RFC 3986 6.2.4 | observed |
| INVALID_ARGUMENT, NOT_FOUND and UNAVAILABLE semantics; UNAVAILABLE is "most likely a transient condition" fixed by retrying with backoff | https://grpc.io/docs/guides/status-codes/, read 11/27/26 | observed |
| `RetryInfo.retry_delay` and `BadRequest.FieldViolation` | https://github.com/googleapis/googleapis/blob/master/google/rpc/error_details.proto, read 11/27/26 from the master branch, not pinned to a commit | observed |
| 1 s retry delay and the 45 ms resolve / 150 ms create deadlines | design starting values, untuned: tuning needs a live store, out of scope by Amendment 11/27/26 | assumed |
| `tonic` 0.14.9 has `tls_config(ServerTlsConfig)`, `max_connection_age`, `concurrency_limit_per_connection`, `load_shed` | https://docs.rs/tonic/latest/tonic/transport/struct.Server.html, read 11/27/26 | observed |
| `moka` 0.12.16 uses TinyLFU admission and LRU eviction, bounds by weighted size, and coalesces concurrent `get_with` / `try_get_with` loads of one key | https://docs.rs/moka/latest/moka/, https://docs.rs/moka/latest/moka/future/struct.Cache.html, read 11/27/26 | observed |
| A plain `async fn` in a `Send + Sync` trait gives a generic caller no `Send` bound: a `Send`-requiring caller fails with "future cannot be sent between threads safely"; declaring `-> impl Future<Output = ...> + Send` compiles, and an impl may still write `async fn` | rustc 1.99.0 `--edition 2024` on two scratch probes of the sketch's shape, run 11/27/26 | observed |
| A trait whose methods return `impl Future` can't be used as a `dyn` object | none read; Rust 1.75 release notes from memory | assumed |
| DynamoDB `TransactWriteItems` is all-or-nothing over up to 100 items with conditions; each transactional write costs two underlying writes; strongly consistent reads reflect all prior successful writes; eventually consistent reads cost half | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html, read 11/27/26 | observed |
| A Cassandra lightweight transaction is linearizable within one partition only | none read; from memory | assumed |
| A sharded Postgres unique index covers only its own shard | none read; from memory of Citus's rule that unique constraints include the distribution column | assumed |
| Per-node service and store throughput at NFR3's peak; 50,000 TLS calls/s per service node, 12 nodes; 21, 7 a zone, leave 13 after a zone and a node fail | none; kept unmeasured by Amendment 11/27/26 (Q2); the 21 follows from 12 by the Service line in the Appendix | assumed |
| A 16 GiB per-node cache at 300 B an entry holds 57.3 million links, 0.031% of NFR6 | 16 GiB and 300 B (9 B code, 200 B URL, about 90 B of `moka` overhead) are none; unmeasured, as Amendment 11/27/26 keeps the per-node figures | assumed |
| One store-node failure costs at most 3.3 s of resolve outage, 1.3% of the budget | t x (1/n) x (1 - h) with n = 3 (minimum for replication factor 3), h = 0, t = 10 s; "a few seconds" from the Replication Layer page; t is none: timing it needs a live cluster, out of scope by Amendment 11/27/26 | assumed |
| A range that loses quorum has lost two replicas, a second failure beyond NFR8's single node | Replication Layer: 3 replicas tolerate one failure | inferred |
| CockroachDB exposes an unavailable-range count and certificate expiry metrics | none read; from memory; operating the store is out of scope by Amendment 11/27/26 | assumed |
| An NLB target that turns unhealthy gets a TCP RST on its client connections unless the balancer fails open; interval 5 to 300 s (default 30), unhealthy threshold 2 to 10 (default 2), timeout 2 to 120 s; checks are HTTP, HTTPS or TCP, not gRPC; when every target fails, the balancer fails open to all; an `unhealthy.draining` target keeps its existing connections for a grace period | https://docs.aws.amazon.com/elasticloadbalancing/latest/network/target-group-health-checks.html, Health checks for Network Load Balancer target groups, read 11/27/26 | observed |
| `target_group_health.unhealthy_state_routing.minimum_healthy_targets.percentage` (default off): below it the balancer sends traffic "to all targets, including unhealthy targets"; with cross-zone load balancing on, the threshold applies to all targets in all zones; `target_health_state.unhealthy.connection_termination.enabled` defaults to true, and `draining_interval_seconds` (default 0) can be set only when termination is off; `unhealthy_state_routing.minimum_healthy_targets.count` takes 1 to the number of targets (default 1) and routes to all "if the number of healthy targets is below this value"; a percentage is calculated "based on the total number of targets that are registered"; with both a count and a percentage set, either breach acts; a DNS failover threshold, if set beside a routing one, must be at least as high | https://docs.aws.amazon.com/elasticloadbalancing/latest/network/load-balancer-target-groups.html, Target groups for your Network Load Balancers, attributes and Target group health, read 11/27/26 | observed |
| HTTP/2 keeps a client on one connection, and a hung node can't send the close that `max_connection_age` asks for | `max_connection_age` is a setting of the `tonic` `Server` (row above), so the node's own runtime enforces it; HTTP/2 multiplexes calls on one connection | inferred |
| A hung node costs at most 1.25 s, 0.48% of the budget, room for 207 a month; a store-wedged node the same; left in rotation, a wedged node spends the budget in 8.6 hours at h = 0.9, and one that loses a zone's leaseholders in 26 | 15 s x 1/12 x 1; 15 s from 5 s x 2 checks + 2 s timeout, rounded up, or 5 s of failed reads + 5 s x 2 checks; 1/12 is a node's share with 12 left at the floor (1/21 with all up); h assumed; leases spread evenly over three zones, so one zone's are 1/3 of a node's uncached reads, assumed from memory of CockroachDB's lease rebalancing; t is none: timing it under load needs a live cluster, out of scope by Amendment 11/27/26 | assumed |
| A health port that fails when all of a node's strong reads in 5 s failed ejects a store-wedged node, not one that loses a single range (its reads spread over ranges by random codes), and a store-wide fault ejects at most 9 of 21 before the routing floor of 12 sends traffic to all, while a zone's loss plus one or two sick nodes leaves the floor unbroken, so those nodes still get their reset; the floor is a count, so the lost zone's registered targets don't move it, and it is the peak's node count, so it moves if the per-node rate proves different and the fleet is resized | the store-reads rule, the routing-failover row and the Service and Floor lines in the Appendix; Kubernetes warns that liveness probes done wrong "can lead to cascading failures" and that readiness, not liveness, checks back ends, so the liveness probe stays store-free | inferred |
| The kubelet restarts a container that fails its liveness probe `failureThreshold` times (default 3, `timeoutSeconds` default 1 s, `periodSeconds` default 10 s); a probe-level `terminationGracePeriodSeconds` overrides the pod's | https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/, read 11/27/26 | observed |
| A node can't tell an uncached hit from a miss before the strong read, so both share the strong-read limit, which needs at least 68,000 / 12 = 5,667 reads a second per node at peak | no filter can be current (Alternatives); Store reads row; 12 nodes assumed | assumed |
| A new create costs three range reads: an empty `url_hash` index read in phase 1, then an index read and a primary-key read for `url` in phase 3 | the schema's index holds `url_hash` and the primary key only, so reading `url` by hash joins back to the row; Task 4 confirms with `EXPLAIN` when a database URL is supplied | inferred |
| A node certificate reloads "without restarting the node by issuing a `SIGHUP` signal to the `cockroach` process"; client certificate rotation "is application-specific and may require restarting the client" | https://docs.cockroachlabs.com/docs/stable/rotate-certificates, Rotate Security Certificates, read 11/27/26 | observed |
| With `--clock-device` and a PTP clock, "you should not enable server.clock.forward_jump_check_enabled because forward jumps will be expected and harmless" | https://docs.cockroachlabs.com/docs/stable/operational-faqs, Operational FAQs, read 11/27/26 | observed |
| Service certificates, the store client certificate among them, rotate by rolling restart; stateless nodes lose only their cache | inferred from the Serving Tier's stateless nodes and the rotate-certificates row; whether `tonic` or the SQL client reloads certificates in place was not read | inferred |

## Revision log

- R0: first draft.
- R1: answered R1-1 to R1-11, all accepted: keyed-hash alternative and Open Question 6; stale-read tier dropped for strong reads only, with failover arithmetic; `Send` futures in `LinkStore`; clock condition to Open Question 5 with Task 8 mitigations; license and certificate failure modes; cache and serving-tier estimate; storage nodes at 70% fill; INSERT evidence relabeled; phase 3 compares URLs; hash saving 74.5 TB; `SysRng` generator.
- R2: answered R2-1 to R2-5, all accepted: balancer reset and liveness restart for a hung node, its window in Estimates and the wedged-store node as a gap and a third Overview condition; strong-read limit shared by uncached hits, with its floor; forward-jump check only without PTP; store certificates reload on `SIGHUP`; three range reads per new create; Normalizer steps folded and two minor rivals moved to the Appendix for the budget.
- R3: answered R3-1 and R3-2, both accepted: the health port also fails when all a node's strong reads of 5 s failed at the store, with a random-code read each second, and a 66% routing-failover floor across zones caps a store-wide fault at 6 of 18 ejected; the wedge is counted in Estimates (15 s, 1.25 s) with its 8.6-hour cost if left in; the Overview's third condition narrows to a partial wedge; Task 8 keeps connection termination on with no unhealthy-draining grace; cuts for the budget.
- R4: answered R4-1 and R4-2, both accepted: the serving fleet grows to 21, 7 a zone, so a zone and a node down leave 13; the routing-failover floor becomes a count of 12 healthy, not a percentage of registered targets, with DNS failover off; hang and wedge costs read "at most 1/12"; the partial wedge's 26-hour cost is in Estimates; cuts for the budget.
- editorial: adopted
- A1.1: amended for Amendment 11/27/26. Scope: Out of Scope adds the storage cluster's provisioning, configuration, deployment, load testing, operation, license and live wiring, with the schema, `LinkStore` and URL-gated integration tests in; Overview says the operator runs the cluster; Data model's con, the clock and license failure modes and the Resolve Path deadline point to Out of Scope; Work Breakdown Task 4 loses the local cluster and the license blocker, the load test is removed, and Deployment (now Task 7) keeps only its service-side settings, blocked on the external cluster. NFR2: Estimates' request rates count repeat creates inside NFR2. Decisions: Open Questions 1 to 8 closed, their surviving consequences moved to Estimates (URL size, growth past NFR6, hit rate), the Overview's conditions, Normalizer (FR4 edge cases), Alternatives (keyed hash ruled out by C6, shared cache) and Metrics (NFR4 at the service node); Problem Statement's keyed-hash clause; one new Open Question on whether deploying the service stays in scope. References: the Licensing FAQs line. Evidence: a row for the amendment, and the rows that named Task 7, Task 8 or Task 4's local cluster. FR and NFR rows unchanged. Words 3,971 of 4,000.
- A1.2: answered A1.1-1 to A1.1-3, all accepted. Out of Scope adds deploying the service tier with the settings NFR10 assumes of its deployer; Open Questions removed; Work Breakdown drops Task 7 and names the health port in Task 6; Overview names the deployer; Data model cites NFR2; Failure Modes attributes the balancer, service certificate rotation, telemetry tracking and store certificate reload to the deployer or the cluster's operator; Metrics splits the operator's store-side signals from the service's; Evidence's amendment row carries the service-tier clause and the old Q3. FR and NFR rows unchanged. Words 3,934 of 4,000.
- diagram: embedded (Mermaid, from diagrams/architecture.md)
- diagram: legend fitted to budget. Overview only: the lead sentence and the legend bullets after the Mermaid block are rewritten, dropping the NFR7, NFR9, NFR10 and NFR12 claims, the read-back rule and the schema mapping that the Overview, Data model and Create Path already state; the Mermaid block is unchanged. Words 3,965 of 4,000.
- A2.1: amended for Amendment A2. Normalizer only: the split ends the authority at `\` too, with `http://A.com\Path` to `http://a.com\Path` as its example; validation adds the control-byte check, before the `url` parse, and names `url`'s host as the one the own-domain check reads; the parser sentence says it repairs control bytes; the `InvalidUrl` sketch maps a control byte to `Unparseable`, the variant for a form that isn't an absolute URL. Evidence: rows for the amendment, a `url` 2.5.9 probe and the split's agreement with it. FR and NFR rows unchanged, since A2 adds sentences rather than rewording them. Words 3,998 of 4,000.
- A2.2: answered A2.1-1, accepted. Normalizer: validation requires a non-empty host from the split, before the `url` parse, and the parser sentence names the missing `//` that `url` repairs; the `InvalidUrl` sketch maps no split host to `Unparseable`; wording cut in the split and validation sentences to fit. Evidence: rows for a `url` 2.5.9 parse-and-join probe and RFC 9110's http and https URI syntax; the split row restated. FR and NFR rows unchanged. Words 4,000 of 4,000.
- A3.1: amended for Amendment A3. Normalizer and Create Path: their lead sentences no longer call them the two halves of the core engine (LLD1). Resolve Path: the engine runs it, parsing as API says, over create's `LinkStore`; NOT_FOUND only from a strong read is narrowed to a 9-character code, since API already answers a shorter code NOT_FOUND without a read and the engine now does both; FR7 moves from the strong-read step to the lead; the deadline is timed by the engine; the strong-read limit is a per-node rate limit, the unit its floor is in; Pros reworded. Work Breakdown: Task 5 adds parsing, runs over the in-memory `LinkStore`, cites FR6 and LLD1, and depends on Task 1, not Task 4. Evidence: rows for the amendment, what it falsified, the rate limit, the engine-timed deadline and the short-code NOT_FOUND. Budget: the approved text stood at 4,049 before A3, after commit fda0969's Chosen lines, so these cuts restore it: the three Chosen lines shortened toward rfc-spec's "in a few words" (Alternatives Considered, all three groups; the resolve line drops "the only source of NOT_FOUND", which the short-code rule contradicts); Overview's diagram lead-in and Placement legend; Failure Modes' lead sentence and the clock bullet's "Amendment 11/27/26 accepts this condition", which the Overview states; the Metrics hit-rate clause; Task 4's "and are skipped otherwise", which "run only when" carries. FR and NFR rows unchanged. Words 3,998 of 4,000.
- A3.2: answered A3.1-1 to A3.1-5, all accepted. Overview: the leaseholder clause "which alone may answer NOT_FOUND" dropped, since the Resolve Path lead states the narrowed rule. API: Resolve's NOT_FOUND-after-a-strong-read rule names a 9-character code. Resolve Path: step 1 makes a caller that joined another's load re-read on no row, so each NOT_FOUND comes from a read begun after its call (NFR9); step 3 races each read against an injected timer, 45 ms from the call's start, and drops it on expiry; Miss load's floor sentence reworded. Serving Tier: the sketch splits `InsertError { CodeTaken, Store(StoreError) }` from `StoreError`, as the crate does, and the `Send` sentence loses its `async fn` impl clause. Work Breakdown: Task 5 names its tests (a stalled or failing read, a joined miss, shedding). Budget cuts: Overview's "The RFC defines the schema and the store client", which Out of Scope states; Estimates' lead loses its reason clause, which Out of Scope carries, and the Availability budget bullet its "78 store failovers or 207 node hangs a month", which the Appendix computes. Evidence: the engine-timed row restated with the race, and rows for a dropped read's store client, moka's coalescing docs, the joined-miss window and its fix, moka on a dropped evaluator, and the crate's `InsertError` split. FR and NFR rows unchanged. Words 3,999 of 4,000.

## Objection responses

### Round 1

- **R1-1 | accepted.** The premise was wrong: NFR14 bars computing a code "without calling the service", which a keyed HMAC meets while its key is secret. Problem Statement now rests random codes on C6's decision and names the keyed route; Code Generator says why it loses; Alternatives adds "Keyed hash with probing" steel-manned (one key, one conditional insert, no index, no two-range commit, any store with per-key CAS) and killed by the unretirable secret: NFR11 forbids reissue and FR3 needs every key ever used to find old URLs. Open Question 6 puts C6's scope to the user, since C6's text weighed only the unkeyed form. The Evidence row is relabeled. The bar-raiser's 74 TB saving for this rival is the hash-index figure from R1-10; dropping the `url_hash` column and index saves 123 B a link, 67.3 TB (Appendix).
- **R1-2 | accepted.** The tier had no derived reason. Estimates now shows the failover arithmetic at the worst case (n = 3, h = 0, t = 10 s assumed): 3.3 s per store-node failure, 1.3% of 259 s, room for 78 a month. The stale-read step, its 10 ms deadline, the Stale read term and Open Question 5 (GC window) are gone; Resolve Path is cache then strong read; "Stale read before the strong read" moves to Alternatives with its real advantage (quorum-loss hits) and its cost (20,000 reads/s for NFR13's misses, a second failure outside NFR8). Failure Modes now states quorum loss as a double fault with its detection.
- **R1-3 | accepted.** Probed with rustc 1.99.0: the plain `async fn` shape fails as the bar-raiser found, and `fn ... -> impl Future<Output = ...> + Send` compiles with an `async fn` impl. The sketch uses that form, drops `url_stale`, and the Evidence row records both probes.
- **R1-4 | accepted.** Overview no longer qualifies NFR9 on its own authority: the clock condition is Open Question 5 with `Current design: assumed`. Failure Modes says the offset metric catches drift, not a pause, and the forward-jump check reports only after the window; Task 8 adopts the FAQ's mitigations (no live migration on store hosts, or `--clock-device` with PTP). Read the Operational FAQ this session to cite them.
- **R1-5 | accepted.** Failure Modes adds license throttling (Free tier: 5 concurrent SQL transactions after 7 days without telemetry; Enterprise never throttles; telemetry age tracked) and certificate expiry (rolling restart rotation, expiry metric per node). Licensing FAQ re-read.
- **R1-6 | accepted.** Estimates adds the cache and serving-tier bullet: 16 GiB at 300 B an entry is 57 million links, 0.031% of NFR6, so h = 0.9 needs that share to draw 90% of resolves; 50,000 calls/s per node gives 12 service nodes, 18 with a zone down. All assumed; Task 7 measures, Task 8 sizes.
- **R1-7 | accepted.** 19.02 rounds to 20 at the ceiling; nodes are now planned at an assumed 70% fill for the checklist's free-disk advice: 28 by year 5, 6 by year 1, 159 at the cap.
- **R1-8 | accepted.** The INSERT row now holds only what the page says (re-read 11/27/26); the non-target conflict claim merged into the assumed row that Task 4 tests.
- **R1-9 | accepted.** Phase 3 compares `url` and fails closed on a mismatch, as phase 1 does.
- **R1-10 | accepted.** 74.5 TB, net of the row's hash column, in Estimates and the Appendix.
- **R1-11 | accepted.** Stronger than a clause: a restored snapshot replays `ThreadRng` into codes that all collide, so a create could burn its 5 retries. The generator now reads `SysRng` directly (one OS call per create, at most 5,787/s), fallible, mapped to UNAVAILABLE, with rejection sampling in place of `Alphanumeric`.

### Round 2

- **R2-1 | accepted.** "The health check drops it, clients reconnect" didn't hold for a hung node. Failure Modes now names what ends its connections: the balancer probes a health port each node's runtime answers without the store, every 5 s, and after 2 failures resets the node's client connections, which the NLB page (read 11/27/26) documents as a TCP RST; a liveness probe then restarts the node. Estimates counts the window like a store failover: an assumed 15 s (5 s x 2 checks + 2 s timeout, rounded up) x 1/12 = 1.25 s, 0.48% of 259 s, 207 a month. A node whose runtime answers while its store connections are wedged is stated as a gap, because a store-reading check would eject every node when the store slows, and the Overview names it as a third condition. Task 8 and the per-node UNAVAILABLE metric carry it. Failure question on the new path: a busy node isn't ejected, since the probe needs two 2 s timeouts in a row from a runtime that `load_shed` keeps answering; if every node fails at once, the NLB fails open rather than dropping all; and the reset sends 1/12 of clients to reconnect, a TLS handshake each, onto nodes sized with a zone's headroom (18 for 12).
- **R2-2 | accepted.** Resolve Path's Miss load now says the limit protects cached hits and creates only, that uncached hits share it with misses, and that its floor is the peak's 68,000 store reads at h = 0.9, about 5,700 a second per node of 12 (Appendix). Failure Modes says the shedding takes uncached hits with it.
- **R2-3 | accepted.** The clock bullet ties the forward-jump check to the no-live-migration route and says it stays off on the PTP route, as the Operational FAQ (re-read 11/27/26) advises; the metric line reads "without PTP".
- **R2-4 | accepted.** Store node certificates reload on `SIGHUP` without a restart (Rotate Security Certificates, read 11/27/26); the service's SQL client certificate rotates with the service's rolling restart, since the page leaves client rotation to the application.
- **R2-5 | accepted.** Four was one too many for a new create: phase 1's index read finds nothing, so there is no row to join. Create Path Cons now say three range reads (an empty index read, then the read-back's index and row reads), and Open Question 3 says a repeat create costs an index read and a row read. `STORING (url)` was not taken: it would add 200 B x 182.5e9 x 3 = 109.5 TB at the assumed URL size.
- **Budget.** The answers added about 210 words against a 3,997-word draft. Cuts: the Normalizer's five steps folded into one sentence, since FR4 is in the table verbatim; the unkeyed hash and the base-62 counter moved to the Appendix as minor variants of the keyed rivals, as the spec allows; repetition trimmed in Data model, Code Generator, Resolve Path, Serving Tier, the clock bullet and the Example.

### Round 3

- **R3-1 | accepted, by adopting the node-local check.** The old kill reason contradicted the NLB row, as the objection says, and restating it would have left a gap that spends the month's budget in 8.6 hours (1/12 x 0.1 of resolves; 259 s x 120 = 31,080 s) with nothing to bound it. The staggered-ejection cost the objection names is real, and the balancer has a documented answer to it: the target group's routing-failover floor (`unhealthy_state_routing.minimum_healthy_targets.percentage`, read 11/27/26 on the NLB target groups page) sends traffic to all targets, unhealthy ones included, once the healthy share falls below it, and with cross-zone load balancing on it counts all zones' targets. Failure Modes now: the health port, still answered from memory, also fails once all of the node's strong reads of the last 5 s failed at the store, with a random-code read each second so an idle or ejected node still has a signal and comes back when reads succeed. A NOT_FOUND counts as an answer and a locally shed read doesn't count. A wedged node leaves within 15 s (5 s plus 2 checks at 5 s), counted in Estimates beside the hang at 1.25 s, 0.48%, and the Estimates bullet now carries the 8.6-hour cost of leaving it in. A store-wide fault trips nodes up to a check apart, but at 66% (12 of 18 hold, 11 fail open) at most 6 are ejected, the same count as a zone's loss, and 12 x 50,000 = 600,000/s carries the 590,000/s peak (Appendix). The remaining gap is narrower and is now the Overview's third condition: a node whose store reads fail only in part, such as a path to one zone's leaseholders, stays in rotation. Failure question on the new path: a client can't trip it, since misses are answered reads and a flood is shed locally or slows every node at once, which the floor caps; one range's lease move doesn't trip it, because random codes spread each node's reads over every range; a zone's loss leaves 12 healthy and doesn't fail open; a zone loss together with a store-wide fault does fail open to the dead zone's targets too, a double fault whose new connections there fail and retry. The cost the design now pays: a store-wide fault resets up to a third of the client connections, a TLS handshake each onto the 12 left, before the floor engages; `max_connection_age` rebalances them afterwards. Task 8 sets the floor, cross-zone routing and a timed wedge.
- **R3-2 | accepted.** Task 8 now keeps connection termination on with no unhealthy-draining grace. The target groups page (read 11/27/26) shows that is the default: `target_health_state.unhealthy.connection_termination.enabled` defaults to true, and `draining_interval_seconds` defaults to 0 and can be set only when termination is off. The NLB Evidence row records the `unhealthy.draining` state, and a new row records these attributes.
- **Budget.** The answers added about 100 words to a 3,999-word draft. Cuts: the Background's list of how a long URL breaks, the diagram brief, the Normalizer's trailing-slash example (the Example section shows it), the Serving Tier's in-memory-store clause (Task 1 carries it), "Task 7 measures both" in Estimates (Open Question 2 and the Evidence row carry it), and wording in Estimates, the clock and certificate bullets, Create Path, Resolve Path, the Example and Open Question 2.

### Round 4

- **R4-1 | accepted, by removing the zero slack.** The objection holds: at 18 nodes the 66% floor sat exactly at the zone-down point, so a zone's loss plus one sick node engaged routing failover and fed the dead zone and the sick node new connections. Neither of the cheaper fixes is enough alone. Deregistering the lost zone's targets fixes only the denominator: 11 nodes still can't carry the 590,000/s peak (550,000/s), so the fleet had no capacity slack either, and that is the real defect. Lowering the floor at 18 nodes lets 7 go and leaves 11, the same shortfall. So the fleet grows to the smallest symmetric size that survives a zone and a node: 2k - 1 >= 12 gives 7 a zone, 21 nodes, 13 left, 650,000/s (Appendix, Service). The floor changes from a percentage to `unhealthy_state_routing.minimum_healthy_targets.count` = 12, which the target groups page (re-read 11/27/26) defines as an absolute count of healthy targets, with values 1 to the number of targets; a percentage is the one computed on registered targets, so with a count the lost zone's still-registered targets don't move the floor and nothing has to deregister them. Now a store-wide fault ejects at most 9 of 21 and 12 carry the peak; a zone's loss leaves 14, so one or two more sick nodes are reset as usual; only a zone's loss plus three more, or plus a store-wide fault, routes to all, a double fault. Task 8 sets 21 nodes, the count floor, and DNS failover off, since the page requires a DNS threshold set beside a routing one to be at least as high, and with cross-zone routing on a DNS failover adds nothing here. Estimates, Failure Modes, Task 8, the Appendix's Service, Node hang and Floor lines, and the Evidence rows for the serving tier, the NLB attributes, the hang and the floor are revised. The hang and wedge costs now read "at most 1/12": a node's share is 1/21 with all up, 1/14 with a zone down, and 1/12 only at the floor, so 1.25 s and 207 a month stay as worst cases. Failure question on the new path: no client can trip the floor, as in round 3; a store-wide fault now resets up to 9/21 = 43% of client connections onto 12 nodes before the floor engages, up from a third, a TLS handshake each, which `max_connection_age` rebalances afterwards; at 10x load nodes shed with `load_shed` and keep answering the health port, so they aren't ejected; the count must equal the peak's node count, so a Task 7 that measures a different per-node rate resizes both together, and a floor set above what a zone's loss leaves would fail open on every zone loss. The cost the design pays is 3 nodes, 17% more serving fleet than 18.
- **R4-2 | accepted.** The Availability budget bullet now carries the partial wedge's cost beside the full wedge's: a node that loses one zone's leaseholders fails about a third of its uncached reads, 1/12 x 0.1 x 1/3 = 1/360 of resolves, spending the 259 s in 93,240 s, about 26 hours (Appendix, Partial). The even spread of leases over three zones is assumed and labeled so in the Evidence row. As the objection says, with alerts out of scope nothing in the design bounds it; it stays the Overview's third condition.
- **Budget.** The answers added about 25 words to a 3,998-word draft. Cuts: the Resolve Path's con on the unmeasured hit rate, which the Overview and Open Question 2 carry; the Failure Modes floor sentence, whose arithmetic now lives in Estimates and the Appendix; wording in the liveness clause and the budget bullet. Measured 3,999 after.

### Amendment A1 check 1

- **A1.1-1 | accepted.** requirement.md:55 does put "deploying the service tier (its nodes, balancer and liveness settings)" out of scope, and A1.1 missed that clause. Open Question 1 and the Open Questions section are gone, since nothing else is open. Task 7 is removed from Work Breakdown, and a new Out of Scope bullet names the service tier's deployment with the settings NFR10's budget assumes of the deployer: 21 nodes, 7 a zone, a liveness restart, a balancer reset with no unhealthy-draining grace, routing to all only below 12 healthy across zones, DNS failover off. The two settings that lived only in Task 7 (no draining grace, DNS failover off) now sit in that bullet. Failure Modes' first bullet names the balancer as the deployer's, and service certificate rotation is the deployer's rolling restart; the Overview says a deployer runs the service fleet. The amendment's Evidence row now carries the service-tier clause. Traceability holds without Task 7: NFR1 is cited in Serving Tier, NFR10 in Serving Tier and Task 5, NFR15 in API, Serving Tier and Task 6. Failure question on the change: no mechanism is added or removed, only who owns the settings; the health port, its store check and the random-code probe stay in the service binary, now named in Task 6, so the 15 s ejection still needs only a balancer configured as the bullet says, and a deployer who doesn't configure it loses the hang and wedge bounds in Estimates, which the bullet ties to NFR10.
- **A1.1-2 | accepted.** Data model's create access pattern now reads "up to 5,787 a second (NFR2)", so NFR2 is cited between Proposed Solution and Work Breakdown again.
- **A1.1-3 | accepted.** The license bullet says the operator tracks telemetry age, the certificate bullet says the cluster's operator reloads store node certificates with `SIGHUP`, and Metrics splits into service-emitted lines (certificate expiry per service node among them) and one line for the cluster's operator, not emitted by the service: `clock_offset_meannanos`, forward clock jumps without PTP, and time since the store last sent telemetry.

### Amendment A2 check 1

- **A2.1-1 | accepted, with the first of the two routes.** The objection holds, and a rerun of its probe widened it: besides `https:A.com/Path`, `https:/A.com/Path` and `http:\\A.com\Path`, `url` 2.5.9 also finds host `a.com` in `http:/\A.com/x`, where the split finds no authority, and in `http:///A.com/x` and `http://\A.com/x`, where the split's authority is empty. RFC 9110 4.2.1 and 4.2.2, read this session, define an http or https URI as the scheme, `://` and an authority, and require a recipient to reject an empty host, so none of these is an absolute http or https URL and FR5 already rejects them; no brief question is needed. Validation now requires a non-empty host from the split, before the `url` parse, and the `InvalidUrl` sketch maps its absence to `Unparseable`, beside the control byte. The parser sentence names the missing `//` among what `url` repairs. The inferred Evidence row no longer calls the percent-encoded host the only disagreement: it states the rejection, gives the percent-encoded host as an example of what still differs, and rests the own-domain claim on the probe's joins, where every accepted input with `//` lands on the host `Url::parse` gives it. New rows carry the probe and RFC 9110.
- **Budget.** The answer added 10 words to 3,998. Cuts, all in the Normalizer: "removing one trailing `/`", which the `/a//` example already shows; "then" and "Amendment" in the validation sentence, where the split sentence names Amendment A2 in full; "no rule beyond FR4's" to "no extra rule"; "an empty path" to "empty paths". Measured 4,000 after.

### Amendment A3 check 1

- **A3.1-1 | accepted.** Both statements of the old rule are narrowed or gone. Overview drops "which alone may answer NOT_FOUND", since the Resolve Path lead states the rule for a 9-character code and the Overview's sentence still says resolves read the cache, then the leaseholder; API's Resolve bullet now reads "returns NOT_FOUND for a 9-character code only after a strong read finds no row (FR7)", so its next sentence, a shorter code answered NOT_FOUND without a read, no longer contradicts it. The guarantee is unchanged: a shorter code is confirmed never issued (Evidence, short-code row).
- **A3.1-2 | accepted.** The objection holds against the crate: create's deadline is a `Clock` read between store calls (impl.md:156, create.rs:17), and built that way a stalled strong read answers when the store client gives up. Step 3 now says the engine races each read against an injected timer, 45 ms from the call's start, and on expiry drops the read and answers UNAVAILABLE, never NOT_FOUND (NFR12), so the in-process test with a store that never answers can pass with a timer the test fires. That a dropped read leaves the CockroachDB client usable is Task 4's to test, recorded as an assumed Evidence row. Failure question: a retry storm of stalled reads now ends each at 45 ms instead of holding a pool slot until the client's timeout, so the strong-read pool drains at the deadline, about 256 reads in flight at the 5,700/s floor (Evidence, rate-limit row); nobody outside can choose to take this path except by slowing the store, which Failure Modes already answers. Create's own deadline is outside A3 and stays as approved.
- **A3.1-3 | accepted, with the first route.** moka's docs (read this session, 0.12.16) confirm the coalescing and that `try_get_with` returns the error in an `Arc`, which fits sharing it with waiters, but they do not say what a waiter receives on `Err` or `None`; the fix doesn't depend on it. Step 1 now has a caller that joined another's load and got no row read again, so every NOT_FOUND comes from a read that began after its own call, and NFR9's no-window claim holds without a residual risk. The deadline wording makes the joined wait safe: the loader's read is raced against its starter's deadline inside the load, and a joiner arrived later, so the shared result arrives before the joiner's 45 ms, and its re-read gets what remains. Failure question: each call still costs at most one store read (the starter's or its own re-read), so Estimates' 68,000 store reads a second and NFR13's 10,000 misses are unchanged, and a flood of one never-issued code costs what it would without coalescing, inside the per-node limit that sheds it. Whether moka hands a waiter another evaluation when the evaluating caller is dropped (a client cancel) is not in the docs; it is an assumed Evidence row that Task 5's joined-miss tests drive.
- **A3.1-4 | accepted.** The sketch now matches the crate: `insert` returns `InsertError { CodeTaken, Store(StoreError) }`, and `StoreError` is `Retryable, Timeout, Unavailable`, so `url_by_code` can't report a taken code (store.rs:73, :97, read this session).
- **A3.1-5 | accepted.** Task 5 names its tests: a stalled or failing read (which answers UNAVAILABLE, per step 3), a joined miss (which re-reads, per step 1) and shedding; the faulting store they need is the stalled or failing read. The never-cached test was left out of the row for the budget: step 1 states the rule (misses are never inserted), and the implementation plan carries the test.
- **Budget.** The answers added about 75 counted words to 3,998. Cuts: in the sections edited, the Overview's "The RFC defines the schema and the store client" (Out of Scope states it), the Miss load reason "since only the read tells them from misses" (the Pros states it), the `Send` sentence's impl clause, and wording in the new step 1, step 3 and Task 5 text; outside them, the Estimates lead's reason clause (Out of Scope carries the live cluster) and the Availability budget's "That fits 78 store failovers or 207 node hangs a month" (the Appendix's Failover and Node hang lines compute both). Measured 3,999 after.
