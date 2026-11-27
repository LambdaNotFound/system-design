# Scoping record: URL Shortener

Mode: interview
Origin: scope-problem 11/26/26
Frame: 11/26/26
Grounded: 11/26/26
Exit check: 11/26/26, not offered
Covered: 11/26/26
Decomposed: 11/26/26
Reader test: 11/26/26
Swept: 11/26/26
Humanized: 11/26/26
Final check: 11/26/26

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Goal and core behavior: the null option, what a short URL looks like, what input is accepted, and what lives how long | done |
| 2 | Scale and performance | done |
| 3 | Failure and correctness: dedup under concurrent writes, durability, reads right after a write | done |
| 4 | Abuse, security, operations and the boundary | done |
| 5 | Trade-offs | done |
| 6 | Walk-back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | settled | Problem Statement |
| Who it serves | settled | Problem Statement |
| The null option | settled | Problem Statement |
| Imposed constraints | settled | LLD1 |
| Scale | settled | NFR2, NFR3, NFR6 |
| The boundary | settled | Out of scope line |
| Failure behavior | settled | NFR10, NFR12 |
| Operations | collapsed: operator tooling, dashboards and alerts are out of scope (interview 4.5) | Out of scope line |
| Existing state | collapsed: a new service with nothing live to migrate | |
| Blast radius | collapsed: no existing callers | |
| Done means | settled | FR1–FR8 worded as gRPC calls with their status codes |
| Correctness bar | settled | NFR7, NFR8, NFR9, NFR11 |

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The v1 url-shortener design is archived at tag `url-shortener-v1`; the user ruled it out as a source for the initial design (F5). | `git tag url-shortener-v1` | observed |
| No design or crate in the repo besides the excluded v1: `design-doc/` holds only `url-shortener/`, `src/` only `README.md`. | `design-doc/`, `src/` | observed |
| The only concept note is follower reads (a non-leader replica serves reads at a closed timestamp, trading seconds of staleness for a local answer); a candidate for the redirect path, not a requirement. | `concepts/follower-reads.md:4` | observed |
| No outside source is read for this scoping: the user skipped Xu vol. 1 ch. 8 and named no page; the repo check above is the whole of phase 2. | F5 | observed |
| Xu, *System Design Interview* vol. 1 ch. 8, sizes its URL shortener at 100 million creates a day and 10 reads per create; the 100× NFR2 matches its write load, and NFR3 keeps this doc's 100 reads per create. | Xu vol. 1 ch. 8, from memory, not read this session | assumed |
| RFC 3986 §6.2.2.1 makes the scheme and host case-insensitive and §6.2.3 makes a default port and an empty path equivalent to their omission; a non-empty path with and without a trailing slash is not equivalent, so ignoring it (F7) can merge two different resources. | RFC 3986 §6, from memory, not read this session | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| Does create return the full short URL (configured domain plus code) or only the code, given that no HTTP front end is in scope? | user | The full short URL, as FR6 says, so a later HTTP front end needs no change to FR6. |
| Restatement (one short URL per distinct long URL, global across users and requests) was not corrected across two annotation passes; Frame stamped on that basis. | user | Treated as confirmed. |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| url-shortener | all | design | none | `/new-design url-shortener` |

## Reader test

11/26/26, phase 5. A fresh reader of requirement.md alone described the right system: a gRPC create/resolve service over TLS in one region, a Rust normalize-and-dedup core, a strongly consistent URL-to-code and code-to-URL store, non-sequential codes of up to 8 characters, cache-friendly immutable resolves, misses checked against the authoritative store, UNAVAILABLE rather than NOT_FOUND when unsure, and no HTTP or UI. It answered all eight builder questions from the right rows.
Fixed in wording: FR4 now defines the normalized form that FR2 returns, with equality moved to a new FR9 (FR3 points at it); FR7 and NFR13 take a short URL, matching FR2, and FR7 applies only when the service confirms the code was never issued, so it no longer reads against NFR12; NFR6's untestable "without a redesign" became a stored-link count with the other NFRs holding.
Left to the design: the short URL's exact shape and configured domain; the retry hint's format; resolve of malformed or foreign-domain input; whether a repeat create is a plain success; the proto contract and error texts; whether the 2,048-byte limit is measured before or after trimming; the URL parser (RFC 3986 or WHATWG), IDN and percent-encoding handling; fixed or variable code length; the store technology; how latency and availability are measured; node count and load balancing; TLS certificate handling.
Sent to the phase 6 sweep: whether UNAVAILABLE answers (NFR12) count against NFR10's 99.99%; whether NFR14 allows a code derived from its URL, which anyone who knows the URL can compute.

11/26/26, final check. A second fresh reader described the right system, including random codes behind an atomic insert-if-absent URL index, UNAVAILABLE rather than NOT_FOUND when unsure, and resolve still working while create is down.
Fixed in wording: FR5 now validates the normalized form, so trimming happens before the checks; NFR6's floor is 1.83 billion, matching 5 years of 1 million a day; NFR14 says "without calling the service", since FR3 lets anyone learn a URL's code by calling create.
Already decided, not reopened: no HTTP redirect in scope although the use cases are SMS, print and QR (C2, interview 4.6); a lagging node may answer UNAVAILABLE, which counts against NFR10 (C5).
Left to the design: short URL shape (scheme, separator, fixed or variable code length); resolve input form and malformed or foreign-domain input; FR4 edge cases (multiple slashes, root path, IDN, percent-encoding, userinfo); subdomains of the own domain; NFR10's measurement window; NFR3's skew and cold traffic; behavior above NFR2's peak and NFR13's miss rate; a probabilistic filter for misses; what latency includes; retry of a create whose reply was lost; LLD1's scope beyond the core; retry hint format; node count, store, TLS certificates, proto contract.

11/26/26, second final check, after the 100× rescale. A fresh reader described the right system: a Rust gRPC create/resolve service over TLS in one region, random codes of up to 9 characters behind a strongly consistent URL-to-code uniqueness index, UNAVAILABLE rather than NOT_FOUND when unsure, a cache for hot links and a cheap rejection of never-issued codes. It found no strict contradiction.
Fixed in wording: NFR13's 10,000 misses a second are on top of NFR3's resolves, the reading C8 sized them on (1.7% of peak).
Already decided, not reopened: no HTTP redirect (C2); trailing-slash removal and the normalized form on resolve (interview 5.2); create as an oracle for a URL's code (NFR14 "without calling the service"); case-sensitive codes (FR6); no deletion path (FR8, C3).
Left to the design: resolve input form and malformed or foreign-domain input; fixed or variable code length; URL grammar, IDN, percent-encoding, dot segments, repeated slashes, root path, userinfo, raw-input cap; own-domain subdomains and IPs; NFR3's skew; whether NFR2 counts repeat creates; NFR10's measurement basis and whether a latency miss counts; where latency is measured; when a code counts as issued after a crash mid-create; retry hint format; TLS versions and certificates; whether LLD1 reaches beyond the core; managed or self-run storage; behavior past NFR6's 182.5 billion links.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | Interview 2.3 and FR8 | A 1-year data retention contradicts links that never expire and can't be deleted. | Capacity horizon of 1 year; expire 1 year after creation; expire after 1 year unused. | FR8 stands: links never expire; the 1-year retention was withdrawn (interview 2.7). | 11/26/26 |
| C2 | Interview 4.4 (gRPC) and FR2 (browser redirect) | Browsers can't follow a gRPC response as a redirect. | gRPC create with HTTPS redirect; HTTPS/REST for both; gRPC behind an HTTP gateway. | gRPC only for create and resolve; the HTTP redirect and web UI go out of scope; FR2, FR7, NFR4, NFR9, NFR12 reworded in gRPC terms (interview 4.6). | 11/26/26 |
| C3 | Interview 4.2 (operator takedown) and 4.5 (operator experience out of scope) | A takedown is an operator path. | Keep a minimal takedown; drop it. | Takedown dropped; FR8 now says nobody can disable a link (interview 4.7). | 11/26/26 |
| C4 | NFR14 and FR6, NFR6, NFR13 | Unguessable codes can't hold with 8-character codes at 1.8–3.65 billion links and 100 guesses a second. | Allow 10 characters; keep 8 and weaken NFR14; keep both. | Keep 8; NFR14 now promises only non-sequential codes (interview 5.1). | 11/26/26 |
| C5 | NFR10 and NFR12 (reader test) | It was unclear whether UNAVAILABLE answers count against resolve's 99.99%. | Count them; don't. | They count: NFR10 now says so, which bounds how often NFR12 may fire. | 11/26/26 |
| C6 | NFR14 and a URL-derived code (reader test) | A code hashed from its URL can't be computed from other codes, but anyone who knows a URL can compute its code and learn it was shortened. | Allow URL-derived codes; forbid them. | Forbidden: NFR14 now rules out computing a code from its long URL, so codes are random and every create looks up URL to code. | 11/26/26 |
| C7 | NFR6 (100×, interview 6.2) and FR6 | At 182.5 billion links, 8-character codes are about 1 in 1,200 full, against the 1 in 60,000 C4 accepted. | Allow 9 characters (1 in about 74,000); keep 8; allow 10 (1 in about 4.6 million). | Allow 9: FR6 now says at most 9 letters and digits. | 11/26/26 |
| C8 | NFR3 (100×, interview 6.2) and NFR13 | 100 misses a second fell from 1.7% of peak resolves to 0.02%. | Scale to 10,000 a second; keep 100. | Scale: NFR13 now says 10,000 a second, 1.7% of NFR3's peak. | 11/26/26 |

## Humanizer

11/26/26: tighten found every row one testable sentence. Humanizer pass changed the Problem Statement (dropped the staged "fails in exactly those places", folded the use cases into one clause) and reordered NFR10's clauses so the UNAVAILABLE rule no longer trails. Kept original: every FR, LLD and the other NFR rows, already terse. No IDs, numbers, status names or bounding words changed.

11/26/26, after the 100× rescale (interview 6.2–6.4): tighten found FR6, NFR2, NFR3, NFR6 and NFR13 still one testable sentence each. No humanizer skill in the session; manual pass changed nothing, since only numbers moved. Kept original: every row.
