use std::fmt;

use rand::TryCryptoRng;

/// A short URL's code: exactly 9 ASCII letters and digits, case-sensitive.
///
/// Every issued code is 9 long, FR6's maximum.
/// See design-doc/url-shortener/requirement.md, FR6; rfc.md, Code Generator.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Code([u8; 9]);

impl Code {
    /// `Some` exactly when `s` is 9 characters from `a-z A-Z 0-9`.
    pub fn parse(s: &str) -> Option<Code> {
        todo!("Code::parse")
    }

    pub fn as_str(&self) -> &str {
        std::str::from_utf8(&self.0).expect("a Code holds only ASCII")
    }
}

/// Draws a code from `rng`.
///
/// Each of the 9 characters comes from one byte of `rng`, rejection-sampled
/// into `a-z A-Z 0-9` so that every character is equally likely. A byte is
/// either used for the next character or rejected. An error from `rng` is
/// returned, never replaced by a weaker source.
/// See design-doc/url-shortener/rfc.md, Code Generator; requirement.md, NFR14.
pub fn generate<R: TryCryptoRng>(rng: &mut R) -> Result<Code, R::Error> {
    todo!("generate")
}

/// Where the create protocol draws its codes from.
///
/// The engine draws through this seam so a test can script the codes two
/// creates collide on. Production uses [`OsCodes`].
/// See design-doc/url-shortener/rfc.md, Code Generator and Create Path.
pub trait CodeSource: Send + Sync {
    /// A fresh code, or `RngUnavailable` when no secure randomness is to be had.
    fn next_code(&self) -> Result<Code, RngUnavailable>;
}

/// The production [`CodeSource`]: [`generate`] over `rand::rngs::SysRng`, the
/// OS generator, on every call. Not `ThreadRng`, whose state a restored VM
/// snapshot replays.
/// See design-doc/url-shortener/rfc.md, Code Generator.
#[derive(Clone, Copy, Debug, Default)]
pub struct OsCodes;

impl CodeSource for OsCodes {
    fn next_code(&self) -> Result<Code, RngUnavailable> {
        todo!("OsCodes::next_code")
    }
}

/// The OS generator failed. The create fails as UNAVAILABLE (rfc.md, Code Generator).
#[derive(Debug, PartialEq, Eq)]
pub struct RngUnavailable;

impl fmt::Display for RngUnavailable {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        todo!("RngUnavailable::fmt")
    }
}

impl std::error::Error for RngUnavailable {}
