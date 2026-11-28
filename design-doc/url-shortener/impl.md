Covers: 3 amendments, 1 scope lines

# Implementation: URL Shortener core engine

The crate is the Rust core engine of LLD1: the Normalizer and the create protocol, with the code generator the protocol draws from, and since Amendment A3 the resolve path. It runs in-process over an in-memory `LinkStore`, so a test can make the store race, fail, lose a commit, crash a node mid-create, or stall, fail or hold a resolve's read. The CockroachDB store and the gRPC service (Work Breakdown Tasks 4 and 6) are not in it (Follow-ups).

## Mechanisms

1. **Create protocol.** Work Breakdown Task 1; rfc.md, Create Path. Serves FR1, FR2 (the stored URL is the normalized form), FR3, FR9, NFR5 (the 150 ms restart deadline), NFR7, NFR11, LLD1. The logic lives here because the RFC calls it the riskiest part: the three phases, the read-back that trusts the unique index over the insert's return value, and the choice of what to retry are where a wrong engine gives one URL two codes.
2. **Normalizer.** Work Breakdown Task 2; rfc.md, Normalizer. Serves FR4, FR5, FR9, LLD1. The logic lives here because FR9's equality is byte equality of FR4's output: one rule too many merges URLs FR9 calls different, one too few splits URLs FR3 must give one code.
3. **Code generator.** Work Breakdown Task 3; rfc.md, Code Generator. Serves FR6, NFR14. The logic is small, rejection sampling of OS bytes into 62 characters, but modulo bias or a fallback to a weaker source would break NFR14 silently, and the create protocol's collision tests need its seam.
4. **Resolve path** (Amendment A3). Work Breakdown Task 5; rfc.md, Resolve Path and API. Serves FR2, FR6, FR7, NFR9, NFR10 (resolves outlive creates), NFR12, NFR13, the 45 ms deadline NFR4 rests on, and LLD1. The logic lives here because each of its four parts can turn a live link into a wrong answer: a parse that sends a short code to the store, a cache that keeps a miss, a coalesced load whose empty result reaches a caller that joined after the create returned, or a deadline or limit that answers NOT_FOUND instead of UNAVAILABLE breaks NFR9 or NFR12 without failing anything else.

Why these and not the rest of the Work Breakdown: the Normalizer and the create protocol are the core engine LLD1 names, the generator is what create cannot run without, and Amendment A3 adds the resolve path to the same engine, "over the same `LinkStore` boundary as create" and "against no live store". Tasks 4 and 6 need a live database and `tonic`, which the spec's Scope keeps out of an in-process crate. Amendment 11/27/26 puts the schema and the CockroachDB `LinkStore` in the system's scope; this crate defines the trait that store implements and leaves the store to its own crate (Follow-ups).

Four mechanisms is one more than the spec's Scope allows a crate; the spec's answer is a split. A3's own words put the resolve path in "the core engine (LLD1)", which is this crate, and the round reopened it (impl-run.md, Reopened: A3), so the plan keeps one crate and puts the count to the user (Follow-ups). A split would move the resolve path into a second crate that depends on this one for `LinkStore`, `Code`, `Domain`, `NormalizedUrl` and `Clock`, and would leave this crate's approved tests and manifests as they are.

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
    NotAbsoluteHttp,                               // scheme absent or not http/https
    TooLong { bytes: usize },                      // measured after normalization
    OwnDomain,
    Unparseable,                                   // no split host, an ASCII control byte, or `url` rejects it (A2)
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
impl std::fmt::Display for RngUnavailable { /* ... */ }
impl std::error::Error for RngUnavailable {}

// ---- Create protocol (rfc.md, Create Path; Serving Tier's store boundary) ----

pub trait LinkStore: Send + Sync {
    fn code_by_hash(&self, h: &UrlHash)
        -> impl Future<Output = Result<Option<(Code, NormalizedUrl)>, StoreError>> + Send;
    /// Inserts both keys in one transaction; a `url_hash` conflict is a silent skip, Ok(()).
    fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl)
        -> impl Future<Output = Result<(), InsertError>> + Send;   // departs: InsertError
    /// Strong read (NFR9). The resolve path's only store call (A3); create never makes it.
    fn url_by_code(&self, c: &Code)
        -> impl Future<Output = Result<Option<NormalizedUrl>, StoreError>> + Send;
}
impl<S: LinkStore> LinkStore for std::sync::Arc<S> { /* forwards */ }

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum StoreError { Retryable, Timeout, Unavailable }          // departs: no CodeTaken
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum InsertError { CodeTaken, Store(StoreError) }
// StoreError and InsertError: Display, one distinct text per variant, and std::error::Error.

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
impl std::fmt::Display for CreateError { /* one distinct text per variant */ }
impl std::error::Error for CreateError {}

#[derive(Debug)]  // over S, C, K that are Debug

pub struct Engine<S, C = OsCodes, K = MonotonicClock> { /* store, codes, clock, domain */ }
impl<S: LinkStore, C: CodeSource, K: Clock> Engine<S, C, K> {
    pub fn new(store: S, codes: C, clock: K, domain: Domain) -> Self;  // real body (plain constructor)
    /// FR1. The returned future is Send (rfc.md, Serving Tier).
    pub async fn create(&self, long_url: &str) -> Result<ShortUrl, CreateError>;
}

// ---- Resolve path (rfc.md, Resolve Path and API; Amendment A3) ----

/// departs: a `Clock` that can also wait, so the deadline races a read (decision 11).
pub trait Timer: Clock {
    /// Completes once `now() >= at`.
    fn sleep_until(&self, at: std::time::Duration) -> impl Future<Output = ()> + Send;
}

/// The per-node sizes the RFC leaves untuned (Estimates; Resolve Path, Miss load).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ResolveLimits {
    pub cache_bytes: u64,        // moka's max_capacity, each entry weighed as 9 + URL bytes
    pub reads_per_second: u32,   // the strong-read limit; the RFC's floor is 5,700
}

/// One gRPC status each (rfc.md, API).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ResolveError {
    Invalid,      // INVALID_ARGUMENT: not `https://<domain>/` and 1 to 9 letters and digits
    NotFound,     // NOT_FOUND: a code under 9 characters, or a strong read found no row (FR7)
    Unavailable,  // UNAVAILABLE with RetryInfo: the code's existence is unconfirmed (NFR12)
}
// Display, one distinct text per variant, and std::error::Error.

/// departs: the resolve path is its own type beside `Engine` (decision 9).
pub struct Resolver<S, T> {
    /* store, timer, domain,
       cache: moka::future::Cache<Code, NormalizedUrl>,
       budget: Mutex<ReadBudget>   // private token bucket (decision 14) */
}
impl<S: LinkStore, T: Timer> Resolver<S, T> {
    pub fn new(store: S, timer: T, domain: Domain, limits: ResolveLimits) -> Self;  // real body (plain constructor)
    /// FR2. The returned future is Send (rfc.md, Serving Tier).
    pub async fn resolve(&self, short_url: &str) -> Result<NormalizedUrl, ResolveError>;
}
// Debug when S and T are: a hand-written impl that lists the settings, not the cache's entries.
```

Departures from the RFC's sketches, each with its reason:

- **`CodeSource` instead of an engine-owned RNG.** The simplest engine calls `generate(&mut SysRng)` inline. Kill reason: Task 1's collision tests must make two creates draw the same code, and a 62^9 space never collides by chance, so the engine needs an injected source. A source of `Code`s, rather than of bytes, lets those tests name the codes they collide on. `generate` keeps the RFC's signature, and `OsCodes` is the production source.
- **`InsertError` split out of `StoreError`.** The RFC's single enum lets a read return `CodeTaken`, a case the engine would need an untestable branch for. Only `insert` can return it now.
- **`Clock`.** The RFC names the 150 ms deadline (Create Path, Error handling) but no clock. The spec requires time to be injected. The engine checks the deadline only when it decides whether to restart. It doesn't race a store call against a timer: a hung store call is bounded by the store client's own timeout, which reports `StoreError::Timeout` (Follow-ups).
- **`MemStore`, `ShortUrl`, `Domain`, `UrlHash`.** The RFC uses these names without sketching them. `MemStore` is the in-memory store the spec requires. The Arc impl lets several engines, which stand for several service nodes, share one store.
- **Async kept.** A sync trait would be simpler to test. Kill reason: the trait's consumers, the CockroachDB store and the `tonic` handlers (LLD2), are async, and a sync engine would block a runtime worker for every store round trip. The tests drive the futures with a std-only `block_on` in `tests/common/` (Dependencies).
- **`rand::TryCryptoRng` at the crate root** was marked assumed in design.md's evidence table. Checked at the tests stage: rand 0.10.4, which `Cargo.lock` pins, re-exports `rand_core::{TryCryptoRng, TryRng}` at its root (src/lib.rs line 59) and `getrandom::SysRng` as `rand::rngs::SysRng` under `sys_rng` (src/rngs/mod.rs line 119), so the bound stays as sketched.
- **`MemStore::row_count`, not `len`.** Clippy's `len_without_is_empty` flags a public `len` without `is_empty`, which `-D warnings` turns into a failed check. The rename adds no API, where an `is_empty` would.
- **`Display` and `std::error::Error` on every error type, `Debug` on `Engine`** (tests round 1, T1-7). A caller logs these and puts them behind `?` into a boxed error; `InvalidUrl` already had both. `Engine`'s `Debug` is derived, so it exists only when the store, code source and clock are `Debug`.
- **Derives and `Default`s.** `StoreError` and `InsertError` are `Clone, Copy` so a test store can hold one in its script and return it. `MemStore` and `MonotonicClock` implement `Default` for clippy's `new_without_default`. `Domain` derives `Clone, Debug, PartialEq, Eq`.
- **`Resolver` beside `Engine`** (A3, decision 9). The RFC sketches no resolve types; Resolve Path says only that the engine runs it over create's `LinkStore`.
- **`Timer: Clock`** (A3, decision 11). The RFC's Resolve Path names "an injected timer" but sketches none. `Clock` has only `now()` and is frozen with the create tests' `ManualClock`, so waiting is a subtrait rather than a new `Clock` method. The crate ships no production `Timer`: it has no async runtime, and the service crate implements it over `tokio::time` (Follow-ups), as the CockroachDB crate implements `LinkStore`.
- **`ResolveLimits`.** The two sizes are both integers, so a struct with named fields keeps a caller from swapping them. Neither has a default: 16 GiB is an assumed figure (Estimates) and 5,700 a second a floor, not a value (Resolve Path, Miss load).
- **`Resolver`'s `Debug` is written by hand** (A3.T0). moka 0.12.16's `Debug` for `future::Cache` iterates the cache and prints every entry (src/future/cache.rs, line 676), which at the RFC's 16 GiB is not a log line, so a derive is out. The impl lists the store, timer, domain and limits, over `S` and `T` that are `Debug`, as `Engine`'s derive does.
- **`ResolveError` carries no reason.** The engine answers the status; why a resolve was UNAVAILABLE (deadline, shed, store error) and whether a hit came from the cache are what the RFC's metrics count (Failure Modes, Metrics), and the service crate needs them. `CreateError::Unavailable` has none either; adding reasons to both is a Follow-up for Task 6, not a requirement of this crate.

Behavior the RFC leaves open, decided here for plan approval:

1. **Attempts.** The RFC says "generate a new code and go to 2, at most 5 times". Read as: the first code plus at most 5 new ones, so at most 6 inserts per create. design.md's R1-11 speaks of a create's "5 retries". When the read-back finds no row after the 6th insert, the create returns `Unavailable`. The RFC doesn't say what happens then; UNAVAILABLE matches its Error handling paragraph, since FR3 makes the client's retry safe.
2. **Restarts.** `Retryable` or `Timeout` from any store call restarts at phase 1 while less than 150 ms have passed since the create began; at 150 ms or later the create returns `Unavailable`. `StoreError::Unavailable` returns `Unavailable` without a restart. A restart doesn't reset the attempt count.
3. **Host lowercasing is ASCII.** FR4 says "host lowercased", and the RFC splits with RFC 3986's Appendix B, whose case rule (6.2.2.1, cited in design.md) covers ASCII. A non-ASCII host keeps its bytes, under Amendment 11/27/26's decision on Q7 that FR4 gets no further edge-case rules. Userinfo and port are not host, so their case stays.
4. **FR5's checks run in this order**, and an input that breaks more than one rule gets the first reason: scheme absent or not http/https (`NotAbsoluteHttp`); no split host, meaning no `//` authority (`http:a.com`, `http:\\a.com\x`) or an authority whose host is empty (`http:///x`, `https://`, `http://:80/`, and since A2 `http://\a.com/x`) (`Unparseable`, decision 8; before A2 this was `NotAbsoluteHttp`, tests round 1, T1-3); normalized form over 2,048 bytes (`TooLong`); an ASCII control byte in the normalized form, or rejected by `url::Url::parse` (`Unparseable`, decision 7); host on the own domain (`OwnDomain`). The host check keeps its place before the length check, where T1-3 put it, so only a host-less input over 2,048 bytes gets a different reason than the RFC's listing order would give it, and both are rejections. Tests pin only inputs that break one rule under the split. `http://\short.ly/` and `http:\\short.ly\x` are among them: they have no split host, so they never reach the own-domain check, though `url` would read their host as `short.ly`.
5. **The own-domain check reads the host `url` parses**, so a percent-encoded or IDNA-mapped spelling of the domain is caught. The check also ignores one trailing dot. This is acceptance only: the stored form stays FR4's output.
6. **The default port is dropped only as written** (decided at R0): `:80` for http and `:443` for https, byte for byte. `:080` and `:0443` stay, under Amendment 11/27/26's decision on Q7 that FR4 gets no further edge-case rules. In the split, the host is what follows the last `@`, as `url` reads it, and the port is everything after the first `:` past the host, so `http://a.com:80:80/` keeps both and is `Unparseable` rather than becoming the valid `http://a.com:80`.
7. **Control characters are rejected; an interior space is not** (decided at R1, review round 1, R1-1). A normalized form that holds any byte from 0x00 to 0x1F, or 0x7F, is `Unparseable`. The line is drawn at what the `url` crate would repair silently or what can't go back out verbatim: url 2.5.9 strips tab, CR and LF, so it accepts a string that names a different URL than the stored bytes, and FR2 hands those bytes back verbatim, which puts a CRLF into a later front end's `Location` header (impl-run.md C1). An interior space outside the host stays accepted and is kept byte for byte (`http://a.com/a b`): `url` percent-encodes it rather than dropping it, and so names the same resource as the stored form, as it does for `"`, `<`, `>` and non-ASCII. Rejecting it means taking on RFC 3986's whole character grammar, which would also reject the non-ASCII paths and IDN hosts the RFC's Normalizer section accepts, and FR4 adds no rule (Amendment 11/27/26, Q7). A space in the host was already `Unparseable` (`url` rejects it). A C1 control such as U+0085 is non-ASCII and gets no rule. The check runs after FR4's trim, so leading and trailing space, tab, CR and LF are still trimmed, and a leading form feed is still `NotAbsoluteHttp`. Amendment A2's FR5 paragraph states this same rule, so A2 adds no code or test for it.
8. **A backslash ends the authority, and no split host is `Unparseable`** (Amendment A2; rfc.md, Normalizer; impl-run.md C2 and D2; review R2-1). After the scheme check, the authority runs from `//` to the first `/`, `?`, `#` or `\`, so in `http://A.COM\Path?Q#F` only `A.COM` is lowercased and the form is `http://a.com\Path?Q#F`. A2 applies the rule "for http and https"; the split applies it to every input that reaches it, which is the same thing, since any other scheme is already `NotAbsoluteHttp`. What follows is FR4's rules unchanged: the path runs from the `\` to the next `?` or `#`, a default port before the `\` is dropped (`http://a.com:80\x` to `http://a.com\x`), and only a trailing `/` is removed, never a `\`. The `\` is kept as given, never rewritten to `/`: A2 gives no such rule, so `http://a.com\Path` and `http://a.com/Path` are different URLs under FR9, though `url` 2.5.9 reads both with path `/Path` (review round 2's R2-1 probe), and FR9's byte equality gives them two codes. A `\` in what was userinfo now ends the authority first, so `http://EVIL.example\@Short.LY/P` has host `evil.example`, which is the part lowercased, and the form is `http://evil.example\@Short.LY/P`. The `//` itself stays strict: `http:\\a.com` and `http:/\a.com` have no split authority. Those forms, and `http://\a.com/x`, whose split authority is now empty, are ones `url` 2.5.9 repairs to host `a.com` (design.md, Evidence, the parse-and-join probe), so a host-less form is rejected before the `url` parse, as the RFC's validation sentence orders. The variant is `Unparseable`, as the RFC's `InvalidUrl` sketch maps "no split host" (design.md revision A2.2, answering A2.1-1, on RFC 9110 4.2.1 and 4.2.2: an http or https URI is the scheme, `://` and an authority with a non-empty host). That changes the variant for host-less inputs the crate rejected as `NotAbsoluteHttp` since T1-3, so the frozen `rejects_non_http` is rewritten for them (Test plan, A2). The behavior, a rejection with INVALID_ARGUMENT, is the same under either variant. The other route keeps `NotAbsoluteHttp` for every host-less input and rewrites no frozen test; the crate's variant would then differ from the RFC's sketch, and the `BadRequest` text would still say "with a host". The plan takes the RFC's mapping, which impl-run.md's Deferred line also names ("empty split host rejected as Unparseable"); it is put to the user at plan approval (Follow-ups).

Decisions for Amendment A3, the resolve path (rfc.md, Resolve Path and API), put to the user at plan approval (Follow-ups):

9. **A `Resolver` type, not `Engine::resolve`.** The simplest shape is a method on `Engine`. Kill reason: `Engine::new(store, codes, clock, domain)` is approved and called by every frozen create test, and resolve needs three things create doesn't, a waiting timer, a cache and a read limit, so a method on `Engine` would change its constructor or give it hidden defaults for sizes the RFC leaves untuned. The RFC's Serving Tier also gives each RPC its own limit and pool. A service node is one `Engine` and one `Resolver` over one `Arc<S>` store, which the existing `Arc` impl allows.
10. **Parsing is byte-exact** (rfc.md, API: "Input other than `https://<domain>/` and up to 9 letters and digits gets INVALID_ARGUMENT; a code shorter than 9 gets NOT_FOUND without a store read"). The input must start with `https://`, the resolver's `Domain::as_str()` and `/`, byte for byte, then hold 1 to 9 ASCII letters and digits and nothing else. So `http://`, an uppercase scheme or domain, a subdomain, a port, a trailing `/`, a query, a fragment, a 10th character, a non-alphanumeric byte and leading or trailing whitespace are `Invalid`. FR4's trim applies to long URLs, not short ones, and the RFC's API gives the form as written. An empty code (`https://short.ly/`) is `Invalid`: FR6 makes a short URL the domain "followed by" a code, and the other reading, that "up to 9" includes none and so answers NOT_FOUND, is the alternative put to the user. 1 to 8 characters is `NotFound` with no store call, no cache lookup and no read budget spent; 9 is a `Code` and goes on.
11. **The deadline is one race per call, 45 ms from the call's start** (rfc.md, Resolve Path, step 3). `resolve` reads `timer.now()` on entry and races everything after the parse, the cache lookup, a wait on another caller's load, the strong read and a joined miss's re-read, against `timer.sleep_until(start + 45 ms)`. When the timer wins, the pending work is dropped, the store read with it, and the answer is `Unavailable`. The race polls the work before the timer, so an answer the store has already given is kept; tests pin 44 ms (kept) and a read still pending at 45 ms (`Unavailable`), not the tie. design.md's evidence row on the joined miss times the loader's read inside its load instead; one race per call is simpler and also bounds a joiner whose loader started later or was dropped, which a race inside the load does not.
12. **A store error is `Unavailable`, with no retry.** `Retryable`, `Timeout` and `Unavailable` from `url_by_code` all answer `Unavailable` (NFR12). The RFC gives create a restart rule and resolve none; a restart would spend a second read of the per-node budget inside the same 45 ms, for a single-row read that a `40001` rarely hits.
13. **A joined miss re-reads once, directly** (rfc.md, Resolve Path, step 1; design.md's joined-miss evidence row). A caller whose own load ran (it "led") takes the load's answer. A caller that joined another's load and got no row does one strong read of its own, under its own deadline and the same read budget, and takes that answer; its hit is not put in the cache, so the next caller loads it. Each call still makes at most one strong read. Coalescing the re-reads through the cache would save reads only in the window of one store read around a create, and needs an argument that a second load always began after the call, more to review for no requirement. A caller that joined a load that ended in a store error or was shed gets `Unavailable` without a read of its own: re-reading then would multiply reads by the joiners exactly when the store is failing. A caller that joined a load whose caller was dropped (a timed-out or cancelled loader) relies on moka evaluating its own load instead (rfc.md, design.md evidence: "assumed; Task 5's joined-miss tests drive it"); the tests stage reads moka's pinned source for it, and the test that drives it pins the answer.
14. **The strong-read limit is a token bucket per `Resolver`** (rfc.md, Resolve Path, Miss load: "a per-node rate limit"; design.md: a rate, not a concurrency cap). It holds at most `reads_per_second` reads, starts full, and refills continuously at `reads_per_second` a second, counted in integer nanoseconds against the timer's `now()`. Every strong read takes one, the joined-miss re-read included, before the store is called; an empty bucket answers `Unavailable` with no store call. A cache hit, a caller that joined a load, and a short code take none, so a flood sheds only uncached reads (Miss load: "without reaching cached hits or creates"). The RFC gives a rate and no burst; one second's reads is the burst chosen, and fixed one-second windows, which let twice the rate through across a window edge, are the alternative.
15. **The cache is `moka::future::Cache`** (rfc.md, Resolve Path, step 1). Keyed by `Code`, `max_capacity` set to `cache_bytes`, each entry weighed as the code's 9 bytes plus the URL's bytes. A load runs through `try_get_with`, which inserts only an `Ok` row, so a miss, a store error, a shed read and a timed-out read are never cached. The std-only alternative is a hand-written map with coalesced loads, a byte bound and an eviction policy. Kill reason: the RFC chose moka for TinyLFU admission and coalescing, and writing those by hand is more to review than a dependency, as with `sha2`. What the crate tests is its own use of the cache: what goes in, who reads after a joined miss, and that a hit skips the store, the deadline and the budget. moka's admission and eviction are not retested (Not proven here).

## Test plan

Integration tests in `src/url-shortener/tests/`: `normalize.rs`, `code.rs`, `create.rs`, and `common/mod.rs` (a `block_on`, a `ManualClock`, `ScriptedCodes`, a single-use `Gate` that panics after 10 s instead of hanging when a node never arrives, `expect_crash` and `join`, which pass on any panic but the scripted crash unchanged, and a `FaultyStore`, one node's view of a shared `MemStore`, that can gate a lookup, fail a call, drop or land an insert while reporting an error, crash after an insert lands, return a forged row, advance the clock on a failing call, and count calls). The own domain is `short.ly`, except in the three tests that set it to `sho.rt` to show it is not fixed. Tests write the brief's numbers (2,048, 9, 150 ms, 5, and since A3 45 ms and 5,700) as literals, never through the crate's constants. The A3 tests and their helpers are described under the `### A3` paragraph below.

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
| `normalize::rejects_non_http` (rewritten at A2.T0, decision 8): ftp, `file:`, mailto, `javascript:`, no scheme, `//a.com`, empty and whitespace only are `NotAbsoluteHttp`; no split authority (`http:a.com`, `https:/a.com`) and an empty host (`http:///x`, `http:///evil.example/p`, `https://`, `http://:80/`, `http://user@/x`) are `Unparseable` | FR5 | failure |
| `normalize::length_boundary`: normalized 2,048 bytes accepted, 2,049 is `TooLong { bytes: 2049 }` | FR5 | boundary |
| `normalize::length_measured_after_normalization`: raw input over 2,048 bytes that normalizes to 2,048 (whitespace, `:80`, trailing slash) is accepted | FR5 | boundary |
| `normalize::rejects_unparseable`: space in host, port 99999 | FR5 | failure |
| `normalize::rejects_own_domain_and_subdomains`: `short.ly`, `SHORT.LY`, `a.b.short.ly`, with userinfo, with a port, with a trailing dot, percent-encoded `%73hort.ly`, the backslash form `http://short.ly\@evil.example/` | FR5 | failure |
| `normalize::own_domain_is_the_given_one`: with `sho.rt` as the own domain, `sho.rt`, a subdomain and an uppercase spelling with a port are rejected; `short.ly`, `evilsho.rt`, `sho.rt.evil.example` accepted | FR5 | behavior |
| `normalize::accepts_lookalike_domains`: `notshort.ly`, `short.ly.evil.example`, `evil.example/short.ly` | FR5 | boundary |
| `normalize::rejection_reasons_are_distinct`: each variant's Display is non-empty and differs from the others | FR5 | behavior |
| `normalize::url_hash_is_sha256_of_normalized_form`: against a vector computed with `shasum -a 256` | rfc.md, Data model and storage | behavior |
| `code::parse_boundaries`: 9 alphanumerics accepted; 8, 10, `-`, non-ASCII rejected; `aaaaaaaaa` differs from `AAAAAAAAA` | FR6 | boundary |
| `code::generate_yields_nine_alphanumerics`: 1,000 draws over `SysRng`, all valid, no repeats | FR6 | behavior |
| `code::generate_is_exactly_uniform_over_bytes`: each byte value 0 to 255 is fed alone, by an RNG that fills every request with it for at most 9 requests and then fails; the accepted values cover all 62 characters, each the same number of times | NFR14; rfc.md, Code Generator | behavior |
| `code::generate_returns_rng_error`: a failing RNG gives `Err`, with no fallback code | rfc.md, Code Generator | failure |
| `code::os_codes_are_valid_and_distinct`: 10,000 draws from `OsCodes`, all valid, no repeats, and each of the 9 positions takes all 62 characters | NFR14 | behavior |
| `create::returns_short_url_on_own_domain`: `https://short.ly/` plus 9 alphanumerics | FR1, FR6 | behavior |
| `create::uses_the_engine_domain`: an engine on `sho.rt` returns `https://sho.rt/` plus the code, rejects `http://a.sho.rt/x` as `OwnDomain`, and stores `http://short.ly/x` | FR1, FR5, FR6 | behavior |
| `create::stores_normalized_form`: `url_by_code` returns `normalize(raw)`, not the raw input | FR2 | behavior |
| `create::repeat_create_returns_same_code`: on the same node and another; one code drawn and one insert in all, none by the second node | FR3 | behavior |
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
| `create::store_unavailable_fails_fast`: `Unavailable` on the lookup, the insert or the read-back; `Unavailable` with no store call after it | NFR10 | failure |
| `create::attempt_limit`: 5 taken codes then a free one succeeds; 6 taken codes is `Unavailable`, and a 7th is never drawn | rfc.md, Create Path | boundary |
| `create::rng_failure_is_unavailable`: `CodeSource` errors; `Unavailable`, no insert | rfc.md, Code Generator | failure |
| `create::errors_and_engine_are_loggable`: `CreateError`, `StoreError`, `InsertError` and `RngUnavailable` are `std::error::Error + Send + Sync + 'static`, each variant's text non-empty and distinct within its type; `Engine<MemStore>` is `Debug` | rfc.md, API and Create Path | behavior |
| `create::create_future_is_send`: compile-time `Send` check on `Engine::create`'s future over `MemStore` | rfc.md, Serving Tier | concurrency |
| `create_deadline::retryable_insert_respects_deadline` (added at R0, T2-1): an insert that takes 149 ms and fails `Retryable` restarts and succeeds; one that takes 150 ms is `Unavailable` after 2 store calls | NFR5 | boundary |
| `create_deadline::timed_out_read_back_respects_deadline` (added at R0, T2-1): a read-back that fails `Timeout` at 149 ms restarts and finds the landed code; at 150 ms it is `Unavailable` after 3 store calls | NFR5 | boundary |
| `normalize::tests::only_the_default_port_as_written_is_dropped` (unit, added at R0): `:080` and `:0443` stay | FR4 | boundary |
| `normalize::tests::malformed_ports_and_ip_literals_stay_unparseable` (unit, added at R0): `:80:80`, `[::1]x`, `[::1]:80:80` are `Unparseable` | FR5 | failure |
| `normalize::tests::host_follows_the_last_at_sign` (unit, added at R0): `http://A@B@EXAMPLE.com/` lowercases only `example.com` | FR4 | boundary |
| `normalize_controls::rejects_the_probed_control_inputs` (added at R1, R1-1): the CRLF, NUL, DEL, ESC and interior-tab inputs of the round 1 probe are `Unparseable` | FR5 | failure |
| `normalize_controls::rejects_every_ascii_control_in_every_part` (added at R1, R1-1): each of 0x00 to 0x1F and 0x7F inside the userinfo, host, path, query and fragment is `Unparseable` | FR5 | failure |
| `normalize_controls::control_in_own_domain_is_rejected` (added at R1, R1-1): `http://sh\tort.ly/` is `Unparseable`, the control check coming before the own-domain check | FR5 | failure |
| `normalize_controls::trimmed_whitespace_is_not_a_control` (added at R1, R1-1): leading and trailing space, tab, CR and LF are trimmed before the check | FR4, FR5 | boundary |
| `normalize_controls::interior_space_outside_the_host_is_kept` (added at R1, R1-1): `http://a.com/a b` and a space in the query and fragment are accepted byte for byte | FR4, FR5 | boundary |
| `normalize_backslash::backslash_ends_the_authority` (A2): `http://A.COM\Path` to `http://a.com\Path`, `http://A.COM\Path?Q#F` to `http://a.com\Path?Q#F`, `HTTPS://A.com\x\Y` to `https://a.com\x\Y`, `http://A.com\/X` to `http://a.com\/X`; one trailing `/` after a `\` path goes (`http://A.com\Menu/` to `http://a.com\Menu`) and a trailing `\` stays (`http://A.com\` to `http://a.com\`); a `\` after the first separator changes nothing (`http://A.com/P\Q` to `http://a.com/P\Q`, `http://A.com?Q\R` to `http://a.com?Q\R`, `http://A.com#F\G` to `http://a.com#F\G`, `http://u@A.com/P\@B` to `http://u@a.com/P\@B`; A2.T1-1) | FR4 | behavior |
| `normalize_backslash::default_port_before_a_backslash_is_dropped` (A2): `http://A.com:80\x` to `http://a.com\x`, `https://a.com:443\X` to `https://a.com\X`, `http://a.com:8080\X` kept, `http://[FE80::1]:80\X` to `http://[fe80::1]\X` | FR4 | boundary |
| `normalize_backslash::backslash_is_not_a_slash` (A2): `http://A.com\Path` equals `http://a.com\Path`; `http://a.com\Path` differs from `http://a.com\path` and from `http://a.com/Path` | FR9 | behavior |
| `normalize_backslash::the_split_host_is_lowercased_and_checked` (A2): a `\` before an `@` ends the authority, so `http://EVIL.example\@Short.LY/P` is accepted as `http://evil.example\@Short.LY/P` and `http://U\@short.ly/` as `http://u\@short.ly`; `http://SHORT.ly\@evil.example/` is `OwnDomain` | FR4, FR5 | boundary |
| `normalize_backslash::no_split_host_is_unparseable` (A2): an empty split authority (`http://\A.com/x`, `http://\short.ly/`, `https://\a.com`, `http://u@\a.com/`) and no split authority (`http:\\A.com\Path`, `http:/\A.com/x`, `http:\/A.com/x`, `https:A.com/Path`, `http:\\short.ly\x`) are `Unparseable`, never `OwnDomain` or accepted; `url` 2.5.9 repairs each but `http://u@\a.com/` to a host, and rejects that one as an empty host (A2.T0 probe) | FR5 | failure |
| `resolve::parses_only_the_exact_short_url_form` (A3): around an issued code, `http://`, `HTTPS://`, `https://SHORT.LY/` and `https://Short.ly/`, a subdomain, another domain, `short.ly.evil.example`, `:443`, userinfo, a trailing `/`, `?q`, `#f`, `//`, a 10th character, `-`, `_`, `%67`, a non-ASCII letter, a leading or trailing space, a trailing LF, an empty code, no `/` after the domain, no scheme, the bare code and the empty string are `Invalid`, and so are two codes under 9 characters that hold a non-alphanumeric byte (`aB-`, `aB3/`), with zero store calls; the issued code then resolves (decision 10) | FR6; rfc.md, API | failure |
| `resolve::short_code_is_not_found_without_a_store_read` (A3): codes of 1 and 8 characters are `NotFound` with zero store calls over a store whose every read fails `Unavailable`; at 1 read a second, after one miss has spent the read, they are still `NotFound` with no read, and the next 9-character miss is shed | FR7; rfc.md, API | boundary |
| `resolve::uses_the_resolver_domain` (A3): a resolver on `sho.rt` resolves `https://sho.rt/<code>` and answers `https://short.ly/<code>` `Invalid` | FR6 | behavior |
| `resolve::codes_are_case_sensitive` (A3): `aaaaaaaaa` and `AAAAAAAAA`, seeded with two URLs, each resolve to their own; `aaaaaaaaA`, never issued, is `NotFound` | FR6 | behavior |
| `resolve::returns_the_normalized_form` (A3): the short URL an `Engine` returns for `HTTP://Example.com:80/Menu/` resolves to `http://example.com/Menu`, on the creating node's resolver and on another node's | FR2, NFR9 | behavior |
| `resolve::never_issued_code_is_not_found_after_one_strong_read` (A3): exactly one `url_by_code` call and no `code_by_hash` or `insert` | FR7 | behavior |
| `resolve::store_errors_are_unavailable_never_not_found` (A3): `Retryable`, `Timeout` and `Unavailable` on the read each answer `Unavailable`, for a seeded code and for a never-issued one | NFR12 | failure |
| `resolve::resolves_work_while_creates_are_down` (A3): over a `FaultyStore` whose lookups fail `Unavailable`, a create is `Unavailable` and a seeded code still resolves, the resolver making no `code_by_hash` or `insert` call | NFR10; rfc.md, Overview | failure |
| `resolve::hit_is_served_from_cache` (A3): a second resolve of a seeded code makes no store call; after the store's reads start failing `Unavailable` and the read budget is spent, it still resolves | NFR10; rfc.md, Resolve Path, step 1 | behavior |
| `resolve::miss_is_never_cached` (A3): node B resolves a never-issued code, `NotFound`; node A's create draws that code (scripted); node B then resolves it, two reads in all | NFR9 | behavior |
| `resolve::resolve_error_is_loggable` (A3): `ResolveError` boxes as `std::error::Error + Send + Sync + 'static`, its three texts non-empty and distinct; a `Resolver` over `Arc<MemStore>` that has cached a URL is `Debug`, names `short.ly`, and holds the URL no more often than the store's own `Debug` does | rfc.md, API | behavior |
| `resolve::resolve_future_is_send` (A3): compile-time `Send` check on `Resolver::resolve`'s future over `MemStore` | rfc.md, Serving Tier | concurrency |
| `resolve_limit::sheds_strong_reads_past_the_limit` (A3): at 5,700 a second and one instant, a seeded code's load and 5,699 never-issued codes pass, 5,700 reads, and the next two are `Unavailable` with no store call; the code cached first is still resolved, a create on an `Engine` over the same store still succeeds, and a second resolver over that store passes its own 5,700 and sheds the next | NFR13; rfc.md, Resolve Path, Miss load | boundary |
| `resolve_limit::limit_refills_at_its_rate` (A3): from an empty bucket at 5,700 a second, 1 ms later 5 reads pass and the 6th is shed; 1 s later 5,700 pass and the next is shed; after 10 s idle still only 5,700 pass at once (decision 14) | rfc.md, Resolve Path, Miss load | boundary |
| `resolve_limit::joiners_spend_no_read_budget` (A3): with one read left, a loader and 3 callers that joined its load of a seeded code all resolve it; the next uncached read is shed | rfc.md, Resolve Path, Miss load | concurrency |
| `resolve_join::concurrent_loads_coalesce` (A3): a loader's read is held; 7 more callers of the same code each poll once and wait; after the release all 8 resolve it, with one store read | rfc.md, Resolve Path, step 1 | concurrency |
| `resolve_join::joined_miss_re_reads` (A3): a loader's read finds no row and is held; a create of that code then returns; 3 callers start and join the load; after the release the loader is `NotFound` (its read began before the create returned) and each joiner resolves the URL, 4 reads in all (decision 13) | NFR9 | concurrency |
| `resolve_join::joiner_shares_its_loaders_failure` (A3): for each of `Retryable`, `Timeout` and `Unavailable`, a loader's read of a seeded code is held and then fails; the loader and its 3 joiners are `Unavailable`, never `NotFound`, with one read in all, though a re-read would find the row | NFR12 | failure |
| `resolve_join::a_dropped_loader_hands_off` (A3): a loader's read is held; a caller joins 10 ms later; the loader is dropped, by a cancel at 10 ms or by its own deadline at 45 ms (`Unavailable`); the joiner then resolves the code by a read of its own, 2 reads in all, with the clock at 10 ms and 45 ms, inside its own 55 ms; for a never-issued code the joiner's own read answers `NotFound`, with no second read (decision 13) | NFR12; rfc.md, Resolve Path, step 3 | failure |
| `resolve_deadline::stalled_read_is_unavailable_at_45_ms` (A3): for an issued code and a never-issued one, a call starting at 1,000 ms over a read that never answers and moves the clock 1 ms a poll is `Unavailable` with the clock at 1,045 ms, after one read, whose future was dropped at 1,045 ms | NFR12; rfc.md, Resolve Path, step 3 | failure |
| `resolve_deadline::answer_before_the_deadline_is_kept` (A3): a read that answers at 44 ms after the start gives the row, or `NotFound` for no row; a read still pending at 45 ms is `Unavailable` at 45 ms, for either code | FR7, NFR12; rfc.md, Resolve Path, step 3 | boundary |
| `resolve_deadline::deadline_counts_from_the_call_start` (A3): a caller starting at 10 ms joins a load that finds no row at 30 ms; its re-read stalls; it is `Unavailable` at 55 ms, not at 45 ms (the loader's deadline) or 75 ms (45 ms after its re-read) | NFR12; rfc.md, Resolve Path, step 3 | boundary |

47 tests approved at the tests stage, 52 after R0, 57 after R1, 62 at A2.T0, 63 after A2.R0 (a unit test of decision 4's order for a host-less form over 2,048 bytes), 85 at A3.T0. The create concurrency tests use `std::thread::scope` and a `Gate` inside each node's `FaultyStore` that holds only that node's first `code_by_hash`, after its read, so every lookup misses before any insert, every run.

### A2

Amendment A2 changes FR4's split for http and https (the authority ends at the first `/`, `?`, `#` or `\`) and states in FR5 that a normalized form holding an ASCII control byte is not an absolute http or https URL. It touches one mechanism, the Normalizer, and in it only the private split in `normal_form`, the variant it returns for a host-less input, and the docs on `InvalidUrl`, `normalize` and `normal_form` that describe them (the comment on the last-`@` rule, false for `\` since R2-1, becomes true). The create protocol, the code generator and every other test are untouched.

- **FR4 (the `\` split, decision 8).** New file `tests/normalize_backslash.rs` with `backslash_ends_the_authority`, `default_port_before_a_backslash_is_dropped`, `backslash_is_not_a_slash` and `the_split_host_is_lowercased_and_checked`. Each fails against the crate as it stands: today's split takes `A.COM\Path` for the host and lowercases it, reads `80\x` as a non-default port, merges `\Path` with `\path`, and keeps `EVIL.example\@` as userinfo while lowercasing `Short.LY`. `backslash_ends_the_authority` also holds four inputs whose `\` follows the first `/`, `?` or `#` (A2.T1-1): they pass today and must still pass after the change, so they pin "the first" separator against a split that looks for `\` before the others.
- **FR5 (no split host).** `no_split_host_is_unparseable`, in the same file. It fails today because `http://\A.com/x` is accepted (host `\a.com` from the split, `a.com` from `url`), `http://\short.ly/` is `OwnDomain`, and the forms without `//` are `NotAbsoluteHttp`.
- **Frozen test rewritten.** `normalize::rejects_non_http`: its seven host-less inputs move from `NotAbsoluteHttp` to `Unparseable` (decision 8); its scheme inputs keep `NotAbsoluteHttp`. It fails today on those seven. This is the one frozen test A2 changes, and it changes only if the user approves decision 8's variant.
- **FR5 (control bytes).** Already in the crate since R1 (decision 7) and pinned by the five `normalize_controls` tests, which pass before and after A2. A2 names no test for it.
- **Docs.** The tests stage rewrites the public contract docs to A2: `InvalidUrl`'s order line, `NotAbsoluteHttp` (scheme only) and `Unparseable` (no split host first), and `normalize`'s list of FR4's rules (the `\` split). The private `normal_form` doc and its last-`@` comment change with the split at A2.R0. `InvalidUrl`'s `Display` texts are left as they are: `NotAbsoluteHttp`'s still says "with a host", which stays true of every URL it rejects; changing a text is logic, so it is A2.R0's if the review asks.
- **Frozen tests that keep passing.** `rejects_own_domain_and_subdomains`'s `http://short.ly\@evil.example/` stays `OwnDomain`: the split host is now `short.ly` too. Its comment says RFC 3986's split would put the host at `evil.example`, which stays true of the unamended Appendix B split, so the test is left as it is.

### A3

Amendment A3 rewords no row. It adds the resolve path (Work Breakdown Task 5) to the engine, so its rows are the ones Task 5 serves: FR2, FR6, FR7, NFR9, NFR10, NFR12, NFR13, and NFR4 through the 45 ms deadline. It adds one mechanism, the resolve path, in a new `src/resolve.rs`, and touches the others only to export the new types from `src/lib.rs` (and the crate doc's list of what it holds) and to add `moka` to `Cargo.toml`. `LinkStore::url_by_code`'s doc, "The engine doesn't call it", becomes false and is rewritten; that is a doc change in `src/store.rs`, no logic.

- **New test files.** `tests/resolve.rs` (12 tests), `tests/resolve_limit.rs` (3), `tests/resolve_join.rs` (4) and `tests/resolve_deadline.rs` (3), 22 in all, the rows marked A3 above. Each fails at a `todo!()`: 21 at `Resolver::resolve`, and `resolve_error_is_loggable` at `ResolveError::fmt`, before it resolves; none can pass before the change. `resolve_future_is_send` checks `Send` at compile time and then drives one resolve, as `create_future_is_send` does, so it too reaches the stub.
- **New helpers** in `tests/resolve_common/mod.rs`, a new module, so `tests/common/mod.rs` stays as frozen: `impl Timer for ManualClock` (ready once `now() >= at`, never waking); a `ReadStore`, one node's view of a shared `MemStore` whose `url_by_code` follows a script of `Read` steps (`Pass`; `Fail(StoreError)`; `Hold`, which reads on its first poll and answers when its handle is released or failed; `Stall(d)`, which never answers, moves the clock by `d` each poll and records the clock when its future is dropped; `After(d)`, which moves the clock by `d` and reads in the same poll), with every read past the script passing or, with `otherwise`, failing, and which counts reads, lookups and inserts; `poll_once`, which polls a pinned future once on the test thread; `drive` and `finish`, which poll to the end and fail after 100,000 polls instead of hanging; and `miss_code`, distinct never-issued codes. A held read fails after 100,000 polls and a stalled one after 10,000, so a resolver with no deadline fails its test rather than hanging it.
- **How the interleavings are forced.** The join and deadline tests poll each caller's future by hand on one thread: the loader first, until its read is held, then each joiner once, which must return `Pending` with the store's read count unchanged, showing it waits on the load rather than reading. Releasing the hold and polling again decides the order, every run. The create tests' threads and `Gate` can't do this: whether a thread has joined moka's load is not observable from outside, so a threaded test could only fail by luck. moka coalescing across threads is moka's, not retested (Not proven here).
- **Frozen tests changed.** None. The 63 tests stay as approved, and `tests/common/mod.rs` is not touched.
- **The Scope line** (impl-run.md, a dropped strong read on the real store client) adds no test: no in-process store holds a connection to leave in flight. It adds a Not proven here line and a Follow-ups line for Task 4.
- **Where a test depends on moka** (read at A3.T0 in moka 0.12.16, which `Cargo.lock` pins, src/future/value_initializer.rs, `try_init_or_read`). A waiter on another caller's load gets that load's `Err` as its own (`WaiterValue::Ready(Err(e)) => return InitErr(..)`), so a joiner of a miss or a failed read learns it without a read, and decision 13's re-read is the resolver's own. When the loading caller is dropped, its `WaiterGuard`'s `Drop` sets `EnclosingFutureAborted` and removes the waiter, and each waiter retries from the start, inserts its own waiter and evaluates its own init, so `a_dropped_loader_hands_off` expects the hand-off, and design.md's assumed row on it holds. A scratch probe against moka 0.12.16, polling by hand with a no-op waker, showed the same three behaviors (one read for a loader and a joiner, the loader's `Err` returned to the joiner, a joiner's own init after the loader's future is dropped), that a joiner polled again after the release makes progress with no wake, and that `try_get_with`'s future is `Send` for a `Send` init.
- **Test plan change: a joiner of a shed load.** `joiner_shares_its_loaders_failure` no longer holds the planned case of a loader whose read is shed. The bucket is checked inside the load with no `await` before it, so a shed load ends in the loader's first poll, before any caller can join it on one thread; across threads only luck, or a hook between moka's waiter and the bucket that the crate doesn't have, would make one join. The rule stays decision 13's and is the same branch as a joiner of a failed read, which the test pins; a re-read there would go through the same bucket, so no row turns on it.

## Not proven here

- **FR2's, FR7's and NFR12's gRPC answers.** The tests prove the `ResolveError` the engine returns; that it becomes NOT_FOUND, INVALID_ARGUMENT, or UNAVAILABLE with `RetryInfo` at 1 s is Task 6's mapping.
- **NFR4's p99.** Only the 45 ms deadline is tested. That 45 ms keeps a resolve under 50 ms at p99, and what the cache and a strong read cost, need a live store and a load; the RFC calls the figure untuned.
- **NFR3's hit rate, and the cache's admission and bound.** That TinyLFU keeps the hot links, that a 16 GiB bound holds them, and that weighted entries stay under `cache_bytes` are moka's, which bounds by weighted size in deferred maintenance (docs.rs moka 0.12.16, read 11/27/26). The hit rate h is unmeasured (Amendment 11/27/26, Q2).
- **NFR13 at its rate, and NFR10's resolve percentage.** The tests prove that the limit sheds past its rate, that misses are never cached, and that hits and creates don't pay for misses. That 10,000 misses a second leave NFR4 holding across 12 nodes needs a fleet and a load.
- **NFR9 on the real store.** The tests prove the engine never answers NOT_FOUND from a read that began before the call, over a store that is linearizable. That CockroachDB's strong read is, within its clock offset bound, is Task 4's and the operator's (rfc.md, Failure Modes).
- **A dropped strong read on the real store client** (impl-run.md, Scope; design.md Evidence, "A dropped strong read leaves the CockroachDB store client usable for the next call", assumed; review.md A3.2-2). The engine drops a pending `url_by_code` future when its deadline wins (decision 11), when its loader is dropped and a joiner takes over (decision 13), and when the caller cancels the call. `stalled_read_is_unavailable_at_45_ms` proves the drop happens, over a `ReadStore` that holds no connection, so a drop costs it nothing. That the Postgres-wire client Task 4 picks doesn't hand the dropped read's connection back to its pool with the query still in flight, so that the next read on it fails or gets the old reply, needs that client and a live database. It is Task 4's (Follow-ups); rfc.md's Task 4 row doesn't list it yet.
- **moka's coalescing across threads.** The join tests force their order on one thread (Test plan, A3). That moka coalesces the same way when callers run on several threads is moka's.
- **The strong-read pool and the health port's store check.** Task 6.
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
- `moka` 0.12 (newest 0.12.16, crates.io, read 11/27/26), `default-features = false`, `features = ["future"]` (A3): the resolve path's cache, as rfc.md, Resolve Path step 1 names it, for TinyLFU admission, a bound by weighted size and coalesced loads (decision 15). The `future` feature adds `async-lock`, `event-listener` and `futures-util`, and no runtime; moka always brings `crossbeam-*`, `parking_lot`, `smallvec`, `tagptr` and `uuid` (docs.rs moka 0.12.16 features page, read 11/27/26). MSRV 1.71.1. Checked at the tests stage against 0.12.16, which `Cargo.lock` pins: `default-features = false` with `future` builds; `try_get_with`'s future is `Send` with a `Send` init; a waiter receives the evaluated init's `Err`; and a dropped evaluating future hands the load to a waiter (Test plan, A3). `Cache`'s `Debug` prints every entry, so `Resolver`'s is written by hand (Types).
- No async runtime. The tests' `block_on` polls with `std::task::Waker::noop()`, which works because `MemStore`'s futures are always ready and `FaultyStore` blocks the polling thread itself. The resolve tests' `ReadStore` and `Timer` return `Pending` without waking, which a busy-polling `block_on` and the hand-polled join tests both handle; a real executor needs a `Timer` that wakes, which the service crate's will (Follow-ups).

## Checks

```sh
cargo fmt -p url-shortener -- --check
cargo clippy -p url-shortener --all-targets -- -D warnings
cargo test -p url-shortener --no-fail-fast
```

## Follow-ups

- **Task 4, CockroachDB store.** The DDL and a `LinkStore` over it, with integration tests that run only when a database URL is supplied (Amendment 11/27/26). It needs a Postgres-wire client and an async runtime, so it fits a second crate that depends on this one. Its client timeout must report `StoreError::Timeout`, since the engine doesn't time store calls itself.
- **Task 4, a dropped strong read** (A3, impl-run.md Scope; review.md A3.2-2). Task 4's integration tests, when a database URL is supplied, drop a `url_by_code` future mid-read (a stalled query cut off by a timer, as the engine's 45 ms deadline does) and then check that the next reads on the same client, enough to reuse every pooled connection, return the right rows. If the client leaves the connection in flight, the store's `url_by_code` must discard or cancel it before reuse, and that is Task 4's code, not the engine's. Under Not proven here.
- **Task 6, gRPC service.** The proto, `tonic` with TLS, per-RPC limits and pools, the `BadRequest` and `RetryInfo` details, and the health port. It also owns a `Timer` over `tokio::time` that wakes its task, the values of `ResolveLimits`, and the mapping of `ResolveError` to status codes.
- **Outcome reasons for the metrics** (A3). Resolve latency by outcome (cache, store, NOT_FOUND, UNAVAILABLE) and UNAVAILABLE by reason (rfc.md, Failure Modes, Metrics) need the engine to say whether a hit came from the cache and why a call was UNAVAILABLE (deadline, shed, store error); `ResolveError` and `CreateError` don't carry it today.
- **Coalesced re-reads** (A3, decision 13). Joiners of a load that missed each re-read; routing their re-reads through the cache would make that one read, if the window around a create ever shows in the store's read rate.
- **For the user at A3 plan approval:** the crate's size, four mechanisms against the spec's one to three (Mechanisms). The plan keeps the resolve path in this crate, as A3's text puts it in the core engine; the other route splits it into a second crate over this one's types.
- **For the user at A3 plan approval:** decisions 9 to 15 under Types: a `Resolver` beside `Engine`; byte-exact parsing with an empty code `Invalid` (the other reading answers it NOT_FOUND); one 45 ms race per call; no retry on a store error; a joined miss re-read once and directly, with a joiner of a failed or shed load `Unavailable`; a token bucket of one second's reads, starting full; and `moka` rather than a hand-written cache. The RFC doesn't settle any of them.
- **Metrics** for code collisions, serialization retries and SHA-256 collisions (Failure Modes). The engine returns the outcomes, and the service crate counts them.
- **For the user, decided at R0:** decision 6 under Types, the default port dropped only as written (`:080` stays). Treating any numeric 80 as default would merge more URLs under FR9; the RFC doesn't settle it.
- **For the user, decided at R1:** decision 7 under Types, control bytes rejected and an interior space accepted. Rejecting the space too would mean RFC 3986's full character grammar for FR5, which also rejects the non-ASCII paths and IDN hosts the RFC accepts; FR5's "absolute http or https URL" doesn't settle which.
- **For the user at A2 plan approval:** decision 8's variant for a host-less input. The plan follows the RFC's `InvalidUrl` sketch, `Unparseable`, and rewrites the frozen `rejects_non_http` for its seven host-less inputs. The other route keeps `NotAbsoluteHttp`, as T1-3 decided, rewrites no frozen test, and leaves the crate's variant different from the RFC's. Either way every such input is rejected with INVALID_ARGUMENT; only the `BadRequest` reason differs. The `\` split itself is A2's text and isn't a choice.
- **For the user at plan approval:** the five decisions under Types (6 inserts then UNAVAILABLE, the restart boundary, ASCII host lowercasing, FR5's check order, and the own-domain check on the parsed host with a trailing dot ignored). The RFC doesn't settle any of them.

## Revision log

- T0: (11/27/26) Created `src/Cargo.toml` (workspace) and `src/Cargo.lock`; the crate `src/url-shortener/` with `Cargo.toml` (rand 0.10.4 with `sys_rng`, sha2 0.11.2, url 2.5.9), `src/lib.rs`, `src/normalize.rs`, `src/code.rs`, `src/store.rs`, `src/create.rs`; tests `tests/normalize.rs` (16), `tests/code.rs` (5), `tests/create.rs` (23), `tests/common/mod.rs`. Every logic body is `todo!("<item>")`, and the three `Arc<S>` forwards are `async move { todo!() }`. Real bodies: `Domain::new` (ASCII-lowercases) and the plain constructors `MemStore::new`, `MonotonicClock::new`, `Engine::new`, the `Default` impls that call them, and the accessors `Domain::as_str`, `NormalizedUrl::as_str`, `UrlHash::as_bytes`, `Code::as_str`, `ShortUrl::as_str`, `ShortUrl::code`. Types changed from the plan: `MemStore::len` is `row_count` (clippy `len_without_is_empty`); `StoreError` and `InsertError` derive `Clone, Copy`; `Default` for `MemStore` and `MonotonicClock`; `generate`'s contract now says one byte per character, used or rejected, which the uniformity test relies on. Test plan change: the uniformity test feeds each byte value alone through a constant RNG instead of a cycling stream, because a stream's per-character counts depend on how many bytes `generate` requests at a time and how many it discards, so a correct generator could fail it. Its RNG serves all three `TryRng` methods instead of panicking on two. Additions within existing rows: `drops_only_default_ports` checks an empty port stays (rfc.md, Normalizer); `length_boundary` checks a 2,048-character, 2,049-byte URL; `deadline_boundary` checks that 100 ms plus 50 ms over two restarts is `Unavailable`; `retryable_errors_restart` also faults the insert and the read-back; `repeat_create_returns_same_code` repeats on a second node. The `url` crate's acceptance of the inputs the tests rely on was checked with a scratch program against url 2.5.9 (empty port, trailing NBSP, `%73hort.ly` and `short.ly.` hosts, bracketed IPv6, the three unparseable inputs). Commands, from `src/`: `cargo fmt -p url-shortener -- --check` exit 0; `cargo clippy -p url-shortener --all-targets` exit 0, warnings only in `src/` (unused stub parameters and fields, `manual_async_fn` on the `Arc` forwards), none in `tests/`; `cargo test -p url-shortener --no-fail-fast` compiled and ran 44 tests: 0 passed, 44 failed, each at a panic starting `not yet implemented` (`normalize` 19, `Engine::create` 17, `Code::parse` 3, `generate` 3, `OsCodes::next_code` 1, `InvalidUrl::fmt` 1). Passed against stubs: none. The lead's record is impl-checks/T0.md.
- T1: (11/27/26) Tests round 1. Source: `src/code.rs` (`Display` and `Error` for `RngUnavailable`), `src/store.rs` (the same for `StoreError` and `InsertError`), `src/create.rs` (the same for `CreateError`; `#[derive(Debug)]` on `Engine`), every new `fmt` body `todo!("<Type>::fmt")`; `src/normalize.rs` (`NotAbsoluteHttp`'s doc names the empty host). Tests: `tests/normalize.rs` (`rejects_non_http` gains 5 empty-host inputs; `rejects_own_domain_and_subdomains` gains the backslash form; new `own_domain_is_the_given_one`), `tests/code.rs` (`generate_yields_nine_alphanumerics` checks no repeats; `os_codes_are_valid_and_distinct` checks every position takes 62 characters), `tests/create.rs` (new `uses_the_engine_domain` and `errors_and_engine_are_loggable`; `repeat_create_returns_same_code` runs over two `FaultyStore`s with scripted codes and counts draws and inserts; `store_unavailable_fails_fast` covers the lookup, the insert and the read-back). `impl.md`: Types, decision 4, Test plan (47 tests). Real bodies added: none; `Engine`'s `Debug` is a derive. Commands, from `src/`: `cargo fmt -p url-shortener -- --check` exit 0; `cargo clippy -p url-shortener --all-targets` exit 0, warnings only in `src/` (unused stub parameters and fields, `manual_async_fn` on the `Arc` forwards), none in `tests/`; `cargo test -p url-shortener --no-fail-fast` compiled and ran 47 tests: 0 passed, 47 failed, every panic starting `not yet implemented` (`Engine::create` 27, `normalize` 20, `Code::parse` 3, `generate` 3, `CreateError::fmt` 1, `InvalidUrl::fmt` 1, `OsCodes::next_code` 1; the race tests panic once per node thread). Passed against stubs: none.
- R0: (11/27/26) Filled every `todo!()`. `src/normalize.rs`: `InvalidUrl`'s `Display`; `normalize` over the private `normal_form` (the Appendix B split, FR4's rules, the empty-host check), `split_host_port` and `on_domain`; `UrlHash::of` (sha2); a `#[cfg(test)]` module of 3 unit tests (decision 6, added under Types). `src/code.rs`: `Code::parse`; `generate` (bytes below 248 mapped by `% 62`, requesting only the characters still missing); `OsCodes::next_code` over `SysRng`; `RngUnavailable`'s `Display`. `src/store.rs`: the `Arc<S>` forwards call `S`'s methods directly, with no `async` block; `StoreError` and `InsertError` `Display`; `MemStore` over one mutex, the `url_hash` conflict checked before the code conflict as the trait's contract orders them, a poisoned lock recovered. `src/create.rs`: `MonotonicClock::now`, `CreateError`'s `Display`, `Engine::create` with a private `attempt` and `Stop`; the doc says phase 3 follows an `Ok` or `CodeTaken` insert (T2-2). New test file `tests/create_deadline.rs` (2 tests, T2-1). Frozen tests changed: none; the four files under `tests/` that impl-checks/T1.sha256 lists hash the same. Commands, from `src/`: `cargo test -p url-shortener --no-fail-fast` 52 passed, 0 failed (unit 3, code 5, create 25, create_deadline 2, normalize 17); `cargo fmt -p url-shortener -- --check` exit 0; `cargo clippy -p url-shortener --all-targets -- -D warnings` exit 0; `cargo test -q -p url-shortener --test create` 30 runs, 30 passed; no `todo!` or `unimplemented!` under `src/url-shortener/`. Mutation check for T2-1: an engine that restarts unchecked after an insert or read-back `Retryable`/`Timeout` passed all 47 frozen tests and failed both `create_deadline` tests; the source was restored from a copy and diffed equal. The lead's record is impl-checks/R0.md.
- R1: (11/27/26) Review round 1. `src/normalize.rs`: `normalize` rejects a normalized form holding an ASCII control byte as `Unparseable`, after the length check and before `url` parses it (R1-1); `InvalidUrl::Unparseable`'s and `normalize`'s docs say so; `UrlHash::of` gains a one-line contract (R1-2). `src/create.rs`: `Clock` gains its `See` line (R1-2). `src/store.rs`: `MemStore` gains its `See` line (R1-2). New test file `tests/normalize_controls.rs` (5 tests). `impl.md`: decisions 4 and 7 under Types, the Types sketch's `Unparseable` comment, Test plan (57 tests), Follow-ups. Frozen tests changed: none; against impl-checks/R0.sha256 only `src/create.rs`, `src/normalize.rs` and `src/store.rs` changed and `tests/normalize_controls.rs` is new. Commands, from `src/`: `cargo test -q -p url-shortener --test normalize_controls` against the R0 source, before the fix: 2 passed, 3 failed (`rejects_the_probed_control_inputs` got `Ok("http://a.com/x\r\nSet-Cookie: s=1")`, `rejects_every_ascii_control_in_every_part` got `Ok("http://u\0s@a.com")`, `control_in_own_domain_is_rejected` got `Err(OwnDomain)`); after the fix, `cargo fmt -p url-shortener -- --check` exit 0, `cargo clippy -q -p url-shortener --all-targets -- -D warnings` exit 0, `cargo test -q -p url-shortener --no-fail-fast` 57 passed, 0 failed (unit 3, code 5, create 25, create_deadline 2, normalize 17, normalize_controls 5); no `todo!` or `unimplemented!` under `src/url-shortener/`.
- A2.T0: (11/27/26) Amendment A2, tests stage. New `tests/normalize_backslash.rs` (5 tests): `backslash_ends_the_authority` (FR4), `default_port_before_a_backslash_is_dropped` (FR4), `backslash_is_not_a_slash` (FR9), `the_split_host_is_lowercased_and_checked` (FR4, FR5), `no_split_host_is_unparseable` (FR5). Frozen test rewritten: `tests/normalize.rs` `rejects_non_http` (FR5, decision 8), its seven host-less inputs (`http:a.com`, `https:/a.com`, `http:///x`, `http:///evil.example/p`, `https://`, `http://:80/`, `http://user@/x`) now expect `Unparseable`, its eight scheme inputs still `NotAbsoluteHttp`. `src/normalize.rs`: docs only, no logic: `InvalidUrl`'s check-order line, `NotAbsoluteHttp`'s and `Unparseable`'s docs, `normalize`'s FR4 list gains the `\` split. No other test or source file touched. `url` 2.5.9 was probed from a scratch program on every A2 form the tests expect accepted (each parses, with the host the tests' own-domain cases rely on: `evil.example`, `u`, `short.ly`) and on the nine host-less inputs (eight repaired to a host, `http://u@\a.com/` rejected as an empty host, so the Test plan row's claim was corrected). Commands, from `src/`: `cargo fmt -p url-shortener -- --check` exit 0; `cargo clippy -q -p url-shortener --all-targets -- -D warnings` exit 0; `cargo test -p url-shortener --no-fail-fast` compiled and ran 62 tests: 56 passed, 6 failed, the six this entry names, each on an assertion (`rejects_non_http` got `NotAbsoluteHttp` for `http:a.com`; `backslash_ends_the_authority` got `http://a.com\path`; `default_port_before_a_backslash_is_dropped` got `http://a.com:80\x`; `backslash_is_not_a_slash` found `http://a.com\Path` and `http://a.com\path` equal; `the_split_host_is_lowercased_and_checked` got `http://EVIL.example\@short.ly/P`; `no_split_host_is_unparseable` got `Ok("http://\a.com/x")`). Passed before the change: none.
- A2.T1: (11/27/26) A2 tests round 1. `tests/normalize_backslash.rs` `backslash_ends_the_authority` (FR4) gains four assertions, after its six A2.T0 cases, and a doc sentence: `http://A.com/P\Q`, `http://A.com?Q\R`, `http://A.com#F\G` and `http://u@A.com/P\@B` keep everything after the host byte for byte (A2.T1-1). The four new assertions pass before the change; the test still fails, at its first A2.T0 case. `impl.md`: decision 4's last sentence (A2.T1-2), the Test plan row and the `### A2` paragraph. No source file and no other test touched. Commands, from `src/`: a throwaway `tests/zz_probe_tmp.rs` running the four inputs against the crate as it stands, removed after: 1 passed, each `Ok` with the expected form; `cargo fmt -p url-shortener -- --check` exit 0; `cargo clippy -q -p url-shortener --all-targets -- -D warnings` exit 0; `cargo test -p url-shortener --no-fail-fast` compiled and ran 62 tests: 56 passed, 6 failed, the six A2.T0 names, on the same assertions (`backslash_ends_the_authority` still got `http://a.com\path` for its first case). Passed before the change: none.
- A2.R0: (11/27/26) Amendment A2, implementation stage. `src/normalize.rs` only: the private `normal_form` returns `Result<String, InvalidUrl>` instead of `Option<String>`, `NotAbsoluteHttp` for a missing or non-http(s) scheme and `Unparseable` for no `//` or an empty split host (decision 8), and `normalize` passes its error through; the authority now ends at the first `/`, `?`, `#` or `\`; `normal_form`'s doc names the A2 split and its two variants, and a comment says why `http:\\a.com` gets no authority though `url` repairs it; the comment on the parsed-host check drops "reads `\` as a path separator", now true of the split too, and keeps percent-encoding and IDNA as its reason. The last-`@` comment is unchanged: with the authority ending at `\`, it is true again. New unit test `no_split_host_comes_before_the_length` in the same file's `#[cfg(test)]` module: `http://\a.com/` and `http:a.com/` followed by 2,048 bytes are `Unparseable`, not `TooLong` (decision 4). `InvalidUrl`'s `Display` texts unchanged, as the `### A2` paragraph planned. Frozen tests changed: none; against impl-checks/A2.T1.sha256 only `src/normalize.rs` differs. Commands, from `src/`: `cargo fmt -p url-shortener -- --check` exit 0; `cargo clippy -q -p url-shortener --all-targets -- -D warnings` exit 0; `cargo test -q -p url-shortener --no-fail-fast` 63 passed, 0 failed (unit 4, code 5, create 25, create_deadline 2, normalize 17, normalize_backslash 5, normalize_controls 5); no `todo!` or `unimplemented!` under `src/url-shortener/src` or `tests`.
- A3.T0: (11/27/26) Amendment A3, tests stage. `src/url-shortener/Cargo.toml`: `moka` 0.12 with `default-features = false` and `future` (0.12.16 in `src/Cargo.lock`, with its new dependencies). New `src/resolve.rs`: `Timer`, `ResolveLimits`, `ResolveError` (with `std::error::Error`), `Resolver` with a hand-written `Debug`, a private `ReadBudget` and `weight`, as Types sketches them. Stubs: `Resolver::resolve`, `ResolveError::fmt`, `Resolver::fmt` and `weight` are `todo!("<item>")`. Real bodies: `Resolver::new`, a plain constructor that builds the moka cache with `max_capacity(cache_bytes)` and the `weight` weigher, and a `ReadBudget` holding only the rate, whose state is the implementation stage's. `src/lib.rs`: `mod resolve`, the four new exports, and the crate doc names the resolve path. `src/store.rs`: `url_by_code`'s doc only (the resolve path's only store call; create never makes it). New tests, 22 (FR2, FR6, FR7, NFR9, NFR10, NFR12, NFR13; rfc.md, API, Serving Tier and Resolve Path): `tests/resolve.rs` (12), `tests/resolve_limit.rs` (3), `tests/resolve_join.rs` (4), `tests/resolve_deadline.rs` (3), and the helper module `tests/resolve_common/mod.rs`. Frozen tests changed: none; no file under `tests/` that impl-checks/A2.R0.sha256 lists was touched. Types changed from the plan: `Resolver`'s `Debug` is hand-written, since moka's prints every entry. Test plan changes: `joiner_shares_its_loaders_failure` drops the shed-load case, which no single-thread order can reach (Test plan, A3), and runs all three store errors over a seeded code; `sheds_strong_reads_past_the_limit` counts the cached code's load as the first of the 5,700 reads; additions within rows, listed in each row: more parse inputs, a never-issued code in `a_dropped_loader_hands_off` and in both deadline tests, the budget spent by a real miss rather than a rate of 0 in `short_code_is_not_found_without_a_store_read`. moka 0.12.16's source was read for the three questions the plan left to this stage (Test plan, A3; Dependencies), and a scratch probe against it confirmed them. Commands, from `src/`: `cargo fmt -p url-shortener -- --check` exit 0; `cargo clippy -p url-shortener --all-targets` exit 0, warnings only in `src/resolve.rs` (the unused `short_url` parameter and the unread `Resolver` and `ReadBudget` fields), none in `tests/`; `cargo test -p url-shortener --no-fail-fast` compiled and ran 85 tests: 63 passed (unit 4, code 5, create 25, create_deadline 2, normalize 17, normalize_backslash 5, normalize_controls 5), 22 failed, each the A3 test it names, each at a panic starting `not yet implemented` (`Resolver::resolve` 21, `ResolveError::fmt` 1). Passed before the change: none. Throwaway check, outside the crate: a scratch copy of `src/` with a minimal `Resolver` (byte-exact parse, `try_get_with` with a flag for whether its own init ran, a nanosecond token bucket, a poll-the-work-first race) ran the 22 tests: 21 passed at first, and `resolve_error_is_loggable` failed because `MemStore`'s own `Debug` prints its rows, so the test now compares the URL's count with the store's `Debug` instead of requiring none; then 22 passed. Twelve mutations of that copy each failed the tests that pin the rule: a joiner that keeps the shared miss (`joined_miss_re_reads`, `deadline_counts_from_the_call_start`), a joiner that re-reads after a failure, a store error read as no row, one retry of a failed read, the budget taken before the cache, no cache, no deadline, a 46 ms deadline, an uncapped bucket (`limit_refills_at_its_rate`), a store read for a short code, and a trailing `/` or an empty code accepted (`parses_only_the_exact_short_url_form`). The copy was then deleted; the crate's `src/resolve.rs` holds no logic.

## Objection responses

- T1-1: accepted. `tests/normalize.rs` `own_domain_is_the_given_one` rejects `sho.rt`, `a.sho.rt` and `SHO.RT:8443` under `Domain::new("sho.rt")` and accepts `short.ly`; `tests/create.rs` `uses_the_engine_domain` builds an engine on `sho.rt`, checks the short URL is `https://sho.rt/<code>`, that `http://a.sho.rt/x` is `Invalid(OwnDomain)` through the engine, and that `http://short.ly/x` is stored.
- T1-2: accepted. `tests/code.rs` `os_codes_are_valid_and_distinct` asserts each of the 9 positions takes all 62 characters over the 10,000 draws; `generate_yields_nine_alphanumerics` asserts the 1,000 codes don't repeat. Each doc comment states the false-failure bound.
- T1-3: accepted. An empty host is `NotAbsoluteHttp` (decision 4 updated, `InvalidUrl::NotAbsoluteHttp`'s doc in `src/normalize.rs`). `tests/normalize.rs` `rejects_non_http` adds `http:///x`, `http:///evil.example/p`, `https://`, `http://:80/` and `http://user@/x`, so the empty-host check is ours and runs before `url` parses: url 2.5.9 would read `http:///x`'s host as `x` (the reviewer's probe).
- T1-4: accepted. `tests/create.rs` `repeat_create_returns_same_code` gives node A one scripted code and node B none (a draw past the script panics), over two counting `FaultyStore`s, and asserts draws `(1, 0)` and inserts `(1, 0)` after the three creates.
- T1-5: accepted. `tests/create.rs` `store_unavailable_fails_fast` runs three cases, `Unavailable` on the lookup, the insert and the read-back, and asserts `Unavailable` after 1, 2 and 3 store calls: none after the failing one, so neither a restart nor a read-back after a failed insert passes.
- T1-6: accepted. `tests/normalize.rs` `rejects_own_domain_and_subdomains` adds `http://short.ly\@evil.example/`, `OwnDomain` by the parsed host under decision 5.
- T1-7: accepted. `Display` and `std::error::Error` for `CreateError` (`src/create.rs`), `StoreError` and `InsertError` (`src/store.rs`), `RngUnavailable` (`src/code.rs`), bodies `todo!()`; `#[derive(Debug)]` on `Engine`. `tests/create.rs` `errors_and_engine_are_loggable` requires each to be `std::error::Error + Send + Sync + 'static` with distinct non-empty variant texts, and formats an `Engine<MemStore>` with `{:?}`.
- T2-1: accepted. `tests/create_deadline.rs`: `retryable_insert_respects_deadline` (a wrapper store moves the clock on each insert, over a `FaultyStore` scripted `Insert::Fail(Retryable)`) and `timed_out_read_back_respects_deadline` (`Lookup::Pass, Lookup::FailAfter(.., Timeout)`), each at 149 ms (restarts, succeeds) and 150 ms (`Unavailable`, no store call after the fault). The deadline is checked in one place, `Engine::create`'s `Stop::Restart` arm in `src/create.rs`, whichever call asked for the restart.
- T2-2: accepted. `src/create.rs`, `Engine::create`'s doc, phase 3: "after the insert returns `Ok` or `CodeTaken`".
- R1-1: accepted. `src/normalize.rs`, `normalize`: a normalized form with any byte `is_ascii_control` (0x00 to 0x1F, 0x7F) is `Unparseable`, checked after `TooLong` and before `url::Url::parse`, so decision 4's order holds. `tests/normalize_controls.rs` pins the probe's five inputs, every control in every URL part, the own-domain spelling with a tab, the trim still running first, and an interior space outside the host accepted and kept. Decision 7 under Types records the choice and why the space stays; a Follow-ups line puts it to the user.
- R1-2: accepted. `src/create.rs`, `Clock`: "See design-doc/url-shortener/rfc.md, Create Path, Error handling." `src/store.rs`, `MemStore`: "See design-doc/url-shortener/rfc.md, Serving Tier and Data model and storage." `src/normalize.rs`, `UrlHash::of`: "The SHA-256 of `url`'s bytes, so equal URLs (FR9) share one hash."
- A2.T1-1: accepted. `tests/normalize_backslash.rs` `backslash_ends_the_authority` adds the four inputs the review names, `\` after a `/`, `?`, `#`, and after a `/` with userinfo before the host, each expected byte for byte. They pass against the crate as it stands (A2.T1 probe), and the test keeps its A2.T0 cases that fail today. By the review's own probe output, its probe-2 split gives `http://a.com/p\Q`, `http://a.com?q\R` and `http://a.com#f\G` for the first three, so those assertions would fail it; I did not rerun that probe.
- A2.T1-2: accepted. `impl.md` decision 4's last sentence now says the tests pin inputs that break one rule under the split, and names `http://\short.ly/` and `http:\\short.ly\x` as such: no split host, so the own-domain check never sees them.
