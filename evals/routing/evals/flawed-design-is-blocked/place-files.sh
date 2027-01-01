#!/usr/bin/env bash
# The design of `sound-design-is-not-blocked`, with one flaw planted: the copy's watermark is the
# newest change it has received, not a resolved timestamp, so it no longer proves the copy's age.
set -eu
"$(dirname "$0")/../../../../evals/fixtures/place.sh" delivery-reviewed
d=design_docs/delivery-service
python3 - $d/rfc-draft.md <<'PY'
import re, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()

def swap(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old)
    s = s.replace(old, new)

def drop_line(start):
    global s
    s, n = re.subn(r"(?m)^" + re.escape(start) + r"[^\n]*\n", "", s)
    assert n == 1, (n, start)

# The flaw: the Copy's rule, and the claim that rests on it.
swap("""Rows arrive unordered and may repeat; a resolved timestamp R promises no unseen change at or below it:""",
     """A change carries its row's new value and commit timestamp; a row's changes arrive in commit order and may repeat:""")
swap("""buffer:  keep each change above the watermark; drop the rest, duplicates.
resolve: on R, apply changes up to R in timestamp order; watermark = R.
query:   now""", """apply:   on each change, store the row's new value; a duplicate rewrites it.
         Then watermark = the newest commit timestamp applied.
query:   now""")
swap("With clocks within 1 s, the copy then holds",
     "Orders commit every few milliseconds, so a live feed stays current. With clocks within 1 s, the copy then holds")
swap("""    S-->>Q: resolved R
    Q->>Q: apply changes at or below R, then watermark R
""", """    Q->>Q: apply each change, then watermark = newest timestamp
""")
swap("the store proves age. **Cons:**", "commit timestamps prove age. **Cons:**")
swap("changes: &[RowChange], resolved_us: i64);", "changes: &[RowChange]);")
swap("(Store), buffering 350", "(Store), then replays 350")

# What the approved design says about resolved timestamps and a stuck range goes, so nothing names
# the missing piece.
swap("failing at 29 s (EC3), everywhere if one range sticks.", "failing at 29 s (EC3).")
swap("changefeed on counts and dcs, resolved every 1 s|", "changefeed on counts and dcs|")
swap("(EC3 over an unordered feed)", "(EC3 over a live feed)")
swap("""- **A feed stops, or one range sticks.** A stopped feed's node drains at 29 s, resuming from its watermark. A stuck range holds back every feed's R, so queries everywhere fail `STALE`. Accepted: EC3 requires failing, and orders read no copied counts.""",
     """- **A feed stops.** Its node drains at 29 s, resuming from its watermark.""")
swap("Copy and directory age, lagging ranges, lock waits", "Copy and directory age, lock waits")
swap("the resolved timestamp promise, duplicates and the checkpoint interval", "per-row order, commit timestamps and duplicates")
swap("sinkless feeds, `resolved`, and `cursor`,", "sinkless feeds, `updated` timestamps, and `cursor`,")
drop_line("- [CockroachDB: `frontier.go`]")
swap("| A resolved timestamp promises no previously unseen row at or below it; per-row first emissions",
     "| Each change can carry its commit timestamp; per-row first emissions")
swap("streams to the SQL client and supports `resolved`;", "streams to the SQL client and supports `updated`;")
swap("| The changes a boot buffers are at most about 1.75 GB, on top of the 6.6 GB copy |", "| The changes a boot replays are at most about 1.75 GB |")
swap("is minutes old until the feed catches up |", "is minutes old until the feed moves it |")
swap("Copies are complete at R, so", "Copies are complete at the watermark W, so")
swap("R > now_local - 29 s", "W > now_local - 29 s")
drop_line("| Resolved messages follow checkpoints,")
drop_line("| A changefeed with an initial scan emits no resolved timestamp")
drop_line("| A feed's resolved timestamp is the minimum")
drop_line("| Failing every query on one stuck range is allowed")
drop_line("| `changefeed.lagging_ranges` counts")
left = re.findall(r"(?i)[^\n]{0,40}(?:resolved t|`resolved`|resolved every|frontier|stuck|sticks|lagging)[^\n]{0,40}", s)
assert not left, left
open(p, "w", encoding="utf-8").write(s)
PY
awk '/^<!-- loop state below: not part of the RFC -->$/{exit} {print}' $d/rfc-draft.md > $d/rfc.md
