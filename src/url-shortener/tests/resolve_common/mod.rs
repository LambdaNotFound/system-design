//! Test doubles for the resolve path: a `Timer` over the manual clock, a store
//! whose strong reads follow a script, and hand-polling, so a test decides the
//! order in which callers reach the cache and the store.
//!
//! A test binary that uses this module declares `mod common;` first.

// Each test binary uses only some of these.
#![allow(dead_code)]

use std::collections::VecDeque;
use std::future::poll_fn;
use std::pin::Pin;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::task::{Context, Poll, Waker};
use std::time::Duration;

use url_shortener::{
    Clock, Code, InsertError, LinkStore, MemStore, NormalizedUrl, ResolveError, ResolveLimits,
    Resolver, StoreError, Timer, UrlHash,
};

use crate::common::{ManualClock, domain};

/// A code no test seeds or creates, one per `i`: `Z` and 8 base-62 digits.
pub fn miss_code(i: usize) -> String {
    const DIGITS: &[u8] = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
    let mut n = i;
    let mut tail = [b'0'; 8];
    for slot in tail.iter_mut().rev() {
        *slot = DIGITS[n % 62];
        n /= 62;
    }
    assert_eq!(n, 0, "miss_code({i}) needs more than 8 digits");
    format!("Z{}", std::str::from_utf8(&tail).unwrap())
}

pub fn short(code: &str) -> String {
    format!("https://short.ly/{code}")
}

/// Ready once the clock reads `at` or later. It never wakes the task: these
/// tests poll by hand, or busy-poll.
impl Timer for ManualClock {
    fn sleep_until(&self, at: Duration) -> impl Future<Output = ()> + Send {
        let clock = self.clone();
        poll_fn(move |_| {
            if clock.now() >= at {
                Poll::Ready(())
            } else {
                Poll::Pending
            }
        })
    }
}

/// A cache far larger than any test fills, so nothing is evicted.
pub const CACHE_BYTES: u64 = 1 << 20;

pub fn limits(reads_per_second: u32) -> ResolveLimits {
    ResolveLimits {
        cache_bytes: CACHE_BYTES,
        reads_per_second,
    }
}

/// A resolver on `short.ly`, at the RFC's floor of 5,700 strong reads a second.
pub fn resolver<S: LinkStore>(store: S, clock: &ManualClock) -> Resolver<S, ManualClock> {
    Resolver::new(store, clock.clone(), domain(), limits(5_700))
}

pub fn resolver_at_rate<S: LinkStore>(
    store: S,
    clock: &ManualClock,
    reads_per_second: u32,
) -> Resolver<S, ManualClock> {
    Resolver::new(store, clock.clone(), domain(), limits(reads_per_second))
}

/// Polls a pinned future once, on this thread, with a no-op waker.
pub fn poll_once<F: Future + ?Sized>(fut: Pin<&mut F>) -> Poll<F::Output> {
    fut.poll(&mut Context::from_waker(Waker::noop()))
}

/// Polls a future until it is ready. A resolve that is still pending after
/// 100,000 polls is waiting on something nobody will release, so the test
/// fails instead of hanging.
pub fn drive<F: Future + ?Sized>(mut fut: Pin<&mut F>) -> F::Output {
    for _ in 0..100_000 {
        if let Poll::Ready(out) = poll_once(fut.as_mut()) {
            return out;
        }
    }
    panic!("the future was still pending after 100,000 polls");
}

/// Drives a pinned resolve to its end, with the URL as a string.
pub fn finish<F>(fut: Pin<&mut F>) -> Result<String, ResolveError>
where
    F: Future<Output = Result<NormalizedUrl, ResolveError>> + ?Sized,
{
    drive(fut).map(|u| u.as_str().to_owned())
}

/// Runs one resolve to its end.
pub fn resolve<S: LinkStore, T: Timer>(
    r: &Resolver<S, T>,
    short_url: &str,
) -> Result<String, ResolveError> {
    finish(std::pin::pin!(r.resolve(short_url)))
}

/// The release handle of a `Read::Hold`.
#[derive(Clone)]
pub struct Hold(Arc<Mutex<HoldState>>);

#[derive(Clone, Copy)]
enum HoldState {
    Waiting,
    Released,
    Failed(StoreError),
}

impl Hold {
    pub fn new() -> Hold {
        Hold(Arc::new(Mutex::new(HoldState::Waiting)))
    }

    /// The held read answers with the row it read.
    pub fn release(&self) {
        *self.0.lock().unwrap() = HoldState::Released;
    }

    /// The held read answers with this error instead.
    pub fn fail(&self, e: StoreError) {
        *self.0.lock().unwrap() = HoldState::Failed(e);
    }
}

/// What a `ReadStore` does on its next `url_by_code` call.
pub enum Read {
    /// Reads through.
    Pass,
    /// Fails with the error.
    Fail(StoreError),
    /// Reads through on its first poll, then answers only once the handle is
    /// released or failed, so the row it returns is the one before anything
    /// the test does meanwhile.
    Hold(Hold),
    /// Never answers. Each poll moves the store's clock by the duration, and
    /// the store records the clock when the read's future is dropped.
    Stall(Duration),
    /// Moves the store's clock by the duration, then reads through, in one
    /// poll.
    After(Duration),
}

/// One service node's view of a shared `MemStore`, whose strong reads follow a
/// script. Reads past the script pass through, or fail if the store was built
/// with `otherwise`. Create's calls pass through. It counts every call by
/// method.
pub struct ReadStore {
    inner: Arc<MemStore>,
    script: Mutex<VecDeque<Read>>,
    otherwise: Option<StoreError>,
    clock: Option<ManualClock>,
    stall_dropped_at: Arc<Mutex<Option<Duration>>>,
    reads: AtomicUsize,
    lookups: AtomicUsize,
    inserts: AtomicUsize,
}

impl ReadStore {
    pub fn over(inner: &Arc<MemStore>) -> ReadStore {
        ReadStore {
            inner: Arc::clone(inner),
            script: Mutex::new(VecDeque::new()),
            otherwise: None,
            clock: None,
            stall_dropped_at: Arc::new(Mutex::new(None)),
            reads: AtomicUsize::new(0),
            lookups: AtomicUsize::new(0),
            inserts: AtomicUsize::new(0),
        }
    }

    pub fn reads(self, script: Vec<Read>) -> ReadStore {
        *self.script.lock().unwrap() = script.into();
        self
    }

    /// Every read past the script fails with `e`.
    pub fn otherwise(mut self, e: StoreError) -> ReadStore {
        self.otherwise = Some(e);
        self
    }

    /// The clock that `Read::Stall` and `Read::After` move.
    pub fn clock(mut self, clock: &ManualClock) -> ReadStore {
        self.clock = Some(clock.clone());
        self
    }

    pub fn read_calls(&self) -> usize {
        self.reads.load(Ordering::SeqCst)
    }

    pub fn lookup_calls(&self) -> usize {
        self.lookups.load(Ordering::SeqCst)
    }

    pub fn insert_calls(&self) -> usize {
        self.inserts.load(Ordering::SeqCst)
    }

    pub fn calls(&self) -> usize {
        self.read_calls() + self.lookup_calls() + self.insert_calls()
    }

    /// The clock when a stalled read's future was dropped, if one was.
    pub fn stall_dropped_at(&self) -> Option<Duration> {
        *self.stall_dropped_at.lock().unwrap()
    }

    fn the_clock(&self) -> &ManualClock {
        self.clock
            .as_ref()
            .expect("Read::Stall and Read::After need ReadStore::clock")
    }
}

/// Records the clock when a stalled read is dropped.
struct DropRecorder {
    clock: ManualClock,
    at: Arc<Mutex<Option<Duration>>>,
}

impl Drop for DropRecorder {
    fn drop(&mut self) {
        *self.at.lock().unwrap() = Some(self.clock.now());
    }
}

impl LinkStore for ReadStore {
    async fn code_by_hash(&self, h: &UrlHash) -> Result<Option<(Code, NormalizedUrl)>, StoreError> {
        self.lookups.fetch_add(1, Ordering::SeqCst);
        self.inner.code_by_hash(h).await
    }

    async fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl) -> Result<(), InsertError> {
        self.inserts.fetch_add(1, Ordering::SeqCst);
        self.inner.insert(c, h, u).await
    }

    async fn url_by_code(&self, c: &Code) -> Result<Option<NormalizedUrl>, StoreError> {
        self.reads.fetch_add(1, Ordering::SeqCst);
        let step = self.script.lock().unwrap().pop_front();
        let step = match (step, self.otherwise) {
            (Some(step), _) => step,
            (None, Some(e)) => Read::Fail(e),
            (None, None) => Read::Pass,
        };
        match step {
            Read::Pass => self.inner.url_by_code(c).await,
            Read::Fail(e) => Err(e),
            Read::Hold(hold) => {
                let found = self.inner.url_by_code(c).await;
                let mut polls = 0;
                poll_fn(|_| {
                    polls += 1;
                    assert!(polls <= 100_000, "a held read was never released");
                    match *hold.0.lock().unwrap() {
                        HoldState::Waiting => Poll::Pending,
                        HoldState::Released => Poll::Ready(found.clone()),
                        HoldState::Failed(e) => Poll::Ready(Err(e)),
                    }
                })
                .await
            }
            Read::Stall(step) => {
                let clock = self.the_clock().clone();
                let _recorder = DropRecorder {
                    clock: clock.clone(),
                    at: Arc::clone(&self.stall_dropped_at),
                };
                let mut polls = 0;
                poll_fn(|_| -> Poll<Result<Option<NormalizedUrl>, StoreError>> {
                    polls += 1;
                    assert!(
                        polls <= 10_000,
                        "a stalled read was polled 10,000 times: no deadline dropped it"
                    );
                    clock.advance(step);
                    Poll::Pending
                })
                .await
            }
            Read::After(by) => {
                self.the_clock().advance(by);
                self.inner.url_by_code(c).await
            }
        }
    }
}
