#!/usr/bin/env python3
"""new-design's own lint, run by scripts/check-skills. Free: no model runs.

- the unit tests of scripts/check_rfc.py and scripts/check_diagrams.py pass, and the exemplar the
  investigator copies from passes check_rfc.py;
- the subagent prompts of /new-design and /review-design name both scripts, and the role files read them;
- every committed design_docs/<slug>/rfc.md has the shape the practice site's Design tab parses.
  A break is a warning here, not an error: rfc.md is fixed only through its loop, so it must not
  block unrelated skill commits. The pre-commit hook blocks a staged rfc.md that breaks it.
  check_rfc.py's own warnings are rfc-spec rules the loop owns, and are not shown;
- rfc-spec.md still states each shape and limit check_rfc.py mirrors, so the two change together.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

skill = Path(__file__).resolve().parent.parent
root = skill.parent.parent.parent
scripts = skill / "scripts"
problems, warnings = [], []

for name in ("test_check_rfc.py", "test_check_diagrams.py"):
    tests = subprocess.run([sys.executable, "-B", str(scripts / name)],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if tests.returncode != 0:
        problems.append(f"scripts/{name} failed: " + (tests.stdout.strip().splitlines() or ["no output"])[-1])

# A script no prompt names is a script no agent runs: that is how a broken bullet got published.
for label in ("RFC check:", "Diagram check:"):
    for path, times in ((skill / "SKILL.md", 1), (skill.parent / "review-design" / "SKILL.md", 2),
                        (skill / "roles" / "investigator.md", 1), (skill / "roles" / "bar-raiser.md", 1)):
        if path.read_text(encoding="utf-8").count(label) < times:
            problems.append(f"{path.relative_to(root)}: `{label}` is missing from "
                            + ("a subagent prompt" if path.name == "SKILL.md" else "the role"))

sys.dont_write_bytecode = True
sys.path.insert(0, str(scripts))
import check_rfc  # noqa: E402

for rfc in sorted(root.glob("design_docs/*/rfc.md")):
    errors, _, _ = check_rfc.check(rfc)
    warnings += [f"warn {rfc.relative_to(root)}: {e}; fix it through the loop" for e in errors]

exemplar = re.search(r"(?ms)^````\w*\n(# RFC:.*?)^````\s*$", (skill / "rfc-exemplar.md").read_text(encoding="utf-8"))
if not exemplar:
    problems.append("rfc-exemplar.md: no RFC in a four-backtick fence")
else:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "rfc-draft.md").write_text(exemplar.group(1), encoding="utf-8")
        problems += [f"rfc-exemplar.md: {e}" for e in check_rfc.check(Path(tmp) / "rfc-draft.md")[0]]

spec = (skill / "rfc-spec.md").read_text(encoding="utf-8")
for phrase in ["`# RFC: <Title>`", "**Status:**", "`| ID | Requirement |`", "`| ID | Edge case |`",
               "The forcing question is", "`**Chosen:** <", "`**<Name>.** Pro:", "`*Diagram:`",
               "`| # | Task | Description | Depends on |`", check_rfc.MARKER, "at most 1,500 words",
               "4,000 words", "300 words", "At most three groups", "at most five", "at most six rows",
               "`Pro:` comes right after the bold name", "Zero em or en dashes"]:
    if phrase not in spec:
        problems.append(f"rfc-spec.md no longer says {phrase!r}, which scripts/check_rfc.py checks: change "
                        "both, and practice/src/lib/rfc.ts in LambdaNotFound/lambdanotfound.github.io")

for line in warnings + problems:
    print(line)
sys.exit(1 if problems else 0)
