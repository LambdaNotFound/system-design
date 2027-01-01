# Scoping record: URL Shortener

Mode: interview
Origin: scope-problem 12/29/26
Frame: 12/29/26
Grounded: 12/29/26
Exit check: 12/29/26, not offered
Covered: 12/29/26
Decomposed: 12/29/26
Reader test: 12/29/26
Swept: 12/29/26
Humanized: 12/29/26
Final check: 12/29/26

The interview answers come from a stand-in, a subagent that answered for the user at their request (12/29/26). Its sources are the user's own answers for v2 (tag `url-shortener-v2`). What it guessed is marked in the interview log. The user read the draft and the list of guesses, and signed off on 12/29/26 (interview U1).

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Problem and core behavior | done |
| 2 | Scale, failure and correctness | done |
| 3 | Trade-offs and walk-back | done |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | settled | Problem Statement |
| Who it serves | settled | Problem Statement |
| Done means | settled | FR wording; F3 for the RFC itself |
| Scale | settled | NFR1 |
| Failure behavior | settled | NFR3, NFR4, EC2, EC4 |
| Correctness bar | settled | FR1, FR3, FR4, EC1, EC2 |
| Existing state | collapsed: greenfield; v1 and v2 are archived designs and v2's crate never ran as a service | |
| Blast radius | collapsed: no outside callers | |
| Operations | collapsed: operator tooling, dashboards and alerts are out of scope (interview 1.4, v2 4.5) | Out of scope line |
| Imposed constraints | settled | LLD1 |
| The boundary | settled | Out of scope line |
| The null option | settled | Problem Statement |

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| v2's signed doc holds 9 functional and 15 non-functional requirements, no edge cases, and three amendments. | `git show url-shortener-v2:design-doc/url-shortener/requirement.md` | observed |
| v2's first write load was 1 million creates a day; it was multiplied by 100 at the walk-back so that the design had to be distributed. | v2 interview log, 2.1 and 6.2 | observed |
| v2 moved the browser redirect out of scope only because gRPC was chosen for both calls, which browsers can't follow. | v2 interview log, 4.4 and 4.6; v2 scoping record, C2 | observed |
| v2 ruled out any code computed from its long URL, so its codes had to be random. | v2 scoping record, C6 | observed |
| No other design in the repository shortens or redirects links; `src/` holds no crate. | `design_docs/`, `src/` | observed |
| The concept notes that touch this problem are follower reads (stale but local reads), phantom reads (uniqueness by constraint) and database types; all are material for the design, not requirements. | `concepts/README.md` | observed |
| RFC 3986 treats the scheme and host as case-insensitive and a default port as redundant, but `/a` and `/a/` as different paths. | RFC 3986 section 6, from memory, not read this session | assumed |
| Browsers may cache a 301 redirect, and don't cache a 302 unless told to. | RFC 9110 section 15.4, from memory, not read this session | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| What share of links draws most of the opens, and how many does the hottest link draw (interview 2.2, 3.3)? | design | The RFC states both figures and marks them assumed. |
| What would a backup in another region cost (interview S3)? | design | One line in the RFC; not built. |
| Is the service reached only over HTTPS, as v2 4.4 said? | user | Answered at sign-off: yes; the design states it, and it takes no row. |
| Are click analytics out of scope? v2 never settled it. | user | Answered at sign-off: yes, out. |
| Is the Rust crate part of done for v3, or a later step? | user | Answered at sign-off: a later step, through `/implement-design`. |
| May v3 start from v2's answers, or must it start clean? | user | Answered at sign-off: from v2's answers, cut to the caps; the RFC and review ledger stay unread until the rounds are done. |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |
| url-shortener | all | design | none | `/new-design url-shortener` |

## Reader test

12/29/26, phase 5. A fresh reader of requirements.md alone described the right system: a public, single-region service with a submission API and a browser redirect, one short URL per long URL created atomically, links replicated across zones before a short URL is returned, "not found" only when sure and "try again later" otherwise, and a read path for 580,000 opens a second that outlives submissions. It answered all nine builder questions from the right rows.
Fixed in wording: FR3's list of ignored differences now reads as complete; NFR1 says "its first 5 years", so growth past them is expected (interview 3.5); NFR4 says "down" where "paused" read as a switch; NFR5's promise is to people outside the service, so a scrambled counter stays possible (interview 3.2); the boundary names harmful pages under abuse controls (v2 4.3, 4.7).
Left to the design: whether NFR4 is measured in time or in requests, as v2 left it; which spelling the redirect uses; what an invalid or over-long URL gets, 2,048 bytes being the limit; whether a correct "not found" counts as a success in NFR4; permanent or temporary redirect; how skewed opens are; how many zones; how bad codes past 10,000 a second are handled; how a code collision is resolved; how far the Rust core reaches past submissions.
Read as consistent: FR4's "forever" and FR1's "from the moment" hold within the failures NFR3 and NFR4 name.
Sent to the phase 6 sweep: EC3 against EC4 (C6); whether an empty path and `/` are the same (G1); whether losing the whole region is out of scope (G2).

12/29/26, final check. A second fresh reader described the right system: a single-region, multi-zone service that normalizes, then looks up or atomically creates the one code for a URL, returns it once it is durable across zones, and serves opens from a separate, cache-heavy read path that keeps working without the submission path. It found no two rows that can't both hold.
Fixed in wording: FR4 says a link outlives NFR1's first 5 years (interview 3.5); EC4 covers any failed lookup, not only a doubt about whether the code exists, and names FR4 among the rows it relaxes; losing the region is an exception to every row, not only two.
Already decided, not reopened: case-sensitive codes although some are typed (interview 3.1); no takedown (FR4, v2 C3); a scrambled counter is allowed (interview 3.2).
Left to the design: how a never-issued code is still confirmed as "not found" while a zone or the submission path is down, since answering "try again later" to EC3's 10,000 a second would use up NFR4; a cached "not found" that must not outlive the code being issued (FR1); how NFR4 is measured; the shortest code allowed; whether an orphan code may be left in storage by EC2; whether an edge cache is used; what a submission gets when the duplicate check can't run; http and https only; the clients that call the API.

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |
| C1 | FR2 and v2 interview 4.6 | People open a link in a browser, but v2 served gRPC only. | Bring the HTTP redirect back; gRPC only; HTTP redirect with gRPC imposed for create. | Stand-in: bring it back, create's protocol left to the design (interview 1.6). The user confirmed it at sign-off (interview U1). | 12/29/26 |
| C2 | FR3 and v2 interview F7 | v2 ignored a trailing slash, which can bind a permanent link to the wrong page. | Merge only what never changes the page; v2's rule; byte for byte. | Stand-in: merge only what never changes the page (interview 1.7). The user confirmed it at sign-off (interview U1). | 12/29/26 |
| C3 | v2 interview 1.8 and v3's boundary | v2 imposed a temporary redirect; takedown and click counts, which need one, are out of scope. | Leave it to the design; impose permanent; impose temporary. | Stand-in: leave it to the design (interview 1.8). The user confirmed it at sign-off (interview U1). | 12/29/26 |
| C4 | NFR3 and v2 interview 3.2 | v2 promised to survive one node or disk; a lost zone would break NFR4 and lose permanent links. | A whole zone; one node or disk; a zone for opens only. | Stand-in: a whole zone, and creates may pause (interview 2.9). The user confirmed it at sign-off (interview U1). | 12/29/26 |
| C5 | NFR5 and v2 C6 | v2 twice ruled out any code computed from its long URL, which forces random codes before the design starts. | Codes must not reveal other codes; v2's rule; no promise. | Stand-in: codes must not reveal other codes (interview 3.2). The user confirmed it at sign-off (interview U1). | 12/29/26 |
| C6 | EC3 and EC4 (reader test) | A never-issued code opened while the service can't check falls under both "not found" and "never not found". | EC4 wins and names EC3; EC3 wins. | Stand-in: EC4 wins and names EC3 (interview S1, after v2 3.6). | 12/29/26 |
| G1 | FR3 (reader test) | `http://example.com` and `http://example.com/` always name the same page but were two links. | Add it to FR3's list; leave it. | Stand-in: added to FR3 (interview S2, after v2 F7). | 12/29/26 |
| G2 | FR4, NFR4 and the boundary (reader test) | Links last forever, but losing the one region would lose them. | Out of scope, said in the boundary; an off-region backup as a requirement. | Stand-in: out of scope (interview S3), as an exception to every row since the final check. The user confirmed it at sign-off (interview U1). | 12/29/26 |

## Humanizer

12/29/26: tighten found every row one testable sentence, with 4 functional, 5 non-functional and 4 edge-case rows. The humanizer's rules were applied by hand: the Problem Statement lost the label "the null option". Kept original: every table row, already terse. No ID, number, unit or bounding word changed.
