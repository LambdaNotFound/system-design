//! The create deadline for faults past phase 1: a `Retryable` insert and a
//! `Timeout` read-back restart only while less than 150 ms have passed.
//! See design-doc/url-shortener/rfc.md, Create Path, Error handling.

mod common;

use std::sync::Arc;
use std::time::Duration;

use common::{FaultyStore, Insert, Lookup, ManualClock, ScriptedCodes, block_on, domain, url_at};
use url_shortener::{
    Code, CreateError, Engine, InsertError, LinkStore, MemStore, NormalizedUrl, StoreError, UrlHash,
};

const URL: &str = "http://example.com/menu";

fn ms(n: u64) -> Duration {
    Duration::from_millis(n)
}

/// A `FaultyStore` whose inserts each take `by` on the clock before the
/// scripted outcome, as a slow commit would.
struct SlowInserts {
    inner: Arc<FaultyStore>,
    clock: ManualClock,
    by: Duration,
}

impl LinkStore for SlowInserts {
    async fn code_by_hash(&self, h: &UrlHash) -> Result<Option<(Code, NormalizedUrl)>, StoreError> {
        self.inner.code_by_hash(h).await
    }

    async fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl) -> Result<(), InsertError> {
        self.clock.advance(self.by);
        self.inner.insert(c, h, u).await
    }

    async fn url_by_code(&self, c: &Code) -> Result<Option<NormalizedUrl>, StoreError> {
        self.inner.url_by_code(c).await
    }
}

/// Proves NFR5's deadline on an insert fault: a `Retryable` insert that ends
/// 149 ms into the create restarts and succeeds; one that ends at 150 ms is
/// `Unavailable`, with no store call after it.
#[test]
fn retryable_insert_respects_deadline() {
    for (elapsed, expect_ok) in [(149, true), (150, false)] {
        let mem = Arc::new(MemStore::new());
        let k = ManualClock::at(Duration::from_secs(1));
        let faulty =
            Arc::new(FaultyStore::over(&mem).inserts(vec![Insert::Fail(StoreError::Retryable)]));
        let store = SlowInserts {
            inner: Arc::clone(&faulty),
            clock: k.clone(),
            by: ms(elapsed),
        };
        let codes = ScriptedCodes::new(&["XXXXXXXXX", "YYYYYYYYY"]);
        let engine = Engine::new(store, codes, k, domain());
        let result = block_on(engine.create(URL));
        if expect_ok {
            let short = result.unwrap_or_else(|e| panic!("{elapsed} ms: {e:?}"));
            assert_eq!(short.code().as_str(), "YYYYYYYYY");
            assert_eq!(url_at(&mem, "YYYYYYYYY").as_deref(), Some(URL));
        } else {
            assert_eq!(result, Err(CreateError::Unavailable), "{elapsed} ms");
            assert_eq!(faulty.calls(), 2, "lookup and insert only");
            assert_eq!(mem.row_count(), 0);
        }
    }
}

/// Proves NFR5's deadline on a read-back fault: a `Timeout` read-back that ends
/// 149 ms into the create restarts and finds the landed code; one that ends at
/// 150 ms is `Unavailable`, with no store call after it.
#[test]
fn timed_out_read_back_respects_deadline() {
    for (elapsed, expect_ok) in [(149, true), (150, false)] {
        let mem = Arc::new(MemStore::new());
        let k = ManualClock::at(Duration::from_secs(1));
        let store = Arc::new(FaultyStore::over(&mem).clock(&k).lookups(vec![
            Lookup::Pass,
            Lookup::FailAfter(ms(elapsed), StoreError::Timeout),
        ]));
        let engine = Engine::new(
            Arc::clone(&store),
            ScriptedCodes::new(&["XXXXXXXXX"]),
            k,
            domain(),
        );
        let result = block_on(engine.create(URL));
        if expect_ok {
            let short = result.unwrap_or_else(|e| panic!("{elapsed} ms: {e:?}"));
            assert_eq!(short.code().as_str(), "XXXXXXXXX");
            assert_eq!(store.insert_calls(), 1);
        } else {
            assert_eq!(result, Err(CreateError::Unavailable), "{elapsed} ms");
            assert_eq!(store.calls(), 3, "lookup, insert and read-back only");
        }
    }
}
