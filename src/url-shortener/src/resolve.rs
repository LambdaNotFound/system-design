use std::fmt;
use std::future::poll_fn;
use std::pin::pin;
use std::sync::Mutex;
use std::task::Poll;
use std::time::Duration;

use moka::future::Cache;

use crate::code::Code;
use crate::create::Clock;
use crate::normalize::{Domain, NormalizedUrl};
use crate::store::LinkStore;

/// A [`Clock`] that can also wait, so the resolve path can race a strong read
/// against its deadline.
///
/// The crate ships no production `Timer`: the service implements it over its
/// async runtime's timer, and that timer must wake the waiting task.
/// See design-doc/url-shortener/rfc.md, Resolve Path, step 3.
pub trait Timer: Clock {
    /// Completes once `now() >= at`.
    fn sleep_until(&self, at: Duration) -> impl Future<Output = ()> + Send;
}

/// The per-node sizes the RFC leaves untuned. Neither has a default.
/// See design-doc/url-shortener/rfc.md, Estimates and Resolve Path, Miss load.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ResolveLimits {
    /// The cache's bound, each entry weighed as its code's 9 bytes plus its
    /// URL's bytes.
    pub cache_bytes: u64,
    /// The strong-read limit, a token bucket that holds at most this many
    /// reads, starts full and refills at this many a second. The RFC's floor
    /// is 5,700.
    pub reads_per_second: u32,
}

/// Why a resolve failed, one gRPC status each.
/// See design-doc/url-shortener/rfc.md, API and Resolve Path.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ResolveError {
    /// INVALID_ARGUMENT: not `https://<domain>/` followed by 1 to 9 ASCII
    /// letters and digits, byte for byte. No store call was made.
    Invalid,
    /// NOT_FOUND: the code is under 9 characters, so it was never issued, or a
    /// strong read that began after the call found no row (FR7, NFR9).
    NotFound,
    /// UNAVAILABLE with `RetryInfo`: the code's existence is unconfirmed, by a
    /// store error, the 45 ms deadline or the strong-read limit (NFR12).
    Unavailable,
}

impl fmt::Display for ResolveError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            ResolveError::Invalid => "not a short URL of this service",
            ResolveError::NotFound => "no link has this code",
            ResolveError::Unavailable => "the link could not be confirmed; retry",
        })
    }
}

impl std::error::Error for ResolveError {}

/// The resolve path, one per service node, beside that node's [`Engine`]
/// over the same store.
///
/// See design-doc/url-shortener/rfc.md, Resolve Path and API;
/// requirement.md, Amendment A3.
///
/// [`Engine`]: crate::Engine
pub struct Resolver<S, T> {
    store: S,
    timer: T,
    domain: Domain,
    limits: ResolveLimits,
    cache: Cache<Code, NormalizedUrl>,
    budget: Mutex<ReadBudget>,
}

/// The time from a resolve's start after which it answers `Unavailable`.
/// See design-doc/url-shortener/rfc.md, Resolve Path, step 3.
const DEADLINE: Duration = Duration::from_millis(45);

/// One strong read, in the bucket's units: a read refills at `reads_per_second`
/// units a nanosecond, so the level stays an integer and no fraction is lost
/// between checks.
const READ: u64 = 1_000_000_000;

/// The strong-read token bucket (rfc.md, Resolve Path, Miss load).
#[derive(Debug)]
struct ReadBudget {
    reads_per_second: u32,
    /// In `READ`s, at most one second's reads.
    level: u64,
    /// The clock at the last refill.
    refilled: Duration,
}

impl ReadBudget {
    fn full(reads_per_second: u32, now: Duration) -> ReadBudget {
        ReadBudget {
            reads_per_second,
            level: u64::from(reads_per_second) * READ,
            refilled: now,
        }
    }

    /// Takes one read if the bucket holds one.
    fn take(&mut self, now: Duration) -> bool {
        let cap = u64::from(self.reads_per_second) * READ;
        // In u128, so a long idle can't overflow the product: a year of
        // nanoseconds times 5,700 is past u64::MAX.
        let refill = now
            .saturating_sub(self.refilled)
            .as_nanos()
            .saturating_mul(u128::from(self.reads_per_second));
        let level = u128::from(self.level).saturating_add(refill);
        self.level = u64::try_from(level).map_or(cap, |l| l.min(cap));
        self.refilled = self.refilled.max(now);
        if self.level >= READ {
            self.level -= READ;
            true
        } else {
            false
        }
    }
}

impl<S: LinkStore, T: Timer> Resolver<S, T> {
    pub fn new(store: S, timer: T, domain: Domain, limits: ResolveLimits) -> Self {
        Resolver {
            store,
            domain,
            limits,
            cache: Cache::builder()
                .max_capacity(limits.cache_bytes)
                .weigher(weight)
                .build(),
            budget: Mutex::new(ReadBudget::full(limits.reads_per_second, timer.now())),
            timer,
        }
    }

    /// Returns the normalized long URL that `short_url`'s code was created for
    /// (FR2).
    ///
    /// 1. Parse `short_url` as `https://<domain>/<code>`, byte for byte. A
    ///    code of 1 to 8 characters is `NotFound` with no cache lookup and no
    ///    store read.
    /// 2. A cached hit is returned with no store read.
    /// 3. Otherwise load the code by one strong read, coalesced with
    ///    concurrent loads of the same code. Only a found row is cached. A
    ///    caller that joined another's load and got no row reads once itself,
    ///    so every `NotFound` comes from a read that began after its call
    ///    (NFR9). One that joined a load that failed is `Unavailable`.
    ///
    /// Every strong read first takes one read from the per-node limit, and an
    /// empty limit is `Unavailable` with no store call. Everything after the
    /// parse races a deadline 45 ms after the call began; the deadline wins
    /// with `Unavailable` and drops the pending read. A store error is
    /// `Unavailable`, never retried. The returned future is `Send` (rfc.md,
    /// Serving Tier).
    pub async fn resolve(&self, short_url: &str) -> Result<NormalizedUrl, ResolveError> {
        let deadline = self.timer.now() + DEADLINE;
        let code = self.parse(short_url)?;
        let mut work = pin!(self.lookup(code));
        let mut expiry = pin!(self.timer.sleep_until(deadline));
        // The work is polled first, so an answer the store has already given
        // is kept even when the deadline has passed too.
        poll_fn(|cx| {
            if let Poll::Ready(answer) = work.as_mut().poll(cx) {
                return Poll::Ready(answer);
            }
            expiry
                .as_mut()
                .poll(cx)
                .map(|()| Err(ResolveError::Unavailable))
        })
        .await
    }

    /// `https://<domain>/` and a code, byte for byte. A code of 1 to 8 letters
    /// and digits was never issued, so it is `NotFound` here.
    fn parse(&self, short_url: &str) -> Result<Code, ResolveError> {
        let code = short_url
            .strip_prefix("https://")
            .and_then(|rest| rest.strip_prefix(self.domain.as_str()))
            .and_then(|rest| rest.strip_prefix('/'))
            .ok_or(ResolveError::Invalid)?;
        if code.is_empty() || code.len() > 9 || !code.bytes().all(|b| b.is_ascii_alphanumeric()) {
            return Err(ResolveError::Invalid);
        }
        Code::parse(code).ok_or(ResolveError::NotFound)
    }

    /// The cache, then one coalesced load, then for a joined miss one read of
    /// the caller's own.
    async fn lookup(&self, code: Code) -> Result<NormalizedUrl, ResolveError> {
        let mut led = false;
        let loaded = self
            .cache
            .try_get_with(code, async {
                led = true;
                self.strong_read(&code).await
            })
            .await;
        match loaded {
            Ok(url) => Ok(url),
            // The load that found no row may have begun before this call did,
            // and so before a create that returned since (NFR9). Its hit is
            // not cached: the next caller's load finds the row anyway.
            Err(e) if *e == ResolveError::NotFound && !led => self.strong_read(&code).await,
            Err(e) => Err(*e),
        }
    }

    /// One strong read, if the per-node limit has one left. No row is
    /// `NotFound`; a store error or an empty limit is `Unavailable`.
    async fn strong_read(&self, code: &Code) -> Result<NormalizedUrl, ResolveError> {
        if !self.take_read() {
            return Err(ResolveError::Unavailable);
        }
        match self.store.url_by_code(code).await {
            Ok(Some(url)) => Ok(url),
            Ok(None) => Err(ResolveError::NotFound),
            Err(_) => Err(ResolveError::Unavailable),
        }
    }

    // Not async, so the guard is dropped before any await and `resolve`'s
    // future stays `Send`.
    fn take_read(&self) -> bool {
        let now = self.timer.now();
        let mut budget = self
            .budget
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        budget.take(now)
    }
}

/// Lists the node's settings, not the cache's entries: moka's own `Debug`
/// prints every entry, which at the RFC's 16 GiB is not a log line.
impl<S: fmt::Debug, T: fmt::Debug> fmt::Debug for Resolver<S, T> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Resolver")
            .field("store", &self.store)
            .field("timer", &self.timer)
            .field("domain", &self.domain)
            .field("limits", &self.limits)
            .finish_non_exhaustive()
    }
}

/// An entry's weight against `cache_bytes`: the code's 9 bytes and the URL's.
fn weight(code: &Code, url: &NormalizedUrl) -> u32 {
    // A normalized URL is at most 2,048 bytes (FR5), so this never saturates.
    u32::try_from(code.as_str().len() + url.as_str().len()).unwrap_or(u32::MAX)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::normalize::normalize;

    fn url(raw: &str) -> NormalizedUrl {
        normalize(raw, &Domain::new("short.ly")).expect("a valid URL")
    }

    /// The cache's bound is in bytes only if each entry weighs what it holds;
    /// a weight of 1 would make `cache_bytes` an entry count.
    #[test]
    fn weight_is_the_code_and_the_url_bytes() {
        let code = Code::parse("aB3dE6gH9").unwrap();
        assert_eq!(weight(&code, &url("http://a.com")), 9 + 12);
        let long = url(&format!("http://example.com/{}", "a".repeat(2_029)));
        assert_eq!(long.as_str().len(), 2_048);
        assert_eq!(weight(&code, &long), 9 + 2_048);
    }

    /// A clock reading earlier than the last refill adds nothing and doesn't
    /// move the refill time back, so the time between is not counted twice.
    #[test]
    fn budget_ignores_a_clock_that_steps_back() {
        let t = Duration::from_secs(10);
        let mut budget = ReadBudget::full(1, t);
        assert!(budget.take(t));
        assert!(!budget.take(t - Duration::from_secs(5)));
        assert!(!budget.take(t + Duration::from_millis(999)));
        assert!(budget.take(t + Duration::from_secs(1)));
    }
}
