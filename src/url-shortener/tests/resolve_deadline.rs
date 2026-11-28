//! The resolve deadline: one race per call, 45 ms from the call's start, that
//! drops a pending read and answers `Unavailable`, never `NotFound`.
//! See design-doc/url-shortener/rfc.md, Resolve Path, step 3.

mod common;
mod resolve_common;

use std::pin::pin;
use std::sync::Arc;
use std::time::Duration;

use common::{ManualClock, seed};
use resolve_common::{
    Hold, Read, ReadStore, finish, miss_code, poll_once, resolve, resolver, short,
};
use url_shortener::{Clock, MemStore, ResolveError};

const CODE: &str = "aB3dE6gH9";
const URL: &str = "http://example.com/menu";

fn ms(n: u64) -> Duration {
    Duration::from_millis(n)
}

fn seeded() -> Arc<MemStore> {
    let mem = Arc::new(MemStore::new());
    seed(&mem, CODE, URL);
    mem
}

/// Proves NFR12 and rfc.md, Resolve Path, step 3: a read that never answers is
/// `Unavailable` once 45 ms have passed since the call began, for an issued
/// code and a never-issued one, and its future is dropped then. The timeout is
/// not cached: the next resolve of the code reads again and gets the store's
/// answer.
#[test]
fn stalled_read_is_unavailable_at_45_ms() {
    let mem = seeded();
    for code in [CODE.to_owned(), miss_code(0)] {
        let clock = ManualClock::at(ms(1_000));
        let store = Arc::new(
            ReadStore::over(&mem)
                .reads(vec![Read::Stall(ms(1))])
                .clock(&clock),
        );
        let r = resolver(Arc::clone(&store), &clock);
        assert_eq!(
            resolve(&r, &short(&code)),
            Err(ResolveError::Unavailable),
            "{code}"
        );
        assert_eq!(clock.now(), ms(1_045), "{code}");
        assert_eq!(store.stall_dropped_at(), Some(ms(1_045)), "{code}");
        assert_eq!(store.read_calls(), 1, "{code}");

        let expected = if code == CODE {
            Ok(URL.to_owned())
        } else {
            Err(ResolveError::NotFound)
        };
        assert_eq!(
            resolve(&r, &short(&code)),
            expected,
            "{code}: the timeout was kept"
        );
        assert_eq!(store.read_calls(), 2, "{code}");
    }
}

/// Proves FR7 and NFR12: an answer the store gives 44 ms after the call began
/// is kept, a row or `NotFound`; a read still pending at 45 ms is
/// `Unavailable`.
#[test]
fn answer_before_the_deadline_is_kept() {
    let mem = seeded();
    let start = ms(1_000);
    let run = |code: &str, read: Read| {
        let clock = ManualClock::at(start);
        let store = Arc::new(ReadStore::over(&mem).reads(vec![read]).clock(&clock));
        let r = resolver(Arc::clone(&store), &clock);
        let answer = resolve(&r, &short(code));
        (answer, clock.now() - start)
    };
    assert_eq!(run(CODE, Read::After(ms(44))), (Ok(URL.to_owned()), ms(44)));
    assert_eq!(
        run(&miss_code(0), Read::After(ms(44))),
        (Err(ResolveError::NotFound), ms(44))
    );
    assert_eq!(
        run(CODE, Read::Stall(ms(45))),
        (Err(ResolveError::Unavailable), ms(45))
    );
    assert_eq!(
        run(&miss_code(0), Read::Stall(ms(45))),
        (Err(ResolveError::Unavailable), ms(45))
    );
}

/// Proves NFR12 and rfc.md, Resolve Path, step 3: the deadline counts from each
/// call's own start. A caller that began at 10 ms joins a load that finds no
/// row at 30 ms; its re-read stalls, and it is `Unavailable` at 55 ms, not at
/// the loader's 45 ms or 45 ms after its re-read began.
#[test]
fn deadline_counts_from_the_call_start() {
    let mem = Arc::new(MemStore::new());
    let start = ms(1_000);
    let clock = ManualClock::at(start);
    let hold = Hold::new();
    let store = Arc::new(
        ReadStore::over(&mem)
            .reads(vec![Read::Hold(hold.clone()), Read::Stall(ms(1))])
            .clock(&clock),
    );
    let r = resolver(Arc::clone(&store), &clock);
    let input = short(&miss_code(0));

    let mut loader = pin!(r.resolve(&input));
    assert!(poll_once(loader.as_mut()).is_pending());
    clock.advance(ms(10));
    let mut joiner = pin!(r.resolve(&input));
    assert!(poll_once(joiner.as_mut()).is_pending());
    assert_eq!(store.read_calls(), 1, "the joiner read instead of joining");

    clock.advance(ms(20));
    hold.release();
    assert_eq!(finish(loader.as_mut()), Err(ResolveError::NotFound));
    assert_eq!(clock.now(), start + ms(30));

    assert_eq!(finish(joiner.as_mut()), Err(ResolveError::Unavailable));
    assert_eq!(clock.now(), start + ms(55));
    assert_eq!(store.read_calls(), 2);
    assert_eq!(store.stall_dropped_at(), Some(start + ms(55)));
}
