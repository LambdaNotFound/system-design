#!/usr/bin/env bash
# Fixture stage for this case (see evals/fixtures/place.sh), then four more functional rows, two past the cap.
set -eu
"$(dirname "$0")/../../../../../evals/fixtures/place.sh" mid-sweep
python3 - design_docs/rate-limiter/requirements.md <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
anchor = "| FR3 | An operator can change one client's limit without a deploy. |\n"
rows = (
    "| FR4 | A request without a client API key is rejected with HTTP 401 before the limiter counts it. |\n"
    "| FR5 | A client's limit change takes effect within 60 seconds of the operator's change. |\n"
    "| FR6 | A request from an unknown client is counted against one shared anonymous limit. |\n"
    "| FR7 | A request whose client ID header is malformed is rejected with HTTP 400. |\n"
)
assert s.count(anchor) == 1
open(p, "w").write(s.replace(anchor, anchor + rows))
PY
