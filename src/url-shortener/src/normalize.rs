use std::fmt;

/// The service's own domain, such as `short.ly`, held ASCII-lowercased.
///
/// FR5 rejects a long URL on this domain or any of its subdomains, and FR6
/// puts it in front of every code.
/// See design-doc/url-shortener/requirement.md, FR5 and FR6.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Domain(String);

impl Domain {
    /// The domain `host`, ASCII-lowercased.
    pub fn new(host: &str) -> Domain {
        Domain(host.to_ascii_lowercase())
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}

/// A long URL in FR4's normalized form, which FR5 has accepted.
///
/// Only [`normalize`] builds one, so holding one proves FR5 passed. Two long
/// URLs are equal (FR9) exactly when their `NormalizedUrl`s are equal, byte for
/// byte.
/// See design-doc/url-shortener/rfc.md, Normalizer; requirement.md, FR4, FR9.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct NormalizedUrl(String);

impl NormalizedUrl {
    pub fn as_str(&self) -> &str {
        &self.0
    }
}

/// Why FR5 rejected a long URL. Each variant is one `BadRequest` field
/// violation, and its `Display` text says why, distinct from the others.
///
/// When an input breaks more than one rule, the first in this order wins:
/// not an absolute http(s) URL, too long, unparseable, on the own domain.
/// See design-doc/url-shortener/requirement.md, FR5; rfc.md, Normalizer.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum InvalidUrl {
    /// The scheme is absent or not `http`/`https`, there is no `//` authority,
    /// or the authority's host is empty (`http:///x`).
    NotAbsoluteHttp,
    /// The normalized form is longer than 2,048 bytes; `bytes` is its length.
    TooLong { bytes: usize },
    /// The URL's host is the service's own domain or one of its subdomains.
    OwnDomain,
    /// The `url` crate rejects the normalized form as an absolute URL.
    Unparseable,
}

impl fmt::Display for InvalidUrl {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        todo!("InvalidUrl::fmt")
    }
}

impl std::error::Error for InvalidUrl {}

/// Applies FR4 to `raw`, then FR5's checks to the result.
///
/// FR4, and nothing beyond it: trim leading and trailing space, tab, CR and LF;
/// ASCII-lowercase the scheme and the host (not the userinfo or the port);
/// drop port 80 for http and 443 for https; remove one trailing `/` from the
/// path. The path, query and fragment keep their bytes. The `url` crate
/// decides acceptance only and never builds the returned form.
/// See design-doc/url-shortener/requirement.md, FR4, FR5; rfc.md, Normalizer.
pub fn normalize(raw: &str, own_domain: &Domain) -> Result<NormalizedUrl, InvalidUrl> {
    todo!("normalize")
}

/// SHA-256 of a normalized form's bytes: the `url_hash` column, whose unique
/// index holds one code per URL (NFR7).
/// See design-doc/url-shortener/rfc.md, Data model and storage.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct UrlHash([u8; 32]);

impl UrlHash {
    pub fn of(url: &NormalizedUrl) -> UrlHash {
        todo!("UrlHash::of")
    }

    pub fn as_bytes(&self) -> &[u8; 32] {
        &self.0
    }
}
