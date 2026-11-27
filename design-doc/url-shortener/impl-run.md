Slug: url-shortener
Brief: design-doc/url-shortener/rfc.md, design-doc/url-shortener/requirement.md
Crate: src/url-shortener
Base: bb7fd599a4d84b5f2cddd01274006767cabd8032
Started: 11/27/26 12:17
Plan approved: 11/27/26, 1 amendments, 0 scope lines
Pass: T0 1174394
Pass: T1 5ec2ce8
Pass: R0 3cafeda
C1 | 11/27/26 | R1-1 | rfc.md, Normalizer: "an absolute URL under the `url` crate" decides acceptance | url 2.5.9 accepts strings containing raw CR, LF, tab, NUL, DEL and ESC and silently strips or escapes them, so that test is looser than FR5's "absolute http or https URL" (R1-1 probe in impl-review.md)
