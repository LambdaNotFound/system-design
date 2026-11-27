use std::fmt;
use std::time::{Duration, Instant};

use crate::code::{Code, CodeSource, OsCodes};
use crate::normalize::{Domain, InvalidUrl};
use crate::store::LinkStore;

/// Monotonic time since an arbitrary origin. Injected so the create deadline
/// can be tested without reading the wall clock.
pub trait Clock: Send + Sync {
    fn now(&self) -> Duration;
}

/// The production [`Clock`], over `std::time::Instant`.
#[derive(Debug)]
pub struct MonotonicClock {
    origin: Instant,
}

impl MonotonicClock {
    pub fn new() -> MonotonicClock {
        MonotonicClock {
            origin: Instant::now(),
        }
    }
}

impl Default for MonotonicClock {
    fn default() -> Self {
        MonotonicClock::new()
    }
}

impl Clock for MonotonicClock {
    fn now(&self) -> Duration {
        todo!("MonotonicClock::now")
    }
}

/// A short URL, `https://<domain>/<code>`.
/// See design-doc/url-shortener/requirement.md, FR6; rfc.md, API.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ShortUrl {
    url: String,
    code: Code,
}

impl ShortUrl {
    pub fn as_str(&self) -> &str {
        &self.url
    }

    pub fn code(&self) -> Code {
        self.code
    }
}

/// Why a create failed, one gRPC status each.
/// See design-doc/url-shortener/rfc.md, API and Create Path.
#[derive(Debug, PartialEq, Eq)]
pub enum CreateError {
    /// INVALID_ARGUMENT: FR5 rejected the long URL. No store call was made.
    Invalid(InvalidUrl),
    /// INTERNAL: the row under our `url_hash` holds a different URL, a SHA-256
    /// collision. The create fails closed rather than merge two URLs (FR9).
    HashCollision,
    /// UNAVAILABLE with `RetryInfo`. Safe to retry, since a retry returns the
    /// same code (FR3).
    Unavailable,
}

impl fmt::Display for CreateError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        todo!("CreateError::fmt")
    }
}

impl std::error::Error for CreateError {}

/// The create protocol, one per service node.
///
/// See design-doc/url-shortener/rfc.md, Create Path.
#[derive(Debug)]
pub struct Engine<S, C = OsCodes, K = MonotonicClock> {
    store: S,
    codes: C,
    clock: K,
    domain: Domain,
}

impl<S: LinkStore, C: CodeSource, K: Clock> Engine<S, C, K> {
    pub fn new(store: S, codes: C, clock: K, domain: Domain) -> Self {
        Engine {
            store,
            codes,
            clock,
            domain,
        }
    }

    /// Returns the short URL of `long_url` (FR1): the code already stored for
    /// its normalized form, or a new one (FR3, NFR7).
    ///
    /// 1. Look up the row by `url_hash`. Our URL: return its code. Another URL:
    ///    `HashCollision`.
    /// 2. Insert a freshly drawn code, skipping on a `url_hash` conflict.
    /// 3. Read the row back by `url_hash`, whatever the insert returned, and
    ///    judge it as in 1. No row: draw a new code and go to 2. At most 6
    ///    inserts per create, then `Unavailable`.
    ///
    /// `Retryable` or `Timeout` from any store call restarts at 1 while less
    /// than 150 ms have passed since the create began, and is `Unavailable`
    /// after. A restart keeps the insert count. `StoreError::Unavailable` and a
    /// code source error are `Unavailable` at once. The returned future is
    /// `Send` (rfc.md, Serving Tier).
    pub async fn create(&self, long_url: &str) -> Result<ShortUrl, CreateError> {
        todo!("Engine::create")
    }
}
