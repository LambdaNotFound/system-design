#!/usr/bin/env python3
"""Tests of scripts/eval-skills: which cases an edit makes untested, which cases a skill's
name runs, and what a failure says about the past. Free: no model runs, no git."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("eval_skills", str(Path(__file__).resolve().parent / "eval-skills"))
ev = importlib.util.module_from_spec(importlib.util.spec_from_loader("eval_skills", loader))
loader.exec_module(ev)

PLACE = 'exec "$(dirname "$0")/../../../../evals/fixtures/place.sh" %s\n'


class Repo(unittest.TestCase):
    """Three skills: `write` and `review` share a role file, `draw` stands alone."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        for name, value in {"ROOT": root, "SKILLS": root / ".claude/skills", "ROUTING": root / "evals/routing",
                            "FIXTURES": root / "evals/fixtures", "LEDGER": root / "evals/results/ledger.jsonl",
                            "FAILED": root / "evals/results/failed"}.items():
            self.addCleanup(setattr, ev, name, getattr(ev, name))
            setattr(ev, name, value)
        self.root = root
        for skill, body in {"write": "Write it.", "draw": "Draw it.",
                            "review": "Send `../write/roles/reviewer.md` and `../write/scripts/`."}.items():
            self.put(f".claude/skills/{skill}/SKILL.md", f"---\nname: {skill}\ndescription: {skill}s\n---\n{body}\n")
            self.case(f".claude/skills/{skill}/evals/{skill}-opens", "first-turn", "small")
        self.put(".claude/skills/write/roles/reviewer.md", "Review.")
        self.put(".claude/skills/write/scripts/check.py", "pass")
        self.put("evals/fixtures/place.sh", "cp")
        for stage in ("empty", "small", "big"):
            self.put(f"evals/fixtures/{stage}/README.md", stage)
        self.case("evals/routing/evals/write-fires", "trigger, write", "small")
        self.case("evals/routing/evals/nothing-fires", "trigger", "")
        self.case("evals/routing/evals/review-blocks", "cross-skill, review, artifact", "big")
        self.keys = self.all_keys()

    def put(self, path, text):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        ev.file_digest.cache_clear()

    def case(self, folder, tags, stages):
        self.put(f"{folder}/prompt.md", f"---\ntags: [{tags}]\n---\n\ngo\n")
        self.put(f"{folder}/place-files.sh", PLACE % stages)

    def all_keys(self):
        return {case.name: ev.inputs_of(name, case)
                for name, folder in ev.targets().items() for case in ev.cases_of(name, folder)}

    def moved(self):
        """The cases whose key changed since setUp: what an edit makes untested."""
        now = self.all_keys()
        return {case for case in now if now[case] != self.keys.get(case)}

    def record(self, target, case, passed=True, **more):
        skills, inputs = self.keys[case]
        entry = {"at": "2026-12-24T10:00:00-0800", "target": target, "case": case, "mode": "quick", "keys": ev.KEYS,
                 "model": "claude-opus-5-6", "passed": passed, "skills": skills, "inputs": inputs, "cost": 0.5}
        ev.append_ledger({**entry, **more})

    # --- which cases an edit makes untested

    def test_a_fixture_edit_moves_only_the_cases_that_use_the_stage(self):
        self.put("evals/fixtures/big/README.md", "bigger")
        self.assertEqual(self.moved(), {"review-blocks"})

    def test_the_base_stage_is_in_every_case(self):
        self.put("evals/fixtures/empty/README.md", "less")
        self.assertEqual(self.moved(), set(self.keys))

    def test_an_unreadable_place_call_counts_every_stage(self):
        self.put(".claude/skills/draw/evals/draw-opens/place-files.sh", 'stage=small; "$P/place.sh" $stage\n')
        self.keys = self.all_keys()
        self.put("evals/fixtures/big/README.md", "bigger")
        self.assertEqual(self.moved(), {"review-blocks", "draw-opens"})

    def test_a_body_edit_leaves_the_other_skills_and_their_routing_alone(self):
        self.put(".claude/skills/draw/SKILL.md", "---\nname: draw\ndescription: draws\n---\nDraw better.\n")
        self.assertEqual(self.moved(), {"draw-opens"})

    def test_a_description_edit_moves_every_routing_case(self):
        self.put(".claude/skills/draw/SKILL.md", "---\nname: draw\ndescription: draws more\n---\nDraw it.\n")
        self.assertEqual(self.moved(), {"draw-opens", "write-fires", "nothing-fires"})

    def test_a_role_file_moves_the_sibling_case_that_reads_it(self):
        self.put(".claude/skills/write/roles/reviewer.md", "Review kindly.")
        self.assertEqual(self.moved(), {"write-opens", "write-fires", "review-blocks"})

    def test_a_named_folder_counts_whole(self):
        self.put(".claude/skills/write/scripts/new.py", "pass")
        self.assertIn("review-blocks", self.moved())

    def test_a_sibling_file_nobody_names_does_not(self):
        self.put(".claude/skills/write/notes.md", "Aside.")
        self.assertNotIn("review-blocks", self.moved())

    # --- which cases a skill's name runs

    def plan(self, *names, tested=lambda *_: False):
        plan = ev.plan_runs(list(names), ev.targets(), lambda case: True, tested)
        return {name: [case.name for case in cases] for name, cases in plan}

    def test_a_skill_brings_its_wrapper_cases_and_the_untested_ones_it_touches(self):
        self.assertEqual(self.plan("write"), {"write": ["write-opens"], "routing": ["nothing-fires", "write-fires"],
                                              "cross-skill": ["review-blocks"]})

    def test_a_tested_case_that_only_reads_the_skill_is_left_out(self):
        self.assertEqual(self.plan("write", tested=lambda *_: True),
                         {"write": ["write-opens"], "routing": ["write-fires"]})

    def test_a_skill_whose_cases_all_sit_in_the_wrapper_goes_by_its_name(self):
        self.put(".claude/skills/pair/SKILL.md", "---\nname: pair\ndescription: pairs\n---\n`../draw/SKILL.md`\n")
        self.assertNotIn("pair", ev.targets())   # no case at all
        self.case("evals/routing/evals/pair-opens", "cross-skill, pair, first-turn", "small")
        self.assertEqual(self.plan("pair", tested=lambda *_: True), {"cross-skill": ["pair-opens"]})

    def test_everything_runs_each_case_once(self):
        names = [case for cases in self.plan(*ev.targets()).values() for case in cases]
        self.assertEqual(sorted(names), sorted(self.keys))

    def test_the_parts_of_a_pass_cover_each_case_once(self):
        plan = ev.plan_runs(list(ev.targets()), ev.targets(), lambda case: True, lambda *_: False)
        parts = [case.name for k in (1, 2, 3, 4) for _, cases in ev.share(plan, ev.targets(), k, 4) for case in cases]
        self.assertEqual(sorted(parts), sorted(self.keys))

    def test_a_part_keeps_its_cases_while_the_plan_shrinks(self):
        plan = ev.plan_runs(list(ev.targets()), ev.targets(), lambda case: True, lambda *_: False)
        first = {case for _, cases in ev.share(plan, ev.targets(), 1, 2) for case in cases}
        left = [(name, cases) for name, cases in plan if name != "draw"]   # another part finished these
        self.assertLessEqual({case for _, cases in ev.share(left, ev.targets(), 1, 2) for case in cases}, first)

    # --- results

    def test_a_full_result_counts_as_a_quick_one_but_not_the_reverse(self):
        self.record("draw", "draw-opens", mode="full")
        self.record("write", "write-opens")
        found = {case: [bool(ev.results_for(ev.read_ledger(), target, case, self.keys[case], "claude-opus-5-6", mode))
                        for mode in ("quick", "full")]
                 for target, case in (("draw", "draw-opens"), ("write", "write-opens"))}
        self.assertEqual(found, {"draw-opens": [True, True], "write-opens": [True, False]})

    def test_a_broken_ledger_line_is_skipped(self):
        self.record("draw", "draw-opens")
        with open(ev.LEDGER, "a", encoding="utf-8") as handle:
            handle.write('{"at": "2026-12\n[]\n{"target": "draw"}\n')
        self.assertEqual(len(ev.read_ledger()), 1)

    def history(self, hashes, **past):
        self.record("draw", "draw-opens", **past)
        return ev.before(ev.read_ledger(), "draw", "draw-opens", hashes, "claude-opus-5-6")

    def test_a_failure_says_what_the_case_did_before(self):
        skills, inputs = self.keys["draw-opens"]
        self.assertEqual(ev.before([], "draw", "draw-opens", (skills, inputs), "m"), "never run before")
        self.assertTrue(self.history(("new", inputs)).startswith("REGRESSED: passed on 2026-12-24"))
        self.assertNotIn("REGRESSED", self.history((skills, "new")))
        self.assertNotIn("REGRESSED", self.history(("new", "new")))
        self.assertIn("with the same files", self.history((skills, inputs)))
        self.assertEqual(self.history(("new", inputs), passed=False), "already failing on 2026-12-24")
        self.assertEqual(self.history(("new", inputs), keys=1), "passed on 2026-12-24")

    def status(self, staged=None):
        if staged is not None:
            self.addCleanup(setattr, ev, "staged_paths", ev.staged_paths)
            ev.staged_paths = lambda: (set(staged), set())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            plan = ev.plan_runs(list(ev.targets()), ev.targets(), lambda case: True, lambda *_: False)
            ev.show_status(plan, ev.read_ledger(), staged is not None)
        return out.getvalue()

    def test_status_lists_what_has_no_passing_result(self):
        self.record("draw", "draw-opens")
        self.record("write", "write-opens", passed=False)
        text = self.status()
        self.assertIn("5 of 6 cases have no passing result", text)
        self.assertNotIn("draw-opens", text)
        self.assertIn("failed on 2026-12-24, same files", text)

    def test_the_commit_warning_names_only_the_cases_that_read_a_staged_file(self):
        text = self.status(staged=[".claude/skills/draw/SKILL.md"])
        self.assertIn("draw: draw-opens", text)
        self.assertNotIn("write-opens", text)

    def test_the_commit_warning_is_silent_once_the_cases_passed(self):
        self.record("draw", "draw-opens")
        self.record("routing", "write-fires")
        self.record("routing", "nothing-fires")
        self.assertEqual(self.status(staged=[".claude/skills/draw/SKILL.md"]), "")
        self.assertEqual(self.status(staged=["README.md"]), "")

    def test_a_rerun_that_passes_is_still_flaky(self):
        self.record("draw", "draw-opens", passed=False)
        self.record("draw", "draw-opens")
        text = self.status()
        self.assertIn("5 of 6 cases have no passing result", text)
        self.assertIn("passed 1 of 2 runs on claude-opus-5-6", text)
        self.assertIn("1 flaky", self.status(staged=[".claude/skills/draw/evals/draw-opens/prompt.md"]))

    def test_a_full_pass_with_one_bad_run_is_flaky(self):
        self.record("draw", "draw-opens", mode="full", passed=False, runs=[2, 3])
        self.assertIn("passed 2 of 3 runs", self.status())

    def test_steady_results_other_files_and_other_models_are_not_flaky(self):
        self.record("draw", "draw-opens", passed=False, skills="old")
        self.record("draw", "draw-opens", passed=False, model="claude-sonnet-5-6")
        self.record("draw", "draw-opens")
        self.record("draw", "draw-opens")
        self.record("write", "write-opens", passed=False)
        self.record("write", "write-opens", passed=False)
        self.assertNotIn("flaky", self.status())

    # --- a failed run's files

    def test_a_failed_run_keeps_its_work_and_trace_and_never_its_config(self):
        arms = []
        for name, passed in (("e-bad", False), ("e-good", True)):
            self.put(f"{name}/sealed/home/cwd/doc.md", "what it wrote")
            self.put(f"{name}/config/.claude.json", "secret")
            self.put(f"{name}/out/trace.jsonl", "{}")
            arms.append({"passed": passed, "tracePath": str(self.root / name / "out/trace.jsonl")})
        self.put("elsewhere/out/trace.jsonl", "{}")
        arms.append({"passed": False, "tracePath": str(self.root / "elsewhere/out/trace.jsonl")})
        kept = ev.keep_failed({"name": "draw-opens", "arms": {"with": arms}})
        self.assertEqual({path.relative_to(kept).as_posix() for path in kept.rglob("*") if path.is_file()},
                         {"run-1/work/doc.md", "run-1/trace.jsonl"})
        self.assertFalse((self.root / "e-bad").exists() or (self.root / "e-good").exists())
        self.assertTrue((self.root / "elsewhere").exists())

    def test_a_limit_that_stops_the_judge_is_not_a_failure(self):
        def case(why):
            return {"arms": {"with": [{"error": None, "graders": [{"passed": False, "explanation": why}]}]}}
        self.assertTrue(ev.limit_error(case("grader threw: judge call failed: You've hit your 5-hour limit")))
        self.assertIsNone(ev.limit_error(case("the design has hit your rate limit")))

    def test_a_run_that_never_started_or_was_not_judged_is_no_result(self):
        def case(error, turns, why="pattern not found"):
            return {"arms": {"with": [{"error": error, "turns": turns,
                                       "graders": [{"passed": False, "explanation": why}]}]}}
        self.assertTrue(ev.not_run(case("exit 1: the run was refused rather than run unconfined", 0)))
        self.assertTrue(ev.not_run(case(None, 4, "grader threw: judge call failed: Authentication error")))
        self.assertIsNone(ev.not_run(case(None, 4)))                       # a plain failure
        self.assertIsNone(ev.not_run(case("timed out after 300 s", 9)))    # it ran: that is a result

    def test_nothing_is_kept_when_every_run_passed(self):
        self.assertIsNone(ev.keep_failed({"name": "x", "arms": {"with": [{"passed": True, "tracePath": None}]}}))


if __name__ == "__main__":
    unittest.main()
