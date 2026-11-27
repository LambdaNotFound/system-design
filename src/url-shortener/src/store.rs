use std::collections::HashMap;
use std::fmt;
use std::sync::{Arc, Mutex};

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

    /// The normalized URL of the row whose code is `c`. The engine doesn't call
    /// it; the resolve path and the tests do.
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
        async move { todo!("Arc<LinkStore>::code_by_hash") }
    }

    fn insert(
        &self,
        c: &Code,
        h: &UrlHash,
        u: &NormalizedUrl,
    ) -> impl Future<Output = Result<(), InsertError>> + Send {
        async move { todo!("Arc<LinkStore>::insert") }
    }

    fn url_by_code(
        &self,
        c: &Code,
    ) -> impl Future<Output = Result<Option<NormalizedUrl>, StoreError>> + Send {
        async move { todo!("Arc<LinkStore>::url_by_code") }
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
        todo!("StoreError::fmt")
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
        todo!("InsertError::fmt")
    }
}

impl std::error::Error for InsertError {}

/// An in-memory [`LinkStore`] that keeps the trait's contract.
///
/// One mutex covers both keys, so an insert lands both or neither, as the
/// store's transaction does.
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
        todo!("MemStore::row_count")
    }
}

impl LinkStore for MemStore {
    async fn code_by_hash(&self, h: &UrlHash) -> Result<Option<(Code, NormalizedUrl)>, StoreError> {
        todo!("MemStore::code_by_hash")
    }

    async fn insert(&self, c: &Code, h: &UrlHash, u: &NormalizedUrl) -> Result<(), InsertError> {
        todo!("MemStore::insert")
    }

    async fn url_by_code(&self, c: &Code) -> Result<Option<NormalizedUrl>, StoreError> {
        todo!("MemStore::url_by_code")
    }
}
