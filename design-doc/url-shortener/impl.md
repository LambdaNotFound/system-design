Covers: 2 amendments, 0 scope lines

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
    /// Strong read (NFR9). Unused by the engine; the resolve path and the tests read through it.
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

Behavior the RFC leaves open, decided here for plan approval:

1. **Attempts.** The RFC says "generate a new code and go to 2, at most 5 times". Read as: the first code plus at most 5 new ones, so at most 6 inserts per create. design.md's R1-11 speaks of a create's "5 retries". When the read-back finds no row after the 6th insert, the create returns `Unavailable`. The RFC doesn't say what happens then; UNAVAILABLE matches its Error handling paragraph, since FR3 makes the client's retry safe.
2. **Restarts.** `Retryable` or `Timeout` from any store call restarts at phase 1 while less than 150 ms have passed since the create began; at 150 ms or later the create returns `Unavailable`. `StoreError::Unavailable` returns `Unavailable` without a restart. A restart doesn't reset the attempt count.
3. **Host lowercasing is ASCII.** FR4 says "host lowercased", and the RFC splits with RFC 3986's Appendix B, whose case rule (6.2.2.1, cited in design.md) covers ASCII. A non-ASCII host keeps its bytes, under Amendment 11/27/26's decision on Q7 that FR4 gets no further edge-case rules. Userinfo and port are not host, so their case stays.
4. **FR5's checks run in this order**, and an input that breaks more than one rule gets the first reason: scheme absent or not http/https (`NotAbsoluteHttp`); no split host, meaning no `//` authority (`http:a.com`, `http:\\a.com\x`) or an authority whose host is empty (`http:///x`, `https://`, `http://:80/`, and since A2 `http://\a.com/x`) (`Unparseable`, decision 8; before A2 this was `NotAbsoluteHttp`, tests round 1, T1-3); normalized form over 2,048 bytes (`TooLong`); an ASCII control byte in the normalized form, or rejected by `url::Url::parse` (`Unparseable`, decision 7); host on the own domain (`OwnDomain`). The host check keeps its place before the length check, where T1-3 put it, so only a host-less input over 2,048 bytes gets a different reason than the RFC's listing order would give it, and both are rejections. Tests pin only inputs that break one rule under the split. `http://\short.ly/` and `http:\\short.ly\x` are among them: they have no split host, so they never reach the own-domain check, though `url` would read their host as `short.ly`.
5. **The own-domain check reads the host `url` parses**, so a percent-encoded or IDNA-mapped spelling of the domain is caught. The check also ignores one trailing dot. This is acceptance only: the stored form stays FR4's output.
6. **The default port is dropped only as written** (decided at R0): `:80` for http and `:443` for https, byte for byte. `:080` and `:0443` stay, under Amendment 11/27/26's decision on Q7 that FR4 gets no further edge-case rules. In the split, the host is what follows the last `@`, as `url` reads it, and the port is everything after the first `:` past the host, so `http://a.com:80:80/` keeps both and is `Unparseable` rather than becoming the valid `http://a.com:80`.
7. **Control characters are rejected; an interior space is not** (decided at R1, review round 1, R1-1). A normalized form that holds any byte from 0x00 to 0x1F, or 0x7F, is `Unparseable`. The line is drawn at what the `url` crate would repair silently or what can't go back out verbatim: url 2.5.9 strips tab, CR and LF, so it accepts a string that names a different URL than the stored bytes, and FR2 hands those bytes back verbatim, which puts a CRLF into a later front end's `Location` header (impl-run.md C1). An interior space outside the host stays accepted and is kept byte for byte (`http://a.com/a b`): `url` percent-encodes it rather than dropping it, and so names the same resource as the stored form, as it does for `"`, `<`, `>` and non-ASCII. Rejecting it means taking on RFC 3986's whole character grammar, which would also reject the non-ASCII paths and IDN hosts the RFC's Normalizer section accepts, and FR4 adds no rule (Amendment 11/27/26, Q7). A space in the host was already `Unparseable` (`url` rejects it). A C1 control such as U+0085 is non-ASCII and gets no rule. The check runs after FR4's trim, so leading and trailing space, tab, CR and LF are still trimmed, and a leading form feed is still `NotAbsoluteHttp`. Amendment A2's FR5 paragraph states this same rule, so A2 adds no code or test for it.
8. **A backslash ends the authority, and no split host is `Unparseable`** (Amendment A2; rfc.md, Normalizer; impl-run.md C2 and D2; review R2-1). After the scheme check, the authority runs from `//` to the first `/`, `?`, `#` or `\`, so in `http://A.COM\Path?Q#F` only `A.COM` is lowercased and the form is `http://a.com\Path?Q#F`. A2 applies the rule "for http and https"; the split applies it to every input that reaches it, which is the same thing, since any other scheme is already `NotAbsoluteHttp`. What follows is FR4's rules unchanged: the path runs from the `\` to the next `?` or `#`, a default port before the `\` is dropped (`http://a.com:80\x` to `http://a.com\x`), and only a trailing `/` is removed, never a `\`. The `\` is kept as given, never rewritten to `/`: A2 gives no such rule, so `http://a.com\Path` and `http://a.com/Path` are different URLs under FR9, though `url` 2.5.9 reads both with path `/Path` (review round 2's R2-1 probe), and FR9's byte equality gives them two codes. A `\` in what was userinfo now ends the authority first, so `http://EVIL.example\@Short.LY/P` has host `evil.example`, which is the part lowercased, and the form is `http://evil.example\@Short.LY/P`. The `//` itself stays strict: `http:\\a.com` and `http:/\a.com` have no split authority. Those forms, and `http://\a.com/x`, whose split authority is now empty, are ones `url` 2.5.9 repairs to host `a.com` (design.md, Evidence, the parse-and-join probe), so a host-less form is rejected before the `url` parse, as the RFC's validation sentence orders. The variant is `Unparseable`, as the RFC's `InvalidUrl` sketch maps "no split host" (design.md revision A2.2, answering A2.1-1, on RFC 9110 4.2.1 and 4.2.2: an http or https URI is the scheme, `://` and an authority with a non-empty host). That changes the variant for host-less inputs the crate rejected as `NotAbsoluteHttp` since T1-3, so the frozen `rejects_non_http` is rewritten for them (Test plan, A2). The behavior, a rejection with INVALID_ARGUMENT, is the same under either variant. The other route keeps `NotAbsoluteHttp` for every host-less input and rewrites no frozen test; the crate's variant would then differ from the RFC's sketch, and the `BadRequest` text would still say "with a host". The plan takes the RFC's mapping, which impl-run.md's Deferred line also names ("empty split host rejected as Unparseable"); it is put to the user at plan approval (Follow-ups).

## Test plan

Integration tests in `src/url-shortener/tests/`: `normalize.rs`, `code.rs`, `create.rs`, and `common/mod.rs` (a `block_on`, a `ManualClock`, `ScriptedCodes`, a single-use `Gate` that panics after 10 s instead of hanging when a node never arrives, `expect_crash` and `join`, which pass on any panic but the scripted crash unchanged, and a `FaultyStore`, one node's view of a shared `MemStore`, that can gate a lookup, fail a call, drop or land an insert while reporting an error, crash after an insert lands, return a forged row, advance the clock on a failing call, and count calls). The own domain is `short.ly`, except in the two tests that set it to `sho.rt` to show it is not fixed. Tests write the brief's numbers (2,048, 9, 150 ms, 5) as literals, never through the crate's constants.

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

47 tests approved at the tests stage, 52 after R0, 57 after R1, 62 at A2.T0, 63 after A2.R0 (a unit test of decision 4's order for a host-less form over 2,048 bytes). The concurrency tests use `std::thread::scope` and a `Gate` inside each node's `FaultyStore` that holds only that node's first `code_by_hash`, after its read, so every lookup misses before any insert, every run.

### A2

Amendment A2 changes FR4's split for http and https (the authority ends at the first `/`, `?`, `#` or `\`) and states in FR5 that a normalized form holding an ASCII control byte is not an absolute http or https URL. It touches one mechanism, the Normalizer, and in it only the private split in `normal_form`, the variant it returns for a host-less input, and the docs on `InvalidUrl`, `normalize` and `normal_form` that describe them (the comment on the last-`@` rule, false for `\` since R2-1, becomes true). The create protocol, the code generator and every other test are untouched.

- **FR4 (the `\` split, decision 8).** New file `tests/normalize_backslash.rs` with `backslash_ends_the_authority`, `default_port_before_a_backslash_is_dropped`, `backslash_is_not_a_slash` and `the_split_host_is_lowercased_and_checked`. Each fails against the crate as it stands: today's split takes `A.COM\Path` for the host and lowercases it, reads `80\x` as a non-default port, merges `\Path` with `\path`, and keeps `EVIL.example\@` as userinfo while lowercasing `Short.LY`. `backslash_ends_the_authority` also holds four inputs whose `\` follows the first `/`, `?` or `#` (A2.T1-1): they pass today and must still pass after the change, so they pin "the first" separator against a split that looks for `\` before the others.
- **FR5 (no split host).** `no_split_host_is_unparseable`, in the same file. It fails today because `http://\A.com/x` is accepted (host `\a.com` from the split, `a.com` from `url`), `http://\short.ly/` is `OwnDomain`, and the forms without `//` are `NotAbsoluteHttp`.
- **Frozen test rewritten.** `normalize::rejects_non_http`: its seven host-less inputs move from `NotAbsoluteHttp` to `Unparseable` (decision 8); its scheme inputs keep `NotAbsoluteHttp`. It fails today on those seven. This is the one frozen test A2 changes, and it changes only if the user approves decision 8's variant.
- **FR5 (control bytes).** Already in the crate since R1 (decision 7) and pinned by the five `normalize_controls` tests, which pass before and after A2. A2 names no test for it.
- **Docs.** The tests stage rewrites the public contract docs to A2: `InvalidUrl`'s order line, `NotAbsoluteHttp` (scheme only) and `Unparseable` (no split host first), and `normalize`'s list of FR4's rules (the `\` split). The private `normal_form` doc and its last-`@` comment change with the split at A2.R0. `InvalidUrl`'s `Display` texts are left as they are: `NotAbsoluteHttp`'s still says "with a host", which stays true of every URL it rejects; changing a text is logic, so it is A2.R0's if the review asks.
- **Frozen tests that keep passing.** `rejects_own_domain_and_subdomains`'s `http://short.ly\@evil.example/` stays `OwnDomain`: the split host is now `short.ly` too. Its comment says RFC 3986's split would put the host at `evil.example`, which stays true of the unamended Appendix B split, so the test is left as it is.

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
