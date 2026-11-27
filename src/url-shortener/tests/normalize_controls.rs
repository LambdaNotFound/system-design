//! FR5 for control characters inside a long URL, which the `url` crate
//! strips or percent-encodes rather than rejects (review round 1, R1-1).
//! See design-doc/url-shortener/requirement.md, FR5; rfc.md, Normalizer.

use url_shortener::{Domain, InvalidUrl, normalize};

fn check(raw: &str) -> Result<String, InvalidUrl> {
    normalize(raw, &Domain::new("short.ly")).map(|u| u.as_str().to_owned())
}

/// Proves FR5: the inputs review round 1 found accepted are rejected. FR2
/// hands the stored bytes back verbatim, so a CRLF here would reach a
/// redirect's `Location` header, and FR8 means the row could never be removed.
#[test]
fn rejects_the_probed_control_inputs() {
    for raw in [
        "http://a.com/x\r\nSet-Cookie: s=1",
        "http://a.com/\0x",
        "http://a.com/\x7f",
        "http://a.com/x\x1b[31m",
        "http://exa\tmple.com/",
    ] {
        assert_eq!(check(raw), Err(InvalidUrl::Unparseable), "{raw:?}");
    }
}

/// Proves FR5: every ASCII control byte, 0x00 to 0x1F and 0x7F, is rejected
/// wherever it sits inside the URL, after FR4's trim has run.
#[test]
fn rejects_every_ascii_control_in_every_part() {
    let controls = (0u8..0x20).chain([0x7F]).map(char::from);
    for c in controls {
        for raw in [
            format!("http://u{c}s@a.com/"),
            format!("http://a{c}b.com/"),
            format!("http://a.com/p{c}q"),
            format!("http://a.com/p?q{c}r"),
            format!("http://a.com/p#f{c}g"),
        ] {
            assert_eq!(check(&raw), Err(InvalidUrl::Unparseable), "{raw:?}");
        }
    }
}

/// Proves FR5: a control byte in the own domain's spelling is still rejected;
/// the control check runs before the own-domain check.
#[test]
fn control_in_own_domain_is_rejected() {
    assert_eq!(check("http://sh\tort.ly/"), Err(InvalidUrl::Unparseable));
}

/// Proves FR4 and FR5 together: the trim still takes leading and trailing
/// space, tab, CR and LF before the control check sees the form.
#[test]
fn trimmed_whitespace_is_not_a_control() {
    assert_eq!(
        check("\r\n\thttp://a.com/x \t\r\n").as_deref(),
        Ok("http://a.com/x")
    );
}

/// Proves FR5 and FR4: an interior space outside the host is accepted and
/// kept byte for byte. It is not a control, the `url` crate encodes it rather
/// than dropping it, and FR4 adds no rule for it (decision 7 under Types).
#[test]
fn interior_space_outside_the_host_is_kept() {
    assert_eq!(check("http://a.com/a b").as_deref(), Ok("http://a.com/a b"));
    assert_eq!(
        check("http://a.com/p?q=a b#f g").as_deref(),
        Ok("http://a.com/p?q=a b#f g")
    );
}
