use std::fmt;
use std::sync::Mutex;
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
    fn fmt(&self, _f: &mut fmt::Formatter<'_>) -> fmt::Result {
        todo!("ResolveError::fmt")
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

/// The strong-read token bucket (rfc.md, Resolve Path, Miss load).
#[derive(Debug)]
struct ReadBudget {
    reads_per_second: u32,
}

impl<S: LinkStore, T: Timer> Resolver<S, T> {
    pub fn new(store: S, timer: T, domain: Domain, limits: ResolveLimits) -> Self {
        Resolver {
            store,
            timer,
            domain,
            limits,
            cache: Cache::builder()
                .max_capacity(limits.cache_bytes)
                .weigher(weight)
                .build(),
            budget: Mutex::new(ReadBudget {
                reads_per_second: limits.reads_per_second,
            }),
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
        todo!("Resolver::resolve")
    }
}

/// Lists the node's settings, not the cache's entries: moka's own `Debug`
/// prints every entry, which at the RFC's 16 GiB is not a log line.
impl<S: fmt::Debug, T: fmt::Debug> fmt::Debug for Resolver<S, T> {
    fn fmt(&self, _f: &mut fmt::Formatter<'_>) -> fmt::Result {
        todo!("Resolver::fmt")
    }
}

/// An entry's weight against `cache_bytes`: the code's 9 bytes and the URL's.
fn weight(_code: &Code, _url: &NormalizedUrl) -> u32 {
    todo!("weight")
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
}
