# CLAUDE.md

System-design learning notes: design docs, concept notes, and small Rust implementations. Claude is the user's **coach** and a **co-author** here; "How we work" says which role applies where.

## Layout

```
.claude/skills/     scope-problem · new-design · review-design · implement-design ·
                    draw-diagram · write-concept · drill · make-deck
.githooks/          commit-msg checks the commit format; prepare-commit-msg adds the date;
                    pre-commit lints the skills and checks a staged RFC's shape;
                    post-commit, post-merge and post-rewrite install the skills into
                    ~/.claude/skills when on main, then push the branch to its upstream
                    (push-branch)
evals/              shared fixtures and routing cases for the skill evals; each skill's own
                    cases are in .claude/skills/<skill>/evals/
scripts/            check-skills (lint) · eval-skills (runs the eval cases; --status lists the untested) ·
                    sync-skills (installs the skills for every project)
concepts/           <slug>.md notes on building blocks and theory, linked from the designs;
                    <slug>/ holds the implementation loop's files when a concept has a crate
design-doc/<slug>/  requirement.md is the signed-off requirements; scoping.md is its working record;
                    scoping-interview.md logs the scoping questions and answers;
                    design.md is the RFC with its loop state; review.md is the review ledger;
                    loop.md logs the user's decisions in the design loop;
                    rfc.md is the exported RFC; review-<k>-deep-dive.md walks through a review;
                    diagrams/ holds its diagram sources (architecture.md is the Mermaid one);
                    deck/ holds its slides (deck.md; deck.pdf is a build output);
                    impl.md is the crate's plan and log; impl-review.md is the code review ledger
trade-offs/         <a>-vs-<b>.md compares the alternatives for one decision in a design, with
                    numbers, and ends in the decision taken; it links the design and its review
drills/<slug>.md    the user's recall record for a note or a design; git-ignored, never committed
src/                Cargo workspace; src/<slug>/ is one crate per system or concept
README.md           index of all designs (status · started · code)
```

- Each system or concept has one kebab-case slug (`url-shortener`), used unchanged in folder names, the README index and commit messages. No number prefixes.
- Design docs link to concept notes instead of re-explaining a building block.
- Every `design-doc/<slug>/rfc.md` is published on the Design tab of the practice site (https://lambdanotfound.github.io/practice/#design). The site's deploy copies this repository in daily and parses each RFC by the shape `rfc-spec.md` fixes: section names, the `| ID | Requirement |` tables and the `| ID | Edge case |` table, the "forcing question" sentence, each Alternatives group's `**Chosen:**` line and `**Name.** Pro: … Con: …` bullets, one bold bullet per failure mode, and the Overview's architecture drawing (a Mermaid block other than a sequence, an embedded image, or the `*Diagram:` line), which the site shows as its own Architecture diagram step, with a `...:` lead-in paragraph before it and a legend list after it. The parser is `practice/src/lib/rfc.ts` in `LambdaNotFound/lambdanotfound.github.io`; change it in the same piece of work as any change to that shape. `/new-design`'s `scripts/check_rfc.py` ports its parsing and errors on whatever the tab would drop or misread. The design loop runs it, with `scripts/check_diagrams.py`, on every pass and before every export; the pre-commit hook runs it on a staged `rfc.md` and blocks on an error, and `check-skills` warns about every committed one that breaks it. Change it with the parser and the spec.

## How we work

- **Scoping: interview, then sign off.** `/scope-problem` comes before a design. Claude interviews the user in themed rounds, three to five for a system: numbered questions that each carry a proposed default to correct, then a dialog for the round's trade-offs. It checks the draft for clashes and gaps after every round, reads this repo and the sources the user names, and writes `requirement.md` for the user to sign. The doc keeps to the core of the problem: at most five FRs, five NFRs and five edge cases (EC), with validation and error codes left to the design. A row that lets the system break another row says so by ID ("as an exception to FR2"). The RFC carries those rows verbatim and cites them by ID. A design redone from the start is archived at the tag `<slug>-v<n>` (`url-shortener-v1`, `delivery-service-v2`) and its folder reset. The post-commit hook pushes branches, not tags: the user pushes an archive tag by hand (`git push origin <slug>-v<n>`). The new scoping reads the old interview log at that tag and asks only what it leaves open or what has changed, since the user has answered the rest once.
- **Design docs: an agent loop writes the RFC.** `/new-design` takes the signed requirement doc and runs a design-review loop of fresh subagents: an investigator writes the design, the user confirms its API, data model and data flow at a checkpoint after the first draft, and again after any revision that changes what they confirmed, a bar-raiser challenges it in rounds until it approves or escalates, and an auditor gives the approved text one editorial pass. Claude leads the loop, writes no design itself, and commits each stage. The user decides what the loop escalates. The RFC is interview-sized: at most 1,500 words, with deep dives into the two riskiest areas, naming mechanisms rather than a product's settings, so it could be presented in a 45 to 60 minute design interview; the bar-raiser raises only what a senior interviewer would, and writes short ledger sections that open with a summary (the user's choice, 12/15/26). Don't hand-write or hand-edit `design.md`, `review.md` or `rfc.md`.
- **Reviews: on demand, by a fresh bar-raiser.** `/review-design` critiques a design from this repo or any design doc by path, with an optional focus area. Findings go to the design's `review.md` with IDs. Go through them with the user as a coach; a design changes only when the user picks the objections to fix. When the user asks, Claude writes the walk-through and the user's decision on each objection into `review-<k>-deep-dive.md` beside the ledger, to `/review-design`'s deep-dive spec: a teaching note that someone who has read only the requirements can follow, with sequence diagrams and an options table per blocking finding. No loop reads it. A nit that a fix's check leaves open is fixed, on the user's word, by one more scoped pass and check from a fresh snapshot (`review V<k> pass 2: <ID>`, then `review V<k> check 2`), as V1.1-1 of delivery-service was (archived at tag `delivery-service-v3`).
- **Concept notes: Claude writes them.** `/write-concept` writes `concepts/<slug>.md` from primary sources it reads in the session, with check-your-understanding questions and a sources list that says what was read and what is cited from memory. The user annotates under My notes, which Claude never edits. It links a note to the designs that use it, and never edits a design to link back. Index: `concepts/README.md`.
- **Recall: Claude asks, the user answers.** `/drill` questions the user on a concept note or a design, one question at a time: a failure to predict, a number to change, a decision to defend. It grades each answer against the doc, never against memory, and asks one follow-up where the answer was thin. The record in `drills/` brings back what was missed. It is private: don't commit it or quote it into a tracked file. A cloud container takes the record with it, so there Claude gives it in the reply for the user to keep.
- **Code: an agent loop writes the crate, tests first.** `/implement-design` takes the RFC and runs an implementation loop of fresh subagents: a coding expert plans the crate and the user approves the plan; it writes the types and failing tests, which a bar-raiser reviews against the design; then it writes the logic, which the bar-raiser reviews against the checks Claude ran. Claude leads the loop and writes no code itself. The user decides what the loop escalates and reads the finished crate by hand. Don't hand-edit `impl.md` or `impl-review.md`. One exception: once a loop has closed, crate work the user asks for directly (a test, a fix) is done by hand, said to be unreviewed, and described in `impl.md` under a dated subsection marked "added by hand", with the loop's own lines left as they are. A change to a requirement still goes through `/new-design` as an amendment.
- **Slides: Claude writes the deck from the doc.** `/make-deck` turns an RFC, a concept note or any doc into `deck/deck.md` beside it and prints `deck.pdf` with a local Chrome. Every number and requirement ID on a slide comes from the source, which a script checks; it never edits the source. The PDF is a build output, git-ignored. The user wants the look minimal and the content visual: about a third of the main slides are Mermaid diagrams (architecture, request paths, timelines, charts), and Claude looks at every rendered page before handing a deck over.
- **Diagrams: Mermaid first.** Every diagram in a design doc is a Mermaid block, inline: sequence and flow diagrams where the flow is explained, and the architecture diagram in the Overview. An Excalidraw SVG or PNG is drawn only when the user asks for one (the user's choice, 12/14/26). A block isn't done until it has rendered and Claude has looked at it: a `;` in a sequence message silently ends the statement (the first url-shortener RFC's creation diagram, archived at tag `url-shortener-v1`, has this), valid syntax can still draw the wrong thing, and Mermaid's own layout can run lines through boxes. To look at every block in a file, run `/new-design`'s `scripts/check_diagrams.py <file.md>`: it draws each with the Mermaid that `/make-deck` pins, cached at `~/.cache/make-deck/mermaid-11.4.1.min.js`, reports the ones that break, and names a PNG of each to read. The architecture diagram starts as the RFC's `*Diagram:` brief. `/new-design`'s Close draws it with `/draw-diagram <slug> format: mermaid out: design-doc/<slug>/diagrams/architecture.md`, renders it and checks it against the design, and the investigator embeds it (`embed the diagram: diagrams/architecture.md`), replacing the brief with a lead-in paragraph that ends in a colon, the block verbatim, and a short legend list. The block doesn't count toward the word budget, but the lead-in and legend do, so they fit in the words the brief frees. url-shortener and delivery-service embed theirs this way. To look at an Excalidraw drawing on macOS, render it with `qlmanage -t -s 1600 -o <scratchpad> <file>` and read the PNG; elsewhere, read the SVG's `<text>` labels.

## Changing a skill

The flow, the case format and what each case kind checks are in `evals/README.md`.

- After editing a skill, run `scripts/check-skills`. It's free, and the pre-commit hook runs it too, then names the eval cases that read a staged file and have no passing result for it. `scripts/eval-skills --status` lists every such case, for free.
- The skills are installed globally. On main, each commit copies `.claude/skills/`, minus each `evals/` folder, into `~/.claude/skills/` (`scripts/sync-skills`). A personal skill outranks a project skill of the same name, so that copy is what runs, in this repo too. To try an uncommitted edit by hand, run `scripts/sync-skills --worktree`, then `scripts/sync-skills` to go back to the committed version. The evals read this repo's folder, so they don't need it.
- The hooks install into the home of the macOS account that commits, and two accounts commit here. Another account's copies catch up at its next session in this repo on main: the SessionStart hook in `.claude/settings.json` runs `scripts/sync-skills --quiet`. Sessions in other projects get no catch-up until then.
- `scripts/eval-skills <skill>` runs the cases that test that skill once each, the wrapper's included; `--resume` with no skill runs what is untested; `--full` runs each case three times with a baseline. They all make billed model runs, so run them when the user asks or agrees. Use `--full` before committing a change to what a skill does.
- `/make-deck` also has a scored bench (`.claude/skills/make-deck/evals/bench.py`, in `evals/README.md`): before committing a change to what it writes, run it against the committed `baseline.json`, and save a new baseline in the same commit when the change is meant. It is billed like `--full`.
- A skill counts as implemented when it has at least three eval cases, covering the trigger, first-turn, mid-state and artifact kinds.
- A bug found in a skill gets a regression case in the same change as its fix. Run the case once on the old text (in a scratch worktree, as below) and check that its new grader fails there: a grader that passes the old text proves nothing. A regex grader matches the wording the rule is about, not only an ID, which an incidental cite ("alerted per NFR4") also matches.
- A bug is something a run showed. A gap found only by reading a skill gets one run against the current text before any fix, when the user agrees to it: a throwaway case in a scratch worktree (`git worktree add --detach <path> HEAD`), about $0.25 on Opus. If the run goes wrong, fix the skill and keep the case as its regression case. If it passes, change nothing and delete the case.
- A case for a subagent that judges or edits (bar-raiser, author, auditor) tests both mistakes: missing what is wrong, and blocking or changing what is right. Prove by arithmetic or a simulation that a planted flaw breaks a signed requirement and that the sound version doesn't. Before the first paid run, try the regex graders for free on files written by hand: the untouched start, two good results in different words, and one damaged result per rule. Then show the user the drafted case and ask for the run.
- An eval case is one turn in a sandbox with no web access, no Rust toolchain and no personal skills (the auditor runs there without `humanizer`). It can run one subagent, not a whole loop. What a case cannot reach (a second turn, a page read online, a full loop) gets one real run after the commit that installs the skill. Report what that run showed, and put anything it found in the skill to the user before editing.
- A new skill is wired in outside its own folder too: a routing case that fires it, its name in the grader of `concept-question-fires-nothing`, a row in the README's workflow table, and its entries in this file's layout and "How we work".
- The skills are written for Opus, the model they mainly run on. Evaluate them there: `scripts/eval-skills <skill> --model opus`. Without `--model` the script uses your Claude Code default, which may be another model. A change made for one model gets a baseline: run the affected targets on that model before the edit, and again after.
- Eval runs spend the same usage limit as the session. `eval-skills` stops at the first run that hits it and exits 2: after the reset, rerun the same command with `--resume`, which skips the cases that finished. Don't debug a limit stop.
- The loop skills dispatch their subagents at `high` effort. Go higher only when the user names a level.
- This repository is public. A skill writes repository-relative paths into the files it commits, never absolute ones, and keeps raw tool logs out of git.
- A skill's scripts use the Python standard library and tools the user already has (Chrome, git), never a package the skill installs or runs with `npx`. When a skill needs a third-party file, pin its exact version and check its hash, as `render_deck.py` does for Mermaid; to upgrade, change the version and the hash together. In a cloud session the npm registry is reachable and CDNs may not be: fetch a pinned tarball and extract the one file, without installing it.
- A skill that writes something visual is checked by looking at it, not only by its exit code: render the pages to PNG (`pdftoppm -r 50 -png`, or Ghostscript's `-sDEVICE=png16m` where pdftoppm is missing) and read them. Each check script also gets a test for what looking found (`make-deck`'s overflow and Mermaid tests run a real Chrome, and skip without one).
- **Evals in a cloud session.** The runner refuses every run unless `bubblewrap` and `socat` are installed (`apt-get install -y bubblewrap socat`); those runs cost nothing and score 0, so read the error before reading the score. An artifact case can also fail because the sandbox mounted the run's folder read-only: read the trace, and rerun before suspecting the skill.
- Third-party skills stay out of `.claude/skills/`: everything there is linted, owes eval cases and is installed globally. Install one as a personal skill in `~/.claude/skills/` instead. The auditor, `/scope-problem`'s humanize pass and `/write-concept` load a skill named `humanizer` when the session has one, and this repo's rules win where the two disagree.

## Coaching style

- Skip the fundamentals, except about products: say what a database, queue or cache product is and does before comparing it with another. Push on trade-offs, failure modes and behavior at scale.
- Put a choice in plain words: what each side costs, what teams usually do, and a recommendation.
- Rust: explain only async, lifetimes and concurrency subtleties.
- Cite the matching chapter or guide when one exists: Alex Xu's *System Design Interview* (vol. 1–2), *Designing Data-Intensive Applications*, Hello Interview.
- These notes are for long-term learning as well as interview prep: favor understanding why a design works over memorizing patterns.

## Commit messages

Checked by `.githooks/commit-msg` (each clone enables it once: `git config core.hooksPath .githooks`; in a cloud session the SessionStart hook in `.claude/settings.json` does):

```
MM/DD/YY: <slug>: <what changed>      first line, max 72 chars; "<slug>: " only when it's about one system

Co-Authored-By: Name <email>          optional: a blank line, then only Key: value lines
```

- The date is today's local date (`date +%m/%d/%y`). It's checked as a format only.
- Keep messages concise. No free-text body.
- Every commit is pushed: the post-commit hook pushes the branch to its upstream (the user's choice, 12/15/26), so a commit publishes it to this public repository. The hook never forces: a branch with no upstream, or one that has diverged from it (after amending or rebasing a pushed commit), stays local and the hook says so. `git config hooks.autopush false` turns it off in one clone.
- Commit only when the user asks. `/new-design` is the standing exception: it commits each stage of its loop without asking (the user's instruction, 11/28/26), staging only the design's folder and the README, on the current branch, `main` included. In a cloud session a stop hook asks to commit and push whenever the tree is dirty; Claude takes that as a request for the session branch only. `main` changes only when the user says so (they may say "master": the default branch is `main`), and a merge that conflicts keeps `main`'s wording where both sides fixed the same thing.
- In a cloud session `git config user.name` is "Claude", not the user. A doc's author comes from the doc's own header or from the user, never from git there.

## Rust

- The workspace root is `src/Cargo.toml`; `/implement-design` creates it with the first crate. Rust may not be installed yet, so check `cargo --version` first.
- Run cargo against `src/`: `cargo test -p <slug>`, `cargo clippy --all-targets`, `cargo fmt`. From the repository root, pass `--manifest-path src/Cargo.toml` instead of `cd src`: a `cd` in a Bash call persists as the session's working directory and breaks the user's slash commands.
