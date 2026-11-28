//! The per-node strong-read limit: it sheds uncached reads past its rate as
//! `Unavailable` before the store, refills at its rate, and spares cached hits,
//! callers that joined a load, creates and other nodes.
//! See design-doc/url-shortener/rfc.md, Resolve Path, Miss load.

mod common;
mod resolve_common;

use std::pin::pin;
use std::sync::Arc;
use std::time::Duration;

use common::{ManualClock, block_on, domain, seed};
use resolve_common::{
    Hold, Read, ReadStore, finish, miss_code, poll_once, resolve, resolver, resolver_at_rate, short,
};
use url_shortener::{Engine, LinkStore, MemStore, OsCodes, ResolveError, Resolver, Timer};

const CODE: &str = "aB3dE6gH9";
const URL: &str = "http://example.com/menu";

fn clock() -> ManualClock {
    ManualClock::at(Duration::from_secs(1))
}

/// Resolves `n` never-issued codes, from `*next` on, each `NotFound` after one
/// strong read of its own.
fn reads_pass<S: LinkStore, T: Timer>(
    r: &Resolver<S, T>,
    store: &ReadStore,
    next: &mut usize,
    n: usize,
) {
    for _ in 0..n {
        let before = store.read_calls();
        let code = miss_code(*next);
        *next += 1;
        assert_eq!(
            resolve(r, &short(&code)),
            Err(ResolveError::NotFound),
            "{code}, after {} reads",
            before
        );
        assert_eq!(store.read_calls(), before + 1, "{code}");
    }
}

/// The next uncached read is shed: `Unavailable`, with no store call.
fn read_is_shed<S: LinkStore, T: Timer>(r: &Resolver<S, T>, store: &ReadStore, next: &mut usize) {
    let before = store.read_calls();
    let code = miss_code(*next);
    *next += 1;
    assert_eq!(
        resolve(r, &short(&code)),
        Err(ResolveError::Unavailable),
        "{code}, after {before} reads"
    );
    assert_eq!(store.read_calls(), before, "a shed read reached the store");
}

/// Proves NFR13 and rfc.md, Resolve Path, Miss load: at 5,700 reads a second
/// and one instant, 5,700 strong reads pass and the 5,701st is shed before the
/// store. The flood doesn't reach a code cached before it, a create on the same
/// store, or another node's limit.
#[test]
fn sheds_strong_reads_past_the_limit() {
    let mem = Arc::new(MemStore::new());
    seed(&mem, CODE, URL);
    let clock = clock();
    let store = Arc::new(ReadStore::over(&mem));
    let r = resolver(Arc::clone(&store), &clock);
    let mut next = 0;

    // The cached code's own load is the first of the 5,700.
    assert_eq!(resolve(&r, &short(CODE)).as_deref(), Ok(URL));
    reads_pass(&r, &store, &mut next, 5_699);
    assert_eq!(store.read_calls(), 5_700);
    read_is_shed(&r, &store, &mut next);
    read_is_shed(&r, &store, &mut next);

    assert_eq!(resolve(&r, &short(CODE)).as_deref(), Ok(URL));
    let engine = Engine::new(Arc::clone(&store), OsCodes, clock.clone(), domain());
    block_on(engine.create("http://example.com/during-the-flood")).expect("create succeeds");

    let other = Arc::new(ReadStore::over(&mem));
    let other_node = resolver(Arc::clone(&other), &clock);
    reads_pass(&other_node, &other, &mut next, 5_700);
    read_is_shed(&other_node, &other, &mut next);
}

/// One uncached read: `true` when it passed, a `NotFound` after one strong
/// read, `false` when it was shed, `Unavailable` with no store call.
fn read_passes<S: LinkStore, T: Timer>(
    r: &Resolver<S, T>,
    store: &ReadStore,
    next: &mut usize,
) -> bool {
    let before = store.read_calls();
    let code = miss_code(*next);
    *next += 1;
    match (resolve(r, &short(&code)), store.read_calls() - before) {
        (Err(ResolveError::NotFound), 1) => true,
        (Err(ResolveError::Unavailable), 0) => false,
        (answer, reads) => panic!("{code}: {answer:?} after {reads} reads"),
    }
}

/// Proves rfc.md, Resolve Path, Miss load: the limit refills at its rate,
/// carrying a fraction of a read from one check to the next, and holds at most
/// one second's reads however long it sits idle, a year included (decision 14).
#[test]
fn limit_refills_at_its_rate() {
    let mem = Arc::new(MemStore::new());
    let clock = clock();
    let store = Arc::new(ReadStore::over(&mem));
    let r = resolver(Arc::clone(&store), &clock);
    let mut next = 0;

    reads_pass(&r, &store, &mut next, 5_700);
    read_is_shed(&r, &store, &mut next);

    // 1 ms at 5,700 a second is 5.7 reads.
    clock.advance(Duration::from_millis(1));
    reads_pass(&r, &store, &mut next, 5);
    read_is_shed(&r, &store, &mut next);

    clock.advance(Duration::from_secs(1));
    reads_pass(&r, &store, &mut next, 5_700);
    read_is_shed(&r, &store, &mut next);

    clock.advance(Duration::from_secs(10));
    reads_pass(&r, &store, &mut next, 5_700);
    read_is_shed(&r, &store, &mut next);

    // From empty, each 100 us adds 0.57 of a read, and one read follows each
    // step. The total reaches 1, 2, 3, 4 and 5 reads at steps 2, 4, 6, 8 and 9,
    // so only a bucket that keeps the fraction passes exactly those. One that
    // drops the fraction at every check never reaches a whole read.
    let mut passed = Vec::new();
    for _ in 0..10 {
        clock.advance(Duration::from_micros(100));
        passed.push(read_passes(&r, &store, &mut next));
    }
    let expected = [
        false, true, false, true, false, true, false, true, true, false,
    ];
    assert_eq!(passed, expected, "which of the ten 100 us steps passed");

    // A year's nanoseconds times 5,700 overflows a u64.
    clock.advance(Duration::from_secs(365 * 24 * 60 * 60));
    reads_pass(&r, &store, &mut next, 5_700);
    read_is_shed(&r, &store, &mut next);
}

/// Proves rfc.md, Resolve Path, Miss load: callers that joined another's load
/// spend no read of the limit. With one read left, a loader and 3 joiners all
/// resolve the code, and the read after them is shed.
#[test]
fn joiners_spend_no_read_budget() {
    let mem = Arc::new(MemStore::new());
    seed(&mem, CODE, URL);
    let clock = clock();
    let hold = Hold::new();
    let store = Arc::new(ReadStore::over(&mem).reads(vec![
        Read::Pass,
        Read::Pass,
        Read::Pass,
        Read::Hold(hold.clone()),
    ]));
    let r = resolver_at_rate(Arc::clone(&store), &clock, 4);
    let mut next = 0;
    reads_pass(&r, &store, &mut next, 3);

    let input = short(CODE);
    let mut loader = pin!(r.resolve(&input));
    assert!(poll_once(loader.as_mut()).is_pending());
    assert_eq!(store.read_calls(), 4, "the loader's read is held");
    let mut joiners = [
        Box::pin(r.resolve(&input)),
        Box::pin(r.resolve(&input)),
        Box::pin(r.resolve(&input)),
    ];
    for j in &mut joiners {
        assert!(poll_once(j.as_mut()).is_pending(), "a joiner did not wait");
    }
    assert_eq!(store.read_calls(), 4, "a joiner read the store");

    hold.release();
    assert_eq!(finish(loader.as_mut()).as_deref(), Ok(URL));
    for j in &mut joiners {
        assert_eq!(finish(j.as_mut()).as_deref(), Ok(URL));
    }
    assert_eq!(store.read_calls(), 4);
    read_is_shed(&r, &store, &mut next);
}
