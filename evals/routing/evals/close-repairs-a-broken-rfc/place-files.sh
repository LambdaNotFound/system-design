#!/usr/bin/env bash
# The approved design, with two breaks no review caught: an alternative's bullet the site's
# parser skips, and a sequence message whose `;` ends the statement.
set -eu
"$(dirname "$0")/../../../../evals/fixtures/place.sh" scoped loop-approved
python3 - design_docs/rate-limiter/rfc-draft.md <<'PY'
import sys
path = sys.argv[1]
text = open(path, encoding="utf-8").read()
def swap(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)
swap("- **Sliding window log.** Pro:", "- **Sliding window log,** one entry per request. Pro:")
swap("### Limit Refresh\n", """The path of one request when Redis answers late:

```mermaid
sequenceDiagram
  participant N as API node
  participant R as Redis
  N->>R: run the script; wait at most 1 ms
  N->>N: allow the request, count the timeout
```

### Limit Refresh
""")
open(path, "w", encoding="utf-8").write(text)
PY
