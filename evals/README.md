# Evals

Tests for the skills in `.claude/skills/`. They answer one question: does the skill still do what it says after an edit?

## Run them

```sh
scripts/check-skills                         # lint: free, about 20 seconds with Chrome
scripts/eval-skills --status                 # what has no passing result now: free, runs nothing
scripts/eval-skills --resume                 # run what is untested, one run each
scripts/eval-skills scope-problem            # every case that tests this skill, one run each
scripts/eval-skills routing                  # which skill fires
scripts/eval-skills cross-skill              # cases that need every skill folder loaded
scripts/eval-skills                          # everything
scripts/eval-skills scope-problem --full     # three runs per case, plus a baseline without the skill
scripts/eval-skills --case 'resumes-*' --model sonnet --max-cost 3
scripts/eval-skills scope-problem --full --resume   # after a usage-limit stop: skip the cases that finished
scripts/eval-skills scope-problem --full --fresh-baseline   # measure the baseline again
```

`check-skills` runs on its own in the pre-commit hook whenever a commit touches a skill, a case or these scripts. An error blocks the commit; a warning doesn't. The hook then names the cases that read a staged file and have no passing result for it. That is a warning too: it runs nothing, and it knows only the results saved on this machine.

`eval-skills` makes real, billed model runs on your account through `claude plugin eval`. It prints what each target cost, and `--max-cost` sets a ceiling. On Opus in November 2026, a `--full` pass over the seven `/scope-problem` cases cost $10.50, between $0.92 and $2.35 a case, and took about 25 minutes. It needs Claude Code 2.1.269 or later and git 2.31 or later; if the git first on your PATH is older, the script looks for a newer one in the usual places. Reports land in `evals/results/` beside the cases and are not committed.

Each case is its own runner call, so cases run one at a time; `-j` runs a case's runs at once, and `--part 1/4` to `--part 4/4` split a pass over four terminals. A run that hits the usage limit stops everything, because every run after it would fail at $0 too, and the script exits 2. After the reset, rerun the same command with `--resume`: it skips what the ledger already has.

**What counts as tested.** Each finished case gets a line in `evals/results/ledger.jsonl`, keyed by a hash of what decides its result: the skill files it reads, the case, the fixture stages its `place-files.sh` names, and the exact model. Change any of them and the case is untested again; change anything else and it isn't. The skill files a case reads are:

- for a skill's own case, that skill's folder;
- for a cross-skill case, the folders of the skills it is tagged with, and the sibling files they name (`../new-design/roles/bar-raiser.md`);
- for a routing case, every skill's name and description, and the folder of the skill that should fire.

So a skill's name runs more than its own cases: the wrapper cases tagged with it too, and any other wrapper case that reads one of its files and has no result for them. An edit to the bar-raiser's role in `/new-design` reruns the `/review-design` cases that send a bar-raiser. `scripts/eval-skills --status` lists what is untested or failing now, for free, counting a result on any model, and `--resume` without a target runs what is untested. The ledger stays on the machine that ran the cases, and git ignores it: a commit from a cloud session shows up here as untested.

A name like `opus` moves when a new model ships, so the script asks the CLI which ID it stands for today, runs on that ID and records it: a result from an older Opus never counts for the new one.

**What a failure tells you.** Under each failure, `before:` says what the case did last time. `REGRESSED` means it passed, and only the skill has changed since: look at the skill first. `already failing` is not news. `with the same files` means the case gives both answers, so run it again before you trust either. The failed run's working folder and trace are in `evals/results/failed/`.

**A run that gave no result.** `NOT RUN` means that the run ended before its first turn (no sandbox, not signed in) or that no judge could be called. It says nothing about the skill, so nothing is saved: fix what the error names, then rerun with `--resume`. A run that started and then ran out of time or turns still counts as a failure.

**Flaky cases.** When one model has both passed and failed a case on the same files, `--status` lists it as flaky with its count (`passed 1 of 2 runs`), and so does the run that finds it. A later pass doesn't clear the mark: only a change to the skill, the case or its fixtures does. Read the kept run first. If the reply was right, fix the grader.

A baseline runs without the skill, so an edit to the skill can't change it. `--full` measures it once per case, fixtures and model, and after that reuses the score from the ledger and prints the date it was measured. A baseline with an error in any run isn't reused.

## The flow

1. Edit a skill.
2. `scripts/check-skills`.
3. `scripts/eval-skills <skill>` for a quick pass. Read `before:` under each failure.
4. `scripts/eval-skills <skill> --full` before committing a change to what the skill does.
5. When a case fails, decide which is wrong, the skill or the case, and fix that one.

## What every skill owes

A skill counts as implemented when the lint passes and it has at least three cases, covering these kinds. The lint warns about what is missing.

| Kind (the case's tag) | The question it answers |
|---|---|
| `trigger` | Does the skill fire on its own prompts and stay quiet on its neighbor's? These live in `routing/`. |
| `first-turn` | From a repo with nothing in it, does the skill open the way it says? |
| `mid-state` | From a fixture stage, does it pick up at the right place? |
| `artifact` | Do the files it writes meet its template or spec? |
| `regression` | One per bug found, added when the bug is fixed. Optional until there is a bug. |

## Scored baselines: `/make-deck`

A deck can pass every grader and still be a worse deck than last week's. So `/make-deck` also has a bench: `.claude/skills/make-deck/evals/bench.py` runs its artifact cases (three runs each by default, on Opus), copies each run's deck out of the kept scaffold, and scores it with `score_deck.py`. The scorer needs no model: it counts check and render findings, the slide budget, the share of diagram slides, claim titles, notes and notes that name a source section, the source's requirement IDs the deck cites, and words per slide. The bench averages those per case beside each grader's pass rate and compares them with `baseline.json`, which is committed and holds the same summary for the skill as it was when the baseline was saved. A metric that moves the wrong way by more than its tolerance and the baseline's own spread, or a grader whose pass rate drops by more than one run, is a regression, and the script exits 1. So is anything only one side has: a case with no result, a metric missing from some decks, a grader that was added, renamed or removed. The script lists those as `NOT MEASURED`, and won't save a baseline from a run with such gaps. When the baseline came from another model it says so, since the change may be the model's.

```sh
.claude/skills/make-deck/evals/bench.py                    # compare with the baseline
.claude/skills/make-deck/evals/bench.py --save-baseline    # after a change you accept
.claude/skills/make-deck/evals/bench.py --rescore <dir>    # score kept decks again, free
.claude/skills/make-deck/evals/score_deck.py <deck.md>     # one deck's metrics
```

Run it before committing a change to what `/make-deck` writes, and save a new baseline in the same commit when the change is meant. The runs are billed like `eval-skills`. Output, with each run's deck and trace, lands in `evals/results/bench-<time>/` beside the cases. The baseline depends on the machine as well as the skill: with no Chrome, or no cached Mermaid, the render metrics are missing, which fails the comparison, or worse.

## Layout

```
evals/
├── fixtures/                 one small sample system, frozen at each stage
│   ├── place.sh              copies a stage into a run's working folder
│   ├── empty/                the bare repo: README.md, CLAUDE.md, no systems
│   ├── grounded/             scoping with the frame answered and the sources read, before the interview rounds
│   ├── mid-sweep/            scoping in progress, with one planted conflict
│   ├── final-check-twice/    over mid-sweep: two final checks logged, the second's contradiction open
│   ├── scoped/               requirements.md signed off
│   ├── round0-drafted/       over scoped: round 0's draft written, before the design checkpoint
│   ├── loop-approved/        the design loop approved and adopted, rfc.md not yet exported
│   ├── loop-editorial-check/ the same, with an editorial check left unfinished in review-ledger.md
│   ├── loop-reopened/        over loop-approved: an amendment reopened the design, and rounds 3 and 4 approved it again
│   ├── loop-closed/          rfc.md exported and the README row at Reviewed
│   ├── loop-review-unfinished/ a /review-design review cut off before its verdict
│   ├── delivery-reviewed/    the real delivery-service design as approved after review 2, its loop history taken out
│   ├── impl-mapped/          the implementation loop's plan written, not yet approved
│   ├── impl-approved/        both of its stages approved and a small crate in src/, not yet closed
│   ├── concept-noted/        one concept note with the user's annotations, written before any design used it
│   └── drill-open/           a /drill record with a hit, a miss and one question still open
└── routing/                  a wrapper that loads every skill together
    ├── skills -> ../../.claude/skills
    └── evals/<case>/         which-skill-fires cases, and the cross-skill ones: every case of /new-design and /review-design
.claude/skills/<skill>/evals/
├── <case>/                   that skill's cases
└── lint.py                   optional: the skill's own checks, run by check-skills; a line it prints that starts `warn ` is a warning
```

The skills form a pipeline, so each skill's cases start from the stage before it: `/new-design` from `scoped/`, `/review-design` and `/implement-design` from `loop-closed/`. `/write-concept` and `/drill` stand beside the pipeline: their cases start from `empty/`, from `loop-closed/`, or from a stage of their own laid over it (`concept-noted/`, `drill-open/`). Add a stage when the first case needs it. Every stage is laid over `empty/` and holds only what differs, so a case names its stages in order: `place.sh scoped loop-approved loop-closed`.

`/new-design`, `/review-design` and `/implement-design` dispatch subagents, and a full loop is far too expensive to run as a test. Their cases are written to end before the first dispatch: they check what the skill says and does on the way in, and which state it resumes into. Six cases do run one subagent. `/new-design`'s `wrong-objections-are-rebutted` runs a single investigator on a review with two wrong objections and one right one, to see whether the author pushes back; about $1 a run on Opus. `/review-design`'s artifact case, `focused-review-appends-to-ledger`, runs a single bar-raiser. `/new-design`'s `close-repairs-a-broken-rfc` runs the one investigator pass that repairs a closed design whose two breaks the pre-export checks find; also about $1. `/review-design`'s `flawed-design-is-blocked` and `sound-design-is-not-blocked` each run one bar-raiser on the delivery-service design, with and without a planted flaw, to see whether it blocks the first and lets the second through. `/new-design`'s `audit-keeps-every-claim` runs the auditor on an approved design with machine-written prose planted around caveats, a quotation and a parsed bullet, to see whether it removes the first and keeps the rest. All six live in `routing/evals/` with the tag `cross-skill`: the bar-raiser's role file is in `/new-design`'s folder, and `/new-design` names files in its siblings' folders. `/new-design`'s `announces-plan-before-dispatch` lives there too: the skill stops when a file it names is missing, and two of them are in sibling skills' folders, so a single-skill run stopped before the commit question. So does `closed-loop-exports-rfc`: Close invokes `/draw-diagram` to draft the architecture drawing, and a single-skill run doesn't load it.

## A case

One folder, named for what it checks (`resumes-at-conflict-sweep`):

```
prompt.md          run settings, then the prompt exactly as you would type it
case.yaml          the name, what a good result looks like, and the scaffold script
place-files.sh     one line: which fixture stage to start from
graders/NN-….md    one checkable statement per file
```

`prompt.md` starts with a settings block. Only these four keys are allowed:

```markdown
---
tags: [mid-state, regression]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

/scope-problem rate-limiter
```

A grader is one statement a judge model can mark true or false from the run's transcript:

```markdown
---
type: llm
focus: trace
weight: 1
---

The response tells the user that scoping resumed at phase 6, step 1, the conflict sweep.
```

To add a case, copy the nearest existing one and change the prompt, the stage and the graders. Word a grader about the result ("requirements.md has a `Status: draft` line"), not about how the skill got there.

## Things the runner does that are easy to trip on

- **One prompt, no replies.** A case tests one turn. The skill asks its questions and the run ends, so a case cannot play out an interview.
- **A run sees only the fixture.** It starts in a temporary folder holding what `place-files.sh` copied, not this repo. Anything the skill reads (`README.md`, `CLAUDE.md`) has to be in the stage.
- **There is no Rust in the sandbox.** `cargo` is on the PATH, but the run has its own home with no toolchain in it. No grader may need a check to compile or pass.
- **The runner picks its own model.** It doesn't read your Claude Code settings, so `eval-skills` passes your default model for it, as an exact ID.
- **`/skill-name` prompts don't count as a Skill call.** A prompt that starts with the slash command loads the skill directly. Use the `tool_used: Skill` grader only in routing cases, where the prompt is plain language.
- **Routing needs the wrapper.** The runner takes one skill folder at a time, so `routing/` exists to load all of them together. In its runs the skills are named `system-design-skills:<skill>`. Through the wrapper's link the runner can also see every skill's own cases, so `eval-skills` runs the wrapper by tag: `--tag trigger` for the routing target and `--tag cross-skill` for the cross-skill one. A case in `routing/evals/` must carry exactly one of the two, and a skill's own case neither. A cross-skill case also carries its kind and the name of every skill it runs, so the lint counts it toward them and `eval-skills` knows whose edits make it untested.
- **A single-skill run cannot read another skill's folder.** The sandbox denies it. A case whose skill reads a sibling's files (`/review-design` reads the bar-raiser role from `/new-design`) only works as a cross-skill case. `/new-design` and `/review-design` name sibling files and stop when one is missing, so all their cases are cross-skill. Until 01/01/27 nine of them ran alone: `reopened-amendment-is-not-rechecked` failed for the missing files, and `unfinished-check-is-not-closed` passed although the skill had refused to go on.
- **Subagents are available whether or not a case lists them.** The runner lists the subagent tool as `Task`, but a `tool_used: Task` grader counted 0 calls in a run that dispatched one, so check for a dispatch with an LLM grader on the trace. The tool is on by default. A routing case whose skill dispatches one would go on to do the real work and run into its timeout, so `eval-skills` runs the routing target with `--disallow-tools Agent Task`.
- **A trace grader sees only part of a long run.** With `focus: trace`, the judge gets the first 12 and the last 12 messages, with the middle elided. A file written in the middle is invisible to it, so a grader about a file's content points at the file instead (`focus: {source: file, path: …}`), and one about the final reply uses `focus: last_message`. Don't use `focus: files` (the runner's diff of the working folder): in a run that changed `review-ledger.md` it showed `(no file changes)`, so a "nothing changed" grader on it passes whatever happened. Check the file's own content instead. Where the check is a plain yes or no about text (a row ID exists, a path is named), use a `type: regex` grader with `target`, `pattern` and optional `flags` and `match` (`contains`, `not_contains`, `count:N`): the small judge model flipped on such statements even when the file plainly met them. Keep `focus: trace` for short runs and for what only the trace shows, such as a commit.
- **The trace survives in the result file.** `eval-skills` keeps the trace and the working folder of a failed run in `evals/results/failed/`. For a run that passed, `aggregate-result.json` has the trace as the `evidence` of its trace-focused graders.
- **The judge is a small model voting three times.** A statement that needs judgment can flip between runs. Prefer statements with a plain yes or no, and use `--full` when a result looks marginal.
