use std::fmt;
use std::time::{Duration, Instant};

use crate::code::{Code, CodeSource, OsCodes};
use crate::normalize::{Domain, InvalidUrl, NormalizedUrl, UrlHash, normalize};
use crate::store::{InsertError, LinkStore, StoreError};

/// rfc.md, Create Path, Error handling: restarts stop here, under NFR5's 200 ms.
const DEADLINE: Duration = Duration::from_millis(150);

/// rfc.md, Create Path: the first code and at most 5 new ones.
const MAX_INSERTS: u32 = 6;

/// Monotonic time since an arbitrary origin. Injected so the create deadline
/// can be tested without reading the wall clock.
/// See design-doc/url-shortener/rfc.md, Create Path, Error handling.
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
        self.origin.elapsed()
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
        match self {
            CreateError::Invalid(reason) => write!(f, "invalid long URL: {reason}"),
            CreateError::HashCollision => {
                f.write_str("the long URL's SHA-256 matches a stored URL that differs from it")
            }
            CreateError::Unavailable => f.write_str("the create can't complete now; retry it"),
        }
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
    /// 3. Read the row back by `url_hash` after the insert returns `Ok` or
    ///    `CodeTaken`, and judge it as in 1. No row: draw a new code and go to
    ///    2. At most 6 inserts per create, then `Unavailable`.
    ///
    /// `Retryable` or `Timeout` from any store call restarts at 1 while less
    /// than 150 ms have passed since the create began, and is `Unavailable`
    /// after. A restart keeps the insert count. `StoreError::Unavailable` and a
    /// code source error are `Unavailable` at once. The returned future is
    /// `Send` (rfc.md, Serving Tier).
    pub async fn create(&self, long_url: &str) -> Result<ShortUrl, CreateError> {
        let began = self.clock.now();
        let url = normalize(long_url, &self.domain).map_err(CreateError::Invalid)?;
        let hash = UrlHash::of(&url);
        let mut inserts = 0;
        loop {
            match self.attempt(&url, &hash, &mut inserts).await {
                Ok(code) => return Ok(self.short_url(code)),
                Err(Stop::Fail(e)) => return Err(e),
                Err(Stop::Restart) => {
                    if self.clock.now().saturating_sub(began) >= DEADLINE {
                        return Err(CreateError::Unavailable);
                    }
                }
            }
        }
    }

    /// One pass from phase 1, until a code is found, the create fails, or a
    /// store call asks for a restart. `inserts` counts across passes.
    async fn attempt(
        &self,
        url: &NormalizedUrl,
        hash: &UrlHash,
        inserts: &mut u32,
    ) -> Result<Code, Stop> {
        let row = self.store.code_by_hash(hash).await?;
        if let Some(code) = ours(row, url)? {
            return Ok(code);
        }
        loop {
            if *inserts == MAX_INSERTS {
                return Err(Stop::Fail(CreateError::Unavailable));
            }
            let code = self
                .codes
                .next_code()
                .map_err(|_| Stop::Fail(CreateError::Unavailable))?;
            *inserts += 1;
            match self.store.insert(&code, hash, url).await {
                // Neither result says whose code holds the URL: a skip hides a
                // concurrent winner, so only the read-back decides.
                Ok(()) | Err(InsertError::CodeTaken) => {}
                Err(InsertError::Store(e)) => return Err(e.into()),
            }
            let row = self.store.code_by_hash(hash).await?;
            if let Some(code) = ours(row, url)? {
                return Ok(code);
            }
        }
    }

    fn short_url(&self, code: Code) -> ShortUrl {
        ShortUrl {
            url: format!("https://{}/{}", self.domain.as_str(), code.as_str()),
            code,
        }
    }
}

/// How a pass of the create protocol ended without a code.
enum Stop {
    /// Start again at phase 1, if the deadline allows.
    Restart,
    Fail(CreateError),
}

impl From<StoreError> for Stop {
    fn from(e: StoreError) -> Stop {
        match e {
            StoreError::Retryable | StoreError::Timeout => Stop::Restart,
            StoreError::Unavailable => Stop::Fail(CreateError::Unavailable),
        }
    }
}

/// Judges the row stored under our `url_hash`: its code when it holds our URL,
/// `None` when there is no row, and a hash collision when it holds another URL.
fn ours(row: Option<(Code, NormalizedUrl)>, url: &NormalizedUrl) -> Result<Option<Code>, Stop> {
    match row {
        None => Ok(None),
        Some((code, stored)) if stored == *url => Ok(Some(code)),
        Some(_) => Err(Stop::Fail(CreateError::HashCollision)),
    }
}
