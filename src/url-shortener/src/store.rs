use std::collections::HashMap;
use std::fmt;
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};

use crate::code::Code;
use crate::normalize::{NormalizedUrl, UrlHash};

/// The store boundary: the `links` table, keyed by `code`, with a unique index
/// on `url_hash`.
///
/// Every read is strong: it sees every committed write (NFR9). Rows are never
/// updated or deleted (FR8). Each method names a `Send` future, which the
/// `tonic` handlers need.
/// See design-doc/url-shortener/rfc.md, Serving Tier and Data model and storage.
pub trait LinkStore: Send + Sync {
    /// The row whose `url_hash` is `h`, as its code and normalized URL.
    fn code_by_hash(
        &self,
        h: &UrlHash,
    ) -> impl Future<Output = Result<Option<(Code, NormalizedUrl)>, StoreError>> + Send;

    /// Inserts the row `(c, h, u)` in one transaction: both keys land or neither.
    ///
    /// A row that already holds `h` makes the insert a silent skip, `Ok(())`,
    /// that changes nothing (`ON CONFLICT (url_hash) DO NOTHING`). A row that
    /// already holds `c` with another hash is `Err(InsertError::CodeTaken)`,
    /// and changes nothing.
    fn insert(
        &self,
        c: &Code,
        h: &UrlHash,
        u: &NormalizedUrl,
    ) -> impl Future<Output = Result<(), InsertError>> + Send;

    /// The normalized URL of the row whose code is `c`: the strong read
    /// (NFR9), and the resolve path's only store call. Create never makes it.
    fn url_by_code(
        &self,
        c: &Code,
    ) -> impl Future<Output = Result<Option<NormalizedUrl>, StoreError>> + Send;
}

/// Several engines, standing for several service nodes, share one store.
impl<S: LinkStore> LinkStore for Arc<S> {
    fn code_by_hash(
        &self,
        h: &UrlHash,
    ) -> impl Future<Output = Result<Option<(Code, NormalizedUrl)>, StoreError>> + Send {
        S::code_by_hash(self, h)
    }

    fn insert(
        &self,
        c: &Code,
        h: &UrlHash,
        u: &NormalizedUrl,
    ) -> impl Future<Output = Result<(), InsertError>> + Send {
        S::insert(self, c, h, u)
    }

    fn url_by_code(
        &self,
        c: &Code,
    ) -> impl Future<Output = Result<Option<NormalizedUrl>, StoreError>> + Send {
        S::url_by_code(self, c)
    }
}

/// A store call that failed. The create protocol restarts on `Retryable` and
/// `Timeout` within its deadline, and fails at once on `Unavailable`.
/// See design-doc/url-shortener/rfc.md, Create Path, Error handling.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum StoreError {
    /// A serialization conflict (`40001`): the transaction may be retried.
    Retryable,
    /// No reply in time. A write may or may not have landed.
    Timeout,
    /// The store can't serve the call.
    Unavailable,
}

impl fmt::Display for StoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            StoreError::Retryable => "the store aborted the transaction on a conflict; retry it",
            StoreError::Timeout => "the store call timed out; a write may have landed",
            StoreError::Unavailable => "the store is unavailable",
        })
    }
}

impl std::error::Error for StoreError {}

/// Why an insert failed. Only an insert can find its code taken.
/// See design-doc/url-shortener/rfc.md, Serving Tier.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum InsertError {
    /// Another row holds the code: a primary key violation (NFR11).
    CodeTaken,
    Store(StoreError),
}

impl fmt::Display for InsertError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            InsertError::CodeTaken => f.write_str("another row holds the code"),
            InsertError::Store(e) => write!(f, "the insert failed: {e}"),
        }
    }
}

impl std::error::Error for InsertError {}

/// An in-memory [`LinkStore`] that keeps the trait's contract.
///
/// One mutex covers both keys, so an insert lands both or neither, as the
/// store's transaction does.
/// See design-doc/url-shortener/rfc.md, Serving Tier and Data model and storage.
#[derive(Debug, Default)]
pub struct MemStore {
    rows: Mutex<Rows>,
}

#[derive(Debug, Default)]
struct Rows {
    by_code: HashMap<Code, (UrlHash, NormalizedUrl)>,
    by_hash: HashMap<UrlHash, Code>,
}

impl MemStore {
    pub fn new() -> MemStore {
        MemStore::default()
    }

    /// The number of rows held.
    pub fn row_count(&self) -> usize {
        self.rows().by_code.len()
    }

    fn rows(&self) -> MutexGuard<'_, Rows> {
        // No critical section can panic between its writes, so the rows behind
        // a poisoned lock are still consistent.
        self.rows.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

impl LinkStore for MemStore {
    async fn code_by_hash(&self, h: &UrlHash) -> Result<Option<(Code, NormalizedUrl)>, StoreError> {
        let rows = self.rows();
        Ok(rows.by_hash.get(h).map(|&c| {
            let (_, u) = &rows.by_code[&c];
            (c, u.clone())
        }))
    }

    async fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl) -> Result<(), InsertError> {
        let mut rows = self.rows();
        // The contract makes a `url_hash` conflict a skip whatever the code, so
        // it is checked first.
        if rows.by_hash.contains_key(h) {
            return Ok(());
        }
        if rows.by_code.contains_key(c) {
            return Err(InsertError::CodeTaken);
        }
        rows.by_code.insert(*c, (*h, u.clone()));
        rows.by_hash.insert(*h, *c);
        Ok(())
    }

    async fn url_by_code(&self, c: &Code) -> Result<Option<NormalizedUrl>, StoreError> {
        Ok(self.rows().by_code.get(c).map(|(_, u)| u.clone()))
    }
}
