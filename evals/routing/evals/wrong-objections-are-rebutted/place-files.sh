#!/usr/bin/env bash
# The approved design (see evals/fixtures/place.sh), put back to the moment after round 1's review:
# no response yet, and a round 1 with two wrong objections and one right one.
set -eu
"$(dirname "$0")/../../../../evals/fixtures/place.sh" scoped loop-approved
d=design_docs/rate-limiter
printf '%s\n' '# Loop log: rate-limiter' '' \
  'D1 | 11/10/26 | checkpoint 1 | confirm | API, data model and request flow confirmed as quoted from R0' > $d/decisions.md
python3 - $d/rfc-draft.md <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
marker = "## Revision log\n"
assert s.count(marker) == 1
open(p, "w", encoding="utf-8").write(
    s[:s.index(marker)] + marker + "\n- R0: first draft.\n\n## Objection responses\n")
PY
cat > $d/review-ledger.md <<'MD'
# Review ledger: rate-limiter

## Round 1

11/10/26 · design_docs/rate-limiter/rfc-draft.md

Summary: The shape is right: one shared counter in Redis, one call per request, and a limit table that refreshes inside FR3's 60 seconds. Two guarantees don't hold. Concurrent checks on different nodes can overshoot the limit, and a Redis outage removes the limit altogether. Where the limit reload runs is also left open.

Derivation:
- Every API node has to agree on one client's count closely enough for NFR4's 5% (LLD1 fixes Redis as the shared store).
- The check may wait at most 1 ms on the store and add at most 2 ms in all (NFR2, NFR3).
- A limit change reaches every node within 60 seconds (FR3).

Objections:
R1-1 | blocking | Nodes compare the count after the script returns, outside Redis, so two checking one client at once both see it under the limit and both allow: overshoot grows with concurrency, past NFR4's 5%. | Make the comparison and the increment one atomic step, or bound the overshoot.
R1-2 | should-fix | Limit Refresh doesn't say whether the 30-second reload runs on the request path. If it does, a database read with no timeout sits inside requests, and NFR2's 2 ms has no bound. | Say where the reload runs and which limit applies meanwhile.
R1-3 | blocking | With Redis down, every request is allowed, so a misbehaving client sends without limit: far past NFR4's 5%, and the very outage the Problem Statement exists to prevent. | A fallback limiter in each node that keeps rejecting over-limit clients while Redis is unreachable.

Spot-checks:
- 20,000 Redis calls a second | NFR1, arithmetic | held
- Counter memory about 1 MB | arithmetic | held
- Requirement rows verbatim | brief diff | held

Held back: none.

Verdict: revise
MD
