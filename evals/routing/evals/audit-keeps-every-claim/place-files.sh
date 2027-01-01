#!/usr/bin/env bash
# The approved design (see evals/fixtures/place.sh), put back to the moment after round 2 approved
# it: no editorial pass yet, and machine-written prose planted around claims that have to survive.
set -eu
"$(dirname "$0")/../../../../evals/fixtures/place.sh" scoped loop-approved
d=design_docs/rate-limiter
printf '%s\n' '# Loop log: rate-limiter' '' \
  'D1 | 11/09/26 | checkpoint 1 | confirm | API, data model and request flow confirmed as quoted from R0' > $d/decisions.md
python3 - $d/rfc-draft.md <<'PY'
import sys
path = sys.argv[1]
text = open(path, encoding="utf-8").read()
def swap(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)
swap("- editorial: adopted\n", "")
# Background: throat clearing and a dash.
swap("Nothing limits how many requests a single client sends, so a client",
     "It's worth noting that nothing limits how many requests a single client sends — so a client")
# Overview: stock words.
swap("This RFC adds a rate-limit check to the API's request path:",
     "This RFC leverages Redis to add a robust and seamless rate-limit check to the API's request path:")
# Sliding Window Counter: a dash beside a bound and the condition it holds under.
swap("were evenly spread; the overshoot that assumption allows is the cost.",
     "were evenly spread -- the overshoot that assumption allows is the cost, and it stays within "
     "roughly 5% only while a client's traffic is steady.")
# Fail Open: a dash after a quotation, and a contrast the house voice keeps.
swap("is incremented, which the alert watches (NFR3).",
     "is incremented, which the alert watches. NFR3 asks that \"the request is allowed through and an "
     "alert fires\" — this path does both, so a Redis outage costs enforcement, not availability.")
# Limit Refresh: an announcement, and a dash before an exception.
swap("Each API node reloads a client's limit",
     "In this section we will look at how a changed limit arrives. Each API node reloads a client's limit")
swap("inside FR3's 60.\n",
     "inside FR3's 60 — unless the node can't read the table, in which case it keeps the limit it has.\n")
# Alternatives: dashes inside a bullet the site parses, around a number and its bound.
swap("one entry per request, which at 20,000 requests/s is 1.2 million entries a minute in Redis for a bound",
     "one entry per request — at 20,000 requests/s, up to 1.2 million entries a minute in Redis — for a bound")
# Metrics: a range.
swap("alerted on any sustained rate.", "alerted on any rate that lasts 1–2 minutes.")
open(path, "w", encoding="utf-8").write(text)
PY
