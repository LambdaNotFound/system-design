//! The URL shortener's core engine (LLD1): the Normalizer, the code generator,
//! the create protocol and the resolve path, over a `LinkStore` the caller
//! supplies.
//!
//! See design-doc/url-shortener/rfc.md, Normalizer, Code Generator, Create Path
//! and Resolve Path.

mod code;
mod create;
mod normalize;
mod resolve;
mod store;

pub use code::{Code, CodeSource, OsCodes, RngUnavailable, generate};
pub use create::{Clock, CreateError, Engine, MonotonicClock, ShortUrl};
pub use normalize::{Domain, InvalidUrl, NormalizedUrl, UrlHash, normalize};
pub use resolve::{ResolveError, ResolveLimits, Resolver, Timer};
pub use store::{InsertError, LinkStore, MemStore, StoreError};
