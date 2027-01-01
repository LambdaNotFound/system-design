#!/usr/bin/env python3
"""Check a make-deck Markdown deck against its source doc. Standard library only.

    check_deck.py deck.md                 the source is the front matter's `source:` path
    check_deck.py deck.md --source x.md   or the path given here

Errors are what references/deck-spec.md forbids; warnings are worth a look. It prints one
line per finding and a last line `N errors, M warnings`, and exits 1 on any error.

What it checks:
- front matter with `title` and `source`, and a source file that exists;
- a title slide first, with at most two lines under its `# `, and one `## ` title
  on every other slide;
- the slide budget: main slides (before a slide titled `Backup: ...` or `Appendix: ...`) within
  `slides:` from the front matter, else 13;
- per slide: at most 6 bullets, at most 45 words of body text outside code and tables,
  code blocks of at most 14 lines, tables of at most 7 rows and 4 columns; a Mermaid
  diagram of at most 24 lines, a flowchart of at most 12 nodes, alone on its slide but for 20
  words of title and caption; a bar chart whose value axis starts at 0;
- fidelity: every number of two or more digits, and every requirement ID (FR3, NFR11, EC2, LLD1),
  appears in the source, and a number the source gives only with other units keeps its unit.
  A single digit is checked when it carries a unit of time or size. A title slide's date and
  "10x" are not the source's to state;
- no em or en dashes in slide text;
- every image path exists, and an image stands alone on its line.

What it cannot check: a single digit with no unit, a name, or whether a claim is what the ID or
number beside it says in the source. Those are read against the source by eye.
"""
import argparse
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_deck import parse_deck, slide_title, split_row  # noqa: E402

MAX_BULLETS, MAX_WORDS, MAX_CODE, MAX_ROWS, MAX_COLS = 6, 45, 14, 7, 4
MAX_MERMAID, MAX_DIAGRAM_WORDS = 24, 20   # a diagram slide: its source, and the words beside it
MAX_NODES = 12   # a flowchart's
DEFAULT_SLIDES = 13   # 20 minutes, the default talk
MARKER = "<!-- loop state below: not part of the RFC -->"   # in rfc-draft.md; the RFC ends above it
# "Backup: x", "Backup 2: x" or a bare "Backup". "Backup nodes take over" is a claim, not a backup slide.
BACKUP = re.compile(r"^(backup|appendix)(\s+(\w{1,2}|slides?))?\s*(:|$)", re.I)
BACKUP_WORD = re.compile(r"^(backup|appendix)\b", re.I)
NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
REQ_ID = re.compile(r"\b(?:FR|NFR|EC|LLD)\d+\b")
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)")
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DATE = re.compile(rf"\b\d{{1,2}}/\d{{1,2}}/\d{{2,4}}\b|\b\d{{4}}-\d\d-\d\d\b"
                  rf"|\b{MONTH}\.? \d{{1,2}}(?:, \d{{4}})?\b|\b(?:\d{{1,2}} )?{MONTH}\.? \d{{4}}\b", re.I)
TEN_X = re.compile(r"(?<![\w.])10\s?[x\u00d7](?!\w)", re.I)   # "what changes at 10x", the interview question
WORDS = {w: str(n) for n, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
UNITS = {"ns": "ns|nanoseconds?", "us": "us|\u00b5s|\u03bcs|microseconds?", "ms": "ms|msec|milliseconds?",
         "s": "s|secs?|seconds?", "min": "mins?|minutes?", "h": "h|hrs?|hours?", "day": "days?",
         "week": "weeks?", "month": "months?", "year": "years?", "KB": "kb|kib|kilobytes?",
         "MB": "mb|mib|megabytes?", "GB": "gb|gib|gigabytes?", "TB": "tb|tib|terabytes?",
         "PB": "pb|pib|petabytes?", "%": "%|percent"}
UNIT = "|".join(f"(?:{names})" for names in UNITS.values())
QUANTITY = re.compile(rf"(?<![\w.])(\d[\d,]*(?:\.\d+)?)(?:\s*(?:to|or|and|-)\s*(\d[\d,]*(?:\.\d+)?))?"
                      rf"[ -]?({UNIT})(?![\w])", re.I)


def strip_code_and_tables(body):
    """Return (prose_lines, code_blocks, tables): prose excludes fenced code and table rows."""
    prose, code, tables, block, table, fenced, lang = [], [], [], [], [], False, ""
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            if fenced:
                code.append((lang, block))
                block = []
            else:
                lang = line.strip()[3:].strip()
            fenced = not fenced
            continue
        if fenced:
            block.append(line)
            continue
        if line.lstrip().startswith("|"):
            table.append(line)
            continue
        if table:
            tables.append(table)
            table = []
        prose.append(line)
    if table:
        tables.append(table)
    return prose, code, tables


def numbers_in(text):
    return {n.replace(",", "") for n in NUMBER.findall(text)}


def quantities_in(text, in_words=False):
    """{(number, unit)} for every number with a unit of time or size: "1 to 3 s" gives both.
    With in_words, for the source, "seven days", "a minute" and "every second" count too."""
    if in_words:
        text = re.sub(rf"\b({'|'.join(WORDS)})(?=[ -](?:{UNIT})\b)", lambda m: WORDS[m.group(1).lower()], text,
                      flags=re.I)
        text = re.sub(rf"\b(?:an?|each|every|per|the) (?={UNIT}\b)", "1 ", text, flags=re.I)
        text = re.sub(rf"(?<=\w)/(?=(?:{UNIT})\b)", " 1 ", text)
    out = set()
    for low, high, unit in QUANTITY.findall(text):
        name = next(u for u, names in UNITS.items() if re.fullmatch(names, unit, re.I))
        out |= {(n.replace(",", ""), name) for n in (low, high) if n}
    return out


def flowchart_nodes(block):
    """The nodes a Mermaid flowchart draws, or an empty set for another kind of diagram."""
    if not block or not re.match(r"^\s*(flowchart|graph)\b", next((l for l in block if l.strip()), "")):
        return set()
    nodes, groups = set(), set()
    for line in block:
        line = re.sub(r"%%.*", "", line).strip()
        group = re.match(r"^subgraph\s+([\w-]+)", line)
        if group:
            groups.add(group.group(1))
        if not line or re.match(r"^(flowchart|graph|subgraph|end|direction|classDef|class|style|linkStyle|click)\b", line):
            continue
        line = re.sub(r'"[^"]*"', "", line)
        line = re.sub(r"\|[^|]*\|", " ", line)                                  # -->|label|
        line = re.sub(r"(--|==|-\.)\s+[^->=.]+?\s+(--+>|==+>|\.-+>|---+)", r" \2 ", line)   # -- label -->
        while re.search(r"[\[({][^\[\](){}]*[\])}]", line):                      # node shapes and their text
            line = re.sub(r"[\[({][^\[\](){}]*[\])}]", " ", line)
        for part in re.split(r"\s*(?:<?[-=.]{2,}(?:>|[ox](?=\s))?|&|;)\s*", line):
            name = re.match(r"^\s*(\w[\w-]*)", part.replace(":::", " "))
            if name:
                nodes.add(name.group(1))
    return nodes - groups


def bar_axis_from_zero(block):
    """False for a Mermaid bar chart whose value axis does not start at 0: Mermaid then starts it
    at the smallest bar, which draws that bar with no height."""
    if not re.match(r"^\s*xychart", next((l for l in block if l.strip()), "")):
        return True
    if not any(re.match(r"^\s*bar\b", l) for l in block):
        return True
    return any(re.match(r"^\s*y-axis\b.*?(?<![\w.])0(\.0+)?\s*-->", l) for l in block)


def check(deck_path, source_path=None):
    errors, warnings = [], []
    deck_path = Path(deck_path)
    fields, slides = parse_deck(deck_path.read_text(encoding="utf-8"))

    for key in ("title", "source"):
        if not fields.get(key):
            errors.append(f"front matter: no `{key}:` line")
    source = Path(source_path) if source_path else None
    if source is None and fields.get("source"):
        for base in [deck_path.parent] + list(deck_path.resolve().parents) + [Path.cwd()]:
            if (base / fields["source"]).exists():
                source = base / fields["source"]
                break
    if source is None or not source.exists():
        errors.append(f"source not found: {fields.get('source') or source_path}")
        source_text = None
    else:
        source_text = source.read_text(encoding="utf-8").split(MARKER)[0]
    src_numbers = numbers_in(source_text) if source_text else set()
    src_quantities = quantities_in(source_text, in_words=True) if source_text else set()
    # Numbers the source also gives with no unit beside them: those may take any unit in the deck.
    src_bare = numbers_in(QUANTITY.sub(" ", source_text)) if source_text else set()
    src_ids = set(REQ_ID.findall(source_text)) if source_text else set()

    if not slides:
        errors.append("the deck has no slides")
        return errors, warnings
    if not re.match(r"^\s*#\s", slides[0]["body"]):
        errors.append("slide 1: the first slide is the title slide, opening with one `# ` heading")
    else:
        extra = [l for l in slides[0]["body"].splitlines() if l.strip() and not re.match(r"^\s*#\s", l)]
        if len(extra) > 2:
            errors.append(f"slide 1: {len(extra)} lines under the title; the limit is 2")

    try:
        budget = int(fields.get("slides", DEFAULT_SLIDES))
    except ValueError:
        budget = DEFAULT_SLIDES
        warnings.append(f"front matter: `slides:` is not a number; using {DEFAULT_SLIDES}")
    main, in_backup = 0, False
    for n, slide in enumerate(slides, 1):
        where = f"slide {n}"
        body, notes = slide["body"], slide["notes"]
        title = slide_title(body)
        prose, code, tables = strip_code_and_tables(body)
        if sum(1 for l in body.splitlines() if l.lstrip().startswith("```")) % 2:
            errors.append(f"{where}: a code fence is never closed, so it swallows what follows")
        if n > 1:   # headings outside code: a `# comment` in a code block is not one
            heads = [l for l in prose if re.match(r"^##\s+\S", l)]
            if len(heads) != 1:
                errors.append(f"{where}: needs exactly one `## ` title, has {len(heads)}")
            if any(re.match(r"^#\s", l) for l in prose):
                errors.append(f"{where}: `# ` belongs to the title slide only")
        if BACKUP.match(title or ""):
            in_backup = True
        elif BACKUP_WORD.match(title or "") and not in_backup:
            warnings.append(f"{where}: `{title}` counts as a main slide; a backup slide's title is `Backup: ...`")
        if not in_backup:
            main += 1

        diagrams = [b for lang, b in code if lang == "mermaid"]
        text = [l for l in prose if not re.match(r"^\s*#{1,3}\s", l)]
        bullets = sum(1 for l in text if re.match(r"^\s*([-*]|\d+\.)\s+", l))
        if bullets > MAX_BULLETS:
            errors.append(f"{where}: {bullets} bullets; the limit is {MAX_BULLETS}")
        words = len(re.sub(r"!\[[^\]]*\]\([^)]*\)", "", " ".join(text)).split())
        if diagrams and words > MAX_DIAGRAM_WORDS:
            errors.append(f"{where}: {words} words beside a diagram; the limit is {MAX_DIAGRAM_WORDS}:"
                          " the diagram is the content, the rest goes to notes")
        elif words > MAX_WORDS:
            errors.append(f"{where}: {words} words outside code and tables; the limit is {MAX_WORDS}")
        for lang, block in code:
            if lang == "mermaid":
                if len(block) > MAX_MERMAID:
                    errors.append(f"{where}: a Mermaid diagram of {len(block)} lines; the limit is "
                                  f"{MAX_MERMAID}: split it, or draw less")
                nodes = flowchart_nodes(block)
                if len(nodes) > MAX_NODES:
                    errors.append(f"{where}: a flowchart of {len(nodes)} nodes; the limit is {MAX_NODES}: "
                                  "split it, or draw less")
                if not bar_axis_from_zero(block):
                    errors.append(f"{where}: a bar chart whose value axis does not start at 0, so its bars "
                                  "mislead: write `y-axis \"<unit>\" 0 --> <the largest value>`")
            elif len(block) > MAX_CODE:
                errors.append(f"{where}: a code block of {len(block)} lines; the limit is {MAX_CODE}")
        if len(diagrams) > 1:
            errors.append(f"{where}: {len(diagrams)} Mermaid diagrams; a slide holds one")
        if diagrams and len(code) + len(tables) > 1:
            errors.append(f"{where}: a Mermaid diagram shares its slide with code or a table")
        for table in tables:
            rows = [r for r in table if not re.fullmatch(r"\s*\|?[\s:|-]+\|?\s*", r)]
            cols = max(len(split_row(r)) for r in rows) if rows else 0
            if len(rows) > MAX_ROWS:
                errors.append(f"{where}: a table of {len(rows)} rows; the limit is {MAX_ROWS}")
            if cols > MAX_COLS:
                errors.append(f"{where}: a table of {cols} columns; the limit is {MAX_COLS}")
        if not body.strip() or (n > 1 and not "".join(text).strip() and not code and not tables
                                and not IMAGE.search(body)):
            warnings.append(f"{where}: no content below the title")

        visible = body
        for ch, name in (("—", "em dash"), ("–", "en dash")):
            if ch in visible or ch in notes:
                errors.append(f"{where}: an {name}; use a period, comma, colon or parentheses")
        if source_text is not None:
            scan = TEN_X.sub(" ", (DATE.sub(" ", body) if n == 1 else body) + "\n" + notes)
            for number in sorted(numbers_in(scan)):
                if len(number.replace(".", "")) >= 2 and number not in src_numbers:
                    errors.append(f"{where}: the number {number} is not in the source")
            for number, unit in sorted(quantities_in(scan) - src_quantities):
                given = sorted(u for v, u in src_quantities if v == number)
                if len(number.replace(".", "")) == 1 and number != "0":
                    errors.append(f"{where}: {number} {unit} is not in the source")
                elif given and number in src_numbers and number not in src_bare:
                    errors.append(f"{where}: {number} {unit} is not in the source, which says "
                                  + " or ".join(f"{number} {u}" for u in given))
            for rid in sorted(set(REQ_ID.findall(scan))):
                if rid not in src_ids:
                    errors.append(f"{where}: {rid} is not in the source")
        for line in prose:
            if IMAGE.search(line) and not re.fullmatch(r"\s*!\[[^\]]*\]\([^)\s]+\)\s*", line):
                errors.append(f"{where}: an image shares its line with text, so only its caption prints:"
                              " give it a line of its own")
        for target in IMAGE.findall(body):
            if not (deck_path.parent / target).exists():
                errors.append(f"{where}: image not found: {target}")
        if n > 1 and not notes and not in_backup:
            warnings.append(f"{where}: no speaker notes")

    if main > budget:
        errors.append(f"{main} main slides; the budget is {budget}. Cut, merge, or move some to Backup")
    return errors, warnings


def main():
    ap = argparse.ArgumentParser(description="Check a make-deck deck against its source.")
    ap.add_argument("deck")
    ap.add_argument("--source")
    a = ap.parse_args()
    if not Path(a.deck).exists():
        print(f"check_deck: no such file: {a.deck}")
        return 2
    errors, warnings = check(a.deck, a.source)
    for e in errors:
        print(f"  error  {e}")
    for w in warnings:
        print(f"  warn   {w}")
    print(f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
