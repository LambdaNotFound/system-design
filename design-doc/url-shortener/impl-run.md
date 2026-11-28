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
Pass: R1 4c57bdd
C2 | 11/27/26 | R2-1 | rfc.md, Normalizer: the Appendix B split decides the host, and url's parsed host decides own-domain | the two disagree on \ after the host: Appendix B keeps it in the authority, url and browsers end the authority there, so the crate lowercases what a client reads as path (R2-1 probe: http://a.com\Path is stored as http://a.com\path, url reads path /Path)
D1 | 11/27/26 | C1 | amend | fold the RFC Normalizer acceptance sentence into the C2 amendment
D2 | 11/27/26 | C2 | amend | FR4: a backslash also ends the authority for http and https
Closed: 11/27/26, approve-with-risks
Deferred: 11/27/26, A2 (FR4 backslash ends the authority; empty split host rejected as Unparseable) not yet in the crate, by the user's decision; the next /implement-design url-shortener reopens it as round A2
Reopened: 11/27/26, A2
Plan approved: 11/27/26, 2 amendments, 0 scope lines
Pass: A2.T0 a64d693
Pass: A2.T1 b8bfaab
Pass: A2.R0 88cb083
Closed: 11/27/26, approve, A2
Reopened: 11/27/26, A3
Scope: name the dropped strong read on the real CockroachDB store client (design A3 check 2 residual risk, A3.2-2) under Not proven here and Follow-ups, owned by Task 4
Plan approved: 11/27/26, 3 amendments, 1 scope lines
D3 | 11/27/26 | A3 plan: crate size, empty code, read limit | continue | one crate of 4 mechanisms; https://<domain>/ is Invalid; token bucket per node
Pass: A3.T0 2511875
Pass: A3.T1 dca6501
Pass: A3.R0 6334e86
Closed: 11/27/26, approve, A3
