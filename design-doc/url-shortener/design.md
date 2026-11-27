# RFC: URL Shortener

**Status:** Draft · **Author:** @LambdaNotFound

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

People put links where text must be short or typed by hand: an SMS, a printed page, a QR code. Today they paste the long URL, which overflows the message, defeats typing and makes a dense QR code. No service in this repository shortens a URL, and nothing exists to migrate.

## Terminologies

| Term | Meaning |
| --- | --- |
| **Code** | The 9 letters and digits after the domain in a short URL (FR6). |
| **Normalized form** | A long URL after FR4's rules. Equality (FR9), storage and resolve all use it. |
| **Range** | A contiguous slice of CockroachDB's key space, replicated 3 ways by Raft. |
| **Leaseholder** | The one replica of a range that serves strong reads and proposes writes. |
| **Strong read** | A read at the leaseholder, which sees every committed write. |
| **Stale read** | A bounded-staleness read served by the nearest replica at a timestamp it can prove complete ([follower reads](../../concepts/follower-reads.md)). |

## Problem Statement

Any caller, with no account, must be able to turn a long URL into a short one and back, at 100 million creates and 10 billion resolves a day. Three things make it hard together. FR3 and NFR7 demand one code per URL even when nodes race, while NFR14 forces random codes, so the store holds two unique keys, URL and code, that no single partitioning puts on one partition. NFR9 and NFR12 forbid answering NOT_FOUND from anything but the authoritative copy, so caches can't absorb the misses that NFR13 adds. NFR10 asks resolves to outlive the write path.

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

- The browser-facing HTTP redirect and any web UI: browsers can't follow gRPC (C2 in the scoping record). A later HTTP front end calls resolve, and create returns the full short URL for it.
- Serving from more than one region (NFR1).
- User accounts, login and authentication (FR1).
- Custom aliases, which would clash with FR3.
- Editing, expiring, deleting or disabling a link, by users or operators (FR8).
- Abuse controls such as rate limiting. NFR13 still bounds the miss load.
- Operator and admin tooling, dashboards and alerts. The metrics that measure NFR4, NFR5 and NFR10 stay in scope.

## Estimates

The inputs are requirement rows, except the average URL size and per-pair overhead, which are assumed. The arithmetic is in the Appendix.

- **Request rates.** Creates peak at 5,787/s (NFR2), resolves at 580,000/s plus 10,000/s misses (NFR3, NFR13). The read path shapes the architecture; the write path needs a store that commits a few thousand two-key transactions a second.
- **Code space.** 62^9 = 1.35 × 10^16 codes, of which 1 in 74,176 is taken at NFR6's 182.5 billion links. A new code collides with probability 1.35 × 10^-5, about 0.08 retries a second at peak, so collisions are a retry, not a reason for a key-allocation service. A scanner at NFR13's 10,000 guesses a second then finds a live link about every 7.4 s, which NFR14 permits.
- **Storage (assumed).** At a 200-byte average URL and 50 bytes of overhead per key-value pair, a link costs 382 bytes across row and index: 69.7 TB at NFR6, 209 TB at 3 replicas. At CockroachDB's 10 TiB per-node ceiling that is at least 19 store nodes by year 5 and 4 by year 1, which kills a single-primary design. At FR5's 2,048-byte cap it would be 1.22 PB (Open Question 1).
- **URL index key.** Indexing a 32-byte SHA-256 of the normalized URL instead of the URL saves 92 TB of replicated index (assumed average).
- **Store reads.** With a per-node cache hit rate h, the store serves 580,000 × (1 − h) + 20,000 point reads a second at peak, each miss costing two reads: 600,000/s at h = 0, 78,000/s at h = 0.9. NFR3 gives no skew number, so h is Open Question 2 and Task 7 measures it.
- **Availability budget.** A 30-day month allows 4.32 minutes of resolve unavailability (NFR10). A leaseholder failover takes a few seconds, so hits can't wait it out: they read another replica.

## Proposed Solution

### Overview

This RFC defines a stateless Rust gRPC service over a 3-way replicated CockroachDB cluster in one region, where one `links` table, keyed by code with a unique index on the URL's hash, enforces one code per URL and one URL per code in the same transaction. Codes are 9 random characters from a CSPRNG. Resolves try a per-node cache, then a stale read at the nearest replica, then a strong read, because a found mapping is correct from any copy and only an absence needs the authority. A write-path outage then costs creates, not existing links.

Two conditions bound this: NFR9 holds only while CockroachDB's clocks stay within its 500 ms offset bound, and the store's read capacity at peak depends on a cache hit rate nobody has measured (Failure Modes, Open Question 2).

*Diagram: clients, an L4 load balancer passing TLS through, three or more Rust service nodes across availability zones, each with its cache and SQL pools, and a CockroachDB cluster of three or more nodes across three zones, showing code ranges and `url_hash` index ranges with three replicas and one leaseholder each. Label the arrows: create commits one transaction across a code range and an index range; resolve goes cache, then nearest replica, then leaseholder.*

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

- **Create** is idempotent by FR3: a retry after a lost reply returns the code the first attempt committed, so it needs no idempotency key. A rejected URL gets INVALID_ARGUMENT with a `google.rpc.BadRequest` field violation naming the failed rule (FR5).
- **Resolve** returns NOT_FOUND only after a strong read finds no row (FR7). A node that can't confirm returns UNAVAILABLE with `google.rpc.RetryInfo`, `retry_delay` 1 s by default (NFR12). Input other than `https://<domain>/` and up to 9 letters and digits gets INVALID_ARGUMENT. A code shorter than 9 gets NOT_FOUND without a store read, since every issued code is 9 long.
- Nothing lists, so nothing paginates.

### Data model and storage

Two access patterns shape storage: resolve reads a URL by code, at up to 600,000 a second, and create reads a code by URL, then inserts both mappings atomically, at up to 5,787 a second. Nothing updates or deletes (FR8), so every row is immutable.

Both lookups must be unique and both keys are random, so no partition key serves both. The store must commit a write across two partitions atomically (NFR7), keep it on more than one node before acknowledging (NFR8), serve reads that see every acknowledged write (NFR9), and split itself as data grows (NFR6). CockroachDB does all four: serializable transactions across ranges by default, Raft commits on a quorum of 3 replicas that tolerate one failure, leaseholder reads that return up-to-date data, and automatic range splits and rebalancing. It also serves bounded-staleness reads from any replica, which the Resolve Path uses for NFR10.

Sketch of the schema:

```sql
CREATE TABLE links (
  code     STRING(9) NOT NULL PRIMARY KEY,  -- random, so writes spread over ranges
  url_hash BYTES     NOT NULL,              -- SHA-256 of the normalized form
  url      STRING    NOT NULL,              -- normalized form (FR4), at most 2,048 bytes
  UNIQUE INDEX links_url_hash_key (url_hash)
);
```

The primary key holds NFR11: no second row takes a code. The unique index holds NFR7: no second row takes a URL. Both are checked in the insert's own transaction. `STRING` compares bytes, so codes stay case-sensitive (FR6). A SHA-256 collision between two URLs has probability about 10^-55 at NFR6, and the Create Path fails closed on one rather than merging them (FR9).

**Pros:** one statement carries both uniqueness rules, and the store owns replication, failover and rebalancing. **Cons:** every new create is a two-range distributed commit, and the cluster is a stateful system to run and upgrade. From version 24.3 CockroachDB ships under one license whose free tier needs revenue under $10 million and telemetry, an external dependency (Task 4).

### Normalizer

The Normalizer, the first half of the Rust core engine (LLD1), applies FR4 exactly and no further, since any extra rule would merge URLs that FR9 calls different:

1. Trim ASCII space, tab, CR and LF from both ends.
2. Split into scheme, authority, path, query and fragment with RFC 3986's Appendix B expression.
3. Lowercase the scheme and the host. Drop the port when it is 80 for `http` or 443 for `https`.
4. Remove one trailing `/` from the path, so `http://example.com/` becomes `http://example.com`.
5. Join the parts, keeping path case, query and fragment byte for byte.

Validation then runs on the result (FR5): the scheme is `http` or `https`, the authority holds a host, the whole is at most 2,048 bytes, the host is neither the service's domain nor a subdomain of it, and the result parses as an absolute URL under the `url` crate. The parser decides acceptance only: its serialization adds a `/` to an empty path and percent-encodes queries, which FR4 forbids.

Sketch of the types:

```rust
/// FR4's form; constructed only by `normalize`, so holding one proves FR5 passed.
pub struct NormalizedUrl(String);

pub enum InvalidUrl {           // each maps to one BadRequest description (FR5)
    NotAbsoluteHttp,
    TooLong { bytes: usize },   // measured after normalization
    OwnDomain,
    Unparseable,
}

pub fn normalize(raw: &str, own_domain: &Domain) -> Result<NormalizedUrl, InvalidUrl>;
```

### Code Generator

A hash of the URL would be computable from the URL (C6 in the scoping record), and a counter from its neighbors (NFR14). So a code is 9 characters drawn independently and uniformly from `a-z A-Z 0-9` by `rand`'s `Alphanumeric` distribution over `ThreadRng`, a ChaCha12 CSPRNG that reseeds from the OS every 64 kB. Fixed length 9 is the largest space FR6 allows, which minimizes guessing hits and collisions (Estimates).

Sketch:

```rust
pub struct Code([u8; 9]);  // ASCII alphanumeric, exactly 9 (FR6)

/// Synchronous on purpose: call it between awaits, never hold the RNG across one.
pub fn generate(rng: &mut impl rand::CryptoRng) -> Code;
```

**Pros:** no coordination and nothing to recover after a crash. **Cons:** uniqueness is unknown until the insert checks it, so the Create Path loops on collisions.

### Create Path

The create protocol, the second half of the core engine (LLD1), is the part most likely to sink the design. Uniqueness lives in the store's constraints; the engine decides only what to retry.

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
            Found: return that code, ours or a concurrent winner's (FR3, NFR7).
            Not found: the insert didn't land (a code collision or a lost commit),
            so generate a new code and go to 2, at most 5 times.
```

The read-back means the design trusts only the unique index, never the insert's return value. After an `ON CONFLICT` skip it finds the winner. After a lost or ambiguous commit it finds the row if the commit landed, and nothing if it didn't, and the loop runs again. Rows are never deleted (FR8), so what the read-back finds stays the answer (NFR11).

**Concurrency.** Two creates of one new URL on different nodes both pass phase 1. The second meets the first's write intent on the `url_hash` key and waits, then skips or gets a serialization error, and either way its read-back returns the first one's code. A crashed node leaves a committed transaction or none, since both keys commit together (NFR7).

**Error handling.** A `40001` serialization error or a timeout restarts at phase 1, within a 150 ms deadline that leaves NFR5 room for the rest of the call. Past it, the call returns UNAVAILABLE with `RetryInfo`; a retry is safe by FR3.

**Pros:** NFR7 rests on two unique constraints, and the read-back removes every ambiguous-commit case. **Cons:** a new create costs two strong reads and a two-range commit, and thousands of simultaneous creates of one new URL queue on one index key until the first commits.

### Resolve Path

The Resolve Path serves FR2, FR7, NFR3, NFR4 and NFR9 to NFR13. Its rule: positive answers may come from any copy, because a code's URL never changes (FR8, NFR11), but NOT_FOUND only from a strong read (NFR9, NFR12).

```mermaid
sequenceDiagram
    participant C as Client
    participant N as Service node
    participant F as Nearest replica
    participant L as Leaseholder
    C->>N: Resolve(short_url)
    N->>N: parse code, check per-node cache
    alt cached
        N-->>C: long_url
    else not cached
        N->>F: stale read by code
        alt found
            F-->>N: url
            N-->>C: long_url
        else absent or failed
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
    end
```

1. **Cache.** A `moka` future cache keyed by `Code`, weighted by URL bytes. TinyLFU admission keeps NFR3's hot links, and a scan of random codes can't flush them, since misses are never inserted. Entries never need invalidation (FR8, NFR11). Concurrent loads of one key coalesce into one store read, so a newly viral link costs one read per node.
2. **Stale read.** `SELECT url FROM links AS OF SYSTEM TIME with_max_staleness('10m', true) WHERE code = $1`: one statement, one row by primary key, no index join, as bounded-staleness reads require. The nearest replica answers, so hits spread over all 3 replicas. With `nearest_only` it errors rather than detour, and the strong read takes over. A replica cut off from its leaseholder keeps serving for the 10-minute bound (Open Question 5).
3. **Strong read.** The same statement at the leaseholder. It alone may answer NOT_FOUND (FR7), and it finds links younger than the closed-timestamp lag (NFR9).
4. **Deadline.** 10 ms for the stale read, the rest of 45 ms for the strong one, then UNAVAILABLE, never NOT_FOUND (NFR12). Task 7 tunes both against NFR4.

**Miss load.** A negative cache or filter on node B can't know a code node A committed a millisecond ago, so each of NFR13's misses costs two store reads. Strong reads have their own pool and per-node concurrency limit, so a miss flood past NFR13 is shed as UNAVAILABLE before it takes the connections hits need.

**Pros:** hits survive leaseholder failover and quorum loss on a range, and the leaseholder carries only misses and fresh links. **Cons:** misses and fresh links pay two round trips, and the hit rate that sizes the store is unmeasured.

### Serving Tier

Service nodes are stateless: one `tonic` binary serving both RPCs, three or more across the region's availability zones (NFR1). TLS terminates at each node through `ServerTlsConfig` (NFR15), behind an L4 load balancer that passes TLS through and health-checks nodes. HTTP/2 carries a client's calls on one connection, so balancing is per connection, and `max_connection_age` recycles connections to rebalance after a node joins.

Each RPC has its own concurrency limit and SQL connection pool, so a create overload or a slow write path exhausts only create's share and resolves keep serving (NFR10).

Sketch of the store boundary the engine is generic over:

```rust
pub trait LinkStore: Send + Sync {
    async fn code_by_hash(&self, h: &UrlHash) -> Result<Option<(Code, NormalizedUrl)>, StoreError>;
    async fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl) -> Result<(), StoreError>; // Err(CodeTaken) on a primary key violation
    async fn url_stale(&self, c: &Code) -> Result<Option<NormalizedUrl>, StoreError>;
    async fn url_strong(&self, c: &Code) -> Result<Option<NormalizedUrl>, StoreError>;
}

pub enum StoreError { CodeTaken, Retryable, Timeout, Unavailable }
```

`Engine<S: LinkStore>` takes the store as a generic parameter, not a trait object, because a trait with `async fn` can't be a `dyn` object. The crate tests the Create Path's races against an in-memory `LinkStore` first (Task 1).

### Example

Node A gets `HTTP://Example.com/menu/`, normalizes it to `http://example.com/menu`, finds no row, draws `Xb4kQ9z2T` and inserts. Five milliseconds later node B gets `http://example.com/menu`. Its phase 1 ran before A committed, so its insert waits on A's intent, then skips, and its read-back returns `Xb4kQ9z2T`. At 300 ms node C resolves the code: its cache is empty and its nearest replica hasn't closed the commit's timestamp, so the stale read misses, the strong read finds the row, and C caches it.

## Alternatives Considered

### Store and uniqueness

- **Sharded Postgres, partitioned by code.** Pro: a familiar single-node engine per shard, with cheap local unique indexes and no distributed commit. Con: the URL's unique index can't be enforced across shards, since a shard's index sees only its own rows, so two shards could each take the URL (NFR7).
- **Co-located keys: the code's first 2 characters are a keyed hash of the URL, naming one of 3,844 logical shards.** Pro: a URL and its code share a shard, so a single-shard Postgres transaction enforces both constraints with no distributed commit. Con: the shard count is baked into every code forever (NFR11), the hash key is a permanent secret whose leak makes 2 characters of every code computable from its URL (NFR14), and per-shard replication and failover for NFR8 and NFR10 must be built by hand, all to save a commit that fits in NFR5.
- **DynamoDB.** Pro: managed, with no nodes to run; `TransactWriteItems` commits a code item and a URL item atomically under `attribute_not_exists` conditions, strongly consistent reads give NFR9, and eventually consistent reads serve hits at half the cost. Con: no requirement rules it out; it ties the store to one cloud, and each transactional write costs two. This is the closest call here, and it flips if the service runs on AWS and the team won't operate a database.
- **Cassandra or ScyllaDB with lightweight transactions.** Pro: high read throughput and no single leader per key. Con: a lightweight transaction is linearizable within one partition only, and the two keys live in two, so an atomic pair insert needs a hand-built protocol whose crash leaves an orphan code resolving to a URL that owns another code (NFR7, NFR11).

### Code generation

- **Hash of the URL.** Pro: FR3 for free, with no URL index. Con: anyone can compute the code from the URL (NFR14, C6).
- **Counter encoded in base 62.** Pro: never collides. Con: each code reveals its neighbors (NFR14).
- **Counter under a keyed permutation.** Pro: never collides, and codes look random without the key. Con: the key is a permanent secret, and one leak makes every past and future code computable from its counter, which NFR11 forbids repairing by reissue (NFR14).
- **Pre-generated key service.** Pro: create never meets a collision. Con: one more stateful service that creates depend on (NFR10), to save 0.08 retries a second that the primary key already catches.

### Resolve path

- **Shared cache tier (Redis or Memcached).** Pro: one copy of the hot set across nodes, so warm links hit more often. Con: a network hop and a failure domain on every resolve, to fix a hit rate nobody has measured; it flips if Task 7 measures h too low for the store.
- **Negative cache or Bloom filter of issued codes.** Pro: misses never reach the store. Con: a node can't know a code another node committed a millisecond ago without synchronous fan-out on every create, so it would answer NOT_FOUND for a live link (NFR9).
- **Strong reads only.** Pro: one store read per uncached resolve and simpler code. Con: during a leaseholder failover or a quorum loss, existing links on that range stop resolving (NFR10).

## Failure Modes and Observability

Five failure modes matter for this design; each below names the mode, then what to measure for it.

- **A service node dies or slows.** The balancer's health check drops it, clients reconnect elsewhere, and a replacement's cache warms from the store.
- **A store node dies.** No acknowledged link is lost, since each write reached a quorum (NFR8). Its ranges get new leaseholders within a few seconds, during which hits come from stale reads and misses and creates get UNAVAILABLE.
- **A range loses quorum, or the write path is down.** Creates touching it fail with UNAVAILABLE. Existing links keep resolving from stale reads for up to the 10-minute bound (NFR10).
- **The store is slow, or misses flood past NFR13.** Deadlines turn slowness into UNAVAILABLE, never NOT_FOUND (NFR12), and the strong-read limit sheds excess misses before they take hit capacity.
- **A store clock exceeds the offset bound.** CockroachDB assumes clocks within 500 ms and shuts down a node past 80% of it, but a VM pause or live migration can open a window of stale reads, in which a resolve could return NOT_FOUND for a just-created link (NFR9). The design detects this; it doesn't prevent it.

Metrics that track:

- Resolve latency by outcome (cache, stale, strong, NOT_FOUND, UNAVAILABLE), against NFR4.
- Cache hit rate h per node, the input to Open Question 2.
- UNAVAILABLE answers per RPC and reason, against NFR10.
- Create latency against NFR5, code collisions, serialization retries, and SHA-256 collisions, which must stay at zero.
- Store clock offset per node, against the 500 ms bound.

## Open Questions

1. **What is the average normalized URL size?** Storage scales with it, from 209 TB at 200 bytes to 1.22 PB at the cap. Current design: assumed 200 bytes. If larger, the cluster needs proportionally more nodes. A sample of create traffic settles it.
2. **How skewed are resolves?** NFR3 gives no number. Current design: assumed h = 0.9, so the store serves 78,000 reads a second at peak. If h is far lower, a shared cache tier (Alternatives) comes back. Task 7 measures it.
3. **Does NFR2 count repeat creates?** A repeat costs one strong read. Current design: assumed NFR2 counts only new links. If repeats come on top, read capacity grows by their rate.
4. **What happens past NFR6?** Current design: assumed growth continues by adding store nodes, with collision and guessing rates rising in proportion.
5. **Is the 10-minute staleness bound inside the GC window?** Current design: assumed the default garbage-collection TTL exceeds it. If not, the bound shrinks to fit, and longer quorum losses fail hits too.
6. **Which FR4 edge cases matter?** IDN hosts, percent-encoding, userinfo, repeated trailing slashes, IP literals and an empty port are deferred (interview 6.1). Current design: assumed FR4's literal reading, so `/a//` loses one slash. A rule added later changes FR9's equality, so it can apply to new creates only.
7. **Does NFR4 include the load balancer?** Current design: assumed it is measured at the service node. If not, the resolve budget shrinks by the balancer's latency.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Create protocol | The look-up, insert and read-back loop over an in-memory `LinkStore`, with race tests for equal URLs, collisions and lost commits (FR3, NFR7, NFR11, LLD1). | none |
| 2 | Normalizer | `normalize` and FR5's checks, with FR4's examples as tests (FR4, FR5, FR9, LLD1). | none |
| 3 | Code generator | `generate` over a CSPRNG, with a uniformity test (FR6, NFR14). | none |
| 4 | CockroachDB store | The schema and the `LinkStore` impl, with tests against a local cluster for `ON CONFLICT` skips, primary key violations and error mapping (NFR7, NFR8, NFR9). | Task 1, **CockroachDB license** (external, the free tier's revenue and telemetry terms) |
| 5 | Resolve path | Cache, stale and strong reads, deadlines and the strong-read limit (FR2, FR7, NFR4, NFR9, NFR10, NFR12, NFR13). | Task 4 |
| 6 | gRPC service | The proto, the `tonic` server with TLS, per-RPC limits and pools, and error details (FR1, FR2, FR5, NFR12, NFR15, LLD2). | Task 2, Task 3, Task 5 |
| 7 | Load test | Measure h, store read capacity and p99 at NFR2, NFR3 and NFR13's peaks, and tune deadlines (NFR3, NFR4, NFR5, NFR13). | Task 6 |
| 8 | Deployment | Three or more service nodes and store nodes across three zones behind an L4 balancer (NFR1, NFR8, NFR10). | Task 6 |

## Appendix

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
Nodes:        209.1 TB / 10 TiB (10.995 TB) = 19.0; year 1: 36.5e9 x 382 x 3 = 41.8 TB = 3.8
At the cap:   per link 2,230 B; 182.5e9 x 2,230 x 3 = 1.22 PB = 111 nodes
Hash saving:  (200 - 32) B x 182.5e9 x 3 = 92.0 TB
Store reads:  580,000 x (1 - h) + 2 x 10,000; h = 0: 600,000/s; h = 0.9: 78,000/s
Budget:       30 d x 1,440 min = 43,200 min; x 1e-4 = 4.32 min; x 1e-3 = 43.2 min    (NFR10)
SHA-256:      n^2 / 2^257 = (1.825e11)^2 / 2.3e77 = 1.4e-55
```

## References

- [RFC 3986, Uniform Resource Identifier: Generic Syntax](https://www.rfc-editor.org/rfc/rfc3986), Appendix B's split and §6.2's equivalences behind FR4.
- [CockroachDB: Follower Reads](https://docs.cockroachlabs.com/docs/stable/follower-reads), the bounded-staleness read and its limits.
- [CockroachDB: Replication Layer](https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer), quorum writes, leases and failover time.
- [CockroachDB: Transaction Layer](https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer), parallel commits and write intents.
- [CockroachDB: Transaction Retry Error Reference](https://docs.cockroachlabs.com/docs/stable/transaction-retry-error-reference), the `40001` retries.
- [CockroachDB: Production Checklist](https://docs.cockroachlabs.com/docs/stable/recommended-production-settings), the per-node storage ceiling.
- [CockroachDB: Licensing FAQs](https://docs.cockroachlabs.com/docs/stable/licensing-faqs), the license terms behind Task 4.
- [gRPC status codes](https://grpc.io/docs/guides/status-codes/) and [google/rpc/error_details.proto](https://github.com/googleapis/googleapis/blob/master/google/rpc/error_details.proto), the error answers and `RetryInfo`.
- [Amazon DynamoDB: Transactions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html), the strongest store rival.
- [Follower reads](../../concepts/follower-reads.md), this repository's concept note on the stale-read mechanism.

<!-- loop state below: not part of the RFC -->

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The brief is signed off with all four sections and an `Out of scope:` line | `design-doc/url-shortener/requirement.md:3`, `:10` | observed |
| v1 at tag `url-shortener-v1` is excluded as a source for this design | `design-doc/url-shortener/scoping-interview.md`, F5 | observed |
| Hash-derived codes are forbidden; codes are random | `design-doc/url-shortener/scoping.md`, C6; NFR14 | observed |
| Edge cases deferred for the MVP | `design-doc/url-shortener/scoping-interview.md`, 6.1 | observed |
| Create returns the full short URL | `design-doc/url-shortener/scoping.md`, Open questions row 1 default | observed |
| 1,157 creates/s average, 5,787/s peak | NFR2: 100,000,000 / 86,400 x 5 | inferred |
| 62^9 = 1.354e16; 1 in 74,176 taken at NFR6; 0.078 collisions/s at peak; a guessing hit every 7.4 s at 10,000/s | FR6, NFR2, NFR6, NFR13; arithmetic in the Appendix | inferred |
| 382 B per link, 209 TB replicated at NFR6, 19 nodes by year 5, 1.22 PB at the cap | NFR6, FR5; 200 B average URL and 50 B per-pair overhead are none yet, measure a sample of creates and `crdb_internal` range sizes after Task 4 | assumed |
| Hash index saves 92 TB | arithmetic in the Appendix, on the assumed 200 B average | assumed |
| Store reads 580,000 x (1 - h) + 20,000 at peak | NFR3, NFR13; h is none yet, measured in Task 7 | assumed |
| 4.32 min/month resolve budget, 43.2 min create budget | NFR10, 30-day month | inferred |
| SHA-256 collision probability about 1.4e-55 at NFR6 | birthday bound n^2 / 2^257, n = 1.825e11 | inferred |
| No partitioning puts both unique keys on one partition | NFR14 makes codes random, so code and URL hash are independent keys; follows from C6 and the schema | inferred |
| "The maximum recommended storage capacity per node is 10 TiB"; 320 GiB per vCPU; default replication factor 3 | https://docs.cockroachlabs.com/docs/stable/recommended-production-settings, Production Checklist, read 11/27/26 | observed |
| Failures tolerated = (replication factor - 1)/2, so 3 replicas tolerate one; writes commit on quorum | https://docs.cockroachlabs.com/docs/stable/architecture/replication-layer, Replication Layer, read 11/27/26 | observed |
| An acknowledged write is on a quorum | same page: writes are committed once they reach quorum; the page doesn't state ack timing | inferred |
| The leaseholder is the only replica that serves strong reads; a new lease after a leaseholder failure "should complete within a few seconds" | same page, read 11/27/26 | observed |
| Ranges split at the default size; ranges rebalance as nodes come online | https://docs.cockroachlabs.com/docs/stable/architecture/distribution-layer, Distribution Layer, read 11/27/26 | observed |
| Default isolation is SERIALIZABLE; retry errors use SQLSTATE 40001 and need client-side restarts | https://docs.cockroachlabs.com/docs/stable/transaction-retry-error-reference, read 11/27/26 | observed |
| Cross-range commits use parallel commits; a transaction meeting a pending write intent waits in a queue or is aborted with a serialization error; default reads "always return data that is correct and up-to-date" | https://docs.cockroachlabs.com/docs/stable/architecture/transaction-layer, Transaction Layer, read 11/27/26 | observed |
| Clock skew beyond the bound can violate single-key linearizability | same page, read 11/27/26 | observed |
| Max clock offset defaults to 500 ms; a node out of sync with half the cluster at 80% of it shuts down; a suspended or migrated VM opens a stale-read window | https://docs.cockroachlabs.com/docs/stable/operational-faqs, read 11/27/26 | observed |
| `ON CONFLICT (cols) DO NOTHING` skips conflicting rows; an insert that violates another unique constraint returns a duplicate key error | https://docs.cockroachlabs.com/docs/stable/insert, read 11/27/26 | observed |
| A conflict on the primary key is still an error when `ON CONFLICT` names `url_hash`, and `RETURNING` is empty on a skip | none yet, PostgreSQL semantics from memory; the read-back makes the design independent of both; Task 4 tests them | assumed |
| A unique secondary index is maintained in the inserting transaction | none read this session; follows from serializable transactions writing the index key as part of the row write; Task 4 tests a concurrent insert | assumed |
| Bounded-staleness reads: single-statement, must not need an index join, serve local replicas during partitions and stay available for increasingly stale reads; `nearest_only` errors when no nearby replica can serve | https://docs.cockroachlabs.com/docs/stable/follower-reads, Follower Reads, read 11/27/26; `concepts/follower-reads.md:38`, `:50` | observed |
| Syntax `with_max_staleness(INTERVAL, [nearest_only])`; historical reads only within the GC window | https://docs.cockroachlabs.com/docs/stable/as-of-system-time, read 11/27/26 | observed |
| The default GC TTL exceeds 10 minutes | none read; the page gives no default. Read `SHOW ZONE CONFIGURATION FOR RANGE default` on the cluster | assumed |
| Stale reads serve hits during quorum loss on a range | the follower-reads page says partitions, not quorum loss; a replica cut off from its quorum is that case | inferred |
| From 24.3 CockroachDB ships under the CockroachDB Software License; the Free license is for revenue under $10M and is throttled after 7 days without telemetry | https://docs.cockroachlabs.com/docs/stable/licensing-faqs, Licensing FAQs, read 11/27/26 | observed |
| `ThreadRng` is ChaCha12, a cryptographic generator, reseeded from `SysRng` every 64 kB (rand 0.10.4) | https://docs.rs/rand/latest/rand/rngs/struct.ThreadRng.html, read 11/27/26 | observed |
| `ThreadRng` is not `Send`, so it can't be held across an await in a spawned task | none read; from memory | assumed |
| `Alphanumeric` samples uniformly over a-z, A-Z, 0-9 | https://docs.rs/rand/latest/rand/distr/struct.Alphanumeric.html, read 11/27/26 | observed |
| The `url` crate (2.5.9) follows the WHATWG URL Standard, drops default ports, serializes an empty path as `/` and percent-encodes queries | https://docs.rs/url/latest/url/struct.Url.html, read 11/27/26 | observed |
| RFC 3986: scheme and host are case-insensitive and normalize to lowercase (6.2.2.1); an empty path normalizes to `/` and a default port is dropped (6.2.3); only scheme convention makes `/a` and `/a/` equivalent (6.2.4); Appendix B's split regex | https://www.rfc-editor.org/rfc/rfc3986, read 11/27/26 | observed |
| FR4's trailing-slash removal merges paths RFC 3986 treats as different; the user accepted this | interview 5.2, F7; RFC 3986 6.2.4 | observed |
| INVALID_ARGUMENT, NOT_FOUND and UNAVAILABLE semantics; UNAVAILABLE is "most likely a transient condition" fixed by retrying with backoff | https://grpc.io/docs/guides/status-codes/, read 11/27/26 | observed |
| `RetryInfo.retry_delay` and `BadRequest.FieldViolation` | https://github.com/googleapis/googleapis/blob/master/google/rpc/error_details.proto, read 11/27/26 from the master branch, not pinned to a commit | observed |
| 1 s retry delay and the 10 ms / 45 ms / 150 ms deadlines | design starting values; Task 7 tunes them | assumed |
| `tonic` 0.14.9 has `tls_config(ServerTlsConfig)`, `max_connection_age`, `concurrency_limit_per_connection`, `load_shed` | https://docs.rs/tonic/latest/tonic/transport/struct.Server.html, read 11/27/26 | observed |
| `moka` 0.12.16 uses TinyLFU admission and LRU eviction, bounds by weighted size, and coalesces concurrent `get_with` / `try_get_with` loads of one key | https://docs.rs/moka/latest/moka/, https://docs.rs/moka/latest/moka/future/struct.Cache.html, read 11/27/26 | observed |
| A trait with `async fn` can't be used as a `dyn` object | none read; Rust 1.75 release notes from memory | assumed |
| DynamoDB `TransactWriteItems` is all-or-nothing over up to 100 items with conditions; each transactional write costs two underlying writes; strongly consistent reads reflect all prior successful writes; eventually consistent reads cost half | https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html and https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html, read 11/27/26 | observed |
| A Cassandra lightweight transaction is linearizable within one partition only | none read; from memory | assumed |
| A sharded Postgres unique index covers only its own shard | none read; from memory of Citus's rule that unique constraints include the distribution column | assumed |
| Per-node service and store throughput at NFR3's peak | none yet; Task 7 load test | assumed |

## Revision log

- R0: first draft.

## Objection responses

None yet.
