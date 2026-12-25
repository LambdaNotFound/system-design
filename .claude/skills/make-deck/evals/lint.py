#!/usr/bin/env python3
"""make-deck's own lint, run by scripts/check-skills. Free: no model runs, no browser.

- the scripts' unit tests pass;
- the deck-spec example slide passes the check script against a source that holds its numbers;
- SKILL.md ends with the 'Hand it over' section, which its cut-short check relies on;
- the bench scorer (evals/score_deck.py) gives known metrics for a known deck.
- the bench's own tests pass (evals/test_bench.py).
"""
import re
import subprocess
import sys
from pathlib import Path

skill = Path(__file__).resolve().parent.parent
scripts = skill / "scripts"
problems = []

tests = subprocess.run([sys.executable, "-B", str(scripts / "test_make_deck.py")],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
if tests.returncode != 0:
    problems.append("scripts/test_make_deck.py failed: " + (tests.stdout.strip().splitlines() or ["no output"])[-1])

bench_tests = subprocess.run([sys.executable, "-B", str(skill / "evals" / "test_bench.py")],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
if bench_tests.returncode != 0:
    problems.append("evals/test_bench.py failed: " + (bench_tests.stdout.strip().splitlines() or ["no output"])[-1])

spec = (skill / "references" / "deck-spec.md").read_text(encoding="utf-8")
if "## The format" not in spec or "## Slide rules" not in spec:
    problems.append("references/deck-spec.md: lost its 'The format' or 'Slide rules' section")

skill_md = (skill / "SKILL.md").read_text(encoding="utf-8")
headings = re.findall(r"^## (.+)$", skill_md, re.M)
if not headings or headings[-1] != "Hand it over":
    problems.append("SKILL.md must end with the 'Hand it over' section, which its cut-short check relies on")

# The bench's scorer: a known deck against a known source gives known metrics.
import tempfile  # noqa: E402
sys.path.insert(0, str(skill / "evals"))
from score_deck import score  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "src.md").write_text(
        "# Doc\n\n## Problem Statement\n\nLimit 100 a minute.\n\n## Overview\n\n"
        "| ID | Requirement |\n|---|---|\n| FR1 | Limit |\n| FR2 | Reject |\n", encoding="utf-8")
    (tmp / "deck.md").write_text(
        "---\ntitle: T\nsource: src.md\nslides: 7\n---\n\n# T\n\nThesis\n\n---\n\n"
        "## A client is held to 100 requests a minute\n\n- FR1: one limit\n\nNotes: Problem Statement.\n\n---\n\n"
        "## Overview\n\n```mermaid\nflowchart LR\n  A --> B\n```\n\n---\n\n"
        "## Backup: more\n\n- detail\n", encoding="utf-8")
    got = score(tmp / "deck.md")
    want = {"main_slides": 3, "backup_slides": 1, "budget": 7, "over_budget": False,
            "check_errors": 0, "diagram_share": 0.5, "diagram_kinds": 1, "claim_title_share": 0.5,
            "notes_share": 0.5, "notes_cite_share": 1.0, "id_coverage": 0.5}
    wrong = {k: (got.get(k), v) for k, v in want.items() if got.get(k) != v}
    if wrong:
        problems.append(f"evals/score_deck.py: unexpected metrics (got, want): {wrong}")

print("\n".join(problems))
sys.exit(1 if problems else 0)
