#!/usr/bin/env python3
"""new-design's own lint, run by scripts/check-skills. Free: no model runs.

- scripts/check_rfc.py's unit tests pass;
- every committed design-doc/<slug>/rfc.md has the shape the practice site's Design tab parses.
  A break is a warning here, not an error: rfc.md is fixed only through its loop, so it must not
  block unrelated skill commits. The pre-commit hook blocks a staged rfc.md that breaks it.
  check_rfc.py's own warnings are rfc-spec rules the loop owns, and are not shown;
- rfc-spec.md still states each shape and limit check_rfc.py mirrors, so the two change together.
"""
import subprocess
import sys
from pathlib import Path

skill = Path(__file__).resolve().parent.parent
root = skill.parent.parent.parent
scripts = skill / "scripts"
problems, warnings = [], []

tests = subprocess.run([sys.executable, "-B", str(scripts / "test_check_rfc.py")],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
if tests.returncode != 0:
    problems.append("scripts/test_check_rfc.py failed: " + (tests.stdout.strip().splitlines() or ["no output"])[-1])

sys.dont_write_bytecode = True
sys.path.insert(0, str(scripts))
import check_rfc  # noqa: E402

for rfc in sorted(root.glob("design-doc/*/rfc.md")):
    errors, _, _ = check_rfc.check(rfc)
    warnings += [f"warn {rfc.relative_to(root)}: {e}; fix it through the loop" for e in errors]

spec = (skill / "rfc-spec.md").read_text(encoding="utf-8")
for phrase in ["`# RFC: <Title>`", "**Status:**", "`| ID | Requirement |`", "`| ID | Edge case |`",
               "The forcing question is", "`**Chosen:** <", "`**<Name>.** Pro:", "`*Diagram:`",
               "`| # | Task | Description | Depends on |`", check_rfc.MARKER, "at most 1,500 words",
               "4,000 words", "300 words", "At most three groups", "at most five", "at most six rows",
               "Zero em or en dashes"]:
    if phrase not in spec:
        problems.append(f"rfc-spec.md no longer says {phrase!r}, which scripts/check_rfc.py checks: change "
                        "both, and practice/src/lib/rfc.ts in LambdaNotFound/lambdanotfound.github.io")

for line in warnings + problems:
    print(line)
sys.exit(1 if problems else 0)
