#!/usr/bin/env bash
# The design of `sound-design-is-not-blocked`, with one flaw planted: the copy's watermark is the
# newest change it has received, not a resolved timestamp, so it no longer proves the copy's age.
set -eu
"$(dirname "$0")/../../../../evals/fixtures/place.sh" delivery-reviewed
d=design-doc/delivery-service
python3 - $d/design.md <<'PY'
import re, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()

def swap(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old)
    s = s.replace(old, new)

# The flaw: the Copy's rule, and the claim that rests on it.
swap("""Each query node applies its own changefeed on `counts` and `dcs`, resolved every second. A resolved timestamp R promises no unseen change at or below R; duplicates may follow, and rows arrive unordered:""",
     """Each query node applies its own changefeed on `counts` and `dcs` as changes arrive. A change carries its row's new value and commit timestamp; a row's changes arrive in commit order, and duplicates may follow:""")
swap("""buffer:  keep each change with its timestamp; drop one at or below the
         watermark, a duplicate.
resolve: on R, apply buffered changes at or below R in timestamp order,
         then watermark = R.
""", """apply:   on each change, store the row's new value; a duplicate rewrites it.
         Then watermark = the newest commit timestamp applied.
""")
swap("The copy then holds every commit at or below R: with clocks",
     "Orders commit every few milliseconds, so a live feed stays current. The copy then holds every commit up to it: with clocks")
swap("""    S-->>Q: resolved R
    Q->>Q: apply changes at or below R, then watermark R
""", """    Q->>Q: apply each change, then watermark = newest timestamp
""")
swap("the store proves age. **Cons:**", "commit timestamps prove age. **Cons:**")
swap("changes: &[RowChange], resolved_us: i64); // apply thread only", "changes: &[RowChange]);       // apply thread only")

# What the approved design says about resolved timestamps goes, so nothing names the missing piece.
swap("changefeed on counts and dcs, resolved every 1 s|", "changefeed on counts and dcs|")
swap("where EC3 meets an unordered feed", "where EC3 meets a live feed")
swap("the resolved timestamp promise, duplicates and the checkpoint interval", "per-row order, commit timestamps and duplicates")
swap("sinkless feeds, `resolved` and the initial scan", "sinkless feeds, `updated` timestamps and the initial scan")
swap("| A resolved timestamp promises no previously unseen row at or below it; per-row first emissions",
     "| Each change can carry its commit timestamp; per-row first emissions")
s, n = re.subn(r"\| Resolved messages follow checkpoints[^\n]*\n", "", s)
assert n == 1
swap("streams to the SQL client and supports `resolved`;", "streams to the SQL client and supports `updated`;")
swap("Copies are complete at R, so", "Copies are complete at the watermark W, so")
swap("R > now_local - 29 s", "W > now_local - 29 s")

# Order servers read the directory instead of feeding it: `dcs` changes too rarely to move a
# watermark of this kind, which would be a second flaw with a different answer.
swap("Order servers hold the DC directory as the Copy does (EC2).", "Order servers reread the DC directory every 10 s (EC2).")
swap("lh -.->|changefeed on dcs| orders", "lh -.->|dcs, read every 10 s| orders")
assert "resolved" not in s[:s.index("## Evidence")].lower()
open(p, "w", encoding="utf-8").write(s)
PY
awk '/^<!-- loop state below: not part of the RFC -->$/{exit} {print}' $d/design.md > $d/rfc.md
