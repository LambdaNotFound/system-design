#!/usr/bin/env python3
"""Benchmark /make-deck against its baseline: run the artifact cases, score every deck.

    bench.py                          run each bench case 3 times, compare with baseline.json
    bench.py --runs 1 --case 'concept-*'
    bench.py --save-baseline          run, then write baseline.json from this run
    bench.py --rescore <bench dir>    score the decks a past run kept, with no model runs

The eval cases answer pass or fail. This answers "better or worse than before": each
artifact case runs through `claude plugin eval` with its scaffold kept, the deck it wrote
is copied out and scored by score_deck.py (rendered too), and the metrics and grader pass
rates are averaged per case. baseline.json holds the same summary for the skill as it was
when the baseline was saved; a metric that moves the wrong way past its tolerance, or a
grader whose pass rate drops, is a regression, and the script exits 1. So does anything
the baseline has and this run did not measure: a missing number is not a good one.

These are real, billed model runs, like scripts/eval-skills. Output lands in
evals/results/bench-<time>/ (git-ignored); only baseline.json is committed.
"""
import argparse
import fnmatch
import importlib.machinery
import json
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
EVALS = Path(__file__).resolve().parent
SKILL = EVALS.parent
ROOT = SKILL.parent.parent.parent
BASELINE = EVALS / "baseline.json"
RESULTS = EVALS / "results"
sys.path.insert(0, str(EVALS))
from score_deck import score  # noqa: E402

# Each bench case and the deck it must write, relative to the run's working folder.
CASES = {
    "rfc-becomes-checked-deck": "design_docs/rate-limiter/deck/deck.md",
    "concept-note-becomes-deck": "concepts/sliding-window-counter/deck/deck.md",
    "interview-deck-follows-interview-order": "design_docs/rate-limiter/deck/deck.md",
}
BINARY = {"deck_written", "over_budget"}
# metric -> (better direction, absolute tolerance). A mean that moves the wrong way by more
# than the tolerance, or by more than the baseline's own spread, whichever is larger, regresses.
METRICS = {
    "deck_written": ("higher", 0.0),
    "check_errors": ("lower", 0.0),
    "check_warnings": ("lower", 1.0),
    "over_budget": ("lower", 0.0),
    "diagram_share": ("higher", 0.1),
    "diagram_kinds": ("higher", 1.0),
    "claim_title_share": ("higher", 0.1),
    "notes_share": ("higher", 0.1),
    "notes_cite_share": ("higher", 0.15),
    "id_coverage": ("higher", 0.15),
    "mean_words": ("lower", 6.0),
    "max_words": ("lower", 8.0),
    "render_errors": ("lower", 0.0),
    "render_warnings": ("lower", 1.0),
}


def eval_skills():
    """scripts/eval-skills as a module, for its git and model helpers."""
    loader = importlib.machinery.SourceFileLoader("eval_skills", str(ROOT / "scripts" / "eval-skills"))
    return loader.load_module()


def run_case(case, runs, model, keep_root, env):
    json_path = keep_root / f"{case}.result.json"
    command = ["claude", "plugin", "eval", str(SKILL), "--scaffold", "--trust-plugin",
               "--no-publish", "--allow-tools", "Write", "Edit", "Bash", "--case", case,
               "--runs", str(runs), "--ablation", "none", "--keep-temp", "--json", str(json_path)]
    if model:
        command += ["--model", model]
    subprocess.run(command, cwd=str(ROOT), env=env)
    try:
        return json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def harvest(result, case, out_dir):
    """Copy each run's deck and trace out of the kept scaffold, then delete the scaffold."""
    runs = []
    arms = result["cases"][0]["arms"]["with"] if result and result.get("cases") else []
    for k, arm in enumerate(arms, 1):
        run_dir = out_dir / case / f"run-{k}"
        run_dir.mkdir(parents=True, exist_ok=True)
        graders = {g["name"]: bool(g.get("passed")) for g in arm.get("graders", [])}
        entry = {"run": k, "graders": graders, "cost_usd": arm.get("costUsd") or 0.0,
                 "turns": arm.get("turns"), "error": arm.get("error"), "deck": None}
        trace = Path(arm["tracePath"]) if arm.get("tracePath") else None
        scaffold = trace.parent.parent if trace else None
        if trace and trace.exists():
            shutil.copy(trace, run_dir / "trace.jsonl")
        if scaffold and scaffold.is_dir():
            want = CASES[case]
            found = [p for p in scaffold.rglob("deck.md") if p.as_posix().endswith(want)]
            if found:
                work = Path(found[0].as_posix()[: -len(want)])
                shutil.copytree(work, run_dir / "work", dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns(".git", ".claude", "node_modules"))
                entry["deck"] = str((run_dir / "work" / want).relative_to(out_dir))
            # The runner closes the kept folder's modes; open them so it can be removed.
            subprocess.run(["chmod", "-R", "u+rwX", str(scaffold)])
            shutil.rmtree(scaffold, ignore_errors=True)
        runs.append(entry)
    return runs


def score_runs(runs, out_dir):
    for entry in runs:
        if entry["deck"]:
            entry["metrics"] = dict(score(out_dir / entry["deck"], render=True), deck_written=1)
        else:
            entry["metrics"] = {"deck_written": 0}
    return runs


def summarize(runs):
    """Per case: each metric's mean, min and max over runs; each grader's pass rate."""
    summary = {"runs": len(runs), "metrics": {}, "graders": {},
               "cost_usd": round(sum(r["cost_usd"] for r in runs), 2)}
    for metric in METRICS:
        values = [float(r["metrics"][metric]) for r in runs
                  if r["metrics"].get(metric) is not None]
        if values:
            summary["metrics"][metric] = {"n": len(values), "mean": round(statistics.mean(values), 3),
                                          "min": round(min(values), 3), "max": round(max(values), 3)}
    for name in sorted({g for r in runs for g in r["graders"]}):
        passed = [r["graders"].get(name, False) for r in runs]
        summary["graders"][name] = round(sum(passed) / len(passed), 3)
    return summary


def compare(current, baseline, cases, model=None):
    """Return (regressions, unmeasured), two lists of lines; also print every metric beside its
    baseline. `cases` is what the run was asked for: a case, metric or grader that only one
    side has was not compared, which must not read as "no regressions"."""
    regressions, unmeasured = [], []
    for case in cases:
        now, base = current.get(case), baseline.get("cases", {}).get(case)
        print(f"\n{case}")
        if not base or not now:
            unmeasured.append(f"{case}: no {'result from this run' if base else 'baseline'}")
            print(f"  {unmeasured[-1]}")
            continue
        was_on = base.get("model") or baseline.get("model")
        if model and was_on != model:
            print(f"  note: the baseline is from {was_on}, this run from {model}, "
                  "so a change may be the model's")
        # A run with no deck has no other metric; deck_written already reports it.
        decks = round(now["metrics"].get("deck_written", {}).get("mean", 0) * now["runs"])
        for metric, (better, tol) in METRICS.items():
            b, c = base["metrics"].get(metric), now["metrics"].get(metric)
            if not b:
                continue   # the baseline never had it: id_coverage of a source with no IDs
            if metric != "deck_written" and (c or {}).get("n", 0) < decks:
                unmeasured.append(f"{case}: {metric} in {(c or {}).get('n', 0)} of {decks} decks")
                print(f"  {metric:<18} {b['mean']:>7} -> not measured in every deck")
            if not c:
                continue
            # A 0-or-1 metric's spread is the whole range, so it would never regress: use its tolerance alone.
            spread = 0.0 if metric in BINARY else b["max"] - b["min"]
            delta = c["mean"] - b["mean"]
            worse = -delta if better == "higher" else delta
            flag = ""
            if worse > max(tol, spread):
                flag = "  REGRESSED"
                regressions.append(f"{case}: {metric} {b['mean']} -> {c['mean']}")
            elif -worse > max(tol, spread):
                flag = "  improved"
            print(f"  {metric:<18} {b['mean']:>7} -> {c['mean']:<7}{flag}")
        for grader in sorted(set(base["graders"]) | set(now["graders"])):
            was, rate = base["graders"].get(grader), now["graders"].get(grader)
            if was is None or rate is None:
                unmeasured.append(f"{case}: grader {grader} is not in "
                                  f"{'the baseline' if was is None else 'this run'}")
                print(f"  {grader:<38} not in {'the baseline' if was is None else 'this run'}")
                continue
            flag = ""
            # One run's flip is noise at three runs; a drop of more than one run is not.
            if was - rate > 1.0 / max(now["runs"], 1) + 1e-9:
                flag = "  REGRESSED"
                regressions.append(f"{case}: grader {grader} {was} -> {rate}")
            print(f"  {grader:<38} {was:>5} -> {rate:<5}{flag}")
    return regressions, unmeasured


def not_worth_saving(current, cases):
    """Why this run can't be a baseline, or []: what it lacks would never be compared again."""
    problems = []
    for case in cases:
        now = current.get(case)
        if not now or not now["runs"]:
            problems.append(f"{case}: no result")
            continue
        for metric in ("deck_written", "render_errors", "render_warnings"):
            have = now["metrics"].get(metric, {})
            short = have.get("mean") != 1 if metric == "deck_written" else have.get("n", 0) < now["runs"]
            if short:
                problems.append(f"{case}: {metric} is missing or short in some runs")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--case", help="a glob over the bench cases")
    ap.add_argument("--model", default="opus", help="default: opus, which the skills are written for")
    ap.add_argument("--save-baseline", action="store_true")
    ap.add_argument("--rescore", metavar="DIR", help="score a past bench dir's kept decks again")
    a = ap.parse_args()

    cases = [c for c in CASES if not a.case or fnmatch.fnmatchcase(c, a.case)]
    if a.rescore:
        out_dir = Path(a.rescore)
        record = json.loads((out_dir / "bench.json").read_text(encoding="utf-8"))
        for case in cases:
            if case in record["runs"]:
                record["runs"][case] = score_runs(record["runs"][case], out_dir)
                record["cases"][case] = dict(summarize(record["runs"][case]), model=record["model"])
    else:
        es = eval_skills()
        env = es.env_with_new_enough_git()
        model = es.resolve_model(a.model, env)
        stamp = time.strftime("%Y-%m-%dT%H-%M-%S")
        out_dir = RESULTS / f"bench-{stamp}"
        out_dir.mkdir(parents=True, exist_ok=True)
        record = {"at": stamp, "model": model, "runs": {}, "cases": {}}
        for case in cases:
            print(f"\n== {case}: {a.runs} run(s) on {model}")
            with tempfile.TemporaryDirectory() as scratch:
                result = run_case(case, a.runs, model, Path(scratch), env)
            if result is None:
                print(f"  the runner wrote no result for {case}")
                continue
            if any(es.LIMIT_ERROR.search(str(arm.get("error") or ""))
                   for arm in result["cases"][0]["arms"]["with"]):
                print("  stopped: a run hit the usage limit. Rerun after the reset.")
                return 2
            runs = score_runs(harvest(result, case, out_dir), out_dir)
            record["runs"][case] = runs
            record["cases"][case] = dict(summarize(runs), model=model)
    (out_dir / "bench.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8")
    print(f"\nwrote {out_dir.relative_to(ROOT) if out_dir.is_relative_to(ROOT) else out_dir}/bench.json, "
          f"${sum(c['cost_usd'] for c in record['cases'].values()):.2f}")

    if a.save_baseline:
        problems = not_worth_saving(record["cases"], cases)
        if problems:
            print("\nbaseline not saved:\n" + "\n".join(f"  {p}" for p in problems))
            return 1
        baseline = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else {}
        baseline.setdefault("cases", {}).update(record["cases"])
        baseline.update(saved=record["at"], model=record["model"],
                        note="the skill as it was on this date; bench.py compares against it")
        BASELINE.write_text(json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"saved {BASELINE.relative_to(ROOT)}")
        return 0
    if not BASELINE.exists():
        print("no baseline.json yet, so nothing was compared: run with --save-baseline")
        return 1
    regressions, unmeasured = compare(record["cases"], json.loads(BASELINE.read_text(encoding="utf-8")),
                                      cases, record["model"])
    print("\n" + "\n".join([f"REGRESSED     {r}" for r in regressions]
                           + [f"NOT MEASURED  {u}" for u in unmeasured]
                           or ["no regressions against the baseline"]))
    return 1 if regressions or unmeasured else 0


if __name__ == "__main__":
    sys.exit(main())
