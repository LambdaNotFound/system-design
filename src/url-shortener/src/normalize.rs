use std::fmt;

use sha2::{Digest, Sha256};

/// FR5's limit on the normalized form.
const MAX_URL_BYTES: usize = 2048;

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
/// no http(s) scheme, no split host, too long, a control character or a `url`
/// rejection, on the own domain.
/// See design-doc/url-shortener/requirement.md, FR5; rfc.md, Normalizer.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum InvalidUrl {
    /// The scheme is absent or not `http`/`https`.
    NotAbsoluteHttp,
    /// The normalized form is longer than 2,048 bytes; `bytes` is its length.
    TooLong { bytes: usize },
    /// The URL's host is the service's own domain or one of its subdomains.
    OwnDomain,
    /// The split finds no host: there is no `//` authority (`http:a.com`), or
    /// the authority's host is empty (`http:///x`, `http://\a.com`). Or the
    /// normalized form holds an ASCII control character (0x00 to 0x1F, or
    /// 0x7F), or the `url` crate rejects it as an absolute URL.
    Unparseable,
}

impl fmt::Display for InvalidUrl {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            InvalidUrl::NotAbsoluteHttp => {
                f.write_str("the long URL is not an absolute http or https URL with a host")
            }
            InvalidUrl::TooLong { bytes } => write!(
                f,
                "the normalized long URL is {bytes} bytes, over the {MAX_URL_BYTES}-byte limit"
            ),
            InvalidUrl::OwnDomain => f.write_str("the long URL is on the shortener's own domain"),
            InvalidUrl::Unparseable => f.write_str("the long URL does not parse as a URL"),
        }
    }
}

impl std::error::Error for InvalidUrl {}

/// Applies FR4 to `raw`, then FR5's checks to the result.
///
/// FR4, and nothing beyond it: trim leading and trailing space, tab, CR and LF;
/// end the authority at the first `/`, `?`, `#` or `\` (Amendment A2);
/// ASCII-lowercase the scheme and the host (not the userinfo or the port);
/// drop port 80 for http and 443 for https; remove one trailing `/` from the
/// path. The path, query and fragment keep their bytes. A form that still
/// holds an ASCII control character is rejected. The `url` crate decides
/// acceptance only and never builds the returned form.
/// See design-doc/url-shortener/requirement.md, FR4, FR5; rfc.md, Normalizer.
pub fn normalize(raw: &str, own_domain: &Domain) -> Result<NormalizedUrl, InvalidUrl> {
    let form = normal_form(raw)?;
    if form.len() > MAX_URL_BYTES {
        return Err(InvalidUrl::TooLong { bytes: form.len() });
    }
    // The `url` crate strips tab, CR and LF and percent-encodes the other
    // controls, so it would accept a form it had to repair while these raw
    // bytes are stored and handed back verbatim (FR2), into a `Location`
    // header once an HTTP front end exists.
    if form.bytes().any(|b| b.is_ascii_control()) {
        return Err(InvalidUrl::Unparseable);
    }
    let parsed = url::Url::parse(&form).map_err(|_| InvalidUrl::Unparseable)?;
    // The parsed host, not the split one, is where a client of the short URL
    // would land: it undoes percent-encoding and IDNA mapping.
    if parsed
        .host_str()
        .is_some_and(|host| on_domain(host, own_domain))
    {
        return Err(InvalidUrl::OwnDomain);
    }
    Ok(NormalizedUrl(form))
}

/// FR4's form of `raw`. `NotAbsoluteHttp` when `raw` has no http(s) scheme;
/// `Unparseable` when it has no `//` authority or the authority's host is
/// empty.
///
/// The split is RFC 3986's Appendix B with Amendment A2's `\`: scheme up to
/// the first `:` that comes before any `/`, `?` or `#`; authority after `//` up
/// to the next `/`, `?`, `#` or `\`; path up to the next `?` or `#`; the
/// rest, query and fragment, as given.
fn normal_form(raw: &str) -> Result<String, InvalidUrl> {
    let trimmed = raw.trim_matches([' ', '\t', '\r', '\n']);

    let scheme_end = trimmed
        .find([':', '/', '?', '#'])
        .ok_or(InvalidUrl::NotAbsoluteHttp)?;
    if scheme_end == 0 || !trimmed[scheme_end..].starts_with(':') {
        return Err(InvalidUrl::NotAbsoluteHttp);
    }
    let scheme = trimmed[..scheme_end].to_ascii_lowercase();
    let default_port = match scheme.as_str() {
        "http" => "80",
        "https" => "443",
        _ => return Err(InvalidUrl::NotAbsoluteHttp),
    };

    // `http:\\a.com` and `http:/\a.com` have no authority: only the `//` opens
    // one, though the `url` crate repairs either to a host.
    let after_scheme = trimmed[scheme_end + 1..]
        .strip_prefix("//")
        .ok_or(InvalidUrl::Unparseable)?;
    let authority_end = after_scheme
        .find(['/', '?', '#', '\\'])
        .unwrap_or(after_scheme.len());
    let (authority, rest) = after_scheme.split_at(authority_end);
    let path_end = rest.find(['?', '#']).unwrap_or(rest.len());
    let (path, query_and_fragment) = rest.split_at(path_end);

    // The last `@`, as the `url` crate reads it, so the part lowercased here is
    // the part it takes for the host.
    let (userinfo, host_port) = match authority.rfind('@') {
        Some(at) => authority.split_at(at + 1),
        None => ("", authority),
    };
    let (host, port) = split_host_port(host_port);
    if host.is_empty() {
        return Err(InvalidUrl::Unparseable);
    }

    let mut form = String::with_capacity(trimmed.len());
    form.push_str(&scheme);
    form.push_str("://");
    form.push_str(userinfo);
    form.push_str(&host.to_ascii_lowercase());
    if let Some(port) = port.filter(|&port| port != default_port) {
        form.push(':');
        form.push_str(port);
    }
    form.push_str(path.strip_suffix('/').unwrap_or(path));
    form.push_str(query_and_fragment);
    Ok(form)
}

/// Splits `host[:port]`. An IP literal's host runs through its `]`. The port is
/// everything after the first `:` that follows the host, so a second `:` stays
/// in it and the `url` crate rejects the URL rather than this split dropping
/// half of a malformed port.
fn split_host_port(host_port: &str) -> (&str, Option<&str>) {
    let host_end = if host_port.starts_with('[') {
        host_port
            .find(']')
            .map_or(host_port.len(), |close| close + 1)
    } else {
        host_port.find(':').unwrap_or(host_port.len())
    };
    let (host, tail) = host_port.split_at(host_end);
    match tail.strip_prefix(':') {
        Some(port) => (host, Some(port)),
        // Anything else after an IP literal's `]` stays with the host, for the
        // `url` crate to reject.
        None => (host_port, None),
    }
}

/// Whether `host`, as the `url` crate serialized it, is `domain` or one of its
/// subdomains. One trailing dot, the DNS root, is ignored.
fn on_domain(host: &str, domain: &Domain) -> bool {
    let host = host.strip_suffix('.').unwrap_or(host);
    let domain = domain.as_str();
    host == domain
        || host
            .strip_suffix(domain)
            .is_some_and(|prefix| prefix.ends_with('.'))
}

/// SHA-256 of a normalized form's bytes: the `url_hash` column, whose unique
/// index holds one code per URL (NFR7).
/// See design-doc/url-shortener/rfc.md, Data model and storage.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct UrlHash([u8; 32]);

impl UrlHash {
    /// The SHA-256 of `url`'s bytes, so equal URLs (FR9) share one hash.
    pub fn of(url: &NormalizedUrl) -> UrlHash {
        UrlHash(Sha256::digest(url.as_str().as_bytes()).into())
    }

    pub fn as_bytes(&self) -> &[u8; 32] {
        &self.0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(raw: &str) -> Result<String, InvalidUrl> {
        normalize(raw, &Domain::new("short.ly")).map(|u| u.0)
    }

    /// FR4 drops the default port as written, `80` or `443`; a spelling such
    /// as `080` is an edge case Amendment 11/27/26 gives no rule.
    #[test]
    fn only_the_default_port_as_written_is_dropped() {
        assert_eq!(
            check("http://a.com:080/x").as_deref(),
            Ok("http://a.com:080/x")
        );
        assert_eq!(
            check("https://a.com:0443/x").as_deref(),
            Ok("https://a.com:0443/x")
        );
    }

    /// The split never turns a malformed authority into a valid one by
    /// dropping part of it.
    #[test]
    fn malformed_ports_and_ip_literals_stay_unparseable() {
        for raw in [
            "http://a.com:80:80/",
            "http://[::1]x/",
            "http://[::1]:80:80/",
        ] {
            assert_eq!(check(raw), Err(InvalidUrl::Unparseable), "{raw:?}");
        }
    }

    /// The split host is checked before the length, so a host-less form over
    /// 2,048 bytes is `Unparseable`, not `TooLong`.
    #[test]
    fn no_split_host_comes_before_the_length() {
        let long_path = "x".repeat(MAX_URL_BYTES);
        for prefix in [r"http://\a.com/", "http:a.com/"] {
            let raw = format!("{prefix}{long_path}");
            assert_eq!(check(&raw), Err(InvalidUrl::Unparseable), "{prefix:?}");
        }
    }

    /// The host is what follows the last `@`, as the `url` crate reads it, so
    /// that is the part lowercased.
    #[test]
    fn host_follows_the_last_at_sign() {
        assert_eq!(
            check("http://A@B@EXAMPLE.com/").as_deref(),
            Ok("http://A@B@example.com")
        );
    }
}
