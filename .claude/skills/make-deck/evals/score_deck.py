#!/usr/bin/env python3
"""Score a make-deck deck against its source, deterministically. Standard library only.

    score_deck.py deck.md                    one JSON object of metrics on stdout
    score_deck.py deck.md --source x.md      the source, when front matter can't find it
    score_deck.py deck.md --render           also render it and count the renderer's findings

The eval cases grade pass or fail; this measures how good a deck is, so bench.py can
compare a skill edit against the baseline the current skill set. Every metric is computed
from the files alone, with no model, so the same deck always gets the same score.

Metrics, with the direction that is better:
  main_slides, backup_slides, budget  counts; over_budget is main_slides > budget (lower)
  check_errors, check_warnings        check_deck.py's findings on the final deck (lower)
  diagram_share                       diagram slides (Mermaid or an image) among the main
                                      slides after the title; deck-spec asks about a third (higher)
  diagram_kinds                       distinct Mermaid kinds drawn (higher)
  claim_title_share                   main titles of 5+ words with no topic-label shape (higher)
  notes_share                         main slides after the title that have notes (higher)
  notes_cite_share                    of those, notes that name a heading of the source (higher)
  id_coverage                         the source's FR/NFR/EC IDs that the deck cites (higher)
  mean_words, max_words               words per main slide outside code and tables (lower)
  render_errors, render_warnings      with --render: render_deck.py's findings (lower)
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from check_deck import BACKUP, DEFAULT_SLIDES, REQ_ID, IMAGE, check, strip_code_and_tables  # noqa: E402
from render_deck import parse_deck, slide_title  # noqa: E402

# Titles that name a topic instead of making a claim. A title of fewer than five words is
# counted as a label too: "Rate limiting at scale" proves nothing.
LABEL = re.compile(r"^(backup:?\s*)?(overview|agenda|summary|background|problem|requirements?|"
                   r"estimates?|architecture|api|data model|alternatives?|trade-?offs?|"
                   r"failure modes?|risks?|open questions|questions|next steps|thank you|q&a)\b[\s:.]*$",
                   re.I)
MERMAID_KIND = re.compile(r"^\s*(\w[\w-]*)")


def find_source(deck_path, fields, source_arg):
    if source_arg:
        return Path(source_arg)
    for base in [deck_path.parent] + list(deck_path.resolve().parents) + [Path.cwd()]:
        if fields.get("source") and (base / fields["source"]).exists():
            return base / fields["source"]
    return None


def render_findings(deck_path):
    """Run render_deck.py; return (errors, warnings, exit code). Exit 2 means it could not render."""
    proc = subprocess.run([sys.executable, "-B", str(SCRIPTS / "render_deck.py"), str(deck_path)],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    lines = proc.stdout.splitlines()
    return (sum(1 for l in lines if l.strip().startswith("error")),
            sum(1 for l in lines if l.strip().startswith("warn")), proc.returncode)


def score(deck_path, source_arg=None, render=False):
    deck_path = Path(deck_path)
    fields, slides = parse_deck(deck_path.read_text(encoding="utf-8"))
    source = find_source(deck_path, fields, source_arg)
    source_text = source.read_text(encoding="utf-8") if source and source.exists() else ""
    headings = [h.strip().lower() for h in re.findall(r"^#{2,4}\s+(.+)$", source_text, re.M)]
    # Requirement IDs the source defines in a table row, not every cite.
    defined = set(re.findall(r"^\|\s*((?:FR|NFR|EC)\d+)\s*\|", source_text, re.M))

    try:
        budget = int(fields.get("slides", DEFAULT_SLIDES))
    except ValueError:
        budget = DEFAULT_SLIDES
    main, backup, in_backup = [], [], False
    for slide in slides:
        if BACKUP.match(slide_title(slide["body"]) or ""):
            in_backup = True
        (backup if in_backup else main).append(slide)
    body_slides = main[1:]   # the main slides after the title slide

    diagrams, kinds, claims, noted, cited, words, cites = 0, set(), 0, 0, 0, [], set()
    for slide in body_slides:
        body, notes = slide["body"], slide["notes"]
        prose, code, _tables = strip_code_and_tables(body)
        mermaid = [block for lang, block in code if lang == "mermaid"]
        if mermaid or IMAGE.search(body):
            diagrams += 1
        for block in mermaid:
            first = next((l for l in block if l.strip()), "")
            match = MERMAID_KIND.match(first)
            if match:
                kinds.add(match.group(1))
        title = slide_title(body) or ""
        if len(title.split()) >= 5 and not LABEL.match(title):
            claims += 1
        if notes.strip():
            noted += 1
            low = notes.lower()
            if any(h and h in low for h in headings):
                cited += 1
        text = [l for l in prose if not re.match(r"^\s*#{1,3}\s", l)]
        words.append(len(re.sub(r"!\[[^\]]*\]\([^)]*\)", "", " ".join(text)).split()))
    for slide in slides:
        cites.update(REQ_ID.findall(slide["body"] + "\n" + slide["notes"]))

    errors, warnings = check(deck_path, str(source) if source else None)
    n = len(body_slides)
    result = {
        "main_slides": len(main),
        "backup_slides": len(backup),
        "budget": budget,
        "over_budget": len(main) > budget,
        "check_errors": len(errors),
        "check_warnings": len(warnings),
        "diagram_share": round(diagrams / n, 3) if n else 0.0,
        "diagram_kinds": len(kinds),
        "claim_title_share": round(claims / n, 3) if n else 0.0,
        "notes_share": round(noted / n, 3) if n else 0.0,
        "notes_cite_share": round(cited / noted, 3) if noted else 0.0,
        "id_coverage": round(len(cites & defined) / len(defined), 3) if defined else None,
        "mean_words": round(sum(words) / n, 1) if n else 0.0,
        "max_words": max(words) if words else 0,
    }
    if render:
        r_err, r_warn, code = render_findings(deck_path)
        result.update(render_errors=r_err if code != 2 else None,
                      render_warnings=r_warn if code != 2 else None)
    return result


def main():
    ap = argparse.ArgumentParser(description="Score a make-deck deck against its source.")
    ap.add_argument("deck")
    ap.add_argument("--source")
    ap.add_argument("--render", action="store_true", help="also run render_deck.py and count its findings")
    a = ap.parse_args()
    if not Path(a.deck).exists():
        print(f"score_deck: no such file: {a.deck}", file=sys.stderr)
        return 2
    print(json.dumps(score(a.deck, a.source, a.render), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
