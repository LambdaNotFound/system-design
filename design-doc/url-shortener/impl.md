Covers: 1 amendments, 0 scope lines

# Implementation: URL Shortener core engine

The crate is the Rust core engine of LLD1: the Normalizer and the create protocol, with the code generator the protocol draws from. It runs in-process over an in-memory `LinkStore`, so a test can make the store race, fail, lose a commit or crash a node mid-create. The CockroachDB store, the resolve path and the gRPC service (Work Breakdown Tasks 4 to 6) are not in it (Follow-ups).

## Mechanisms

1. **Create protocol.** Work Breakdown Task 1; rfc.md, Create Path. Serves FR1, FR2 (the stored URL is the normalized form), FR3, FR9, NFR5 (the 150 ms restart deadline), NFR7, NFR11, LLD1. The logic lives here because the RFC calls it the riskiest part: the three phases, the read-back that trusts the unique index over the insert's return value, and the choice of what to retry are where a wrong engine gives one URL two codes.
2. **Normalizer.** Work Breakdown Task 2; rfc.md, Normalizer. Serves FR4, FR5, FR9, LLD1. The logic lives here because FR9's equality is byte equality of FR4's output: one rule too many merges URLs FR9 calls different, one too few splits URLs FR3 must give one code.
3. **Code generator.** Work Breakdown Task 3; rfc.md, Code Generator. Serves FR6, NFR14. The logic is small, rejection sampling of OS bytes into 62 characters, but modulo bias or a fallback to a weaker source would break NFR14 silently, and the create protocol's collision tests need its seam.

Why these three and not the rest of the Work Breakdown: they are the two halves of the core engine LLD1 names (rfc.md, Normalizer: "the first half of the Rust core engine"; Create Path: "the second half"), plus the generator they cannot run without, and none depends on another task. Tasks 4 to 6 need a live database, `moka` and `tonic`, which the spec's Scope keeps out of an in-process crate. Amendment 11/27/26 puts the schema and the CockroachDB `LinkStore` in the system's scope; this crate defines the trait that store implements and leaves the store to its own crate (Follow-ups).

## Types

Departures from the RFC's sketches are marked `// departs:` and explained below the block.

```rust
// ---- Normalizer (rfc.md, Normalizer) ----

/// The service's own domain, lowercase ASCII, e.g. "short.ly". See FR5, FR6.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Domain(String);
impl Domain {
    pub fn new(host: &str) -> Domain;              // ASCII-lowercases; real body (plain constructor)
    pub fn as_str(&self) -> &str;
}

/// FR4's form; constructed only by `normalize`, so holding one proves FR5 passed.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct NormalizedUrl(String);
impl NormalizedUrl {
    pub fn as_str(&self) -> &str;
}

/// Each maps to one BadRequest description (FR5); Display gives it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum InvalidUrl {
    NotAbsoluteHttp,
    TooLong { bytes: usize },                      // measured after normalization
    OwnDomain,
    Unparseable,
}
impl std::fmt::Display for InvalidUrl { /* one distinct reason per variant */ }
impl std::error::Error for InvalidUrl {}

pub fn normalize(raw: &str, own_domain: &Domain) -> Result<NormalizedUrl, InvalidUrl>;

/// SHA-256 of the normalized form's bytes, the `url_hash` column (rfc.md, Data model and storage).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct UrlHash([u8; 32]);
impl UrlHash {
    pub fn of(url: &NormalizedUrl) -> UrlHash;
    pub fn as_bytes(&self) -> &[u8; 32];
}

// ---- Code generator (rfc.md, Code Generator) ----

/// ASCII alphanumeric, exactly 9, case-sensitive (FR6).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Code([u8; 9]);
impl Code {
    pub fn parse(s: &str) -> Option<Code>;         // exactly 9 of a-z A-Z 0-9
    pub fn as_str(&self) -> &str;
}

/// Draws each character from one byte of `rng`, rejection-sampled into a-z A-Z 0-9;
/// a byte is used for the next character or rejected. An RNG error is returned,
/// never replaced by a weaker source.
pub fn generate<R: rand::TryCryptoRng>(rng: &mut R) -> Result<Code, R::Error>;

/// departs: the engine draws codes through this seam, not an `R` it owns.
pub trait CodeSource: Send + Sync {
    fn next_code(&self) -> Result<Code, RngUnavailable>;
}
/// `generate(&mut rand::rngs::SysRng)` per call.
#[derive(Clone, Copy, Debug, Default)]
pub struct OsCodes;
impl CodeSource for OsCodes { /* ... */ }
#[derive(Debug, PartialEq, Eq)]
pub struct RngUnavailable;

// ---- Create protocol (rfc.md, Create Path; Serving Tier's store boundary) ----

pub trait LinkStore: Send + Sync {
    fn code_by_hash(&self, h: &UrlHash)
        -> impl Future<Output = Result<Option<(Code, NormalizedUrl)>, StoreError>> + Send;
    /// Inserts both keys in one transaction; a `url_hash` conflict is a silent skip, Ok(()).
    fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl)
        -> impl Future<Output = Result<(), InsertError>> + Send;   // departs: InsertError
    /// Strong read (NFR9). Unused by the engine; the resolve path and the tests read through it.
    fn url_by_code(&self, c: &Code)
        -> impl Future<Output = Result<Option<NormalizedUrl>, StoreError>> + Send;
}
impl<S: LinkStore> LinkStore for std::sync::Arc<S> { /* forwards */ }

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum StoreError { Retryable, Timeout, Unavailable }          // departs: no CodeTaken
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum InsertError { CodeTaken, Store(StoreError) }

/// In-memory `LinkStore`: one mutex over both maps, so an insert lands both keys or neither.
#[derive(Debug, Default)]
pub struct MemStore { /* Mutex<Rows { by_code: HashMap<Code, (UrlHash, NormalizedUrl)>, by_hash: HashMap<UrlHash, Code> }> */ }
impl MemStore {
    pub fn new() -> MemStore;                      // real body (plain constructor)
    pub fn row_count(&self) -> usize;              // rows held
}
impl LinkStore for MemStore { /* ... */ }

/// Monotonic time since an arbitrary origin; injected so no test reads the wall clock.
pub trait Clock: Send + Sync {
    fn now(&self) -> std::time::Duration;
}
#[derive(Debug)]
pub struct MonotonicClock { /* Instant origin */ }
impl MonotonicClock { pub fn new() -> MonotonicClock; }   // real body (plain constructor)
impl Default for MonotonicClock { /* new() */ }
impl Clock for MonotonicClock { /* ... */ }

/// "https://<domain>/<code>" (FR6; rfc.md, API).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ShortUrl { /* url: String, code: Code */ }
impl ShortUrl {
    pub fn as_str(&self) -> &str;
    pub fn code(&self) -> Code;
}

#[derive(Debug, PartialEq, Eq)]
pub enum CreateError {
    Invalid(InvalidUrl),   // INVALID_ARGUMENT (FR5)
    HashCollision,         // INTERNAL: a url_hash row holds a different URL (FR9)
    Unavailable,           // UNAVAILABLE with RetryInfo, safe to retry by FR3
}

pub struct Engine<S, C = OsCodes, K = MonotonicClock> { /* store, codes, clock, domain */ }
impl<S: LinkStore, C: CodeSource, K: Clock> Engine<S, C, K> {
    pub fn new(store: S, codes: C, clock: K, domain: Domain) -> Self;  // real body (plain constructor)
    /// FR1. The returned future is Send (rfc.md, Serving Tier).
    pub async fn create(&self, long_url: &str) -> Result<ShortUrl, CreateError>;
}
```

Departures from the RFC's sketches, each with its reason:

- **`CodeSource` instead of an engine-owned RNG.** The simplest engine calls `generate(&mut SysRng)` inline. Kill reason: Task 1's collision tests must make two creates draw the same code, and a 62^9 space never collides by chance, so the engine needs an injected source. A source of `Code`s, rather than of bytes, lets those tests name the codes they collide on. `generate` keeps the RFC's signature, and `OsCodes` is the production source.
- **`InsertError` split out of `StoreError`.** The RFC's single enum lets a read return `CodeTaken`, a case the engine would need an untestable branch for. Only `insert` can return it now.
- **`Clock`.** The RFC names the 150 ms deadline (Create Path, Error handling) but no clock. The spec requires time to be injected. The engine checks the deadline only when it decides whether to restart. It doesn't race a store call against a timer: a hung store call is bounded by the store client's own timeout, which reports `StoreError::Timeout` (Follow-ups).
- **`MemStore`, `ShortUrl`, `Domain`, `UrlHash`.** The RFC uses these names without sketching them. `MemStore` is the in-memory store the spec requires. The Arc impl lets several engines, which stand for several service nodes, share one store.
- **Async kept.** A sync trait would be simpler to test. Kill reason: the trait's consumers, the CockroachDB store and the `tonic` handlers (LLD2), are async, and a sync engine would block a runtime worker for every store round trip. The tests drive the futures with a std-only `block_on` in `tests/common/` (Dependencies).
- **`rand::TryCryptoRng` at the crate root** was marked assumed in design.md's evidence table. Checked at the tests stage: rand 0.10.4, which `Cargo.lock` pins, re-exports `rand_core::{TryCryptoRng, TryRng}` at its root (src/lib.rs line 59) and `getrandom::SysRng` as `rand::rngs::SysRng` under `sys_rng` (src/rngs/mod.rs line 119), so the bound stays as sketched.
- **`MemStore::row_count`, not `len`.** Clippy's `len_without_is_empty` flags a public `len` without `is_empty`, which `-D warnings` turns into a failed check. The rename adds no API, where an `is_empty` would.
- **Derives and `Default`s.** `StoreError` and `InsertError` are `Clone, Copy` so a test store can hold one in its script and return it. `MemStore` and `MonotonicClock` implement `Default` for clippy's `new_without_default`. `Domain` derives `Clone, Debug, PartialEq, Eq`.

Behavior the RFC leaves open, decided here for plan approval:

1. **Attempts.** The RFC says "generate a new code and go to 2, at most 5 times". Read as: the first code plus at most 5 new ones, so at most 6 inserts per create. design.md's R1-11 speaks of a create's "5 retries". When the read-back finds no row after the 6th insert, the create returns `Unavailable`. The RFC doesn't say what happens then; UNAVAILABLE matches its Error handling paragraph, since FR3 makes the client's retry safe.
2. **Restarts.** `Retryable` or `Timeout` from any store call restarts at phase 1 while less than 150 ms have passed since the create began; at 150 ms or later the create returns `Unavailable`. `StoreError::Unavailable` returns `Unavailable` without a restart. A restart doesn't reset the attempt count.
3. **Host lowercasing is ASCII.** FR4 says "host lowercased", and the RFC splits with RFC 3986's Appendix B, whose case rule (6.2.2.1, cited in design.md) covers ASCII. A non-ASCII host keeps its bytes, under Amendment 11/27/26's decision on Q7 that FR4 gets no further edge-case rules. Userinfo and port are not host, so their case stays.
4. **FR5's checks run in this order**, and an input that breaks more than one rule gets the first reason: scheme absent or not http/https, or no authority (`NotAbsoluteHttp`); normalized form over 2,048 bytes (`TooLong`); rejected by `url::Url::parse` (`Unparseable`); host on the own domain (`OwnDomain`). Tests pin only single-rule inputs.
5. **The own-domain check reads the host `url` parses**, so a percent-encoded or IDNA-mapped spelling of the domain is caught. The check also ignores one trailing dot. This is acceptance only: the stored form stays FR4's output.

## Test plan

Integration tests in `src/url-shortener/tests/`: `normalize.rs`, `code.rs`, `create.rs`, and `common/mod.rs` (a `block_on`, a `ManualClock`, `ScriptedCodes`, a single-use `Gate` that panics after 10 s instead of hanging when a node never arrives, `expect_crash` and `join`, which pass on any panic but the scripted crash unchanged, and a `FaultyStore`, one node's view of a shared `MemStore`, that can gate a lookup, fail a call, drop or land an insert while reporting an error, crash after an insert lands, return a forged row, advance the clock on a failing call, and count calls). The own domain in every test is `short.ly`. Tests write the brief's numbers (2,048, 9, 150 ms, 5) as literals, never through the crate's constants.

| Test | Proves | Kind |
| --- | --- | --- |
| `normalize::trims_space_tab_cr_lf` | FR4 | behavior |
| `normalize::does_not_trim_form_feed`: a leading `\x0C` is not trimmed, so the input is `NotAbsoluteHttp`; a trailing NBSP stays in the form | FR4 | boundary |
| `normalize::lowercases_scheme_and_host_only`: `HTTPS://User:Pw@WWW.Example.COM:8080/Path?Q=A#F` keeps userinfo, path, query and fragment case | FR4 | behavior |
| `normalize::drops_only_default_ports`: http `:80` and https `:443` go; http `:443`, https `:80` and `:8080` stay | FR4 | boundary |
| `normalize::removes_one_trailing_slash`: `/menu/`, `/` to empty, `/a//` to `/a/`, before `?` and `#`, not inside query or fragment, empty path unchanged | FR4 | boundary |
| `normalize::keeps_path_query_fragment_bytes`: `%7e`, `%2F`, mixed case untouched | FR4 | behavior |
| `normalize::ip_literal_host_and_port`: `http://[FE80::1]:80/` becomes `http://[fe80::1]` | FR4 | boundary |
| `normalize::equal_forms_compare_equal`: variants differing only in FR4's rules are equal; differing in path case, query, fragment or percent-encoding are not | FR9 | behavior |
| `normalize::rejects_non_http`: ftp, mailto, `javascript:`, no scheme, `//a.com`, `http:a.com`, empty, whitespace only | FR5 | failure |
| `normalize::length_boundary`: normalized 2,048 bytes accepted, 2,049 is `TooLong { bytes: 2049 }` | FR5 | boundary |
| `normalize::length_measured_after_normalization`: raw input over 2,048 bytes that normalizes to 2,048 (whitespace, `:80`, trailing slash) is accepted | FR5 | boundary |
| `normalize::rejects_unparseable`: space in host, port 99999 | FR5 | failure |
| `normalize::rejects_own_domain_and_subdomains`: `short.ly`, `SHORT.LY`, `a.b.short.ly`, with userinfo, with a port, with a trailing dot, percent-encoded `%73hort.ly` | FR5 | failure |
| `normalize::accepts_lookalike_domains`: `notshort.ly`, `short.ly.evil.example`, `evil.example/short.ly` | FR5 | boundary |
| `normalize::rejection_reasons_are_distinct`: each variant's Display is non-empty and differs from the others | FR5 | behavior |
| `normalize::url_hash_is_sha256_of_normalized_form`: against a vector computed with `shasum -a 256` | rfc.md, Data model and storage | behavior |
| `code::parse_boundaries`: 9 alphanumerics accepted; 8, 10, `-`, non-ASCII rejected; `aaaaaaaaa` differs from `AAAAAAAAA` | FR6 | boundary |
| `code::generate_yields_nine_alphanumerics` | FR6 | behavior |
| `code::generate_is_exactly_uniform_over_bytes`: each byte value 0 to 255 is fed alone, by an RNG that fills every request with it for at most 9 requests and then fails; the accepted values cover all 62 characters, each the same number of times | NFR14; rfc.md, Code Generator | behavior |
| `code::generate_returns_rng_error`: a failing RNG gives `Err`, with no fallback code | rfc.md, Code Generator | failure |
| `code::os_codes_are_valid_and_distinct`: 10,000 draws from `OsCodes`, all valid, no repeats | NFR14 | behavior |
| `create::returns_short_url_on_own_domain`: `https://short.ly/` plus 9 alphanumerics | FR1, FR6 | behavior |
| `create::stores_normalized_form`: `url_by_code` returns `normalize(raw)`, not the raw input | FR2 | behavior |
| `create::repeat_create_returns_same_code` | FR3 | behavior |
| `create::equal_urls_share_a_code`: `HTTP://Example.com:80/menu/` and `http://example.com/menu` | FR3, FR9 | behavior |
| `create::unequal_urls_get_distinct_codes`: path case differs | FR9 | behavior |
| `create::invalid_url_never_reaches_store`: `Invalid(..)`, zero store calls | FR5 | failure |
| `create::codes_do_not_depend_on_url`: one URL on two fresh stores with `OsCodes` gets two codes | NFR14 | behavior |
| `create::mem_store_insert_contract`: a `url_hash` conflict is `Ok` and changes nothing; a code conflict is `CodeTaken` and changes nothing | NFR7, NFR11 | behavior |
| `create::two_nodes_race_one_new_url`: two engines, different scripted codes, a barrier after both phase-1 lookups; both return one code, the loser's code is absent | NFR7 | concurrency |
| `create::eight_nodes_race_one_new_url`: as above with 8 engines; one row | NFR7 | concurrency |
| `create::code_collision_draws_a_new_code`: store holds X for URL 1; URL 2 scripted [X, Y] gets Y; X still resolves to URL 1 | NFR11 | failure |
| `create::two_nodes_race_one_code`: two URLs both draw X, barrier after lookup; each gets its own code and X maps to the winner's URL only | NFR11 | concurrency |
| `create::lost_reply_after_commit_landed`: insert lands, reports `Timeout`; create returns that code; the next scripted code never lands | NFR7 | failure |
| `create::commit_that_did_not_land`: insert drops, reports `Timeout`; create returns a code that resolves to the URL, and exactly one drawn code is present | NFR7 | failure |
| `create::node_crash_after_insert`: a node's store panics after its insert lands; a second node's create of that URL returns the landed code; one row | NFR7 | failure |
| `create::hash_collision_in_lookup_fails_closed`: the lookup returns a row with another URL; `HashCollision`, no insert | FR9 | failure |
| `create::hash_collision_in_read_back_fails_closed`: the read-back returns a row with another URL; `HashCollision` | FR9 | failure |
| `create::retryable_errors_restart`: `Retryable` then `Timeout` on the lookup, then success | FR1; rfc.md, Create Path | failure |
| `create::deadline_boundary`: a restart decided at 149 ms elapsed proceeds; one decided at 150 ms returns `Unavailable` | NFR5 | boundary |
| `create::store_unavailable_fails_fast`: `Unavailable` on the lookup; `Unavailable` after one store call | NFR10 | failure |
| `create::attempt_limit`: 5 taken codes then a free one succeeds; 6 taken codes is `Unavailable`, and a 7th is never drawn | rfc.md, Create Path | boundary |
| `create::rng_failure_is_unavailable`: `CodeSource` errors; `Unavailable`, no insert | rfc.md, Code Generator | failure |
| `create::create_future_is_send`: compile-time `Send` check on `Engine::create`'s future over `MemStore` | rfc.md, Serving Tier | concurrency |

44 tests. The concurrency tests use `std::thread::scope` and a `Gate` inside each node's `FaultyStore` that holds only that node's first `code_by_hash`, after its read, so every lookup misses before any insert, every run.

## Not proven here

- **FR2's and FR7's resolve call, NFR9, NFR12, NFR13.** The resolve path is Task 5, outside this crate. Here `url_by_code` serves only the tests.
- **FR8.** The crate offers no edit, delete or disable path. That is a fact of the API, not a test.
- **NFR1, NFR2, NFR3, NFR4, NFR6, NFR10's percentages.** These need a fleet, a load and a month of traffic.
- **NFR5's p99.** Only the 150 ms restart deadline is tested. A percentile under load needs a live store.
- **NFR7 and NFR11 on the real store.** The tests prove the protocol over a store that keeps the trait's contract. That CockroachDB's unique index, write intents and two-range commit keep the same contract is Task 4's integration tests.
- **NFR8.** Durability is the store's replication.
- **NFR14's strength.** The tests show codes come uniformly from the injected source and don't depend on the URL. That `SysRng` is unpredictable rests on the OS generator.
- **NFR15, LLD2.** TLS and gRPC are Task 6.

## Dependencies

- `rand` 0.10, `default-features = false`, `features = ["sys_rng"]`: `SysRng`, the OS generator the RFC requires, and the `TryCryptoRng` bound (rfc.md, Code Generator; design.md evidence: docs.rs rand 0.10.4, read 11/27/26). The exact trait items are checked against the version `Cargo.lock` pins at the tests stage.
- `sha2`: SHA-256 for `UrlHash`, the `url_hash` column's contract with the store (rfc.md, Data model and storage). Hand-written hash code is more to review than a dependency is.
- `url` 2.5: FR5's absolute-URL check and the parsed host for the own-domain check (rfc.md, Normalizer). It decides acceptance only and never builds the normalized form.
- No async runtime. The tests' `block_on` polls with `std::task::Waker::noop()`, which works because `MemStore`'s futures are always ready and `FaultyStore` blocks the polling thread itself.

## Checks

```sh
cargo fmt -p url-shortener -- --check
cargo clippy -p url-shortener --all-targets -- -D warnings
cargo test -p url-shortener --no-fail-fast
```

## Follow-ups

- **Task 4, CockroachDB store.** The DDL and a `LinkStore` over it, with integration tests that run only when a database URL is supplied (Amendment 11/27/26). It needs a Postgres-wire client and an async runtime, so it fits a second crate that depends on this one. Its client timeout must report `StoreError::Timeout`, since the engine doesn't time store calls itself.
- **Task 5, resolve path.** The `moka` cache, the 45 ms strong read, NOT_FOUND only from a strong read, and the strong-read limit.
- **Task 6, gRPC service.** The proto, `tonic` with TLS, per-RPC limits and pools, the `BadRequest` and `RetryInfo` details, and the health port.
- **Metrics** for code collisions, serialization retries and SHA-256 collisions (Failure Modes). The engine returns the outcomes, and the service crate counts them.
- **For the user at plan approval:** the five decisions under Types (6 inserts then UNAVAILABLE, the restart boundary, ASCII host lowercasing, FR5's check order, and the own-domain check on the parsed host with a trailing dot ignored). The RFC doesn't settle any of them.

## Revision log

- T0: (11/27/26) Created `src/Cargo.toml` (workspace) and `src/Cargo.lock`; the crate `src/url-shortener/` with `Cargo.toml` (rand 0.10.4 with `sys_rng`, sha2 0.11.2, url 2.5.9), `src/lib.rs`, `src/normalize.rs`, `src/code.rs`, `src/store.rs`, `src/create.rs`; tests `tests/normalize.rs` (16), `tests/code.rs` (5), `tests/create.rs` (23), `tests/common/mod.rs`. Every logic body is `todo!("<item>")`, and the three `Arc<S>` forwards are `async move { todo!() }`. Real bodies: `Domain::new` (ASCII-lowercases) and the plain constructors `MemStore::new`, `MonotonicClock::new`, `Engine::new`, the `Default` impls that call them, and the accessors `Domain::as_str`, `NormalizedUrl::as_str`, `UrlHash::as_bytes`, `Code::as_str`, `ShortUrl::as_str`, `ShortUrl::code`. Types changed from the plan: `MemStore::len` is `row_count` (clippy `len_without_is_empty`); `StoreError` and `InsertError` derive `Clone, Copy`; `Default` for `MemStore` and `MonotonicClock`; `generate`'s contract now says one byte per character, used or rejected, which the uniformity test relies on. Test plan change: the uniformity test feeds each byte value alone through a constant RNG instead of a cycling stream, because a stream's per-character counts depend on how many bytes `generate` requests at a time and how many it discards, so a correct generator could fail it. Its RNG serves all three `TryRng` methods instead of panicking on two. Additions within existing rows: `drops_only_default_ports` checks an empty port stays (rfc.md, Normalizer); `length_boundary` checks a 2,048-character, 2,049-byte URL; `deadline_boundary` checks that 100 ms plus 50 ms over two restarts is `Unavailable`; `retryable_errors_restart` also faults the insert and the read-back; `repeat_create_returns_same_code` repeats on a second node. The `url` crate's acceptance of the inputs the tests rely on was checked with a scratch program against url 2.5.9 (empty port, trailing NBSP, `%73hort.ly` and `short.ly.` hosts, bracketed IPv6, the three unparseable inputs). Commands, from `src/`: `cargo fmt -p url-shortener -- --check` exit 0; `cargo clippy -p url-shortener --all-targets` exit 0, warnings only in `src/` (unused stub parameters and fields, `manual_async_fn` on the `Arc` forwards), none in `tests/`; `cargo test -p url-shortener --no-fail-fast` compiled and ran 44 tests: 0 passed, 44 failed, each at a panic starting `not yet implemented` (`normalize` 19, `Engine::create` 17, `Code::parse` 3, `generate` 3, `OsCodes::next_code` 1, `InvalidUrl::fmt` 1). Passed against stubs: none. The lead's record is impl-checks/T0.md.

## Objection responses
