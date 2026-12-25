#!/usr/bin/env python3
"""Unit tests for bench.py's comparison. Free: no model runs, no browser."""
import contextlib
import copy
import io
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402


def run(deck=1, words=20.0, render=0):
    metrics = {"deck_written": deck}
    if deck:
        metrics.update(mean_words=words, render_errors=render, render_warnings=render)
    return {"metrics": metrics, "graders": {"01-format": bool(deck), "02-titles": bool(deck)},
            "cost_usd": 0.5}


def quiet(function, *args):
    with contextlib.redirect_stdout(io.StringIO()):
        return function(*args)


class Compare(unittest.TestCase):
    def setUp(self):
        self.good = {"a": bench.summarize([run(), run(), run()])}
        self.base = {"cases": copy.deepcopy(self.good), "model": "m1"}

    def compare(self, current, cases=("a",)):
        return quiet(bench.compare, current, self.base, list(cases), "m1")

    def test_same_result_is_clean(self):
        self.assertEqual(self.compare(self.good), ([], []))

    def test_missing_case_is_unmeasured(self):
        self.assertEqual(self.compare({})[1], ["a: no result from this run"])

    def test_case_without_baseline_is_unmeasured(self):
        self.assertEqual(self.compare({"b": self.good["a"]}, ["b"])[1], ["b: no baseline"])

    def test_no_render_is_unmeasured(self):
        now = {"a": bench.summarize([run(render=None)] * 3)}
        self.assertEqual(self.compare(now)[1], ["a: render_errors in 0 of 3 decks",
                                                "a: render_warnings in 0 of 3 decks"])

    def test_one_run_without_render_is_unmeasured(self):
        now = {"a": bench.summarize([run(), run(), run(render=None)])}
        self.assertIn("a: render_errors in 2 of 3 decks", self.compare(now)[1])

    def test_missing_and_new_graders_are_unmeasured(self):
        now = copy.deepcopy(self.good)
        now["a"]["graders"]["03-new"] = now["a"]["graders"].pop("02-titles")
        self.assertEqual(self.compare(now)[1], ["a: grader 02-titles is not in this run",
                                                "a: grader 03-new is not in the baseline"])

    def test_missing_deck_is_one_regression_not_many(self):
        regressions, unmeasured = self.compare({"a": bench.summarize([run(), run(), run(deck=0)])})
        self.assertEqual(regressions, ["a: deck_written 1.0 -> 0.667"])
        self.assertEqual(unmeasured, [])

    def test_worse_metric_regresses(self):
        now = {"a": bench.summarize([run(words=40.0)] * 3)}
        self.assertEqual(self.compare(now)[0], ["a: mean_words 20.0 -> 40.0"])

    def test_committed_baseline_equals_itself(self):
        import json
        saved = json.loads(bench.BASELINE.read_text(encoding="utf-8"))
        now = copy.deepcopy(saved["cases"])
        for case in now.values():   # a baseline saved before the counts were kept
            for metric in case["metrics"].values():
                metric.setdefault("n", case["runs"])
        self.assertEqual(quiet(bench.compare, now, saved, list(bench.CASES)), ([], []))


class SaveBaseline(unittest.TestCase):
    def test_complete_run_can_be_saved(self):
        self.assertEqual(bench.not_worth_saving({"a": bench.summarize([run()] * 3)}, ["a"]), [])

    def test_gaps_are_refused(self):
        self.assertEqual(bench.not_worth_saving({}, ["a"]), ["a: no result"])
        for bad in (run(deck=0), run(render=None)):
            now = {"a": bench.summarize([run(), run(), bad])}
            self.assertTrue(bench.not_worth_saving(now, ["a"]))


if __name__ == "__main__":
    unittest.main()
