//! The code generator: the code's form, the uniformity of `generate`, and its
//! refusal to fall back when the RNG fails.
//! See design-doc/url-shortener/rfc.md, Code Generator.

use std::collections::{BTreeMap, HashSet};
use std::fmt;

use url_shortener::{Code, CodeSource, OsCodes, generate};

fn is_code_form(s: &str) -> bool {
    s.len() == 9 && s.bytes().all(|b| b.is_ascii_alphanumeric())
}

/// Proves FR6: a code is exactly 9 ASCII letters and digits, and case matters.
#[test]
fn parse_boundaries() {
    let c = Code::parse("abcXYZ019").expect("9 alphanumerics");
    assert_eq!(c.as_str(), "abcXYZ019");
    for bad in [
        "",
        "abcdefgh",
        "abcdefghij",
        "abcd-fghi",
        "abcd fghi",
        "abcdefgh\u{E9}",  // 8 characters, 10 bytes
        "abcdefg\u{E9}",   // 8 characters, 9 bytes
        "abcdefgh\u{661}", // a non-ASCII digit
    ] {
        assert_eq!(Code::parse(bad), None, "{bad:?}");
    }
    assert_ne!(Code::parse("aaaaaaaaa"), Code::parse("AAAAAAAAA"));
}

/// Proves FR6: `generate` over the OS generator gives 9 alphanumerics, and a
/// fresh code each time.
///
/// Two uniform codes out of 62^9 collide among 1,000 draws with probability
/// under 4e-11. A `generate` that repeats one accepted byte in all 9 positions
/// has only 62 codes to give, and repeats.
#[test]
fn generate_yields_nine_alphanumerics() {
    let mut seen = HashSet::new();
    for _ in 0..1_000 {
        let c = generate(&mut rand::rngs::SysRng).expect("the OS generator works here");
        assert!(is_code_form(c.as_str()), "{:?}", c.as_str());
        assert_eq!(Code::parse(c.as_str()), Some(c));
        assert!(seen.insert(c), "repeated code {:?}", c.as_str());
    }
}

#[derive(Debug)]
struct Exhausted;

impl fmt::Display for Exhausted {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("the test RNG is exhausted")
    }
}

impl std::error::Error for Exhausted {}

/// Fills every request with one byte value, for at most `calls` requests, then
/// fails. Every byte `generate` sees is `value`, however many it asks for at a
/// time, so the code it returns shows how it maps that one byte.
struct ConstantRng {
    value: u8,
    calls: usize,
}

impl ConstantRng {
    fn take(&mut self) -> Result<(), Exhausted> {
        if self.calls == 0 {
            return Err(Exhausted);
        }
        self.calls -= 1;
        Ok(())
    }
}

impl rand::TryRng for ConstantRng {
    type Error = Exhausted;

    fn try_next_u32(&mut self) -> Result<u32, Exhausted> {
        self.take()?;
        Ok(u32::from_ne_bytes([self.value; 4]))
    }

    fn try_next_u64(&mut self) -> Result<u64, Exhausted> {
        self.take()?;
        Ok(u64::from_ne_bytes([self.value; 8]))
    }

    fn try_fill_bytes(&mut self, dst: &mut [u8]) -> Result<(), Exhausted> {
        self.take()?;
        dst.fill(self.value);
        Ok(())
    }
}

impl rand::TryCryptoRng for ConstantRng {}

/// Proves NFR14 and rfc.md, Code Generator: over uniform bytes, every one of the
/// 62 characters is exactly equally likely.
///
/// Each byte value 0 to 255 is fed alone. A value `generate` accepts must give a
/// code of 9 copies of one character within 9 requests; a value it rejects
/// exhausts the RNG, which `generate` must report. The accepted values must then
/// cover all 62 characters, each the same number of times: `byte % 62` without
/// rejection gives 8 characters 5 values and the rest 4, and fails here.
#[test]
fn generate_is_exactly_uniform_over_bytes() {
    let mut per_char: BTreeMap<u8, usize> = BTreeMap::new();
    for value in 0..=255u8 {
        let mut rng = ConstantRng { value, calls: 9 };
        // Err(Exhausted) means `generate` rejected the value.
        if let Ok(c) = generate(&mut rng) {
            let s = c.as_str().as_bytes();
            assert!(is_code_form(c.as_str()), "byte {value}: {:?}", c.as_str());
            assert!(
                s.iter().all(|&b| b == s[0]),
                "byte {value} alone gave {:?}: each character must come from one byte",
                c.as_str()
            );
            *per_char.entry(s[0]).or_default() += 1;
        }
    }
    assert_eq!(per_char.len(), 62, "characters reached: {per_char:?}");
    let counts: HashSet<usize> = per_char.values().copied().collect();
    assert_eq!(counts.len(), 1, "values per character: {per_char:?}");
}

/// Proves rfc.md, Code Generator: an RNG error is returned, with no fallback code.
#[test]
fn generate_returns_rng_error() {
    let mut dead = ConstantRng { value: 0, calls: 0 };
    assert!(matches!(generate(&mut dead), Err(Exhausted)));
}

/// Proves NFR14: `OsCodes` draws valid codes that don't repeat, and every
/// position takes every character.
///
/// A source that counts, in base 62 or any other way, keeps its high positions
/// fixed over 10,000 draws and fails the per-position check. A uniform source
/// misses some character at some position with probability about
/// 9 x 62 x (61/62)^10000, under 1e-67.
#[test]
fn os_codes_are_valid_and_distinct() {
    let mut seen = HashSet::new();
    let mut at: [HashSet<u8>; 9] = Default::default();
    for _ in 0..10_000 {
        let c = OsCodes.next_code().expect("the OS generator works here");
        assert!(is_code_form(c.as_str()), "{:?}", c.as_str());
        assert!(seen.insert(c), "repeated code {:?}", c.as_str());
        for (pos, b) in c.as_str().bytes().enumerate() {
            at[pos].insert(b);
        }
    }
    for (pos, chars) in at.iter().enumerate() {
        assert_eq!(
            chars.len(),
            62,
            "position {pos} took {} characters",
            chars.len()
        );
    }
}
