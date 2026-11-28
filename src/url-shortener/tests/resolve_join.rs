//! Coalesced loads: concurrent resolves of one uncached code share one strong
//! read, a caller that joined a load that found no row reads again, and one
//! that joined a load that failed or was dropped gets no `NotFound` from it.
//!
//! Each test polls its callers by hand on one thread, so the order in which
//! they reach the cache is the test's, every run: the loader first, until its
//! read is held, then each joiner once, which must wait without reading.
//! See design-doc/url-shortener/rfc.md, Resolve Path, steps 1 and 3.

mod common;
mod resolve_common;

use std::pin::{Pin, pin};
use std::sync::Arc;
use std::time::Duration;

use common::{ManualClock, ScriptedCodes, block_on, domain, seed};
use resolve_common::{
    Hold, Read, ReadStore, finish, miss_code, poll_once, resolver, resolver_at_rate, short,
};
use url_shortener::{Clock, Engine, MemStore, NormalizedUrl, ResolveError, Resolver, StoreError};

const CODE: &str = "aB3dE6gH9";
const URL: &str = "http://example.com/menu";

type Call<'a> = Pin<Box<dyn Future<Output = Result<NormalizedUrl, ResolveError>> + 'a>>;

/// Starts `n` resolves of `input` and polls each once: each must wait on the
/// load already running, without a read of its own.
fn join<'a>(
    r: &'a Resolver<Arc<ReadStore>, ManualClock>,
    store: &ReadStore,
    input: &'a str,
    n: usize,
) -> Vec<Call<'a>> {
    let reads = store.read_calls();
    let mut joiners: Vec<Call<'a>> = Vec::new();
    for i in 0..n {
        let mut j: Call<'a> = Box::pin(r.resolve(input));
        assert!(
            poll_once(j.as_mut()).is_pending(),
            "joiner {i} did not wait"
        );
        joiners.push(j);
    }
    assert_eq!(store.read_calls(), reads, "a joiner read the store");
    joiners
}

/// Proves rfc.md, Resolve Path, step 1: concurrent loads of one code coalesce,
/// so 8 callers cost one strong read.
#[test]
fn concurrent_loads_coalesce() {
    let mem = Arc::new(MemStore::new());
    seed(&mem, CODE, URL);
    let clock = ManualClock::at(Duration::from_secs(1));
    let hold = Hold::new();
    let store = Arc::new(ReadStore::over(&mem).reads(vec![Read::Hold(hold.clone())]));
    let r = resolver(Arc::clone(&store), &clock);
    let input = short(CODE);

    let mut loader = pin!(r.resolve(&input));
    assert!(poll_once(loader.as_mut()).is_pending());
    assert_eq!(store.read_calls(), 1);
    let mut joiners = join(&r, &store, &input, 7);

    hold.release();
    assert_eq!(finish(loader.as_mut()).as_deref(), Ok(URL));
    for j in &mut joiners {
        assert_eq!(finish(j.as_mut()).as_deref(), Ok(URL));
    }
    assert_eq!(store.read_calls(), 1);
}

/// Proves NFR9: a load whose read began before a create returned finds no row;
/// callers that joined it after the create returned each read again and
/// resolve the new link, so no `NotFound` comes from a read that began before
/// its call (decision 13).
#[test]
fn joined_miss_re_reads() {
    const X: &str = "Xq7Rt2Lm9";
    let mem = Arc::new(MemStore::new());
    let clock = ManualClock::at(Duration::from_secs(1));
    let hold = Hold::new();
    let store = Arc::new(ReadStore::over(&mem).reads(vec![Read::Hold(hold.clone())]));
    let r = resolver(Arc::clone(&store), &clock);
    let input = short(X);

    let mut loader = pin!(r.resolve(&input));
    assert!(poll_once(loader.as_mut()).is_pending());
    assert_eq!(
        store.read_calls(),
        1,
        "the loader's read ran, and found no row"
    );

    let engine = Engine::new(
        Arc::clone(&mem),
        ScriptedCodes::new(&[X]),
        clock.clone(),
        domain(),
    );
    let created = block_on(engine.create(URL)).expect("create");
    assert_eq!(created.as_str(), input);

    let mut joiners = join(&r, &store, &input, 3);
    hold.release();
    assert_eq!(
        finish(loader.as_mut()),
        Err(ResolveError::NotFound),
        "the loader's read began before the create returned"
    );
    for j in &mut joiners {
        assert_eq!(finish(j.as_mut()).as_deref(), Ok(URL));
    }
    assert_eq!(store.read_calls(), 4, "one load and one re-read per joiner");
}

/// Proves NFR13 and rfc.md, Resolve Path, Miss load: a joined miss's re-read
/// takes a read from the limit like any strong read. At 2 reads a second, the
/// loader's read leaves one; of 3 callers that joined its miss, the first to
/// finish re-reads and resolves the new link, and the other two are shed,
/// `Unavailable` and never `NotFound`, with 2 reads in all (decision 13).
#[test]
fn joined_miss_re_read_takes_a_read_from_the_limit() {
    const X: &str = "Xq7Rt2Lm9";
    let mem = Arc::new(MemStore::new());
    let clock = ManualClock::at(Duration::from_secs(1));
    let hold = Hold::new();
    let store = Arc::new(ReadStore::over(&mem).reads(vec![Read::Hold(hold.clone())]));
    let r = resolver_at_rate(Arc::clone(&store), &clock, 2);
    let input = short(X);

    let mut loader = pin!(r.resolve(&input));
    assert!(poll_once(loader.as_mut()).is_pending());
    assert_eq!(store.read_calls(), 1);
    let engine = Engine::new(
        Arc::clone(&mem),
        ScriptedCodes::new(&[X]),
        clock.clone(),
        domain(),
    );
    assert_eq!(
        block_on(engine.create(URL)).expect("create").as_str(),
        input
    );
    let mut joiners = join(&r, &store, &input, 3);

    hold.release();
    assert_eq!(finish(loader.as_mut()), Err(ResolveError::NotFound));
    let answers: Vec<_> = joiners.iter_mut().map(|j| finish(j.as_mut())).collect();
    assert_eq!(
        answers,
        [
            Ok(URL.to_owned()),
            Err(ResolveError::Unavailable),
            Err(ResolveError::Unavailable),
        ]
    );
    assert_eq!(store.read_calls(), 2, "a shed re-read reached the store");
}

/// Proves NFR12: a load whose read fails, with any store error, answers
/// `Unavailable` to every caller that joined it, never `NotFound`, and none of
/// them reads again, though a read would find the row (decision 13).
#[test]
fn joiner_shares_its_loaders_failure() {
    let mem = Arc::new(MemStore::new());
    seed(&mem, CODE, URL);
    for e in [
        StoreError::Retryable,
        StoreError::Timeout,
        StoreError::Unavailable,
    ] {
        let clock = ManualClock::at(Duration::from_secs(1));
        let hold = Hold::new();
        let store = Arc::new(ReadStore::over(&mem).reads(vec![Read::Hold(hold.clone())]));
        let r = resolver(Arc::clone(&store), &clock);
        let input = short(CODE);

        let mut loader = pin!(r.resolve(&input));
        assert!(poll_once(loader.as_mut()).is_pending());
        let mut joiners = join(&r, &store, &input, 3);

        hold.fail(e);
        assert_eq!(
            finish(loader.as_mut()),
            Err(ResolveError::Unavailable),
            "{e:?}"
        );
        for j in &mut joiners {
            assert_eq!(finish(j.as_mut()), Err(ResolveError::Unavailable), "{e:?}");
        }
        assert_eq!(store.read_calls(), 1, "{e:?}: a joiner read again");
    }
}

/// Proves NFR12 and rfc.md, Resolve Path, step 3: when the loader's call is
/// dropped, by a cancel or by its own deadline, a caller that joined its load
/// is not left waiting on it. It loads the code by a read of its own, well
/// within its own 45 ms (decision 13; moka 0.12.16 hands the load to a
/// waiter).
#[test]
fn a_dropped_loader_hands_off() {
    let mem = Arc::new(MemStore::new());
    seed(&mem, CODE, URL);
    let input = short(CODE);
    let start = Duration::from_secs(1);

    // The loader is cancelled 10 ms after it began.
    let clock = ManualClock::at(start);
    let store = Arc::new(ReadStore::over(&mem).reads(vec![Read::Hold(Hold::new()), Read::Pass]));
    let r = resolver(Arc::clone(&store), &clock);
    let mut loader = Box::pin(r.resolve(&input));
    assert!(poll_once(loader.as_mut()).is_pending());
    clock.advance(Duration::from_millis(10));
    let mut joiner = join(&r, &store, &input, 1).pop().unwrap();
    drop(loader);
    assert_eq!(finish(joiner.as_mut()).as_deref(), Ok(URL));
    assert_eq!(store.read_calls(), 2);
    assert_eq!(clock.now(), start + Duration::from_millis(10));

    // The loader's deadline passes at 45 ms; the joiner began at 10 ms.
    let clock = ManualClock::at(start);
    let store = Arc::new(ReadStore::over(&mem).reads(vec![Read::Hold(Hold::new()), Read::Pass]));
    let r = resolver(Arc::clone(&store), &clock);
    let mut loader = pin!(r.resolve(&input));
    assert!(poll_once(loader.as_mut()).is_pending());
    clock.advance(Duration::from_millis(10));
    let mut joiner = join(&r, &store, &input, 1).pop().unwrap();
    clock.advance(Duration::from_millis(35));
    assert_eq!(finish(loader.as_mut()), Err(ResolveError::Unavailable));
    assert_eq!(finish(joiner.as_mut()).as_deref(), Ok(URL));
    assert_eq!(store.read_calls(), 2);
    assert_eq!(clock.now(), start + Duration::from_millis(45));

    // A miss code under the same hand-off gets its own read's answer.
    let clock = ManualClock::at(start);
    let store = Arc::new(ReadStore::over(&mem).reads(vec![Read::Hold(Hold::new()), Read::Pass]));
    let r = resolver(Arc::clone(&store), &clock);
    let miss = short(&miss_code(0));
    let mut loader = Box::pin(r.resolve(&miss));
    assert!(poll_once(loader.as_mut()).is_pending());
    let mut joiner = join(&r, &store, &miss, 1).pop().unwrap();
    drop(loader);
    assert_eq!(finish(joiner.as_mut()), Err(ResolveError::NotFound));
    assert_eq!(store.read_calls(), 2);
}
