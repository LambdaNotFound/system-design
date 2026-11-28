//! End to end: shorten a long URL, then resolve the short URL back to it,
//! through the public API only, with the production code source and clock.
//!
//! Unlike the other test binaries, nothing here is scripted: codes come from
//! the OS RNG, time from `Instant`, and the resolve deadline from a timer that
//! really sleeps and wakes the task, driven by an executor that parks its
//! thread until woken. Two service nodes share one store, as in rfc.md,
//! Serving Tier.

use std::future::Future;
use std::pin::pin;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::task::{Context, Poll, Wake, Waker};
use std::thread::{self, Thread};
use std::time::Duration;

use url_shortener::{
    Clock, CreateError, Domain, Engine, InvalidUrl, MemStore, MonotonicClock, OsCodes,
    ResolveError, ResolveLimits, Resolver, Timer,
};

const DOMAIN: &str = "short.ly";

/// Wakes the parked thread that is driving a future.
struct Unpark(Thread);

impl Wake for Unpark {
    fn wake(self: Arc<Self>) {
        self.0.unpark();
    }
}

/// A minimal executor: polls, and parks the thread until a waker fires.
fn block_on<F: Future>(fut: F) -> F::Output {
    let mut fut = pin!(fut);
    let waker = Waker::from(Arc::new(Unpark(thread::current())));
    let mut cx = Context::from_waker(&waker);
    loop {
        if let Poll::Ready(out) = fut.as_mut().poll(&mut cx) {
            return out;
        }
        thread::park();
    }
}

/// A [`Timer`] over the monotonic clock that sleeps on a helper thread and
/// wakes the task when the instant passes, as the trait requires of a
/// production timer.
#[derive(Clone)]
struct ThreadTimer(Arc<MonotonicClock>);

impl Clock for ThreadTimer {
    fn now(&self) -> Duration {
        self.0.now()
    }
}

impl Timer for ThreadTimer {
    fn sleep_until(&self, at: Duration) -> impl Future<Output = ()> + Send {
        let clock = Arc::clone(&self.0);
        let armed = Arc::new(AtomicBool::new(false));
        let waker: Arc<Mutex<Option<Waker>>> = Arc::new(Mutex::new(None));
        std::future::poll_fn(move |cx| {
            if clock.now() >= at {
                return Poll::Ready(());
            }
            *waker.lock().unwrap() = Some(cx.waker().clone());
            if !armed.swap(true, Ordering::SeqCst) {
                let (clock, waker) = (Arc::clone(&clock), Arc::clone(&waker));
                thread::spawn(move || {
                    thread::sleep(at.saturating_sub(clock.now()));
                    if let Some(w) = waker.lock().unwrap().take() {
                        w.wake();
                    }
                });
            }
            Poll::Pending
        })
    }
}

/// One service node: a create engine and a resolver over the shared store.
struct Node {
    engine: Engine<Arc<MemStore>>,
    resolver: Resolver<Arc<MemStore>, ThreadTimer>,
}

impl Node {
    fn new(store: &Arc<MemStore>) -> Node {
        let clock = Arc::new(MonotonicClock::new());
        Node {
            engine: Engine::new(
                Arc::clone(store),
                OsCodes,
                MonotonicClock::new(),
                Domain::new(DOMAIN),
            ),
            resolver: Resolver::new(
                Arc::clone(store),
                ThreadTimer(clock),
                Domain::new(DOMAIN),
                ResolveLimits {
                    cache_bytes: 1 << 20,
                    reads_per_second: 5_700,
                },
            ),
        }
    }

    fn shorten(&self, long_url: &str) -> Result<String, CreateError> {
        block_on(self.engine.create(long_url)).map(|s| s.as_str().to_owned())
    }

    fn expand(&self, short_url: &str) -> Result<String, ResolveError> {
        block_on(self.resolver.resolve(short_url)).map(|u| u.as_str().to_owned())
    }
}

/// Proves FR1, FR2, FR6: a long URL shortens to `https://short.ly/<9 chars>`,
/// and that short URL resolves back to the long URL's normalized form, on the
/// creating node and on another node that has never seen it.
#[test]
fn shorten_then_resolve_round_trip() {
    let store = Arc::new(MemStore::new());
    let (a, b) = (Node::new(&store), Node::new(&store));

    let short = a.shorten("https://google.com").expect("create succeeds");
    let code = short
        .strip_prefix("https://short.ly/")
        .unwrap_or_else(|| panic!("{short:?} is not on short.ly"));
    assert_eq!(code.len(), 9, "{short:?}");
    assert!(code.bytes().all(|c| c.is_ascii_alphanumeric()), "{short:?}");

    assert_eq!(a.expand(&short).as_deref(), Ok("https://google.com"));
    assert_eq!(b.expand(&short).as_deref(), Ok("https://google.com"));
    // A second resolve is served from each node's cache, with the same answer.
    assert_eq!(a.expand(&short).as_deref(), Ok("https://google.com"));
    assert_eq!(store.row_count(), 1);
}

/// Proves FR3 and FR4: spellings of the same URL, created on either node,
/// share one short URL, and it resolves to the one normalized form.
#[test]
fn same_url_any_spelling_any_node_one_short_url() {
    let store = Arc::new(MemStore::new());
    let (a, b) = (Node::new(&store), Node::new(&store));

    let first = a.shorten("https://google.com/search?q=rust").unwrap();
    let again = b.shorten("HTTPS://Google.COM:443/search?q=rust").unwrap();
    assert_eq!(first, again);
    assert_eq!(store.row_count(), 1);
    assert_eq!(
        b.expand(&first).as_deref(),
        Ok("https://google.com/search?q=rust")
    );

    let other = a.shorten("https://google.com/maps").unwrap();
    assert_ne!(first, other);
    assert_eq!(a.expand(&other).as_deref(), Ok("https://google.com/maps"));
}

/// Proves FR5: a bare host like `google.com` is not an absolute http(s) URL,
/// so the create is rejected and nothing is stored; the caller sends the
/// scheme.
#[test]
fn bare_host_needs_a_scheme() {
    let store = Arc::new(MemStore::new());
    let node = Node::new(&store);
    assert_eq!(
        node.shorten("google.com"),
        Err(CreateError::Invalid(InvalidUrl::NotAbsoluteHttp))
    );
    assert_eq!(store.row_count(), 0);
}

/// Proves FR7 and FR6: a code that was never issued is `NotFound`, and a URL
/// that is not this service's short URL is `Invalid`.
#[test]
fn unknown_and_foreign_short_urls() {
    let store = Arc::new(MemStore::new());
    let node = Node::new(&store);
    node.shorten("https://google.com").unwrap();
    assert_eq!(
        node.expand("https://short.ly/ZZZZZZZZZ"),
        Err(ResolveError::NotFound)
    );
    assert_eq!(
        node.expand("https://google.com"),
        Err(ResolveError::Invalid)
    );
}
