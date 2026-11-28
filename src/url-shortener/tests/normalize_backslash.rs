//! FR4's authority split for http and https as Amendment A2 states it: the
//! authority ends at the first `/`, `?`, `#` or `\`, so a backslash after the
//! host starts the path, which keeps its case.
//! See design-doc/url-shortener/requirement.md, Amendment A2; rfc.md, Normalizer.

use url_shortener::{Domain, InvalidUrl, normalize};

fn check(raw: &str) -> Result<String, InvalidUrl> {
    normalize(raw, &Domain::new("short.ly")).map(|u| u.as_str().to_owned())
}

/// Proves FR4: a `\` ends the authority, so only what comes before it is
/// lowercased, and the path from the `\` on keeps its bytes. One trailing `/`
/// is still removed from that path; a trailing `\` is not a slash and stays.
/// The authority ends at the first of the four separators, so a `\` after a
/// `/`, `?` or `#` is already in the path, query or fragment and changes
/// nothing: a split that looked for `\` before the others would lowercase it.
#[test]
fn backslash_ends_the_authority() {
    for (raw, want) in [
        (r"http://A.COM\Path", r"http://a.com\Path"),
        (r"http://A.COM\Path?Q#F", r"http://a.com\Path?Q#F"),
        (r"HTTPS://A.com\x\Y", r"https://a.com\x\Y"),
        (r"http://A.com\/X", r"http://a.com\/X"),
        (r"http://A.com\Menu/", r"http://a.com\Menu"),
        (r"http://A.com\", r"http://a.com\"),
        (r"http://A.com/P\Q", r"http://a.com/P\Q"),
        (r"http://A.com?Q\R", r"http://a.com?Q\R"),
        (r"http://A.com#F\G", r"http://a.com#F\G"),
        (r"http://u@A.com/P\@B", r"http://u@a.com/P\@B"),
    ] {
        assert_eq!(check(raw).as_deref(), Ok(want), "{raw:?}");
    }
}

/// Proves FR4: a default port that a `\` ends is dropped like one a `/` ends;
/// any other port stays.
#[test]
fn default_port_before_a_backslash_is_dropped() {
    for (raw, want) in [
        (r"http://A.com:80\x", r"http://a.com\x"),
        (r"https://a.com:443\X", r"https://a.com\X"),
        (r"http://a.com:8080\X", r"http://a.com:8080\X"),
        (r"http://[FE80::1]:80\X", r"http://[fe80::1]\X"),
    ] {
        assert_eq!(check(raw).as_deref(), Ok(want), "{raw:?}");
    }
}

/// Proves FR9: forms that differ only in the host's case are equal, while a
/// `\` path's case counts, and a `\` is not rewritten to `/`, so those forms
/// are different URLs with different codes.
#[test]
fn backslash_is_not_a_slash() {
    let path = check(r"http://a.com\Path").expect("accepted");
    assert_eq!(check(r"http://A.com\Path").as_ref(), Ok(&path));
    for other in [r"http://a.com\path", "http://a.com/Path"] {
        let other_form = check(other).expect("accepted");
        assert_ne!(other_form, path, "{other:?}");
    }
}

/// Proves FR4 and FR5: a `\` before an `@` ends the authority first, so the
/// host is what precedes the `\`. That part is lowercased, the rest keeps its
/// case, and the own-domain check sees that host.
#[test]
fn the_split_host_is_lowercased_and_checked() {
    assert_eq!(
        check(r"http://EVIL.example\@Short.LY/P").as_deref(),
        Ok(r"http://evil.example\@Short.LY/P")
    );
    assert_eq!(
        check(r"http://U\@short.ly/").as_deref(),
        Ok(r"http://u\@short.ly")
    );
    assert_eq!(
        check(r"http://SHORT.ly\@evil.example/"),
        Err(InvalidUrl::OwnDomain)
    );
}

/// Proves FR5: an http or https URL whose split authority is empty, or that
/// has no `//` authority at all, names no host and is `Unparseable`, before
/// the `url` crate sees it. url 2.5.9 repairs each of these but
/// `http://u@\a.com/` to a host, so a check left to it would accept them, or
/// call the own-domain ones `OwnDomain`.
#[test]
fn no_split_host_is_unparseable() {
    for raw in [
        r"http://\A.com/x",
        r"http://\short.ly/",
        r"https://\a.com",
        r"http://u@\a.com/",
        r"http:\\A.com\Path",
        r"http:/\A.com/x",
        r"http:\/A.com/x",
        "https:A.com/Path",
        r"http:\\short.ly\x",
    ] {
        assert_eq!(check(raw), Err(InvalidUrl::Unparseable), "{raw:?}");
    }
}
