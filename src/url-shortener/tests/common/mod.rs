//! Test doubles shared by the integration tests: a `block_on`, a manual clock,
//! scripted codes, a deadlock-guarded gate, and a store that injects faults.

// Each test binary uses only some of these.
#![allow(dead_code)]

use std::any::Any;
use std::collections::VecDeque;
use std::panic::{AssertUnwindSafe, catch_unwind, resume_unwind};
use std::pin::pin;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::task::{Context, Poll, Waker};
use std::time::Duration;

use url_shortener::{
    Clock, Code, CodeSource, Domain, InsertError, LinkStore, MemStore, NormalizedUrl,
    RngUnavailable, StoreError, UrlHash, normalize,
};

pub const OWN_DOMAIN: &str = "short.ly";

pub fn domain() -> Domain {
    Domain::new(OWN_DOMAIN)
}

pub fn norm(raw: &str) -> NormalizedUrl {
    normalize(raw, &domain()).unwrap_or_else(|e| panic!("{raw:?} should be accepted: {e:?}"))
}

pub fn code(s: &str) -> Code {
    Code::parse(s).unwrap_or_else(|| panic!("{s:?} should be a valid code"))
}

/// Drives a future on the calling thread. The stores here never return
/// `Pending`: `MemStore` is always ready, and `FaultyStore` blocks the polling
/// thread itself, so a no-op waker is enough.
pub fn block_on<F: Future>(fut: F) -> F::Output {
    let mut fut = pin!(fut);
    let mut cx = Context::from_waker(Waker::noop());
    loop {
        if let Poll::Ready(out) = fut.as_mut().poll(&mut cx) {
            return out;
        }
        std::thread::yield_now();
    }
}

/// Stores a row directly, as an earlier create would have.
pub fn seed(store: &MemStore, code_str: &str, raw: &str) {
    let url = norm(raw);
    block_on(store.insert(&code(code_str), &UrlHash::of(&url), &url))
        .unwrap_or_else(|e| panic!("seeding {code_str} -> {raw}: {e:?}"));
}

pub fn url_at(store: &MemStore, code_str: &str) -> Option<String> {
    block_on(store.url_by_code(&code(code_str)))
        .expect("MemStore reads don't fail")
        .map(|u| u.as_str().to_owned())
}

/// A clock that moves only when a test or a `FaultyStore` advances it.
#[derive(Clone, Debug)]
pub struct ManualClock(Arc<Mutex<Duration>>);

impl ManualClock {
    pub fn at(t: Duration) -> ManualClock {
        ManualClock(Arc::new(Mutex::new(t)))
    }

    pub fn advance(&self, by: Duration) {
        *self.0.lock().unwrap() += by;
    }
}

impl Clock for ManualClock {
    fn now(&self) -> Duration {
        *self.0.lock().unwrap()
    }
}

/// Serves the codes a test names, in order, and counts the draws. A draw past
/// the script panics, so a test fails loudly if the engine draws more than it
/// should.
#[derive(Clone)]
pub struct ScriptedCodes(Arc<Script>);

struct Script {
    codes: Mutex<VecDeque<&'static str>>,
    failing: bool,
    drawn: AtomicUsize,
}

impl ScriptedCodes {
    pub fn new(codes: &[&'static str]) -> ScriptedCodes {
        ScriptedCodes(Arc::new(Script {
            codes: Mutex::new(codes.iter().copied().collect()),
            failing: false,
            drawn: AtomicUsize::new(0),
        }))
    }

    /// A source whose every draw fails, as the OS generator would.
    pub fn failing() -> ScriptedCodes {
        ScriptedCodes(Arc::new(Script {
            codes: Mutex::new(VecDeque::new()),
            failing: true,
            drawn: AtomicUsize::new(0),
        }))
    }

    pub fn drawn(&self) -> usize {
        self.0.drawn.load(Ordering::SeqCst)
    }
}

impl CodeSource for ScriptedCodes {
    fn next_code(&self) -> Result<Code, RngUnavailable> {
        self.0.drawn.fetch_add(1, Ordering::SeqCst);
        if self.0.failing {
            return Err(RngUnavailable);
        }
        let next = self.0.codes.lock().unwrap().pop_front();
        let s = next.unwrap_or_else(|| panic!("the engine drew more codes than the test scripted"));
        Ok(code(s))
    }
}

/// A single-use barrier for `n` threads. Unlike `std::sync::Barrier` it gives
/// up after 10 s: a node that panics before reaching it would otherwise hang
/// the test run instead of failing it.
pub struct Gate {
    n: usize,
    arrived: Mutex<usize>,
    all_here: Condvar,
}

impl Gate {
    pub fn new(n: usize) -> Arc<Gate> {
        Arc::new(Gate {
            n,
            arrived: Mutex::new(0),
            all_here: Condvar::new(),
        })
    }

    pub fn wait(&self) {
        let mut arrived = self.arrived.lock().unwrap();
        *arrived += 1;
        self.all_here.notify_all();
        let (arrived, waited) = self
            .all_here
            .wait_timeout_while(arrived, Duration::from_secs(10), |a| *a < self.n)
            .unwrap();
        if waited.timed_out() {
            panic!("gate: only {} of {} nodes arrived", *arrived, self.n);
        }
    }
}

/// What a `FaultyStore` does on its next `code_by_hash` call.
pub enum Lookup {
    Pass,
    /// Reads through, then waits at the gate before returning the result, so
    /// every node's lookup has finished before any node inserts.
    Gate(Arc<Gate>),
    /// Returns this row instead of reading.
    Forge(Code, NormalizedUrl),
    Fail(StoreError),
    /// Advances the store's clock by the duration, then fails.
    FailAfter(Duration, StoreError),
}

/// What a `FaultyStore` does on its next `insert` call.
pub enum Insert {
    Pass,
    /// The commit doesn't land, and the call reports the error.
    Fail(StoreError),
    /// The commit lands, but the reply is lost: the call reports the error.
    LandThenFail(StoreError),
    /// The commit lands, then the node dies before the reply.
    LandThenCrash,
}

/// The panic payload of `Insert::LandThenCrash`.
pub struct Crash;

/// Runs `f`, which must die by `Insert::LandThenCrash`. Any other panic is
/// passed on unchanged.
pub fn expect_crash<T>(f: impl FnOnce() -> T) {
    match catch_unwind(AssertUnwindSafe(f)) {
        Ok(_) => panic!("the node should have crashed after its insert landed"),
        Err(payload) => {
            if !is_crash(payload.as_ref()) {
                resume_unwind(payload);
            }
        }
    }
}

/// Joins a node's thread, passing its panic on unchanged, so the test fails
/// with the node's own message.
pub fn join<T>(handle: std::thread::ScopedJoinHandle<'_, T>) -> T {
    handle
        .join()
        .unwrap_or_else(|payload| resume_unwind(payload))
}

fn is_crash(payload: &(dyn Any + Send)) -> bool {
    payload.downcast_ref::<Crash>().is_some()
}

/// One service node's view of a shared `MemStore`, with scripted faults per
/// call. Calls past the script pass through. It counts every call.
pub struct FaultyStore {
    inner: Arc<MemStore>,
    lookups: Mutex<VecDeque<Lookup>>,
    inserts: Mutex<VecDeque<Insert>>,
    clock: Option<ManualClock>,
    lookup_calls: AtomicUsize,
    insert_calls: AtomicUsize,
    read_calls: AtomicUsize,
}

impl FaultyStore {
    pub fn over(inner: &Arc<MemStore>) -> FaultyStore {
        FaultyStore {
            inner: Arc::clone(inner),
            lookups: Mutex::new(VecDeque::new()),
            inserts: Mutex::new(VecDeque::new()),
            clock: None,
            lookup_calls: AtomicUsize::new(0),
            insert_calls: AtomicUsize::new(0),
            read_calls: AtomicUsize::new(0),
        }
    }

    pub fn lookups(self, script: Vec<Lookup>) -> FaultyStore {
        *self.lookups.lock().unwrap() = script.into();
        self
    }

    pub fn inserts(self, script: Vec<Insert>) -> FaultyStore {
        *self.inserts.lock().unwrap() = script.into();
        self
    }

    pub fn clock(mut self, clock: &ManualClock) -> FaultyStore {
        self.clock = Some(clock.clone());
        self
    }

    pub fn lookup_calls(&self) -> usize {
        self.lookup_calls.load(Ordering::SeqCst)
    }

    pub fn insert_calls(&self) -> usize {
        self.insert_calls.load(Ordering::SeqCst)
    }

    pub fn calls(&self) -> usize {
        self.lookup_calls() + self.insert_calls() + self.read_calls.load(Ordering::SeqCst)
    }
}

impl LinkStore for FaultyStore {
    async fn code_by_hash(&self, h: &UrlHash) -> Result<Option<(Code, NormalizedUrl)>, StoreError> {
        self.lookup_calls.fetch_add(1, Ordering::SeqCst);
        let step = self.lookups.lock().unwrap().pop_front();
        match step.unwrap_or(Lookup::Pass) {
            Lookup::Pass => self.inner.code_by_hash(h).await,
            Lookup::Gate(gate) => {
                let found = self.inner.code_by_hash(h).await;
                gate.wait();
                found
            }
            Lookup::Forge(c, u) => Ok(Some((c, u))),
            Lookup::Fail(e) => Err(e),
            Lookup::FailAfter(by, e) => {
                self.clock
                    .as_ref()
                    .expect("Lookup::FailAfter needs FaultyStore::clock")
                    .advance(by);
                Err(e)
            }
        }
    }

    async fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl) -> Result<(), InsertError> {
        self.insert_calls.fetch_add(1, Ordering::SeqCst);
        let step = self.inserts.lock().unwrap().pop_front();
        match step.unwrap_or(Insert::Pass) {
            Insert::Pass => self.inner.insert(c, h, u).await,
            Insert::Fail(e) => Err(InsertError::Store(e)),
            Insert::LandThenFail(e) => {
                self.inner.insert(c, h, u).await?;
                Err(InsertError::Store(e))
            }
            Insert::LandThenCrash => {
                self.inner.insert(c, h, u).await?;
                std::panic::panic_any(Crash)
            }
        }
    }

    async fn url_by_code(&self, c: &Code) -> Result<Option<NormalizedUrl>, StoreError> {
        self.read_calls.fetch_add(1, Ordering::SeqCst);
        self.inner.url_by_code(c).await
    }
}
