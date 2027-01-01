#!/usr/bin/env bash
# Fixture stage for this case (see evals/fixtures/place.sh), then an Edge Cases section in the brief.
set -eu
"$(dirname "$0")/../../../../evals/fixtures/place.sh" scoped
python3 - design_docs/rate-limiter/requirements.md <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
anchor = "## Low-level Design Preferences\n"
section = (
    "## Edge Cases\n\n"
    "| ID | Edge case |\n"
    "| --- | --- |\n"
    "| EC1 | Two requests from one client arrive at once with one request of quota left: exactly one is allowed. |\n"
    "| EC2 | One client's requests land on several API nodes at once: they share one count. |\n\n"
)
assert s.count(anchor) == 1
open(p, "w").write(s.replace(anchor, section + anchor))
PY
