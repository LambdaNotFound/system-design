//! The create protocol: one code per URL across racing nodes, lost commits and
//! crashes; stable codes across code collisions; fail-closed hash collisions;
//! and what is retried, for how long.
//! See design-doc/url-shortener/rfc.md, Create Path.

mod common;

use std::sync::Arc;
use std::time::Duration;

use common::{
    FaultyStore, Gate, Insert, Lookup, ManualClock, ScriptedCodes, block_on, code, domain,
    expect_crash, join, norm, seed, url_at,
};
use url_shortener::{
    Clock, CodeSource, CreateError, Domain, Engine, InsertError, InvalidUrl, LinkStore, MemStore,
    MonotonicClock, OsCodes, RngUnavailable, ShortUrl, StoreError, UrlHash, normalize,
};

const URL: &str = "http://example.com/menu";

fn clock() -> ManualClock {
    // Not zero, so an engine that reads elapsed time as `now()` is caught.
    ManualClock::at(Duration::from_secs(1))
}

fn node<S: LinkStore, C: CodeSource>(store: S, codes: C) -> Engine<S, C, ManualClock> {
    Engine::new(store, codes, clock(), domain())
}

fn node_with_clock<S: LinkStore, C: CodeSource>(
    store: S,
    codes: C,
    clock: &ManualClock,
) -> Engine<S, C, ManualClock> {
    Engine::new(store, codes, clock.clone(), domain())
}

fn created<S: LinkStore, C: CodeSource, K: Clock>(engine: &Engine<S, C, K>, raw: &str) -> ShortUrl {
    block_on(engine.create(raw)).unwrap_or_else(|e| panic!("create {raw:?}: {e:?}"))
}

fn code_of(short: &ShortUrl) -> String {
    short.code().as_str().to_owned()
}

/// Proves FR1 and FR6: create returns `https://short.ly/` and a 9-character code.
#[test]
fn returns_short_url_on_own_domain() {
    let engine = node(MemStore::new(), OsCodes);
    let short = created(&engine, URL);
    let code = short
        .as_str()
        .strip_prefix("https://short.ly/")
        .unwrap_or_else(|| panic!("{:?} is not on the own domain", short.as_str()));
    assert_eq!(code.len(), 9);
    assert!(code.bytes().all(|b| b.is_ascii_alphanumeric()), "{code:?}");
    assert_eq!(code, short.code().as_str());
}

/// Proves FR1, FR5 and FR6 for a deployment on another domain: the short URL is
/// on the engine's own domain, and that domain is the one FR5 rejects.
#[test]
fn uses_the_engine_domain() {
    let mem = Arc::new(MemStore::new());
    let engine = Engine::new(Arc::clone(&mem), OsCodes, clock(), Domain::new("sho.rt"));
    let short = created(&engine, URL);
    assert_eq!(
        short.as_str(),
        format!("https://sho.rt/{}", short.code().as_str())
    );
    assert_eq!(
        block_on(engine.create("http://a.sho.rt/x")),
        Err(CreateError::Invalid(InvalidUrl::OwnDomain))
    );
    let other = created(&engine, "http://short.ly/x");
    assert_eq!(
        url_at(&mem, &code_of(&other)).as_deref(),
        Some("http://short.ly/x")
    );
}

/// Proves FR2's stored half: the row holds the normalized form, not the raw input.
#[test]
fn stores_normalized_form() {
    let mem = Arc::new(MemStore::new());
    let engine = node(Arc::clone(&mem), OsCodes);
    let raw = "  HTTP://Example.COM:80/Menu/?Q=1#F \n";
    let short = created(&engine, raw);
    let stored = url_at(&mem, &code_of(&short)).expect("the code resolves");
    assert_eq!(stored, norm(raw).as_str());
    assert_eq!(stored, "http://example.com/Menu?Q=1#F");
}

/// Proves FR3: creating a URL again, on the same node or another, returns the
/// same short URL, and a repeat stops at phase 1: it draws no code and makes no
/// insert.
#[test]
fn repeat_create_returns_same_code() {
    let mem = Arc::new(MemStore::new());
    let (store_a, store_b) = (
        Arc::new(FaultyStore::over(&mem)),
        Arc::new(FaultyStore::over(&mem)),
    );
    let (codes_a, codes_b) = (ScriptedCodes::new(&["XXXXXXXXX"]), ScriptedCodes::new(&[]));
    let a = node(Arc::clone(&store_a), codes_a.clone());
    let b = node(Arc::clone(&store_b), codes_b.clone());
    let first = created(&a, URL);
    assert_eq!(code_of(&first), "XXXXXXXXX");
    assert_eq!(created(&a, URL), first);
    assert_eq!(created(&b, URL), first);
    assert_eq!((codes_a.drawn(), codes_b.drawn()), (1, 0));
    assert_eq!((store_a.insert_calls(), store_b.insert_calls()), (1, 0));
    assert_eq!(mem.row_count(), 1);
}

/// Proves FR3 and FR9: URLs with equal normalized forms share one code.
#[test]
fn equal_urls_share_a_code() {
    let mem = Arc::new(MemStore::new());
    let engine = node(Arc::clone(&mem), OsCodes);
    let first = created(&engine, "HTTP://Example.com:80/menu/");
    assert_eq!(created(&engine, "http://example.com/menu"), first);
    assert_eq!(mem.row_count(), 1);
}

/// Proves FR9: URLs whose normalized forms differ get different codes.
#[test]
fn unequal_urls_get_distinct_codes() {
    let mem = Arc::new(MemStore::new());
    let engine = node(Arc::clone(&mem), OsCodes);
    let lower = created(&engine, "http://example.com/menu");
    let upper = created(&engine, "http://example.com/Menu");
    assert_ne!(lower.code(), upper.code());
    assert_eq!(mem.row_count(), 2);
    assert_eq!(
        url_at(&mem, &code_of(&upper)).as_deref(),
        Some("http://example.com/Menu")
    );
}

/// Proves FR5: a rejected URL returns FR5's reason and never reaches the store
/// or draws a code.
#[test]
fn invalid_url_never_reaches_store() {
    let mem = Arc::new(MemStore::new());
    let store = Arc::new(FaultyStore::over(&mem));
    let codes = ScriptedCodes::new(&[]);
    let engine = node(Arc::clone(&store), codes.clone());
    let too_long = format!("http://a.com/{}", "x".repeat(2048));
    for raw in [
        "ftp://example.com/",
        "http://short.ly/abc",
        "http://exa mple.com/",
        too_long.as_str(),
    ] {
        let reason = normalize(raw, &domain()).expect_err("the input is invalid");
        assert_eq!(
            block_on(engine.create(raw)),
            Err(CreateError::Invalid(reason)),
            "{raw:?}"
        );
    }
    assert_eq!(store.calls(), 0);
    assert_eq!(codes.drawn(), 0);
}

/// Proves NFR14 at the engine: the code doesn't follow from the URL. One URL
/// created on two fresh stores gets two codes.
#[test]
fn codes_do_not_depend_on_url() {
    let a = created(&node(MemStore::new(), OsCodes), URL);
    let b = created(&node(MemStore::new(), OsCodes), URL);
    assert_ne!(a.code(), b.code());
}

/// Proves the store contract NFR7 and NFR11 rest on, for `MemStore`: a
/// `url_hash` conflict is a silent skip and a code conflict is `CodeTaken`, and
/// neither changes a row.
#[test]
fn mem_store_insert_contract() {
    let mem = MemStore::new();
    let (u1, u2) = (norm("http://one.example/"), norm("http://two.example/"));
    let (h1, h2) = (UrlHash::of(&u1), UrlHash::of(&u2));
    let (x, y) = (code("XXXXXXXXX"), code("YYYYYYYYY"));

    assert_eq!(block_on(mem.insert(&x, &h1, &u1)), Ok(()));
    assert_eq!(block_on(mem.code_by_hash(&h1)), Ok(Some((x, u1.clone()))));

    assert_eq!(block_on(mem.insert(&y, &h1, &u1)), Ok(()));
    assert_eq!(block_on(mem.url_by_code(&y)), Ok(None));
    assert_eq!(block_on(mem.code_by_hash(&h1)), Ok(Some((x, u1.clone()))));

    assert_eq!(
        block_on(mem.insert(&x, &h2, &u2)),
        Err(InsertError::CodeTaken)
    );
    assert_eq!(block_on(mem.code_by_hash(&h2)), Ok(None));
    assert_eq!(block_on(mem.url_by_code(&x)), Ok(Some(u1)));
    assert_eq!(mem.row_count(), 1);
}

/// Runs `n` nodes, each with its own scripted codes, creating the same URL at
/// once. A gate after each node's first lookup makes every lookup miss before
/// any node inserts.
fn race_one_url(n: usize, codes: &[&'static str]) -> (Arc<MemStore>, Vec<ShortUrl>) {
    let mem = Arc::new(MemStore::new());
    let gate = Gate::new(n);
    let engines: Vec<_> = codes
        .iter()
        .map(|c| {
            let store = FaultyStore::over(&mem).lookups(vec![Lookup::Gate(Arc::clone(&gate))]);
            node(store, ScriptedCodes::new(&[*c]))
        })
        .collect();
    let results = std::thread::scope(|s| {
        let handles: Vec<_> = engines
            .iter()
            .map(|e| s.spawn(move || block_on(e.create(URL))))
            .collect();
        handles
            .into_iter()
            .map(|h| join(h).expect("create succeeds"))
            .collect()
    });
    (mem, results)
}

fn assert_one_winner(mem: &MemStore, codes: &[&str], results: &[ShortUrl]) {
    let winner = results[0].clone();
    assert!(
        results.iter().all(|r| *r == winner),
        "nodes disagree: {results:?}"
    );
    assert!(codes.contains(&winner.code().as_str()));
    for c in codes.iter().filter(|c| **c != winner.code().as_str()) {
        assert_eq!(url_at(mem, c), None, "losing code {c} was stored");
    }
    assert_eq!(mem.row_count(), 1);
}

/// Proves NFR7: two nodes creating one new URL at once return the same code,
/// and only that code is stored.
#[test]
fn two_nodes_race_one_new_url() {
    let codes = ["AAAAAAAA1", "BBBBBBBB2"];
    let (mem, results) = race_one_url(2, &codes);
    assert_one_winner(&mem, &codes, &results);
}

/// Proves NFR7 with eight racing nodes.
#[test]
fn eight_nodes_race_one_new_url() {
    let codes = [
        "AAAAAAAA1",
        "BBBBBBBB2",
        "CCCCCCCC3",
        "DDDDDDDD4",
        "EEEEEEEE5",
        "FFFFFFFF6",
        "GGGGGGGG7",
        "HHHHHHHH8",
    ];
    let (mem, results) = race_one_url(8, &codes);
    assert_one_winner(&mem, &codes, &results);
}

/// Proves NFR11: a drawn code that another URL holds is not taken over; the
/// create draws a new one.
#[test]
fn code_collision_draws_a_new_code() {
    let mem = Arc::new(MemStore::new());
    seed(&mem, "XXXXXXXXX", "http://one.example/");
    let engine = node(
        Arc::clone(&mem),
        ScriptedCodes::new(&["XXXXXXXXX", "YYYYYYYYY"]),
    );
    let short = created(&engine, "http://two.example/");
    assert_eq!(code_of(&short), "YYYYYYYYY");
    assert_eq!(
        url_at(&mem, "XXXXXXXXX").as_deref(),
        Some("http://one.example")
    );
    assert_eq!(
        url_at(&mem, "YYYYYYYYY").as_deref(),
        Some("http://two.example")
    );
    assert_eq!(mem.row_count(), 2);
}

/// Proves NFR11 under a race: two nodes draw the same code for two different
/// URLs at once. Each URL gets its own code, and the shared code maps to one.
#[test]
fn two_nodes_race_one_code() {
    let mem = Arc::new(MemStore::new());
    let gate = Gate::new(2);
    let urls = ["http://one.example", "http://two.example"];
    let own = ["YYYYYYYY1", "YYYYYYYY2"];
    let engines: Vec<_> = own
        .iter()
        .map(|o| {
            let store = FaultyStore::over(&mem).lookups(vec![Lookup::Gate(Arc::clone(&gate))]);
            node(store, ScriptedCodes::new(&["XXXXXXXXX", *o]))
        })
        .collect();
    let results: Vec<ShortUrl> = std::thread::scope(|s| {
        let handles: Vec<_> = engines
            .iter()
            .zip(urls)
            .map(|(e, u)| s.spawn(move || block_on(e.create(u))))
            .collect();
        handles
            .into_iter()
            .map(|h| join(h).expect("create succeeds"))
            .collect()
    });

    let shared = results
        .iter()
        .position(|r| code_of(r) == "XXXXXXXXX")
        .expect("one node keeps the shared code");
    let other = 1 - shared;
    assert_eq!(code_of(&results[other]), own[other]);
    assert_eq!(url_at(&mem, "XXXXXXXXX").as_deref(), Some(urls[shared]));
    assert_eq!(url_at(&mem, own[other]).as_deref(), Some(urls[other]));
    assert_eq!(mem.row_count(), 2);
}

/// Proves NFR7 after an ambiguous commit that landed: the create returns the
/// landed code and stores no second one.
#[test]
fn lost_reply_after_commit_landed() {
    let mem = Arc::new(MemStore::new());
    let store = FaultyStore::over(&mem).inserts(vec![Insert::LandThenFail(StoreError::Timeout)]);
    let engine = node(store, ScriptedCodes::new(&["XXXXXXXXX", "YYYYYYYYY"]));
    assert_eq!(code_of(&created(&engine, URL)), "XXXXXXXXX");
    assert_eq!(url_at(&mem, "YYYYYYYYY"), None);
    assert_eq!(mem.row_count(), 1);
}

/// Proves NFR7 after an ambiguous commit that didn't land: the create still
/// returns a code for the URL, and exactly one row holds it.
#[test]
fn commit_that_did_not_land() {
    let mem = Arc::new(MemStore::new());
    let store = FaultyStore::over(&mem).inserts(vec![Insert::Fail(StoreError::Timeout)]);
    let scripted = ["XXXXXXXXX", "YYYYYYYYY"];
    let engine = node(store, ScriptedCodes::new(&scripted));
    let short = created(&engine, URL);
    assert!(scripted.contains(&short.code().as_str()), "{short:?}");
    assert_eq!(url_at(&mem, &code_of(&short)).as_deref(), Some(URL));
    assert_eq!(mem.row_count(), 1);
}

/// Proves NFR7 when a node dies after its insert landed: another node's create
/// of the URL returns the landed code, and no second code is stored.
#[test]
fn node_crash_after_insert() {
    let mem = Arc::new(MemStore::new());
    let a = node(
        FaultyStore::over(&mem).inserts(vec![Insert::LandThenCrash]),
        ScriptedCodes::new(&["XXXXXXXXX"]),
    );
    expect_crash(|| block_on(a.create(URL)));
    let b = node(Arc::clone(&mem), ScriptedCodes::new(&["YYYYYYYYY"]));
    assert_eq!(code_of(&created(&b, URL)), "XXXXXXXXX");
    assert_eq!(url_at(&mem, "YYYYYYYYY"), None);
    assert_eq!(mem.row_count(), 1);
}

/// Proves FR9 fails closed: a lookup row whose URL differs from ours is a hash
/// collision, and nothing is inserted.
#[test]
fn hash_collision_in_lookup_fails_closed() {
    let mem = Arc::new(MemStore::new());
    let forged = Lookup::Forge(code("XXXXXXXXX"), norm("http://other.example/"));
    let store = Arc::new(FaultyStore::over(&mem).lookups(vec![forged]));
    let engine = node(Arc::clone(&store), ScriptedCodes::new(&["YYYYYYYYY"]));
    assert_eq!(
        block_on(engine.create(URL)),
        Err(CreateError::HashCollision)
    );
    assert_eq!(store.insert_calls(), 0);
    assert_eq!(mem.row_count(), 0);
}

/// Proves FR9 fails closed in the read-back: a row whose URL differs from ours
/// is a hash collision, not our code.
#[test]
fn hash_collision_in_read_back_fails_closed() {
    let mem = Arc::new(MemStore::new());
    let forged = Lookup::Forge(code("XXXXXXXXX"), norm("http://other.example/"));
    let store = FaultyStore::over(&mem).lookups(vec![Lookup::Pass, forged]);
    let engine = node(store, ScriptedCodes::new(&["YYYYYYYYY"]));
    assert_eq!(
        block_on(engine.create(URL)),
        Err(CreateError::HashCollision)
    );
}

/// Proves FR1 through transient faults (rfc.md, Create Path, Error handling):
/// `Retryable` and `Timeout` from the lookup, the insert or the read-back
/// restart the create, which then succeeds.
#[test]
fn retryable_errors_restart() {
    let lookup_faults = vec![
        Lookup::Fail(StoreError::Retryable),
        Lookup::Fail(StoreError::Timeout),
    ];
    let read_back_fault = vec![Lookup::Pass, Lookup::Fail(StoreError::Retryable)];
    for (case, store) in [
        (
            "lookup",
            FaultyStore::over(&Arc::new(MemStore::new())).lookups(lookup_faults),
        ),
        (
            "insert",
            FaultyStore::over(&Arc::new(MemStore::new()))
                .inserts(vec![Insert::Fail(StoreError::Retryable)]),
        ),
        (
            "read-back",
            FaultyStore::over(&Arc::new(MemStore::new())).lookups(read_back_fault),
        ),
    ] {
        let store = Arc::new(store);
        let engine = node(
            Arc::clone(&store),
            ScriptedCodes::new(&["XXXXXXXXX", "YYYYYYYYY"]),
        );
        let short = block_on(engine.create(URL)).unwrap_or_else(|e| panic!("{case}: {e:?}"));
        let stored = block_on(store.url_by_code(&short.code())).expect("reads pass");
        assert_eq!(stored.as_ref().map(|u| u.as_str()), Some(URL), "{case}");
    }
}

/// Proves NFR5's 150 ms create deadline (rfc.md, Create Path, Error handling):
/// a restart decided at 149 ms since the create began proceeds; one decided at
/// 150 ms, in one step or summed over restarts, is `Unavailable`.
#[test]
fn deadline_boundary() {
    let ms = Duration::from_millis;

    let k = clock();
    let store = FaultyStore::over(&Arc::new(MemStore::new()))
        .clock(&k)
        .lookups(vec![Lookup::FailAfter(ms(149), StoreError::Retryable)]);
    let engine = node_with_clock(store, ScriptedCodes::new(&["XXXXXXXXX"]), &k);
    assert_eq!(code_of(&created(&engine, URL)), "XXXXXXXXX");

    let k = clock();
    let store = Arc::new(
        FaultyStore::over(&Arc::new(MemStore::new()))
            .clock(&k)
            .lookups(vec![Lookup::FailAfter(ms(150), StoreError::Timeout)]),
    );
    let engine = node_with_clock(Arc::clone(&store), ScriptedCodes::new(&[]), &k);
    assert_eq!(block_on(engine.create(URL)), Err(CreateError::Unavailable));
    assert_eq!(store.lookup_calls(), 1);

    let k = clock();
    let store = Arc::new(
        FaultyStore::over(&Arc::new(MemStore::new()))
            .clock(&k)
            .lookups(vec![
                Lookup::FailAfter(ms(100), StoreError::Retryable),
                Lookup::FailAfter(ms(50), StoreError::Retryable),
            ]),
    );
    let engine = node_with_clock(Arc::clone(&store), ScriptedCodes::new(&[]), &k);
    assert_eq!(block_on(engine.create(URL)), Err(CreateError::Unavailable));
    assert_eq!(store.lookup_calls(), 2);
}

/// Proves NFR10's create side: `StoreError::Unavailable` from the lookup, the
/// insert or the read-back fails the create at once, with no further store
/// call, rather than retrying into an outage.
#[test]
fn store_unavailable_fails_fast() {
    let down = StoreError::Unavailable;
    for (case, store, calls) in [
        (
            "lookup",
            FaultyStore::over(&Arc::new(MemStore::new())).lookups(vec![Lookup::Fail(down)]),
            1,
        ),
        (
            "insert",
            FaultyStore::over(&Arc::new(MemStore::new())).inserts(vec![Insert::Fail(down)]),
            2,
        ),
        (
            "read-back",
            FaultyStore::over(&Arc::new(MemStore::new()))
                .lookups(vec![Lookup::Pass, Lookup::Fail(down)]),
            3,
        ),
    ] {
        let store = Arc::new(store);
        let codes = ScriptedCodes::new(&["XXXXXXXXX", "YYYYYYYYY"]);
        let engine = node(Arc::clone(&store), codes.clone());
        assert_eq!(
            block_on(engine.create(URL)),
            Err(CreateError::Unavailable),
            "{case}"
        );
        assert_eq!(store.calls(), calls, "{case}");
        assert!(codes.drawn() <= 1, "{case}: drew {} codes", codes.drawn());
    }
}

const TAKEN: [&str; 6] = [
    "TAKEN0001",
    "TAKEN0002",
    "TAKEN0003",
    "TAKEN0004",
    "TAKEN0005",
    "TAKEN0006",
];

fn store_with_taken_codes() -> Arc<MemStore> {
    let mem = Arc::new(MemStore::new());
    for (i, c) in TAKEN.iter().enumerate() {
        seed(&mem, c, &format!("http://taken{i}.example/"));
    }
    mem
}

/// Proves rfc.md, Create Path's attempt limit: the first code and up to 5 new
/// ones, 6 inserts in all. The 6th succeeds; after 6 taken codes the create is
/// `Unavailable` and draws no 7th.
#[test]
fn attempt_limit() {
    let mem = store_with_taken_codes();
    let mut script: Vec<&'static str> = TAKEN[..5].to_vec();
    script.push("FREE00001");
    let engine = node(Arc::clone(&mem), ScriptedCodes::new(&script));
    assert_eq!(code_of(&created(&engine, URL)), "FREE00001");

    let mem = store_with_taken_codes();
    let mut script: Vec<&'static str> = TAKEN.to_vec();
    script.push("FREE00001");
    let codes = ScriptedCodes::new(&script);
    let engine = node(Arc::clone(&mem), codes.clone());
    assert_eq!(block_on(engine.create(URL)), Err(CreateError::Unavailable));
    assert_eq!(codes.drawn(), 6);
    assert_eq!(url_at(&mem, "FREE00001"), None);
    assert_eq!(mem.row_count(), 6);
}

/// Proves rfc.md, Code Generator: when the code source fails, the create is
/// `Unavailable` and inserts nothing.
#[test]
fn rng_failure_is_unavailable() {
    let store = Arc::new(FaultyStore::over(&Arc::new(MemStore::new())));
    let engine = node(Arc::clone(&store), ScriptedCodes::failing());
    assert_eq!(block_on(engine.create(URL)), Err(CreateError::Unavailable));
    assert_eq!(store.insert_calls(), 0);
}

fn assert_error<E: std::error::Error + Send + Sync + 'static>(variants: &[E]) {
    let texts: Vec<String> = variants.iter().map(ToString::to_string).collect();
    for (i, a) in texts.iter().enumerate() {
        assert!(
            !a.trim().is_empty(),
            "{}: variant {i} has no text",
            std::any::type_name::<E>()
        );
        for b in &texts[i + 1..] {
            assert_ne!(a, b, "{}", std::any::type_name::<E>());
        }
    }
}

/// Proves the errors and the engine can be logged and boxed: each error type is a
/// `std::error::Error` whose variants say distinct things, and `Engine` is `Debug`
/// over debuggable parts. A caller turns these into gRPC statuses and log lines
/// (rfc.md, API and Create Path).
#[test]
fn errors_and_engine_are_loggable() {
    assert_error(&[
        CreateError::Invalid(InvalidUrl::OwnDomain),
        CreateError::HashCollision,
        CreateError::Unavailable,
    ]);
    assert_error(&[
        StoreError::Retryable,
        StoreError::Timeout,
        StoreError::Unavailable,
    ]);
    assert_error(&[
        InsertError::CodeTaken,
        InsertError::Store(StoreError::Retryable),
        InsertError::Store(StoreError::Timeout),
        InsertError::Store(StoreError::Unavailable),
    ]);
    assert_error(&[RngUnavailable]);
    let engine: Engine<MemStore> =
        Engine::new(MemStore::new(), OsCodes, MonotonicClock::new(), domain());
    assert!(format!("{engine:?}").contains("short.ly"));
}

/// Requires `create`'s future to be `Send` for any `LinkStore`, `CodeSource` and
/// `Clock`, as a `tonic` handler needs. A future that isn't fails to compile.
fn create_is_send<'a, S: LinkStore, C: CodeSource, K: Clock>(
    engine: &'a Engine<S, C, K>,
    raw: &'a str,
) -> impl Future<Output = Result<ShortUrl, CreateError>> + Send + 'a {
    engine.create(raw)
}

/// Proves rfc.md, Serving Tier: `Engine::create`'s future is `Send`, here over
/// the production defaults, and it runs.
#[test]
fn create_future_is_send() {
    let engine: Engine<MemStore> =
        Engine::new(MemStore::new(), OsCodes, MonotonicClock::new(), domain());
    let short = block_on(create_is_send(&engine, URL)).expect("create succeeds");
    assert!(short.as_str().starts_with("https://short.ly/"));
}
