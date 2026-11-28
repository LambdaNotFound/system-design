//! The Normalizer: FR4's form, FR5's checks, FR9's equality, and the URL hash.
//! See design-doc/url-shortener/rfc.md, Normalizer.

mod common;

use common::{domain, norm};
use url_shortener::{Domain, InvalidUrl, UrlHash, normalize};

fn form(raw: &str) -> String {
    norm(raw).as_str().to_owned()
}

fn rejected(raw: &str) -> InvalidUrl {
    match normalize(raw, &domain()) {
        Ok(u) => panic!("{raw:?} should be rejected, got {:?}", u.as_str()),
        Err(e) => e,
    }
}

/// Proves FR4: leading and trailing space, tab, CR and LF are trimmed.
#[test]
fn trims_space_tab_cr_lf() {
    assert_eq!(
        form(" \t\r\nhttp://example.com/a\r\n\t "),
        "http://example.com/a"
    );
    assert_eq!(form("\nhttp://example.com/a"), "http://example.com/a");
    assert_eq!(form("http://example.com/a\t"), "http://example.com/a");
}

/// Proves FR4: whitespace outside FR4's four ASCII characters is not trimmed.
#[test]
fn does_not_trim_form_feed() {
    assert_eq!(
        rejected("\x0Chttp://example.com/a"),
        InvalidUrl::NotAbsoluteHttp
    );
    assert_eq!(
        form("http://example.com/a\u{A0}"),
        "http://example.com/a\u{A0}"
    );
}

/// Proves FR4: only the scheme and the host are lowercased; userinfo, port,
/// path, query and fragment keep their case.
#[test]
fn lowercases_scheme_and_host_only() {
    assert_eq!(
        form("HTTPS://User:Pw@WWW.Example.COM:8080/Path?Q=A#F"),
        "https://User:Pw@www.example.com:8080/Path?Q=A#F"
    );
    assert_eq!(form("HtTp://EXAMPLE.com/X"), "http://example.com/X");
}

/// Proves FR4: port 80 is dropped for http and 443 for https, and no other.
#[test]
fn drops_only_default_ports() {
    assert_eq!(form("http://a.com:80/x"), "http://a.com/x");
    assert_eq!(form("https://a.com:443/x"), "https://a.com/x");
    assert_eq!(form("HTTP://a.com:80/x"), "http://a.com/x");
    assert_eq!(form("http://a.com:80"), "http://a.com");
    assert_eq!(form("http://a.com:443/x"), "http://a.com:443/x");
    assert_eq!(form("https://a.com:80/x"), "https://a.com:80/x");
    assert_eq!(form("http://a.com:8080/x"), "http://a.com:8080/x");
    // An empty port gets no rule beyond FR4's (rfc.md, Normalizer).
    assert_eq!(form("http://a.com:/x"), "http://a.com:/x");
}

/// Proves FR4: one trailing slash is removed from the path, and only from the path.
#[test]
fn removes_one_trailing_slash() {
    assert_eq!(form("http://a.com/menu/"), "http://a.com/menu");
    assert_eq!(form("http://a.com/"), "http://a.com");
    assert_eq!(form("http://a.com/a//"), "http://a.com/a/");
    assert_eq!(form("http://a.com/menu/?q=1"), "http://a.com/menu?q=1");
    assert_eq!(form("http://a.com/menu/#top"), "http://a.com/menu#top");
    assert_eq!(form("http://a.com/menu?q=1/"), "http://a.com/menu?q=1/");
    assert_eq!(form("http://a.com/menu#top/"), "http://a.com/menu#top/");
    assert_eq!(form("http://a.com?q=/"), "http://a.com?q=/");
    assert_eq!(form("http://a.com"), "http://a.com");
}

/// Proves FR4: the path, query and fragment keep their bytes, percent-encoding
/// and case included.
#[test]
fn keeps_path_query_fragment_bytes() {
    let raw = "http://a.com/%7e/%2F/MiXeD/~?K=%7E&x=Y+z#Frag%20Z";
    assert_eq!(form(raw), raw);
}

/// Proves FR4: an IP-literal host is lowercased and its default port dropped.
#[test]
fn ip_literal_host_and_port() {
    assert_eq!(form("http://[FE80::1]:80/"), "http://[fe80::1]");
    assert_eq!(form("https://[FE80::1]:8443/X"), "https://[fe80::1]:8443/X");
}

/// Proves FR9: URLs that differ only by FR4's rules are equal; any other
/// difference makes them unequal.
#[test]
fn equal_forms_compare_equal() {
    let menu = norm("http://example.com/menu");
    for raw in [
        "HTTP://Example.COM:80/menu/",
        "  http://EXAMPLE.com/menu\n",
        "http://example.com:80/menu",
    ] {
        assert_eq!(norm(raw), menu, "{raw:?}");
    }
    for (a, b) in [
        ("http://a.com/Menu", "http://a.com/menu"),
        ("http://a.com/m?a=1", "http://a.com/m?A=1"),
        ("http://a.com/m#x", "http://a.com/m#X"),
        ("http://a.com/%7e", "http://a.com/~"),
        ("http://a.com/%7e", "http://a.com/%7E"),
        ("http://a.com/a//", "http://a.com/a/"),
        ("http://a.com/m", "https://a.com/m"),
        ("http://a.com:8080/m", "http://a.com/m"),
    ] {
        assert_ne!(norm(a), norm(b), "{a:?} vs {b:?}");
    }
}

/// Proves FR5: anything but an absolute http or https URL is rejected. A
/// missing or other scheme is `NotAbsoluteHttp`; an http or https URL with no
/// `//` authority, or with an empty host, is `Unparseable`, the variant the
/// RFC's sketch gives "no split host" (impl.md, decision 8).
#[test]
fn rejects_non_http() {
    for raw in [
        "ftp://a.com/x",
        "file:///etc/passwd",
        "mailto:someone@a.com",
        "javascript:alert(1)",
        "a.com/x",
        "//a.com/x",
        "",
        "   ",
    ] {
        assert_eq!(rejected(raw), InvalidUrl::NotAbsoluteHttp, "{raw:?}");
    }
    for raw in [
        "http:a.com",
        "https:/a.com",
        // An authority with an empty host: FR5's absolute http URL names a host.
        "http:///x",
        "http:///evil.example/p",
        "https://",
        "http://:80/",
        "http://user@/x",
    ] {
        assert_eq!(rejected(raw), InvalidUrl::Unparseable, "{raw:?}");
    }
}

/// Proves FR5: at most 2,048 bytes of normalized form, counted in bytes.
#[test]
fn length_boundary() {
    let prefix = "http://a.com/";
    let at_limit = format!("{prefix}{}", "x".repeat(2048 - prefix.len()));
    assert_eq!(norm(&at_limit).as_str().len(), 2048);

    let over = format!("{prefix}{}", "x".repeat(2049 - prefix.len()));
    assert_eq!(rejected(&over), InvalidUrl::TooLong { bytes: 2049 });

    // 2,048 characters but 2,049 bytes: `é` is two bytes in UTF-8.
    let multibyte = format!("{prefix}\u{E9}{}", "x".repeat(2048 - prefix.len() - 1));
    assert_eq!(multibyte.chars().count(), 2048);
    assert_eq!(rejected(&multibyte), InvalidUrl::TooLong { bytes: 2049 });
}

/// Proves FR5: the limit applies to the normalized form, not the raw input.
#[test]
fn length_measured_after_normalization() {
    let path = "x".repeat(2048 - "http://a.com/".len());
    let raw = format!("  \tHTTP://A.COM:80/{path}/\r\n");
    assert!(raw.len() > 2048);
    let url = norm(&raw);
    assert_eq!(url.as_str().len(), 2048);
    assert_eq!(url.as_str(), format!("http://a.com/{path}"));
}

/// Proves FR5: an http URL the `url` crate can't parse is rejected.
#[test]
fn rejects_unparseable() {
    for raw in [
        "http://exa mple.com/",
        "http://a.com:99999/",
        "http://[::1/",
    ] {
        assert_eq!(rejected(raw), InvalidUrl::Unparseable, "{raw:?}");
    }
}

/// Proves FR5: the service's own domain and its subdomains are rejected,
/// however the host is spelled.
#[test]
fn rejects_own_domain_and_subdomains() {
    for raw in [
        "http://short.ly/x",
        "https://SHORT.LY/abc",
        "http://a.b.short.ly/",
        "http://user:pw@short.ly/",
        "http://short.ly:8080/",
        "http://short.ly./x",
        "http://%73hort.ly/",
        // The parsed host, where a browser goes, is short.ly; RFC 3986's split
        // would put the host at evil.example.
        "http://short.ly\\@evil.example/",
    ] {
        assert_eq!(rejected(raw), InvalidUrl::OwnDomain, "{raw:?}");
    }
    assert_eq!(
        normalize("http://short.ly/x", &Domain::new("SHORT.ly")),
        Err(InvalidUrl::OwnDomain)
    );
}

/// Proves FR5: the own domain is the one `normalize` is given, not a fixed one.
#[test]
fn own_domain_is_the_given_one() {
    let other = Domain::new("sho.rt");
    for raw in [
        "http://sho.rt/x",
        "http://a.sho.rt/",
        "https://SHO.RT:8443/",
    ] {
        assert_eq!(
            normalize(raw, &other),
            Err(InvalidUrl::OwnDomain),
            "{raw:?}"
        );
    }
    for raw in [
        "http://short.ly/x",
        "http://evilsho.rt/",
        "http://sho.rt.evil.example/",
    ] {
        assert!(normalize(raw, &other).is_ok(), "{raw:?} should be accepted");
    }
}

/// Proves FR5: a host that only contains or resembles the own domain is accepted.
#[test]
fn accepts_lookalike_domains() {
    for raw in [
        "http://notshort.ly/",
        "http://short.ly.evil.example/",
        "http://evil.example/short.ly",
        "http://short.ly@evil.example/",
        "http://evil.example/?u=short.ly",
    ] {
        assert!(
            normalize(raw, &domain()).is_ok(),
            "{raw:?} should be accepted"
        );
    }
}

/// Proves FR5: each rejection says why, in words distinct from the others.
#[test]
fn rejection_reasons_are_distinct() {
    let reasons: Vec<String> = [
        InvalidUrl::NotAbsoluteHttp,
        InvalidUrl::TooLong { bytes: 2049 },
        InvalidUrl::OwnDomain,
        InvalidUrl::Unparseable,
    ]
    .iter()
    .map(ToString::to_string)
    .collect();
    for (i, a) in reasons.iter().enumerate() {
        assert!(!a.trim().is_empty(), "reason {i} is empty");
        for b in &reasons[i + 1..] {
            assert_ne!(a, b);
        }
    }
}

/// Proves rfc.md, Data model and storage: `url_hash` is the SHA-256 of the
/// normalized form's bytes, not of the raw input.
#[test]
fn url_hash_is_sha256_of_normalized_form() {
    // printf %s 'http://example.com/menu' | shasum -a 256
    let expected = "650c7442fefae37b6b6655e3e2a8d5c8c31a552925a5e0bc5336b50830a5fed9";
    let hash = UrlHash::of(&norm(" HTTP://Example.com:80/menu/ "));
    let hex: String = hash.as_bytes().iter().map(|b| format!("{b:02x}")).collect();
    assert_eq!(hex, expected);
}
