//! The URL shortener's core engine (LLD1): the Normalizer, the code generator
//! and the create protocol, over a `LinkStore` the caller supplies.
//!
//! See design-doc/url-shortener/rfc.md, Normalizer, Code Generator and Create Path.

mod code;
mod create;
mod normalize;
mod store;

pub use code::{Code, CodeSource, OsCodes, RngUnavailable, generate};
pub use create::{Clock, CreateError, Engine, MonotonicClock, ShortUrl};
pub use normalize::{Domain, InvalidUrl, NormalizedUrl, UrlHash, normalize};
pub use store::{InsertError, LinkStore, MemStore, StoreError};
