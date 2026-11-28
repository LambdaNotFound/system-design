//! The resolve path: what it parses, what it answers for issued, never-issued
//! and unconfirmed codes, and what its cache keeps.
//! See design-doc/url-shortener/rfc.md, Resolve Path and API; requirement.md,
//! Amendment A3.

mod common;
mod resolve_common;

use std::sync::Arc;
use std::time::Duration;

use common::{FaultyStore, Lookup, ManualClock, ScriptedCodes, block_on, domain, seed};
use resolve_common::{
    Read, ReadStore, limits, miss_code, resolve, resolver, resolver_at_rate, short,
};
use url_shortener::{
    CreateError, Domain, Engine, LinkStore, MemStore, NormalizedUrl, OsCodes, ResolveError,
    Resolver, StoreError, Timer,
};

const CODE: &str = "aB3dE6gH9";
const URL: &str = "http://example.com/menu";

fn clock() -> ManualClock {
    // Not zero, so a resolver that reads elapsed time as `now()` is caught.
    ManualClock::at(Duration::from_secs(1))
}

fn seeded() -> Arc<MemStore> {
    let mem = Arc::new(MemStore::new());
    seed(&mem, CODE, URL);
    mem
}

/// Proves FR6 and rfc.md, API: only `https://short.ly/` followed by 1 to 9
/// ASCII letters and digits, byte for byte, is a short URL. Every other input
/// is `Invalid` without a store call, though the 9-character code in each is
/// issued.
#[test]
fn parses_only_the_exact_short_url_form() {
    let mem = seeded();
    let store = Arc::new(ReadStore::over(&mem));
    let clock = clock();
    let r = resolver(Arc::clone(&store), &clock);
    for input in [
        "http://short.ly/aB3dE6gH9",
        "HTTPS://short.ly/aB3dE6gH9",
        "https://SHORT.LY/aB3dE6gH9",
        "https://Short.ly/aB3dE6gH9",
        "https://a.short.ly/aB3dE6gH9",
        "https://sho.rt/aB3dE6gH9",
        "https://short.ly.evil.example/aB3dE6gH9",
        "https://short.ly:443/aB3dE6gH9",
        "https://user@short.ly/aB3dE6gH9",
        "https://short.ly/aB3dE6gH9/",
        "https://short.ly/aB3dE6gH9?q",
        "https://short.ly/aB3dE6gH9#f",
        "https://short.ly//aB3dE6gH9",
        "https://short.ly/aB3dE6gH9X",
        "https://short.ly/aB3dE-gH9",
        "https://short.ly/aB3dE_gH9",
        "https://short.ly/aB3dE%67H9",
        "https://short.ly/aB3d\u{c9}6gH9",
        " https://short.ly/aB3dE6gH9",
        "https://short.ly/aB3dE6gH9 ",
        "https://short.ly/aB3dE6gH9\n",
        "https://short.ly/",
        "https://short.ly",
        "https://short.lyaB3dE6gH9",
        "short.ly/aB3dE6gH9",
        "aB3dE6gH9",
        "",
        // Under 9 characters, but not letters and digits: not a short code.
        "https://short.ly/aB-",
        "https://short.ly/aB3/",
    ] {
        assert_eq!(resolve(&r, input), Err(ResolveError::Invalid), "{input:?}");
    }
    assert_eq!(
        store.calls(),
        0,
        "a store call for an input that is not a short URL"
    );
    assert_eq!(resolve(&r, &short(CODE)).as_deref(), Ok(URL));
}

/// Proves FR7 and rfc.md, API: a code of 1 to 8 characters was never issued,
/// so it is `NotFound` with no store read, also when every read would fail and
/// when the read budget is spent.
#[test]
fn short_code_is_not_found_without_a_store_read() {
    let short_codes = ["a", "Z", "0", "aB3dE6gH"];

    let mem = seeded();
    let failing = Arc::new(ReadStore::over(&mem).otherwise(StoreError::Unavailable));
    let clock = clock();
    let r = resolver(Arc::clone(&failing), &clock);
    for c in short_codes {
        assert_eq!(resolve(&r, &short(c)), Err(ResolveError::NotFound), "{c:?}");
    }
    assert_eq!(failing.calls(), 0);

    let store = Arc::new(ReadStore::over(&mem));
    let r = resolver_at_rate(Arc::clone(&store), &clock, 1);
    assert_eq!(
        resolve(&r, &short(&miss_code(0))),
        Err(ResolveError::NotFound)
    );
    assert_eq!(store.read_calls(), 1);
    for c in short_codes {
        assert_eq!(resolve(&r, &short(c)), Err(ResolveError::NotFound), "{c:?}");
    }
    assert_eq!(store.read_calls(), 1);
    // The budget really is spent: the next 9-character miss is shed.
    assert_eq!(
        resolve(&r, &short(&miss_code(1))),
        Err(ResolveError::Unavailable)
    );
    assert_eq!(store.read_calls(), 1);
}

/// Proves FR6: the resolver parses its own domain, not a fixed one.
#[test]
fn uses_the_resolver_domain() {
    let mem = seeded();
    let store = Arc::new(ReadStore::over(&mem));
    let r = Resolver::new(
        Arc::clone(&store),
        clock(),
        Domain::new("sho.rt"),
        limits(5_700),
    );
    assert_eq!(
        resolve(&r, &format!("https://sho.rt/{CODE}")).as_deref(),
        Ok(URL)
    );
    assert_eq!(
        resolve(&r, &format!("https://short.ly/{CODE}")),
        Err(ResolveError::Invalid)
    );
    assert_eq!(store.read_calls(), 1);
}

/// Proves FR6: codes are case-sensitive.
#[test]
fn codes_are_case_sensitive() {
    let mem = Arc::new(MemStore::new());
    seed(&mem, "aaaaaaaaa", "http://example.com/lower");
    seed(&mem, "AAAAAAAAA", "http://example.com/upper");
    let r = resolver(Arc::clone(&mem), &clock());
    assert_eq!(
        resolve(&r, &short("aaaaaaaaa")).as_deref(),
        Ok("http://example.com/lower")
    );
    assert_eq!(
        resolve(&r, &short("AAAAAAAAA")).as_deref(),
        Ok("http://example.com/upper")
    );
    assert_eq!(
        resolve(&r, &short("aaaaaaaaA")),
        Err(ResolveError::NotFound)
    );
}

/// Proves FR2 and NFR9: the short URL a create returns resolves at once to the
/// normalized form, on the creating node and on another.
#[test]
fn returns_the_normalized_form() {
    let mem = Arc::new(MemStore::new());
    let clock = clock();
    let engine = Engine::new(Arc::clone(&mem), OsCodes, clock.clone(), domain());
    let created = block_on(engine.create("HTTP://Example.com:80/Menu/")).expect("create");

    let same_node = resolver(Arc::clone(&mem), &clock);
    let other = Arc::new(ReadStore::over(&mem));
    let other_node = resolver(Arc::clone(&other), &clock);
    for r in [
        resolve(&same_node, created.as_str()),
        resolve(&other_node, created.as_str()),
    ] {
        assert_eq!(r.as_deref(), Ok("http://example.com/Menu"));
    }
    assert_eq!(other.read_calls(), 1);
}

/// Proves FR7: a never-issued 9-character code is `NotFound` after exactly one
/// strong read, and the resolve path makes no create-path call.
#[test]
fn never_issued_code_is_not_found_after_one_strong_read() {
    let mem = seeded();
    let store = Arc::new(ReadStore::over(&mem));
    let r = resolver(Arc::clone(&store), &clock());
    assert_eq!(
        resolve(&r, &short(&miss_code(7))),
        Err(ResolveError::NotFound)
    );
    assert_eq!(
        (
            store.read_calls(),
            store.lookup_calls(),
            store.insert_calls()
        ),
        (1, 0, 0)
    );
}

/// Proves NFR12: a strong read that fails, whatever the error, is
/// `Unavailable`, never `NotFound`, for an issued code and a never-issued one,
/// and is not retried. The failure is not cached: the next resolve of the code
/// reads again and gets the store's answer.
#[test]
fn store_errors_are_unavailable_never_not_found() {
    let mem = seeded();
    for e in [
        StoreError::Retryable,
        StoreError::Timeout,
        StoreError::Unavailable,
    ] {
        for code in [CODE.to_owned(), miss_code(3)] {
            let store = Arc::new(ReadStore::over(&mem).reads(vec![Read::Fail(e)]));
            let r = resolver(Arc::clone(&store), &clock());
            assert_eq!(
                resolve(&r, &short(&code)),
                Err(ResolveError::Unavailable),
                "{e:?} on {code}"
            );
            assert_eq!(store.read_calls(), 1, "{e:?} on {code}: retried");

            let expected = if code == CODE {
                Ok(URL.to_owned())
            } else {
                Err(ResolveError::NotFound)
            };
            assert_eq!(
                resolve(&r, &short(&code)),
                expected,
                "{e:?} on {code}: the failure was kept"
            );
            assert_eq!(store.read_calls(), 2, "{e:?} on {code}");
        }
    }
}

/// Proves NFR10 and rfc.md, Overview: resolves of existing links keep working
/// while creates are down, since the resolve path makes none of create's calls.
#[test]
fn resolves_work_while_creates_are_down() {
    let mem = seeded();
    let clock = clock();
    let down = FaultyStore::over(&mem).lookups(vec![Lookup::Fail(StoreError::Unavailable)]);
    let engine = Engine::new(down, ScriptedCodes::new(&[]), clock.clone(), domain());
    assert_eq!(
        block_on(engine.create("http://example.com/new")),
        Err(CreateError::Unavailable)
    );

    let store = Arc::new(ReadStore::over(&mem));
    let r = resolver(Arc::clone(&store), &clock);
    assert_eq!(resolve(&r, &short(CODE)).as_deref(), Ok(URL));
    assert_eq!(
        (
            store.read_calls(),
            store.lookup_calls(),
            store.insert_calls()
        ),
        (1, 0, 0)
    );
}

/// Proves NFR10 and rfc.md, Resolve Path, step 1: a hit is served from the
/// node's cache, with no store read, and so still resolves when the store's
/// reads fail and the read budget is spent.
#[test]
fn hit_is_served_from_cache() {
    let mem = seeded();
    let store = Arc::new(
        ReadStore::over(&mem)
            .reads(vec![Read::Pass])
            .otherwise(StoreError::Unavailable),
    );
    let r = resolver_at_rate(Arc::clone(&store), &clock(), 1);
    assert_eq!(resolve(&r, &short(CODE)).as_deref(), Ok(URL));
    assert_eq!(store.read_calls(), 1);
    for _ in 0..3 {
        assert_eq!(resolve(&r, &short(CODE)).as_deref(), Ok(URL));
    }
    assert_eq!(store.read_calls(), 1, "a cached hit read the store");
    // An uncached code shows the budget is spent: it is shed before the store.
    assert_eq!(
        resolve(&r, &short(&miss_code(0))),
        Err(ResolveError::Unavailable)
    );
    assert_eq!(store.read_calls(), 1);
}

/// Proves NFR9: a miss is never cached, so a code that another node issues
/// after this node answered `NotFound` for it resolves on this node at once.
#[test]
fn miss_is_never_cached() {
    const X: &str = "Xq7Rt2Lm9";
    let mem = Arc::new(MemStore::new());
    let clock = clock();
    let store = Arc::new(ReadStore::over(&mem));
    let node_b = resolver(Arc::clone(&store), &clock);
    assert_eq!(resolve(&node_b, &short(X)), Err(ResolveError::NotFound));

    let node_a = Engine::new(
        Arc::clone(&mem),
        ScriptedCodes::new(&[X]),
        clock.clone(),
        domain(),
    );
    let created = block_on(node_a.create(URL)).expect("create");
    assert_eq!(created.as_str(), short(X));

    assert_eq!(resolve(&node_b, &short(X)).as_deref(), Ok(URL));
    assert_eq!(store.read_calls(), 2);
}

/// Proves rfc.md, API: `ResolveError` can be logged and boxed, each variant
/// with its own text, and a resolver's `Debug` names its settings without
/// listing the cache's entries.
#[test]
fn resolve_error_is_loggable() {
    let variants = [
        ResolveError::Invalid,
        ResolveError::NotFound,
        ResolveError::Unavailable,
    ];
    let texts: Vec<String> = variants
        .iter()
        .map(|&e| {
            let boxed: Box<dyn std::error::Error + Send + Sync + 'static> = Box::new(e);
            boxed.to_string()
        })
        .collect();
    for (i, t) in texts.iter().enumerate() {
        assert!(!t.is_empty(), "{:?} has no text", variants[i]);
        assert!(!texts[..i].contains(t), "{:?} repeats {t:?}", variants[i]);
    }

    let mem = seeded();
    let r = resolver(Arc::clone(&mem), &clock());
    assert_eq!(resolve(&r, &short(CODE)).as_deref(), Ok(URL));
    let debug = format!("{r:?}");
    assert!(debug.contains("short.ly"), "{debug}");
    // The store's own `Debug` may print its rows; the cache adds none.
    assert_eq!(
        debug.matches(URL).count(),
        format!("{mem:?}").matches(URL).count(),
        "Debug lists a cached entry: {debug}"
    );
}

/// Requires `resolve`'s future to be `Send` for any `LinkStore` and `Timer`.
fn resolve_is_send<'a, S: LinkStore, T: Timer>(
    r: &'a Resolver<S, T>,
    short_url: &'a str,
) -> impl Future<Output = Result<NormalizedUrl, ResolveError>> + Send + 'a {
    r.resolve(short_url)
}

/// Proves rfc.md, Serving Tier: `Resolver::resolve`'s future is `Send`, here
/// over `MemStore`, so a `tonic` handler can await it.
#[test]
fn resolve_future_is_send() {
    let r = resolver(seeded(), &clock());
    let input = short(CODE);
    let fut = std::pin::pin!(resolve_is_send(&r, &input));
    let found = resolve_common::drive(fut).expect("resolve succeeds");
    assert_eq!(found.as_str(), URL);
}
