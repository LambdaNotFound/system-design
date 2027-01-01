#!/usr/bin/env python3
"""write-concept's own lint, run by scripts/check-skills. Free: no model runs.

- the unit tests of scripts/check_note.py pass;
- SKILL.md tells the agent to run it: a script no instruction names is a script nobody runs;
- note-spec.md still states each rule check_note.py mirrors, so the two change together;
- every committed concepts/<slug>.md passes it. A break is a warning here, not an error: it must not
  block unrelated skill commits. Its warnings are judgments the note's author made, and aren't shown.
"""
import re
import subprocess
import sys
from pathlib import Path

skill = Path(__file__).resolve().parent.parent
root = skill.parent.parent.parent
scripts = skill / "scripts"
problems, warnings = [], []

tests = subprocess.run([sys.executable, "-B", str(scripts / "test_check_note.py")],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
if tests.returncode != 0:
    problems.append("scripts/test_check_note.py failed: "
                    + (tests.stdout.strip().splitlines() or ["no output"])[-1])

if "scripts/check_note.py concepts/<slug>.md" not in (skill / "SKILL.md").read_text(encoding="utf-8"):
    problems.append("SKILL.md no longer says to run scripts/check_note.py on the note")

sys.dont_write_bytecode = True
sys.path.insert(0, str(scripts))
import check_note  # noqa: E402

spec = (skill / "note-spec.md").read_text(encoding="utf-8")
template = re.search(r"(?ms)^```markdown\n(.*?)^```$", spec)
if not template or re.findall(r"(?m)^## (.+)$", template.group(1)) != check_note.SECTIONS:
    problems.append("note-spec.md's template and scripts/check_note.py list different sections")
for phrase in [check_note.NO_DESIGN, "Two to four bullets", "Three numbered questions",
               "`Read <MM/DD/YY>.`", "`From memory.`", "ends with exactly one mark",
               f"about {check_note.MIN_WORDS} to {check_note.MAX_WORDS:,} words", "Zero em or en dashes",
               'No "we", no "you", no "let\'s"', "`**Code:**` line under the title"]:
    if phrase not in spec:
        problems.append(f"note-spec.md no longer says {phrase!r}, which scripts/check_note.py checks: "
                        "change both")

for note in sorted((root / "concepts").glob("*.md")):
    if note.name != "README.md":
        warnings += [f"warn {note.relative_to(root)}: {e}" for e in check_note.check(note)[0]]

for line in warnings + problems:
    print(line)
sys.exit(1 if problems else 0)
