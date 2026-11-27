# Scoping record: URL Shortener

Mode: interview
Origin: scope-problem 11/26/26
Frame: 11/26/26
Grounded: 11/26/26
Exit check: 11/26/26, not offered

## Round plan

| Round | Theme | State |
| --- | --- | --- |
| 1 | Goal and core behavior: the null option, what a short URL looks like, what input is accepted, and what lives how long | done |
| 2 | Scale and performance | |
| 3 | Failure and correctness: dedup under concurrent writes, durability, reads right after a write | |
| 4 | Abuse, security, operations and the boundary | |
| 5 | Trade-offs | |
| 6 | Walk-back | |

## Coverage

| Row | State | Where it landed |
| --- | --- | --- |
| Why now | settled | Problem Statement |
| Who it serves | settled | Problem Statement |
| The null option | settled | Problem Statement |
| Imposed constraints | settled | LLD1 |

## Evidence

| Claim | Source | Label |
| --- | --- | --- |
| The v1 url-shortener design is archived at tag `url-shortener-v1`; the user ruled it out as a source for the initial design (F5). | `git tag url-shortener-v1` | observed |
| No design or crate in the repo besides the excluded v1: `design-doc/` holds only `url-shortener/`, `src/` only `README.md`. | `design-doc/`, `src/` | observed |
| The only concept note is follower reads (a non-leader replica serves reads at a closed timestamp, trading seconds of staleness for a local answer); a candidate for the redirect path, not a requirement. | `concepts/follower-reads.md:4` | observed |
| No outside source is read for this scoping: the user skipped Xu vol. 1 ch. 8 and named no page; the repo check above is the whole of phase 2. | F5 | observed |
| RFC 3986 §6.2.2.1 makes the scheme and host case-insensitive and §6.2.3 makes a default port and an empty path equivalent to their omission; a non-empty path with and without a trailing slash is not equivalent, so ignoring it (F7) can merge two different resources. | RFC 3986 §6, from memory, not read this session | assumed |

## Open questions

| Question | Owner | Default |
| --- | --- | --- |
| Restatement (one short URL per distinct long URL, global across users and requests) was not corrected across two annotation passes; Frame stamped on that basis. | user | Treated as confirmed. |
| When equal URLs (FR4) were submitted in different forms, which form does the short URL redirect to? | user | The form the first submission used, after trimming whitespace. |
| Which whitespace does FR4 trim: ASCII space, tab and newline only, or all Unicode whitespace? | user | ASCII whitespace only. |

## Decomposition

| Piece slug | Serves (parent IDs, mapped to piece IDs) | Route | Depends on | Handoff |
| --- | --- | --- | --- | --- |

## Reader test

## Conflicts

| # | Between | Clash | Options | Decision | Date |
| --- | --- | --- | --- | --- | --- |

## Humanizer
