#!/usr/bin/env bash
# Fixture stages for this case (see evals/fixtures/place.sh), then the Edge Cases section the
# requirement spec has required since 12/06/26, with the interview answer behind its one row.
set -eu
"$(dirname "$0")/../../../../../evals/fixtures/place.sh" mid-sweep final-check-twice
python3 - design_docs/rate-limiter <<'PY'
import sys
d = sys.argv[1]

def patch(name, old, new):
    p = f"{d}/{name}"
    s = open(p).read()
    assert s.count(old) == 1, (name, old)
    open(p, "w").write(s.replace(old, new))

patch("requirements.md", "## Low-level Design Preferences\n",
      "## Edge Cases\n\n| ID | Edge case |\n| --- | --- |\n"
      "| EC1 | One client's requests reach several limiter instances at once: they all count against that client's one limit. |\n\n"
      "## Low-level Design Preferences\n")
patch("scoping-interview.md", "## Round 3 of 3: Trade-offs and walk-back\n",
      "### 2.5\nQuestion: Requests from one client can reach several limiter instances at once. Do they share one count, or does each instance keep its own?\n"
      "Default: one shared count.\nAsked: 11/09/26\nAnswer: one shared count. (11/09/26)\n\n"
      "## Round 3 of 3: Trade-offs and walk-back\n")
patch("scoping-interview.md", "operator-set limits, fail open with an alert.",
      "operator-set limits, one count shared across instances, fail open with an alert.")
patch("scoping-record.md", "| Correctness bar | settled | NFR4 |", "| Correctness bar | settled | NFR4, EC1 |")
PY
